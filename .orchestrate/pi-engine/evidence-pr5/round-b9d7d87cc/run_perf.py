"""The PR5 perf probe: the scripted machine tool call, trunk vs head.

The plan's probe: 50 scripted built-in calls, interleaved at trunk through
the old terminal path and at head through the binding route. Both sides run
a full turn against the same fake provider and the same fake machine, so
the only structural difference is the route the call takes:

- trunk: the model's tool call executes server-side through
  `execute_tool_server` against the machine's OpenAPI `/execute` (the
  pre-PR5 terminal path; no sidecar in the turn).
- head: pi's rebound `bash` custom tool calls the loopback executor
  (`/loopback/machines`, signed binding, X-Session-Id per chat), which
  forwards into the same `execute_tool_server` call.

The trunk baseline records first (10 turns), then the sides alternate in
rounds of ten until each side holds 50 measured turns.

Run: /tmp/open-webui-tests/.venv/bin/python /tmp/pr5-lane-verify/run_perf.py
"""

from __future__ import annotations

import contextlib
import json
import os
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr5-lane-verify")

import httpx

from harness import upstream as reply_module
from harness.instance import launch
from harness.terminal_server import serving_terminal
from lane_support import AGENT_MODEL_ID, MACHINE_KEY, MachineDisk, machine_connection, machine_routes

import lane_support as lane

TRUNK_BACKEND = Path("/tmp/perf-trunk")
HEAD_BACKEND = Path("/tmp/pr5-work")
OUT = Path("/tmp/swarm-pr5/perf")
LANE_DIR = Path("/tmp/pr5-perf-lane")

SIDECAR_PORT = 8945
FAKE_PORT = 18945
FAKE_URL = f"http://127.0.0.1:{FAKE_PORT}/v1"

TURNS_PER_SIDE_PER_ROUND = 10
ROUNDS = 5  # 5 x 10 = 50 measured turns per side, plus the 10-turn trunk baseline
RULE_MS = 150.0
MACHINE_NAME = "pier-a"

OUT.mkdir(parents=True, exist_ok=True)
LANE_DIR.mkdir(parents=True, exist_ok=True)


def log(message: str) -> None:
    print(f"[perf] {message}", flush=True)


def kill_and_wait(port: str) -> None:
    subprocess.run(["fuser", "-k", f"{port}/tcp"], capture_output=True)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if subprocess.run(["fuser", f"{port}/tcp"], capture_output=True).returncode != 0:
            return
        time.sleep(0.2)
    raise AssertionError(f"port {port} never freed")


def boot_sidecar_for_head() -> None:
    subprocess.run(["pkill", "-f", "[o]penai_fake.py"], check=False)
    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)
    time.sleep(1.2)
    # the renamed scripted fake from a previous round survives the pkill
    kill_and_wait(str(FAKE_PORT))
    subprocess.run(
        ["bash", "/tmp/open-webui-tests/agent_sidecar/boot_sidecar.sh", "start", str(HEAD_BACKEND), str(SIDECAR_PORT)],
        check=True,
        env={**os.environ, "AGENT_SIDECAR_LANE_DIR": str(LANE_DIR)},
    )


def fake_listener_is_ours() -> bool:
    out = subprocess.run(["fuser", f"{FAKE_PORT}/tcp"], capture_output=True, text=True).stdout.split()
    for pid in out:
        try:
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace")
        except OSError:
            continue
        if "pr4_scripted_fake" in cmdline:
            return True
    return False


def start_fast_fake() -> None:
    kill_and_wait(str(FAKE_PORT))
    fake_src = "/root/open-webui/.orchestrate/pi-engine/evidence-pr4/swarm-pr4/perf/pr4_scripted_fake.py"
    log_path = open(OUT / "fake-fast.log", "ab")
    subprocess.Popen(
        [sys.executable, fake_src, "--port", str(FAKE_PORT)],
        stdout=log_path,
        stderr=subprocess.STDOUT,
        env={**os.environ, "OPENAI_FAKE_LOG": str(OUT / "fake-requests.jsonl")},
        start_new_session=True,
    )
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if fake_listener_is_ours():
            return
        time.sleep(0.2)
    raise AssertionError("the scripted fake never took the port")


