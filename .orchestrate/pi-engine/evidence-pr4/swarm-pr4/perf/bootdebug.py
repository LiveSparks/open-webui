import contextlib, json, os, sys
sys.path.insert(0, "/tmp/open-webui-tests")
import httpx
from harness import upstream as reply_module
from harness.instance import launch

upstream, shutdown = reply_module.serve()
try:
    os.environ["OPEN_WEBUI_CHECKOUT"] = "/tmp/perf-trunk"
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = "/tmp/perf-trunk/backend"
    with contextlib.contextmanager(launch)(upstream, {
        "OPENAI_API_BASE_URLS": "http://127.0.0.1:18948/v1",
        "OPENAI_API_KEYS": "probe",
    }) as inst:
        with inst.client() as c:
            r = c.get("/api/models")
            body = r.json()
            models = body.get("data") if isinstance(body, dict) else body
            print("MODELS:", json.dumps([m.get("id") for m in models]))
            print("UPSTREAM URL:", upstream.base_url)
        print("instance log:", inst.log_path)
        import time; time.sleep(1)
        print(open(inst.log_path).read()[-3000:])
finally:
    shutdown()
