import contextlib, json, os, sys, time
from pathlib import Path
sys.path.insert(0, "/tmp/open-webui-tests")
sys.path.insert(0, "/tmp/pr5-lane-verify")
from lane_support import AGENT_MODEL_ID, boot_sidecar, machine_connection, machine_routes, MachineDisk, MACHINE_KEY
from harness import upstream as reply_module
from harness.actors import admin_of
from harness.instance import launch
from harness.terminal_server import serving_terminal
import subprocess, httpx, uuid

os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"
os.environ["OPEN_WEBUI_SOURCE_DIR"] = "/tmp/perf-trunk/backend"
os.environ["OPEN_WEBUI_CHECKOUT"] = "/tmp/perf-trunk"
os.environ["OPEN_WEBUI_LOG_DIR"] = "/tmp/pr5-perf-logs"

with contextlib.ExitStack() as stack:
    upstream, shutdown_upstream = reply_module.serve()
    stack.callback(shutdown_upstream)
    with serving_terminal() as machine:
        disk = MachineDisk()
        machine_routes(machine, disk)
        connection = machine_connection(machine, "pier-a", key=MACHINE_KEY)
        connection["server_type"] = "orchestrator"
        instance_env = {
            "OPENAI_API_BASE_URLS": "http://127.0.0.1:18945/v1",
            "OPENAI_API_KEYS": "probe",
            "TOOL_SERVER_CONNECTIONS": json.dumps([connection]),
        }
        instance = stack.enter_context(contextlib.contextmanager(launch)(upstream, instance_env))
        admin = admin_of(instance)
        with admin.client() as client:
            client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
            from harness.terminal_server import TERMINAL_SERVERS_CONFIG
            saved = client.post(TERMINAL_SERVERS_CONFIG[1], json={"TERMINAL_SERVER_CONNECTIONS": [connection]})
            print("save:", saved.status_code, saved.text[:200])
            tools = client.get("/api/tools")
            print("tools api:", tools.status_code, tools.text[:200])
            # one tool turn with the server tool id
            server_id = connection["id"]
            amid = str(uuid.uuid4())
            payload = {
                "model": "fake-model",
                "messages": [{"role": "user", "content": 'TOOL: run_command :: {"command": "hostname dbg"}'}],
                "stream": True,
                "id": amid,
                "parent_id": None,
                "tool_ids": [f"server:{server_id}"],
                "background_tasks": {"title_generation": False, "tags_generation": False, "follow_up_generation": False},
                "session_id": "dbg-perf",
                "user_message": {"id": str(uuid.uuid4()), "parentId": None, "childrenIds": [amid],
                                 "role": "user", "content": payload["messages"][-1]["content"], "models": ["fake-model"], "timestamp": int(time.time())},
            }
            with httpx.Client(base_url=instance.base_url, headers={"Authorization": f"Bearer {admin.token}"}, timeout=120) as http:
                r = http.post("/api/chat/completions", json=payload)
                cid = r.json()["chat_id"]
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline:
                    stored = http.get(f"/api/v1/chats/{cid}").json()["chat"]["history"]["messages"]
                    message = stored.get(amid, {})
                    if message.get("done"):
                        break
                    time.sleep(0.02)
                print("turn content:", json.dumps(message, default=str)[:600])
            # find the chat model for machines
            models = client.get("/api/models", params={"refresh": "true"}).json()
            data = models.get("data") if isinstance(models, dict) else models
            print("models:", [m.get("id") for m in data][:10])
