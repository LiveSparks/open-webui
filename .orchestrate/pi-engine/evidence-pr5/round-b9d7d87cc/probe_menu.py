import contextlib, json, os, sys, time
from pathlib import Path
sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr5-lane-verify")
from lane_support import AGENT_MODEL_ID, SIDECAR_PORT, boot_sidecar, machine_connection, machine_routes, MachineDisk, MACHINE_KEY  # noqa
from harness import upstream as reply_module
from harness.actors import admin_of
from harness.instance import launch
from harness.terminal_server import serving_terminal
from playwright.sync_api import sync_playwright

OUT = Path("/tmp/swarm-pr5/debug"); OUT.mkdir(parents=True, exist_ok=True)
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
            from harness.terminal_server import TERMINAL_SERVERS_CONFIG
            saved = client.post(TERMINAL_SERVERS_CONFIG[1], json={"TERMINAL_SERVER_CONNECTIONS": [machine_connection(machine, n, key=MACHINE_KEY) for n in ("pier-a", "pier-b")]})
            print("terminal config saved:", saved.status_code, saved.text[:300])
            got = client.get(TERMINAL_SERVERS_CONFIG[0]).json()
            print("terminal config now:", json.dumps(got)[:500])
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            ctx = browser.new_context(base_url=instance.base_url, viewport={"width": 1600, "height": 1000}, locale="en-US")
            from e2e.conftest import _signed_in_page
            from utils.chat_ui import chat_input, open_input_menu
            from utils.tooltips import tooltip_button
            page = _signed_in_page(ctx, admin.token, 60_000, hold_events=False)
            chat_input(page).wait_for(timeout=30_000)
            tooltip_button(page.get_by_role("main"), "Terminal").click()
            time.sleep(2)
            menu = page.get_by_role("menu")
            page.screenshot(path=str(OUT / "terminal-menu.png"), full_page=True)
            items = page.get_by_role("menuitemradio").all_inner_texts()
            print("menu radios:", items)
            print("menu text:", menu.inner_text()[:600] if menu.count() else "NO MENU")
            browser.close()
