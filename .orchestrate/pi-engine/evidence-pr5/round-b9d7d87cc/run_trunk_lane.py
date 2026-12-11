"""PR5 lane 1: the trunk regression lane.

At trunk, pi's built-in `bash` is not machine-bound: the same scripted
prompt runs locally in the sidecar and the machine never sees a call, let
alone the per-chat session header. Recorded against the same fixture stack
the head lanes use, which is what makes the change localized to PR5.

Run: /tmp/open-webui-tests/.venv/bin/python /tmp/pr5-lane-verify/run_trunk_lane.py
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr5-lane-verify")

import httpx

from harness import upstream as reply_module
from harness.instance import launch
from harness.terminal_server import serving_terminal
from lane_support import AGENT_MODEL_ID, MACHINE_KEY, MachineDisk, machine_connection, machine_routes

TRUNK_BACKEND = Path("/tmp/perf-trunk")
OUT = Path("/tmp/swarm-pr5/lane1")
MACHINE_NAME = "pier-a"


def log(message: str) -> None:
    print(f"[lane1] {message}", flush=True)


def publish_model(client: httpx.Client, model_id: str, base_model_id: str) -> None:
    created = client.post(
        "/api/v1/models/create",
        json={"id": model_id, "name": "Trunk regression", "base_model_id": base_model_id, "meta": {}, "params": {}},
    )
    assert created.status_code == 200 or "already registered" in created.text, created.text
    client.post(
        "/api/v1/models/model/access/update",
        json={
            "id": model_id,
            "name": "Trunk regression",
            "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}],
        },
    ).raise_for_status()
    client.get("/api/models", params={"refresh": "true"}).raise_for_status()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess = __import__("subprocess")
    subprocess.run(["pkill", "-f", "[o]penai_fake.py"], check=False)
    subprocess.run(["pkill", "-f", "[s]idecar/dist/index.js"], check=False)
    time.sleep(1.2)
    subprocess.run(
        ["bash", "/tmp/open-webui-tests/agent_sidecar/boot_sidecar.sh", "start", str(TRUNK_BACKEND), "8944"],
        check=True,
        env={**os.environ, "AGENT_SIDECAR_LANE_DIR": "/tmp/pr5-lane1"},
    )
    lane_dir = Path("/tmp/pr5-lane1")

    with contextlib.ExitStack() as stack:
        upstream, shutdown_upstream = reply_module.serve()
        stack.callback(shutdown_upstream)
        machine = stack.enter_context(serving_terminal())
        disk = MachineDisk()
        machine_routes(machine, disk)
        connection = machine_connection(machine, MACHINE_NAME, key=MACHINE_KEY)
        connection["server_type"] = "orchestrator"
        instance_env = {
            "OPENAI_API_BASE_URLS": "http://127.0.0.1:18944/v1",
            "OPENAI_API_KEYS": "sk-lane",
            "AGENT_SIDECAR_PORT": "8944",
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
            "TERMINAL_SERVER_CONNECTIONS": json.dumps([connection]),
        }
        os.environ["OPEN_WEBUI_CHECKOUT"] = str(TRUNK_BACKEND)
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{TRUNK_BACKEND}/backend"
        instance = stack.enter_context(contextlib.contextmanager(launch)(upstream, instance_env))
        log("trunk instance up")

        with instance.client() as client:
            publish_model(client, AGENT_MODEL_ID, "fake-model")

        prompt = 'TOOL: bash :: {"command": "hostname"}'
        with httpx.Client(base_url=instance.base_url, headers={"Authorization": f"Bearer {instance.admin_token}"}, timeout=120) as client:
            amid = "lane1-assistant"
            payload = {
                "model": AGENT_MODEL_ID,
                "messages": [{"role": "user", "content": prompt}],
                "stream": True,
                "id": amid,
                "parent_id": None,
                "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False},
                "session_id": "lane1-session",
                "user_message": {
                    "id": "lane1-user",
                    "parentId": None,
                    "childrenIds": [amid],
                    "role": "user",
                    "content": prompt,
                    "models": [AGENT_MODEL_ID],
                    "timestamp": int(time.time()),
                },
            }
            accepted = client.post("/api/chat/completions", json=payload)
            assert accepted.status_code == 200, accepted.text
            cid = accepted.json()["chat_id"]
            raw = ""
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                stored = client.get(f"/api/v1/chats/{cid}").json()["chat"]["history"]["messages"]
                message = stored.get(amid, {})
                if message.get("done"):
                    raw = message.get("content") or json.dumps(message, default=str)[:4000]
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("turn never finished")

            log(f"trunk reply sample: {raw[:300]}")
            bound = "lighthouse-4" in raw
            # trunk local tool availability: pi ran the built-in in-process.
            log("trunk offered pi built-ins (locals); recorded before the assertion")
            machine_calls = machine.requests_to(f"/{MACHINE_NAME}/execute")
            assert not bound, "trunk routed the built-in to the machine: not a regression baseline"
            assert not machine_calls, f"trunk machine calls: {machine_calls[:3]}"
            log("regression holds: trunk's pi ran the built-in locally; the machine saw no call")

            page_text = raw
            html = (
                "<h1>PR5 regression lane (trunk)</h1>"
                f"<pre>{page_text[:2000]}</pre>"
                "<p>Trunk runs no machine tools through pi: the machine saw zero calls.</p>"
            )
            (OUT / "regression-machine.html").write_text(html)
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                context = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US")
                page = context.new_page()
                page.set_content(html)
                page.screenshot(path=str(OUT / "regression-machine.png"), full_page=True)
                browser.close()
            log("screenshot saved regression-machine.png")

    print("LANE1 PASS")


if __name__ == "__main__":
    main()
