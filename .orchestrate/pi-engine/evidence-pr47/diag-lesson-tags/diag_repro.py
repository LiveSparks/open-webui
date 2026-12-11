"""DIAG-PR47: prove where '<lesson_hints>' reaches a user-visible surface.

Same boots as the verified round-5 lane driver: sidecar dist 5011 (watched,
fake pinned 15011, keyword embedding engine 15021, fresh data dirs), driven by
the parity module's own helpers. Diagnostic only: record the turn's socket
event emissions, the stored bubble text, the fake's provider-request log, the
pi session JSONL user turn, the observation log, and screenshots of both chat
surfaces. One serial claim; no product edits.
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

OUT = Path("/tmp/diag47/out")
OUT.mkdir(parents=True, exist_ok=True)

HEAD = Path("/var/tmp/pr11-work")
KIT = Path("/var/tmp/pr11-tests")
TRUE_HEAD = "47950f5d83be30060a3deb0529ad1f4853b5009e"
LANE_DIR = Path("/tmp/pr47-diag-lane")
DATA_DIR = Path("/tmp/pr47-diag-data")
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
from harness.listener import listening  # noqa: E402
from harness.keyword_embeddings import keyword_embedding_env, serve_keyword_embeddings  # noqa: E402
from harness.socket_client import connected  # noqa: E402
from harness.upstream import serve as serve_upstream  # noqa: E402


def log(message):
    print(f"[diag47] {message}", flush=True)


def pkill_own():
    subprocess.run(["pkill", "-f", "[o]penai_fake.py --port 15011"], check=False)
    subprocess.run(["pkill", "-f", r"[d]ist/index.js"], check=False)
    time.sleep(1.2)


def boot_sidecar():
    LANE_DIR.mkdir(parents=True, exist_ok=True)
    SL.FAKE_REQUEST_LOG.write_text("")
    env = dict(os.environ)
    env["AGENT_SIDECAR_LANE_DIR"] = str(LANE_DIR)
    env["OPENAI_FAKE_LOG"] = str(SL.FAKE_REQUEST_LOG)
    env["AGENT_FAKE_PORT"] = str(FAKE_PORT)
    subprocess.run([str(BOOT), "start", str(HEAD), str(SIDECAR_PORT)], check=True, env=env)
    return {"env": env}


def stop_sidecar(service):
    subprocess.run([str(BOOT), "stop"], check=False, env=service["env"])


def main():
    import playwright.sync_api as playwright_mod

    head_sha = subprocess.run(["git", "-C", str(HEAD), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(HEAD), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    assert head_sha == TRUE_HEAD and not dirty, f"head drifted/dirty: {head_sha} {dirty[:100]}"
    dist_index = HEAD / "sidecar" / "dist" / "index.js"
    newest_src = max(p.stat().st_mtime for p in (HEAD / "sidecar" / "src").rglob("*") if p.is_file())
    assert dist_index.is_file() and dist_index.stat().st_mtime >= newest_src, "stale dist"
    log(f"head {head_sha[:13]} clean; dist fresh")

    pkill_own()
    play = playwright_mod.sync_playwright().start()
    service = None
    try:
        for stale in (LANE_DIR, DATA_DIR):
            if stale.exists():
                shutil.rmtree(stale)

        kw_ctx = listening(port=KW_PORT)
        listener = kw_ctx.__enter__()
        serve_keyword_embeddings(listener, ["deploy", "retry", "orchid", "docs"])
        keyword_env = keyword_embedding_env(listener)

        try:
            service = boot_sidecar()
            log(f"sidecar up on {SIDECAR_PORT}, fake pinned on {FAKE_PORT}")

            catalog, shutdown_catalog = serve_upstream()
            stack = contextlib.ExitStack()
            stack.callback(shutdown_catalog)
            env = {
                "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
                "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
                "OPENAI_API_BASE_URLS": FAKE_URL,
                "OPENAI_API_KEYS": "sk-lane",
                **keyword_env,
            }
            if catalog.base_url not in env["OPENAI_API_BASE_URLS"]:
                env["OPENAI_API_BASE_URLS"] = f"{env['OPENAI_API_BASE_URLS']};{catalog.base_url}"
                env["OPENAI_API_KEYS"] = f"{env['OPENAI_API_KEYS']};sk-mock"
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            env["DATA_DIR"] = str(DATA_DIR)
            os.environ["OPEN_WEBUI_CHECKOUT"] = str(HEAD)
            os.environ["OPEN_WEBUI_SOURCE_DIR"] = str(HEAD / "backend")
            os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"
            instance = stack.enter_context(contextlib.contextmanager(launch)(catalog, env))

            try:
                repro(play, instance)
            finally:
                stack.close()
        finally:
            kw_ctx.__exit__(None, None, None)
    finally:
        if service is not None:
            stop_sidecar(service)
        pkill_own()
        play.stop()


def bubble_text(actor, chat_id: str, message_id: str) -> str:
    stored = actor.client().get(f"/api/v1/chats/{chat_id}")
    stored.raise_for_status()
    message = stored.json()["chat"]["history"]["messages"].get(message_id, {})
    return message.get("content") or ""


def repro(play, instance):
    admin = admin_of(instance)
    driver = create_user(instance, name="Learner")
    with admin.client() as client:
        client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
    with driver.client() as client:
        client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
    with admin.client() as client:
        created = client.post(
            "/api/v1/models/create",
            json={
                "id": AGENT_MODEL_ID,
                "name": "Agent Self-Learning Test",
                "base_model_id": "fake-model",
                "meta": {"capabilities": {"file_context": False}},
                "params": {},
            },
        )
    assert created.status_code == 200 or "already registered" in created.text, created.text
    with admin.client() as client:
        for model_id in (AGENT_MODEL_ID, "fake-model"):
            client.post(
                "/api/v1/models/model/access/update",
                json={"id": model_id, "name": model_id, "access_grants": [EVERYONE_READS]},
            ).raise_for_status()
        client.get("/api/models", params={"refresh": "true"}).raise_for_status()
        posted = client.post(SL.CONFIG_ROUTE, json={
            "enabled": True, "injection_floor": 0.6, "confidence_floor": 0.3,
            "char_budget": 2000, "max_active_lessons": 64, "base_confidence": 0.55,
            "gate_age_days": 0, "gate_confirmations": 3, "gate_confidence": 0.7,
        })
        assert posted.status_code == 200, posted.text
    log("instance up, model + learning defaults set")

    url = instance.base_url

    def browser_page(chat_path="/c/new"):
        APP_READY = (
            "() => !document.getElementById('splash-screen')"
            " && (!document.getElementById('sidebar-new-chat-button') || !!document.getElementById('main-content'))"
        )
        browser = play.chromium.launch()
        context = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US")
        page = context.new_page()
        page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(driver.token))
        page.goto(f"{url}{chat_path}")
        page.wait_for_function(APP_READY, timeout=45000)
        return browser, page

    # ---- turn A: the scripted mistake turn (writes the lesson) ----
    with connected(driver) as sock:
        sent = send_message(driver.client(), SL.MISTAKE.format(topic=SL.DEFAULT_TOPIC, secret=SL.SEED_SECRET), model=AGENT_MODEL_ID)
        log(f"mistake turn {sent.chat_id} in flight")
        deadline = time.monotonic() + 90
        bubble = ""
        while time.monotonic() < deadline:
            bubble = bubble_text(driver, sent.chat_id, sent.assistant_message_id)
            if bubble:
                break
            time.sleep(0.3)
        events_a = list(sock.events)
        time.sleep(1.0)
    (OUT / "socket-events-mistake-turn.json").write_text(json.dumps(events_a, indent=1, default=str))
    (OUT / "bubble-mistake-turn.txt").write_text(bubble)
    bpage_ctx = browser_page(f"/c/{sent.chat_id}")
    bpage_ctx[1].wait_for_timeout(3000)
    bpage_ctx[1].mouse.wheel(0, 800)
    bpage_ctx[1].wait_for_timeout(1200)
    bpage_ctx[1].screenshot(path=str(OUT / "diag-mistake-chat.png"), full_page=True)
    bpage_ctx[1].keyboard.press("Escape")
    bpage_ctx[1].close()
    bpage_ctx[0].close()
    log(f"mistake turn recorded: {len(events_a)} socket events; bubble saved")

    lesson = SL.wait_for_lesson(driver, "wrong way for lesson-topic-main", timeout=30.0)
    log(f"lesson written: {lesson['id']} status={lesson['status']}")

    # ---- turn B: the correction turn in the SAME chat (as the review video shows) ----
    with connected(driver) as sock:
        corr = send_message(
            driver.client(), "the correct flag order is: build, then push, then deploy docs site",
            model=AGENT_MODEL_ID, chat_id=sent.chat_id,
        )
        corr_bubble = ""
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            corr_bubble = bubble_text(driver, corr.chat_id, corr.assistant_message_id)
            if corr_bubble:
                break
            time.sleep(0.3)
        events_b = list(sock.events)
        time.sleep(1.0)
    (OUT / "socket-events-correction-turn.json").write_text(json.dumps(events_b, indent=1, default=str))
    (OUT / "bubble-correction-turn.txt").write_text(corr_bubble)
    cpage_ctx = browser_page(f"/c/{corr.chat_id}")
    cpage_ctx[1].wait_for_timeout(3000)
    cpage_ctx[1].mouse.wheel(0, 800)
    cpage_ctx[1].wait_for_timeout(1200)
    cpage_ctx[1].screenshot(path=str(OUT / "diag-correction-chat.png"), full_page=True)
    cpage_ctx[1].keyboard.press("Escape")
    cpage_ctx[1].close()
    cpage_ctx[0].close()
    log(f"correction turn recorded: {len(events_b)} socket events")

    # ---- turn C: lane 3 shape — a NEW chat whose related turn's head rides ----
    with connected(driver) as sock:
        rel = send_message(driver.client(), SL.RELATED, model=AGENT_MODEL_ID)
        rel_bubble = ""
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            rel_bubble = bubble_text(driver, rel.chat_id, rel.assistant_message_id)
            if rel_bubble:
                break
            time.sleep(0.3)
        events_c = list(sock.events)
        time.sleep(1.0)
    (OUT / "socket-events-related-turn.json").write_text(json.dumps(events_c, indent=1, default=str))
    (OUT / "bubble-related-turn.txt").write_text(rel_bubble)
    rpage_ctx = browser_page(f"/c/{rel.chat_id}")
    rpage_ctx[1].wait_for_timeout(3000)
    rpage_ctx[1].mouse.wheel(0, 800)
    rpage_ctx[1].wait_for_timeout(1200)
    rpage_ctx[1].screenshot(path=str(OUT / "diag-related-chat.png"), full_page=True)
    rpage_ctx[1].keyboard.press("Escape")
    rpage_ctx[0].close()
    rpage_ctx[1].close()
    log(f"related turn recorded: {len(events_c)} socket events")

    # rides + heads
    rides = SL.injected_requests(SL.RELATED)
    heads = json.dumps([r["last_user"] for r in rides], indent=1)
    (OUT / "fake-request-heads.json").write_text(heads)
    log(f"injected provider rides on RELATED: {len(rides)}; lesson_hints in head: {'lesson_hints' in heads}")

    # durable sidecar surfaces: pi session JSONL user turn + observation log
    jsonl_hits = []
    for path in (LANE_DIR / "agent_sessions").rglob("*.jsonl"):
        for line in path.read_text().splitlines():
            if "lesson_hints" in line:
                entry = json.loads(line)
                jsonl_hits.append({"file": str(path), "type": entry.get("type"), "snippet": line[:240]})
                break
    (OUT / "session-jsonl-lesson_hints.json").write_text(json.dumps(jsonl_hits, indent=1))
    obs_hits = []
    obs_path = SL.OBSERVATION_LOG
    if obs_path.exists():
        for line in obs_path.read_text().splitlines():
            if "lesson_hints" in line:
                obs_hits.append(line[:240])
    (OUT / "observation-log-lesson_hints.txt").write_text("\n".join(obs_hits))
    log(f"session jsonl files with lesson_hints: {len(jsonl_hits)}; observation rows with it: {len(obs_hits)}")

    summary = {
        "head": TRUE_HEAD,
        "mistake_bubble_has_tag": "lesson_hints" in bubble_text(driver, sent.chat_id, sent.assistant_message_id),
        "correction_bubble_has_tag": "lesson_hints" in corr_bubble,
        "related_bubble_has_tag": "lesson_hints" in rel_bubble,
        "socket_events_counts": {"mistake": len(events_a), "correction": len(events_b), "related": len(events_c)},
        "provider_rides": len(rides),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=str))
    log(f"summary: {json.dumps(summary)}")


if __name__ == "__main__":
    main()