def publish_model(client: httpx.Client, model_id: str, base_model_id: str) -> None:
    created = client.post(
        "/api/v1/models/create",
        json={"id": model_id, "name": "Machine perf", "base_model_id": base_model_id, "meta": {}, "params": {}},
    )
    assert created.status_code == 200 or "already registered" in created.text, created.text
    client.post(
        "/api/v1/models/model/access/update",
        json={
            "id": model_id,
            "name": "Machine perf",
            "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}],
        },
    ).raise_for_status()
    client.get("/api/models", params={"refresh": "true"}).raise_for_status()


class TurnTimer:
    def __init__(self, base_url: str, token: str):
        self.http = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=120)

    def turn(self, prompt: str, *, model: str, tool_ids=None, terminal_id=None) -> tuple[float, str]:
        amid = str(uuid.uuid4())
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "id": amid,
            "parent_id": None,
            "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False},
            "session_id": f"perf-{uuid.uuid4().hex[:8]}",
            "user_message": {
                "id": str(uuid.uuid4()),
                "parentId": None,
                "childrenIds": [amid],
                "role": "user",
                "content": prompt,
                "models": [model],
                "timestamp": int(time.time()),
            },
        }
        if tool_ids:
            payload["tool_ids"] = tool_ids
        if terminal_id:
            payload["terminal_id"] = terminal_id
        t0 = time.perf_counter()
        r = self.http.post("/api/chat/completions", json=payload)
        post_s = time.perf_counter() - t0
        if r.status_code >= 400:
            raise AssertionError(f"chat completion failed {r.status_code}: {r.text[:500]}")
        cid = r.json()["chat_id"]
        deadline = time.monotonic() + 90
        raw = ""
        while time.monotonic() < deadline:
            stored = self.http.get(f"/api/v1/chats/{cid}").json()["chat"]["history"]["messages"]
            message = stored.get(amid, {})
            if message.get("done"):
                raw = message.get("content") or json.dumps(message, default=str)[:4000]
                break
            time.sleep(0.02)
        else:
            raise AssertionError(f"turn never finished: {prompt}")
        t_end = time.perf_counter()
        return round((t_end - t0) * 1000, 1), raw


def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["ok"]]
    ms = sorted(r["ms"] for r in ok)
    return {
        "turns": len(rows),
        "ok": len(ok),
        "failed": [r.get("content", "")[:120] for r in rows if not r["ok"]][:3],
        "median_ms": round(statistics.median(ms), 1) if ms else None,
        "min_ms": ms[0] if ms else None,
        "max_ms": ms[-1] if ms else None,
    }


