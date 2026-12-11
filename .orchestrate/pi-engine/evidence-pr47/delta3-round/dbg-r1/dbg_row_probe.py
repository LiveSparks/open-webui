"""DBG probe for the DELTA3 lane2 DOM-row miss: the stored row lands (poll
finds it) but the open page's DOM never rendered 'Lesson saved:' in lane 2,
while the identical journey shape at the end of the round rendered it. This
probe replays lane2's exact shape twice (page-open-before-write, and
page-opened-after-write) and dumps the socket frames + store polls + DOM state
at every step.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/var/tmp/pr11-tests")
os.environ["TMPDIR"] = "/var/tmp"

OUT = Path("/tmp/swarm-pr47/dbg-row")
OUT.mkdir(parents=True, exist_ok=True)

HEAD = Path("/var/tmp/pr11-work")
KIT = Path("/var/tmp/pr11-tests")
LANE_DIR = Path("/tmp/pr47-dbg-lane")
DATA_DIR = Path("/tmp/pr47-dbg-data")
SIDECAR_PORT = 5011
FAKE_PORT = 15011
KW_PORT = 15021
BOOT = KIT / "agent_sidecar" / "boot_sidecar.sh"
AGENT_MODEL_ID = "agent-self-learning.test"
FAKE_URL = f"http://127.0.0.1:{FAKE_PORT}/v1"
EVERYONE_READS = {"principal_type": "user", "principal_id": "*", "permission": "read"}

import integration.chat.agent_self_learning as SL  # noqa: E402

SL.LANE_DIR = LANE_DIR
SL.FAKE_REQUEST_LOG = LANE_DIR / "fake-requests.log"
SL.OBSERVATION_LOG = LANE_DIR / "agent_learning" / "observation.jsonl"

from harness.actors import admin_of, create_user  # noqa: E402
from harness.chat import send_message, wait_for_reply  # noqa: E402
from harness.instance import launch  # noqa: E402
from harness.keyword_embeddings import keyword_embedding_env, serve_keyword_embeddings  # noqa: E402
from harness.listener import listening  # noqa: E402
from harness.upstream import serve as serve_upstream  # noqa: E402

APP_READY = (
    "() => !document.getElementById('splash-screen')"
    " && (!document.getElementById('sidebar-new-chat-button') || !!document.getElementById('main-content'))"
)
ROW_TEXT_JS = "() => document.body.innerText.includes('Lesson saved:')"


def log(m):
    print(f"[dbg] {m}", flush=True)


def main():
    import playwright.sync_api as pw

    subprocess.run(["pkill", "-f", "[o]penai_fake.py --port 15011"], check=False)
    subprocess.run(["pkill", "-f", r"[d]ist/index.js"], check=False)
    time.sleep(1.2)
    for stale in (LANE_DIR, DATA_DIR):
        if stale.exists():
            shutil.rmtree(stale)
    play = pw.sync_playwright().start()
    try:
        kw_ctx = listening(port=KW_PORT)
        listener = kw_ctx.__enter__()
        serve_keyword_embeddings(listener, ["deploy", "retry", "orchid", "docs"])
        keyword_env = keyword_embedding_env(listener)
        LANE_DIR.mkdir(parents=True, exist_ok=True)
        SL.FAKE_REQUEST_LOG.write_text("")
        svc_env = dict(os.environ)
        svc_env.update({
            "AGENT_SIDECAR_LANE_DIR": str(LANE_DIR),
            "OPENAI_FAKE_LOG": str(SL.FAKE_REQUEST_LOG),
            "AGENT_FAKE_PORT": str(FAKE_PORT),
        })
        service_up = subprocess.run([str(BOOT), "start", str(HEAD), str(SIDECAR_PORT)], check=True, env=svc_env)
        log("sidecar up")
        catalog, shutdown_catalog = serve_upstream()
        stack = contextlib.ExitStack()
        stack.callback(shutdown_catalog)
        env = {
            "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
            "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
            "OPENAI_API_BASE_URLS": FAKE_URL,
            "OPENAI_API_KEYS": "sk-lane",
            "OPEN_WEBUI_BUILD_DIR": str(HEAD / "build"),
            "DATA_DIR": str(DATA_DIR),
            **keyword_env,
        }
        if catalog.base_url not in env["OPENAI_API_BASE_URLS"]:
            env["OPENAI_API_BASE_URLS"] = f"{env['OPENAI_API_BASE_URLS']};{catalog.base_url}"
            env["OPENAI_API_KEYS"] = f"{env['OPENAI_API_KEYS']};sk-mock"
        os.environ["OPEN_WEBUI_CHECKOUT"] = str(HEAD)
        os.environ["OPEN_WEBUI_SOURCE_DIR"] = str(HEAD / "backend")
        os.environ["OPEN_WEBUI_BUILD_DIR"] = str(HEAD / "build")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        instance = stack.enter_context(contextlib.contextmanager(launch)(catalog, env))
        try:
            admin = admin_of(instance)
            driver = create_user(instance, name="DbgLearner")
            if catalog.base_url not in env["OPENAI_API_BASE_URLS"]:
                pass
            with admin.client() as client:
                created = client.post("/api/v1/models/create", json={
                    "id": AGENT_MODEL_ID, "name": "Agent Self-Learning Test",
                    "base_model_id": "fake-model", "meta": {"capabilities": {"file_context": False}}, "params": {},
                })
                assert created.status_code == 200 or "already registered" in created.text
                for model_id in (AGENT_MODEL_ID, "fake-model"):
                    client.post("/api/v1/models/model/access/update", json={
                        "id": model_id, "name": model_id, "access_grants": [EVERYONE_READS]}).raise_for_status()
                client.get("/api/models", params={"refresh": "true"}).raise_for_status()
                posted = client.post(SL.CONFIG_ROUTE, json={
                    "enabled": True, "injection_floor": 0.6, "confidence_floor": 0.3,
                    "char_budget": 2000, "max_active_lessons": 64, "base_confidence": 0.55,
                    "gate_age_days": 0, "gate_confirmations": 3, "gate_confidence": 0.7,
                })
                assert posted.status_code == 200, posted.text
            url = instance.base_url

            def open_page(tag, token, chat_path):
                browser = play.chromium.launch()
                context = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US")
                page = context.new_page()
                frames = []
                console_msgs = []
                page.on("websocket", lambda ws: ws.on("framereceived", lambda payload: frames.append(str(payload))))
                page.on("console", lambda msg: console_msgs.append(f"{msg.type}: {msg.text[:300]}"))
                page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
                page.goto(f"{url}{chat_path}" if chat_path.startswith("/") else chat_path)
                page.wait_for_function(APP_READY, timeout=45000)
                page.wait_for_timeout(1500)
                log(f"{tag}: page open at {chat_path}, frames so far {len(frames)}")
                return browser, page, frames, console_msgs

            # ---------- V1: page open BEFORE the write (lane2's shape) ----------
            def api_turn(actor, content, chat_id=None):
                sent = send_message(actor.client(), content, model=AGENT_MODEL_ID, chat_id=chat_id)
                stored = wait_for_reply(actor.client(), sent, timeout=90.0) or {}
                stored.setdefault("chat_id", sent.chat_id)
                stored["assistant_message_id"] = sent.assistant_message_id
                return stored

            warm = api_turn(driver, "warm the dbg chat")
            b1, p1, f1, c1 = open_page("V1", driver.token, f"/c/{warm['chat_id']}")
            mistake = api_turn(driver, SL.MISTAKE.format(topic="lesson-topic-dbgmain", secret=SL.SEED_SECRET), chat_id=warm["chat_id"])
            lesson = SL.wait_for_lesson(driver, "lesson-topic-dbgmain", timeout=30.0)
            log(f"V1 lesson {lesson['id']} rows target {mistake['chat_id']}/{mistake['assistant_message_id']}")
            reads = []
            row_present = False
            for i in range(28):
                rows = SL.lesson_saved_rows(driver, mistake["chat_id"], mistake["assistant_message_id"])
                reads.append((round(time.time(), 1), len(rows)))
                if rows:
                    row_present = True
                dom = p1.evaluate("document.body.innerText.includes('Lesson saved:')")
                if dom and row_present:
                    log(f"V1 row in store at attempt {i}; DOM rendered")
                    break
                time.sleep(1.0)
            else:
                log(f"V1 store reads: {reads}")
                dom_txt = p1.evaluate("document.body.innerText.slice(-800)")
                status_frames = [fr for fr in f1 if 'lesson_saved' in fr or "'status'" in fr or '"status"' in fr]
                log(f"V1 status frames on page socket: {len(status_frames)}  total frames: {len(f1)}")
                for fr in status_frames[:4]:
                    log(f"V1 frame: {fr[:260]}")
                msgs_frames = [fr for fr in f1 if 'chat:messages' in fr]
                log(f"V1 chat:messages frames: {len(msgs_frames)} of {len(f1)}")
                # local message state via the page's console (the app logs every event)
                p1.screenshot(path=str(OUT / "v1-no-dom.png"))
                (OUT / "v1-frames.txt").write_text("\n-\n".join(f1))
                p1.reload()
                p1.wait_for_function(APP_READY, timeout=45000)
                dom_after = p1.wait_for_timeout(3000)
                dom_ok = p1.evaluate("document.body.innerText.includes('Lesson saved:')")
                log(f"V1 after reload DOM row: {dom_ok}")
            (OUT / "v1-console.txt").write_text("\n".join(c1))
            status_lines = [l for l in c1 if 'status' in l.lower()][:30]
            log(f"V1 console status lines: {status_lines}")
            for line in [l for l in c1 if 'lesson_saved' in l or 'add_message_status' in l][:6]:
                log(f"V1 console: {line[:240]}")
            b1.close()

            # ---------- V2: the write happens while a FRESH page watches (journey shape) ----------
            warm2 = api_turn(driver, "warm the second dbg chat")
            lesson2_target = None
            b2, p2, f2, c2 = open_page("V2", driver.token, f"/c/{warm2['chat_id']}")
            mistake2 = api_turn(driver, SL.MISTAKE.format(topic="lesson-topic-dbgmain2", secret=SL.SEED_SECRET), chat_id=warm2["chat_id"])
            lesson2 = SL.wait_for_lesson(driver, "lesson-topic-dbgmain2", timeout=30.0)
            t0 = time.time()
            dom_state = []
            rows_state = []
            for i in range(30):
                try:
                    dom_state.append(p2.evaluate("document.body.innerText.includes('Lesson saved:')"))
                except Exception as exc:
                    dom_state.append(f"err {str(exc)[:60]}")
                rows_state.append(len(SL.lesson_saved_rows(driver, mistake2["chat_id"], mistake2["assistant_message_id"])))
                if dom_state[-1] is True and rows_state[-1] >= 1:
                    log(f"V2 DOM row at +{time.time()-t0:.1f}s (store rows {rows_state[-1]})")
                    break
                time.sleep(1.0)
            else:
                log(f"V2 store rows: {rows_state}")
                log(f"V2 dom states: {dom_state}")
                status_frames = [fr for fr in f2 if 'lesson_saved' in fr or '"status"' in fr or "'status'" in fr]
                log(f"V2 status frames: {len(status_frames)} / {len(f2)}")
                (OUT / "v2-frames.txt").write_text("\n-\n".join(f2))
                for fr in status_frames[:6]:
                    log(f"V2 frame: {fr[:280]}")
                p2.screenshot(path=str(OUT / "v2-no-dom.png"))
            b2.close()
        finally:
            stack.close()
    finally:
        kw_ctx.__exit__(None, None, None)
        subprocess.run([str(BOOT), "stop"], check=False, env=svc_env)
        play.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
