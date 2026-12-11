"""Shared boot + fake machine pieces for the PR5 verification lanes.

The lane kit runs the PR5 head (b9d7d87cc on feat/agent-machines) against the
real stack: backend source in /tmp/pr5-work, the sidecar built in its dist,
the parity suite's upstream mock, and a headless Chromium at locale en-US.
Screenshots land in /tmp/swarm-pr5/verify.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, "/tmp/open-webui-tests")

TESTS = Path("/tmp/open-webui-tests")
SHOTS = Path("/tmp/swarm-pr5/verify")
LANE = Path("/tmp/pr5-verify-lane")
DISK_ROOT = LANE / "machine-disk"
SIDECAR_PORT = 8944
FAKE_PORT = 18944
BACKEND = Path("/tmp/pr5-work")
AGENT_MODEL_ID = "agent-machine.test"


def log(message: str) -> None:
    print(f"[lane] {message}", flush=True)


def boot_sidecar(backend: str | Path = BACKEND) -> None:
    subprocess.run(["pkill", "-f", "[o]penai_fake.py"], check=False)
    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)
    time.sleep(1.2)
    subprocess.run(
        [str(TESTS / "agent_sidecar" / "boot_sidecar.sh"), "start", str(backend), str(SIDECAR_PORT)],
        check=True,
        env={**os.environ, "AGENT_SIDECAR_LANE_DIR": str(LANE)},
    )


def stop_sidecar() -> None:
    subprocess.run(
        [str(TESTS / "agent_sidecar" / "boot_sidecar.sh"), "stop"],
        check=False,
        env={**os.environ, "AGENT_SIDECAR_LANE_DIR": str(LANE)},
    )


MACHINE_KEY = "sk-own-9802"

MACHINE_SPEC = {
    "openapi": "3.0.0",
    "info": {"title": "Harbour machine", "version": "1"},
    "paths": {
        "/execute": {
            "post": {
                "operationId": "run_command",
                "parameters": [{"name": "wait", "in": "query", "schema": {"type": "number"}}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"type": "object", "properties": {"command": {"type": "string"}}}
                        }
                    },
                },
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/files/read": {
            "get": {
                "operationId": "read_file",
                "parameters": [{"name": "path", "in": "query", "required": True, "schema": {"type": "string"}}],
                "responses": {"200": {"description": "ok"}},
            }
        },
        "/files/write": {
            "post": {
                "operationId": "write_file",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                            }
                        }
                    },
                },
                "responses": {"200": {"description": "ok"}},
            }
        },
    },
}


class MachineDisk:
    """The machine side of a roundtrip: files land on real disk, one directory
    per chat session, keyed by the X-Session-Id header the executor sends."""

    def __init__(self) -> None:
        LANE.mkdir(parents=True, exist_ok=True)
        DISK_ROOT.mkdir(parents=True, exist_ok=True)
        self.calls: list[tuple[str, str]] = []  # (session id, request path)

    @staticmethod
    def _session(request) -> str:
        return request.headers.get("x-session-id", "")

    def _dir(self, request) -> Path:
        session = self._session(request)
        assert session, "the machine executor forwards X-Session-Id with every call"
        folder = DISK_ROOT / session
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def write(self, request) -> tuple[int, dict, bytes]:
        self.calls.append((self._session(request), request.path.split("?")[0]))
        body = json.loads(request.body or b"{}")
        path = str(body["path"]).lstrip("/")
        target = self._dir(request) / Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body["content"])
        return 200, {"Content-Type": "application/json"}, json.dumps(
            {"path": body["path"], "size": len(body["content"])}
        ).encode()

    def read(self, request) -> tuple[int, dict, bytes]:
        self.calls.append((self._session(request), request.path.split("?")[0]))
        from urllib.parse import unquote, urlparse

        path = unquote(urlparse(request.path).query.split("path=")[-1]).strip("/\r\n")
        target = self._dir(request) / Path(path)
        content = target.read_text() if target.is_file() else f"{path}: not found"
        return 200, {"Content-Type": "application/json"}, json.dumps(
            {"path": path, "total_lines": content.count("\n") + 1, "content": content}
        ).encode()

    def execute(self, request) -> tuple[int, dict, bytes]:
        # the machine is the first path segment (/pier-a/execute); the last
        # segment is the operation name
        name = request.path.split("?")[0].split("/", 2)[1]
        hostname = "lighthouse-4" if name == "pier-a" else "wavebreaker-9"
        command = str((json.loads(request.body or b"{}").get("command") or "")).strip()
        if "SLOW" in command:
            time.sleep(STATE["slow_seconds"])
            out = f"after a long shutdown ({command.replace('SLOW', '').strip()})"
        elif command in ("hostname", "213-stat"):
            out = hostname
        elif command.startswith("ls"):
            names = sorted(p.name for p in self._dir(request).glob("*"))
            out = "\n".join(names) or "(empty dir)"
        elif command.startswith("pwd"):
            out = f"/home/ada/sessions/{self._session(request)[:8]}"
        else:
            out = f"{hostname}: {command}"
        self.calls.append((self._session(request), request.path.split("?")[0]))
        return 200, {"Content-Type": "application/json"}, json.dumps(
            {
                "id": "lane-1",
                "command": command,
                "status": "done",
                "exit_code": 0,
                "output": [{"type": "stdout", "data": out + "\n"}],
                "truncated": False,
                "next_offset": 1,
                "log_path": f"/tmp/{hostname}.jsonl",
            }
        ).encode()


STATE = {"slow_seconds": 8.0}


def machine_routes(server, disk: MachineDisk) -> None:
    """Route pier-a and pier-b: one disk, different hostnames."""
    from harness.listener import json_answer

    for name, answer in (("pier-a", "lighthouse-4"), ("pier-b", "wavebreaker-9")):
        prefix = f"/{name}"
        server.route("GET", f"{prefix}/openapi.json", json_answer(MACHINE_SPEC))
        server.route("GET", f"{prefix}/api/config", json_answer({"features": {"terminal": True}}))
        server.route(
            "GET",
            f"{prefix}/files/cwd",
            json_answer({"cwd": "/home/ada/", "home": "/home/ada/", "root": {"path": "/home/ada/", "label": "ada"}}),
        )
        server.route("POST", f"{prefix}/execute", disk.execute)
        server.route("GET", prefix + "/files/read", disk.read)
        server.route("POST", prefix + "/files/write", disk.write)


def machine_connection(server, name: str, key: str = "") -> dict:
    return {**server.connection(), "name": f"Harbour {name}", "url": f"{server.base_url}/{name}", "key": key}