def main() -> None:
    boot_sidecar_for_head()
    start_fast_fake()
    if not fake_listener_is_ours():
        raise AssertionError("the scripted fake never took the port")

    disk = MachineDisk()
    rows_by_side: dict[str, list[dict]] = {"trunk": [], "head": []}

    with contextlib.ExitStack() as stack:
        upstream, shutdown_upstream = reply_module.serve()
        stack.callback(shutdown_upstream)
        machine = stack.enter_context(serving_terminal())
        machine_routes(machine, disk)
        connection = machine_connection(machine, MACHINE_NAME, key=MACHINE_KEY)
        connection["server_type"] = "orchestrator"
        instance_env = {
            "OPENAI_API_BASE_URLS": FAKE_URL,
            "OPENAI_API_KEYS": "probe",
        }
        os.environ["OPEN_WEBUI_CHECKOUT"] = str(TRUNK_BACKEND)
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{TRUNK_BACKEND}/backend"
        # trunk's old path runs the machine through its generic OpenAPI tool
        # server registration, offered to the model by server tool_ids. The
        # registration form needs config.enable or get_tool_servers_data skips it.
        tool_server_connection = {
            "id": connection["id"],
            "info": {"id": connection["id"], "name": connection["name"]},
            "name": connection["name"],
            "url": connection["url"],
            "path": "/openapi.json",
            "key": "",
            "auth_type": "none",
            "enabled": True,
            "config": {"enable": True},
        }
        trunk = stack.enter_context(contextlib.contextmanager(launch)(upstream, {
            **instance_env,
            "TOOL_SERVER_CONNECTIONS": json.dumps([tool_server_connection]),
        }))
        log("trunk instance up")
        os.environ["OPEN_WEBUI_CHECKOUT"] = str(HEAD_BACKEND)
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{HEAD_BACKEND}/backend"
        head = stack.enter_context(contextlib.contextmanager(launch)(upstream, {
            **instance_env,
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
        }))
        log("head instance up")

        def configure_terminals(instance) -> None:
            from harness.terminal_server import TERMINAL_SERVERS_CONFIG

            with instance.client() as client:
                saved = client.post(
                    TERMINAL_SERVERS_CONFIG[1],
                    json={"TERMINAL_SERVER_CONNECTIONS": [connection]},
                )
                assert saved.status_code == 200, saved.text

        configure_terminals(trunk)
        configure_terminals(head)

        with trunk.client() as client:
            publish_model(client, "trunk-perf.model", "fake-model")
        with head.client() as client:
            publish_model(client, AGENT_MODEL_ID, "fake-model")
        trunk_timer = TurnTimer(trunk.base_url, trunk.admin_token)
        head_timer = TurnTimer(head.base_url, head.admin_token)
        server_id = connection["id"]

        def trunk_turn(prompt: str) -> dict:
            ms, raw = trunk_timer.turn(prompt, model="trunk-perf.model", tool_ids=[f"server:{server_id}"])
            return {"ms": ms, "ok": "lighthouse-4" in raw, "content": raw[:150]}

        def head_turn(prompt: str) -> dict:
            # the browser turn carries the chat's picked machine as terminal_id,
            # the same way the parity module's send_message does
            ms, raw = head_timer.turn(prompt, model=AGENT_MODEL_ID, terminal_id=server_id)
            return {"ms": ms, "ok": "lighthouse-4" in raw, "content": raw[:150]}

        # --- trunk baseline first (the old terminal path, no sidecar) ---
        for n in range(TURNS_PER_SIDE_PER_ROUND):
            rows_by_side["trunk"].append(trunk_turn(f'TOOL: run_command :: {{"command": "hostname {n}"}}'))
        log(f"TRUNK BASELINE (first {TURNS_PER_SIDE_PER_ROUND}): {json.dumps(summarize(rows_by_side['trunk']))}")

        for round_no in range(ROUNDS):
            if not fake_listener_is_ours():
                raise AssertionError("the scripted fake died mid-run; discard and rerun")
            for t in range(TURNS_PER_SIDE_PER_ROUND):
                n = round_no * TURNS_PER_SIDE_PER_ROUND + t
                rows_by_side["trunk"].append(trunk_turn(f'TOOL: run_command :: {{"command": "hostname {n}"}}'))
                rows_by_side["head"].append(head_turn(f'TOOL: bash :: {{"command": "hostname {n}"}}'))
            t_med = summarize(rows_by_side["trunk"])["median_ms"]
            h_med = summarize(rows_by_side["head"])["median_ms"]
            log(f"round {round_no}: trunk={t_med}ms head={h_med}ms (median per call)")

    trunk_rows = rows_by_side["trunk"][TURNS_PER_SIDE_PER_ROUND:]
    t_med = summarize(trunk_rows)["median_ms"]
    h_med = summarize(rows_by_side["head"])["median_ms"]
    delta = round(h_med - t_med, 1) if t_med is not None and h_med is not None else None
    sessions = {s for s, _ in disk.calls}
    report = {
        "trunk": summarize(trunk_rows),
        "head": summarize(rows_by_side["head"]),
        "trunk_baseline_first10": summarize(rows_by_side["trunk"][:TURNS_PER_SIDE_PER_ROUND]),
        "route_shape": {
            "machine_calls": len(disk.calls),
            "x_session_ids": len(sessions),
            "note": "the executor forwards X-Session-Id with every call; a flat set over sessions of 1 chat per turn",
        },
        "verdict": {
            "trunk_median_ms": t_med,
            "head_median_ms": h_med,
            "delta_ms": delta,
            "rule_head_may_not_exceed_trunk_by_more_than_150ms": delta is not None and delta <= RULE_MS,
        },
        "trunk_ms": [r["ms"] for r in trunk_rows],
        "head_ms": [r["ms"] for r in rows_by_side["head"]],
    }
    (OUT / "perf-probe.json").write_text(json.dumps(report, indent=2))
    log("PERF REPORT:")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
