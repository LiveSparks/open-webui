import contextlib, json, os, sys, time
from pathlib import Path
sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr5-lane-verify")
from lane_support import AGENT_MODEL_ID, SIDECAR_PORT, boot_sidecar, machine_connection, machine_routes, MachineDisk, MACHINE_KEY
from harness import upstream as reply_module
from harness.actors import admin_of
from harness.instance import launch
from harness.terminal_server import serving_terminal
from playwright.sync_api import sync_playwright

os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"
os.environ["OPEN_WEBUI_SOURCE_DIR"] = "/tmp/pr5-work/backend"
os.environ["OPEN_WEBUI_CHECKOUT"] = "/tmp/pr5-work"

with contextlib.ExitStack() as stack:
    upstream, shutdown_upstream = reply_module.serve()
    stack.callback(shutdown_upstream)
    boot_sidecar()
    with serving_terminal() as machine:
        disk = MachineDisk()
        machine_routes(machine, disk)
        instance_env = {
            "DEFAULT_MODELS": AGENT_MODEL_ID,
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "OPENAI_API_BASE_URLS": "http://127.0.0.1:18944/v1",
            "OPENAI_API_KEYS": "sk-lane",
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
        }
        instance = stack.enter_context(contextlib.contextmanager(launch)(upstream, instance_env))
        admin = admin_of(instance)
        with admin.client() as client:
            client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
            connections = client.get("/api/v1/configs/connections").json()
            client.post("/api/v1/configs/connections", json={**connections, "ENABLE_DIRECT_CONNECTIONS": True}).raise_for_status()
            created = client.post("/api/v1/models/create", json={"id": AGENT_MODEL_ID, "name": "Machine Binding", "base_model_id": "fake-model", "meta": {"capabilities": {"file_context": False}}, "params": {}})
            assert created.status_code == 200 or "already registered" in created.text, created.text
            for mid in ("fake-model", AGENT_MODEL_ID):
                client.post("/api/v1/models/model/access/update", json={"id": mid, "name": mid, "access_grants": [{"principal_type": "user", "principal_id": "*", "permission": "read"}]}).raise_for_status()
            from harness.terminal_server import TERMINAL_SERVERS_CONFIG
            saved = client.post(TERMINAL_SERVERS_CONFIG[1], json={"TERMINAL_SERVER_CONNECTIONS": [machine_connection(machine, n, key=MACHINE_KEY) for n in ("pier-a", "pier-b")]})
            assert saved.status_code == 200, saved.text
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US")
            from e2e.conftest import _signed_in_page
            from utils.chat_ui import chat_input, expect_reply, send
            from utils.cached_chat import pick_terminal
            page = _signed_in_page(ctx, admin.token, 60_000, hold_events=False)
            chat_input(page).wait_for(timeout=30_000)
            pick_terminal(page, "Harbour pier-a")
            send(page, 'TOOL: bash :: {"command": "hostname"}')
            expect_reply(page, "tool said: lighthouse-4", timeout=120_000)
            print("lane2 ok; calls:", [(s, p) for s, p in disk.calls])
            pick_terminal(page, "Harbour pier-b")
            send(page, 'TOOL_CHAIN: bash :: {"command": "hostname"}')
            expect_reply(page, "chained: wavebreaker-9", timeout=120_000)
            print("lane4 ok; calls:", [(s, p) for s, p in disk.calls])
            send(page, 'TOOL: write :: {"path": "ferry.txt", "content": "roundtrip 06:40 from pier 7"}')
            expect_reply(page, "tool said:", timeout=120_000)
            print("lane6 write; calls:", [(s, p) for s, p in disk.calls])
            send(page, 'TOOL_CHAIN: read :: {"path": "ferry.txt"}')
            expect_reply(page, "tool said:", timeout=120_000)
            time.sleep(1.0)
            print("lane6 read tail:", page.get_by_role("main").inner_text()[-200:])
            browser.close()
