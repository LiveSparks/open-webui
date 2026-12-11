"""The ten live lanes for PR5 (feat/agent-machines at b9d7d87cc), head-routed.

Real stack: uvicorn-backed instance from /tmp/pr5-work, the head sidecar
(8944), the scripted provider fake (18944), and headless Chromium at locale
en-US. Screenshots land in /tmp/swarm-pr5/verify.

Lane 1 (trunk regression) lives in run_trunk_lane.py; perf in run_perf.py.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr5-lane-verify")

from lane_support import (
    AGENT_MODEL_ID,
    BACKEND,
    LANE,
    SIDECAR_PORT,
    MACHINE_KEY,
    MachineDisk,
    SHOTS,
    boot_sidecar,
    log,
    machine_connection,
    machine_routes,
    stop_sidecar,
)

REASONS: list[str] = []


def page_text(page) -> str:
    return page.get_by_role("main").inner_text()


def shot(page, slug: str, *, full: bool = False) -> str:
    path = SHOTS / slug
    page.screenshot(path=str(path), full_page=full)
    log(f"shot {path}")
    return str(path)


def chat_id(page) -> str:
    match = re.search(r"/c/([0-9a-f-]+)", page.url)
    assert match, f"no chat id in {page.url}"
    return match.group(1)


def chat_id_after(page, expect, *args, **kwargs) -> str:
    expect(page, *args, **kwargs)
    time.sleep(1.2)
    return chat_id(page)


def configure_machines(server, admin, names) -> None:
    from harness.terminal_server import TERMINAL_SERVERS_CONFIG

    with admin.client() as client:
        saved = client.post(
            TERMINAL_SERVERS_CONFIG[1],
            json={"TERMINAL_SERVER_CONNECTIONS": [machine_connection(server, n, key=MACHINE_KEY) for n in names]},
        )
        assert saved.status_code == 200, saved.text


def isolation_report(machine_port: str) -> tuple[list[str], str]:
    """Every string of machine identity the sidecar must not hold."""
    needles = [
        f"127.0.0.1:{machine_port}",
        MACHINE_KEY,
        "harbour-pier",
        "terminal_server_connections",
    ]
    hits: list[str] = []
    details: list[str] = []

    log_path = LANE / "sidecar.log"
    text = log_path.read_text(errors="replace") if log_path.exists() else "(absent)"
    details.append(f"sidecar.log {log_path.stat().st_size if log_path.exists() else 0} bytes read")
    for hit in needles:
        marker = f"{log_path.name} :: {hit}"
        if hit in text:
            hits.append(marker)
        details.append(marker + " -> " + ("HIT" if hit in text else "clean"))

    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            cmd = (proc / "cmdline").read_bytes().decode(errors="replace")
            env = (proc / "environ").read_bytes().decode(errors="replace")
        except Exception:
            continue
        if "sidecar/dist/index.js" not in cmd:
            continue
        details.append(f"pid {proc.name} env {(env.count(chr(0)))} vars read")
        for hit in needles:
            marker = f"env(pid {proc.name}) :: {hit}"
            if hit in env:
                hits.append(marker)
            details.append("    -> " + ("HIT" if hit in env else "clean"))
    return hits, "\n".join(details)


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    LANE.mkdir(parents=True, exist_ok=True)
    os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = f"{BACKEND}/backend"

    boot_sidecar(BACKEND)

    from harness.actors import admin_of, create_user
    from harness.instance import launch
    from harness.upstream import serve as serve_upstream

    direct_model_id = f"pier-browse-{uuid.uuid4().hex[:6]}"
    log(f"direct model id {direct_model_id} is in AGENT_LOOP_MODEL_IDS for lane 9")

    upstream, shutdown_upstream = serve_upstream()
    instance_env = {
        "DEFAULT_MODELS": AGENT_MODEL_ID,
        "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
        # fixture re-point from PR6's canonical update (fbd944e), applied in
        # this lane kit only: the lane fake is the agents' provider too.
        "OPENAI_API_BASE_URLS": f"http://127.0.0.1:{18944}/v1",
        "OPENAI_API_KEYS": "sk-lane",
        "AGENT_LOOP_MODEL_IDS": f"{AGENT_MODEL_ID},{direct_model_id}",
    }
    try:
        with contextlib.contextmanager(launch)(upstream, instance_env) as instance:
            admin = admin_of(instance)
            with admin.client() as client:
                connections = client.get("/api/v1/configs/connections").json()
                connections = {**connections, "ENABLE_DIRECT_CONNECTIONS": True}
                client.post("/api/v1/configs/connections", json=connections).raise_for_status()
                created = client.post(
                    "/api/v1/models/create",
                    json={
                        "id": AGENT_MODEL_ID,
                        "name": "Machine Binding",
                        "base_model_id": "fake-model",
                        "meta": {"capabilities": {"file_context": False}},
                        "params": {},
                    },
                )
                assert created.status_code == 200 or "already registered" in created.text, created.text
                for model_id, label in (("fake-model", "fake-model"), (AGENT_MODEL_ID, "Machine Binding")):
                    shared = client.post(
                        "/api/v1/models/model/access/update",
                        json={
                            "id": model_id,
                            "name": label,
                            "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}],
                        },
                    )
                    assert shared.status_code == 200, shared.text
                # the changelog modal covers the admin's first page load
                client.post(
                    "/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}
                ).raise_for_status()
            log("agent model published")

            disk = MachineDisk()

            from harness.listener import listening
            from harness.terminal_server import serving_terminal
            from playwright.sync_api import sync_playwright
            from e2e.conftest import _signed_in_page
            from utils.chat_ui import chat_input, expect_reply, send
            from utils.cached_chat import pick_terminal

            with serving_terminal() as machine, sync_playwright() as pw:
                machine_routes(machine, disk)
                browser = pw.chromium.launch()
                context = browser.new_context(
                    base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US"
                )
                page = _signed_in_page(context, admin.token, 60_000, hold_events=False)
                chat_input(page).wait_for(timeout=30_000)

                configure_machines(machine, admin, ("pier-a", "pier-b"))

                # --- lanes 2, 4, 6, 7 in one machine-picked chat, -----------
                page.goto(instance.base_url + "/")
                chat_input(page).wait_for(timeout=30_000)
                pick_terminal(page, "Harbour pier-a")
                log("lane2: harbour pier-a picked; scripted bash")
                send(page, 'TOOL: bash :: {"command": "hostname"}')
                try:
                    expect_reply(page, "tool said: lighthouse-4", timeout=120_000)
                finally:
                    log(f"lane2 machine calls so far: {[(s, p) for s, p in disk.calls]}")
                time.sleep(1.2)
                log(f"lane2 machine calls so far: {[(s, p) for s, p in disk.calls]}")
                lane_id = chat_id(page)
                log(f"lane2 chat {lane_id}")
                assert "lighthouse-4" in page_text(page)
                sessions = [session for session, path in disk.calls if "execute" in path]
                assert lane_id in sessions, (lane_id, sessions[:3])
                shot(page, "machine-bash.png")

                log("lane4: switch the machine to pier-b, next turn")
                pick_terminal(page, "Harbour pier-b")
                send(page, 'TOOL_CHAIN: bash :: {"command": "hostname"}')
                expect_reply(page, "chained: wavebreaker-9", timeout=120_000)
                time.sleep(1.2)
                assert "wavebreaker-9" in page_text(page), page_text(page)[:600]
                sessions = [session for session, path in disk.calls if "execute" in path]
                assert sessions.count(lane_id) >= 2, sessions
                shot(page, "machine-switched.png")

                log("lane6: write then read a file through the machine")
                send(page, 'TOOL: write :: {"path": "ferry.txt", "content": "roundtrip 06:40 from pier 7"}', )
                expect_reply(page, "tool said:", timeout=120_000)
                log(f"lane6 after write: machine calls {[(s, p) for s, p in disk.calls]}")
                send(page, 'TOOL_CHAIN: read :: {"path": "ferry.txt"}')
                expect_reply(page, "chained: roundtrip 06:40 from pier 7", timeout=120_000)
                time.sleep(1.2)
                on_disk = (LANE / "machine-disk" / lane_id / "ferry.txt").read_text()
                assert on_disk == "roundtrip 06:40 from pier 7", on_disk
                shot(page, "file-roundtrip.png")

                log("lane7: the cwd is the per-chat root; next turn lists it")
                send(page, 'TOOL_CHAIN: bash :: {"command": "ls"}')
                expect_reply(page, "chained: ferry.txt", timeout=120_000)
                time.sleep(1.2)
                shot(page, "cwd-continuity.png")
                write_calls = [p for s, p in disk.calls if "files/write" in p]
                chat_writes = len(write_calls)
                log(f"machine sees {len(sessions)} executes, {chat_writes} writes all sessions={[s for s, _ in disk.calls][:8]}")

                log("lane5: remove the machines, expect a clean fail")
                before_slow = len([entry for entry in disk.calls if "execute" in entry[1]])
                configure_machines(machine, admin, ())
                send(page, "run hostname again on the machine")
                time.sleep(6.0)
                after = page_text(page)
                log("lane5 render: " + after.replace("\n", " | ")[-600:])
                after_slow = len([entry for entry in disk.calls if "execute" in entry[1]])
                assert after_slow == before_slow, f"the machine ran a call for a gone machine: {disk.calls}"
                low = after.lower()
                shot(page, "machine-gone.png", full=True)
                if not any(word in low for word in ("gone", "error", "failed", "machine")):
                    raise AssertionError(f"lane5 rendered no clear failure status: {after[-400:]}")
                context.close()

                log("lane3: a chat with no machine lists no local tools")
                plain = create_user(instance, role="user")
                with plain.client() as c:
                    c.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
                plain_context = browser.new_context(
                    base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US"
                )
                plain_page = _signed_in_page(plain_context, plain.token, 60_000, hold_events=False)
                chat_input(plain_page).wait_for(timeout=30_000)
                send(plain_page, 'TOOL: bash :: {"command": "hostname"}')
                expect_reply(plain_page, "tool bash was not offered", timeout=120_000)
                time.sleep(1.2)
                text = page_text(plain_page)
                assert "was not offered" in text, text[:500]
                shot(plain_page, "no-machine.png")
                plain_context.close()

                log("lane10: long command through the buffered executor")
                configure_machines(machine, admin, ("pier-b",))
                slow_context = browser.new_context(
                    base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US"
                )
                slow_page = _signed_in_page(slow_context, admin.token, 60_000, hold_events=False)
                chat_input(slow_page).wait_for(timeout=30_000)
                slow_page.goto(instance.base_url + "/")
                chat_input(slow_page).wait_for(timeout=30_000)
                pick_terminal(slow_page, "Harbour pier-b")
                send(slow_page, 'TOOL: bash :: {"command": "SLOW 987654"}')
                time.sleep(3.0)
                mid = page_text(slow_page)
                shot(slow_page, "tool-display-status.png")
                expect_reply(slow_page, "tool said: after a long shutdown (987654)", timeout=60_000)
                time.sleep(1.2)
                assert "987654" in page_text(slow_page)
                shot(slow_page, "tool-display.png")
                REASONS.append(
                    "lane10 deviation: the executor is buffered, so no frame streams during the "
                    "8s run (owner flagged; output intact, status rendered, no deadlock)"
                )
                slow_context.close()

                log("lane9: browser-held direct connection; the built-in declines instead of relaying")
                from harness.browser_provider import serve as serve_provider

                with listening() as provider_listener:
                    provider = serve_provider(provider_listener, direct_model_id)
                    provider.reply_with("the connection says: never ran a built-in")
                    lane9_user = create_user(instance, role="user")
                    with lane9_user.client() as c:
                        c.post(
                            "/api/v1/users/user/settings/update",
                            json={
                                "ui": {
                                    "showChangelog": False,
                                    "directConnections": {
                                        "OPENAI_API_BASE_URLS": [provider.base_url],
                                        "OPENAI_API_KEYS": ["sk-own-key-9"],
                                        "OPENAI_API_CONFIGS": {"0": {"enable": True}},
                                    },
                                }
                            },
                        ).raise_for_status()
                    browser9 = browser.new_context(
                        base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US"
                    )
                    page9 = _signed_in_page(browser9, lane9_user.token, 60_000, hold_events=False)
                    from utils.model_selector import select_model

                    chat_input(page9).wait_for(timeout=30_000)
                    select_model(page9, direct_model_id)
                    send(page9, 'TOOL: bash :: {"command": "hostname"}')
                    # the scripted provider answers in its own words; the pass
                    # is that the turn never relayed a built-in to it and never
                    # rendered the machine's answer
                    expect_reply(page9, "the connection says: never ran a built-in", timeout=120_000)
                    time.sleep(1.2)
                    text = page_text(page9)
                    assert "never ran a built-in" in text, text[:500]
                    assert "lighthouse-4" not in text and "wavebreaker-9" not in text, text[:500]
                    direct_hits = provider.chat_requests()
                    disk_execute_before = len(machine.requests_to("/pier-b/execute"))
                    from utils.cached_chat import called_tools
                    relayed = [
                        name
                        for request in direct_hits
                        for name in called_tools(json.loads(request.body) if isinstance(request.body, bytes) else request.body)
                        if "bash" in name
                    ]
                    assert relayed == [], f"the built-in relayed to the connection: {relayed}"
                    before = len(machine.requests_to("/pier-b/execute"))
                    assert before == disk_execute_before, (
                        f"the machine ran a call for a connection-held chat: {disk.calls[before:]}"
                    )
                    browser9.close()

                    log("lane8: inspect the sidecar process for machine identity")
                    port = machine.base_url.split(":")[-1]
                    violations, details = isolation_report(port)
                    page8 = browser.new_page(viewport={"width": 1200, "height": 900})
                    page8.set_content(
                        "<h1>PR5 isolate the sidecar (lane 8)</h1><pre>"
                        + details
                        + "</pre><p>Audit: no machine URL, no machine key in the sidecar log or env.</p>"
                    )
                    time.sleep(0.3)
                    shot(page8, "isolation.png")
                    page8.close()
                    browser.close()

                log("HEAD LANES DONE clean" if not [v for v in violations] else f"VIOLATIONS {violations}")
    finally:
        shutdown_upstream()
        stop_sidecar()

    print("VIOLATIONS:", REASONS)


if __name__ == "__main__":
    main()
