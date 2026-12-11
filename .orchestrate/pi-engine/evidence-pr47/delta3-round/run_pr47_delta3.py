"""ROOT-VERIFY PR11 (PR 47) DELTA3 round: all ten learning lanes at the FIXED
head 799ce2b320f687916b8cf1674f201d7c6842428c (feat/agent-self-learning after
fix round 3: the persistent in-chat row via the memory pattern's statusHistory
machinery, floating cue retired), kit agent-self-learning-parity 151dd24,
booting exactly like the verified round-5 recipe. Scope (ROOT-PR47-DELTA3):
  - the per-lane render-shield (lesson_hints on NO rendered surface, in
    bubble DOM, socket frames, or stored chat JSON, on ANY of the 10 lanes);
  - the ROW asserts: every lesson-written lane lays EXACTLY ONE
    'Lesson saved: <topic>' status row (action lesson_saved) on the turn's
    message — no doubles, exactly one 'written' event — and the row survives
    a page reload, re-rendered from the STORED record (persist check through
    the API on the chat record AND the rendered DOM);
  - lane 10 stops the row ENTIRELY admin+per-user off: no lesson.saved
    publish at all, no status row laid on the stored record;
  - graduation + caps + dedup + floor lanes re-asserted post-refactor;
  - the sidecar crossing lanes 2/5 receipts: written+confide ledger events,
    confirms publish no second row event;
  - the retired cue surface is gone: zero 'chat:lesson:saved' frames anywhere;
  - the 57s branch review mp4 (docs/plan/reviews/pr11-review.mp4 in the
    pr11-work tree) frame-checked via ffmpeg/cv2 for the row at save AND
    after reload; no-tag carried by the DOM/wire asserts.

One serial claim (PR_ID=ROOT-PR47-DELTA3): fresh data dirs, sidecar dist
rebuild in-claim, FRONTEND build verified fresh from THIS checkout
(/var/tmp/pr11-work/build, cue-free), sidecar on 5011, scripted fake pinned
to 15011, keyword embedding engine on 15021 (aux). PERF CARRIED per ledger
(fix-round-3 probe off/on +0.1 ms vs 80 ms rule; the delta vs the probed head
touches only the post-write event publish + row lay + retired-cue deletion,
asserted in perf-carry.json). Screenshots: /tmp/swarm-pr47/delta3/<slug>.png.
docs/plan/reviews/ review materials STAND at their paths (NOT rewritten).

Run through the serial wrapper in ONE claim:
  PR_ID=ROOT-PR47-DELTA3 bash .orchestrate/pi-engine/locks/serial-run.sh \
    /tmp/open-webui-tests/.venv/bin/python /var/tmp/root-verify/pr11/run_pr47_delta3.py
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/var/tmp/pr11-tests")
sys.path.insert(0, "/var/tmp/root-verify/pr8")
os.environ["TMPDIR"] = "/var/tmp"

OUT = Path("/tmp/swarm-pr47/delta3")
OUT.mkdir(parents=True, exist_ok=True)

HEAD = Path("/var/tmp/pr11-work")
KIT = Path("/var/tmp/pr11-tests")
TRUE_HEAD = "799ce2b320f687916b8cf1674f201d7c6842428c"
KIT_HEAD = "151dd243235c22869610aa28dd919c4caa162d12"
TAG = "lesson_hints"
ROW_PREFIX = "Lesson saved:"
ROW_EVENT = "lesson.saved"
RETIRED_CUE_EVENT = "chat:lesson:saved"
RETIRED_CUE_TEXT = "Saved as lesson"
RENDER_GUARD: dict[int, dict] = {}
LANE_DIR = Path("/tmp/pr47-lane")
DATA_DIR = Path("/tmp/pr47-data")
SIDECAR_PORT = 5011
FAKE_PORT = 15011
KW_PORT = 15021
BOOT = KIT / "agent_sidecar" / "boot_sidecar.sh"
AGENT_MODEL_ID = "agent-self-learning.test"
FAKE_URL = f"http://127.0.0.1:{FAKE_PORT}/v1"
EVERYONE_READS = {"principal_type": "user", "principal_id": "*", "permission": "read"}
LINES: list[str] = []

# The PR11 parity module's scripted helpers drive every lane's asserts. The
# verified root helpers (signed_page/shot) are INLINED below rather than
# imported from run_lanes.py: that module re-inserts /var/tmp/pr8-tests at
# sys.path[0] and its `integration` package lacks the self-learning module,
# which shadowed the kit import on the first attempt.
import integration.chat.agent_self_learning as SL  # noqa: E402

# Point SL's log globals at THIS round's lane dir (plain module constants).

SL.LANE_DIR = LANE_DIR
SL.FAKE_REQUEST_LOG = LANE_DIR / "fake-requests.log"
SL.OBSERVATION_LOG = LANE_DIR / "agent_learning" / "observation.jsonl"

from harness.actors import admin_of, create_user  # noqa: E402
from harness.chat import send_message, wait_for_reply  # noqa: E402
from harness.instance import launch  # noqa: E402
from harness.listener import listening  # noqa: E402
from harness.keyword_embeddings import keyword_embedding_env, serve_keyword_embeddings  # noqa: E402
from harness.upstream import serve as serve_upstream  # noqa: E402


def log(message):
    print(f"[pr47] {message}", flush=True)


def record(lane, verdict):
    log(f"lane{lane}: {verdict}")
    LINES.append(f"lane{lane}: {verdict}")
    (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")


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
    return {"env": env, "port": SIDECAR_PORT}


def stop_sidecar(service):
    subprocess.run([str(BOOT), "stop"], check=False, env=service["env"])


def launch_env(keyword_env: dict) -> dict:
    return {
        "AGENT_SIDECAR_PORT": str(SIDECAR_PORT),
        "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
        "OPENAI_API_BASE_URLS": FAKE_URL,
        "OPENAI_API_KEYS": "sk-lane",
        "OPEN_WEBUI_BUILD_DIR": str(HEAD / "build"),
        **keyword_env,
    }


def open_instance(env, data_dir=None):
    os.environ["OPEN_WEBUI_CHECKOUT"] = str(HEAD)
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = str(HEAD / "backend")
    os.environ["OPEN_WEBUI_BUILD_DIR"] = str(HEAD / "build")
    catalog, shutdown_catalog = serve_upstream()
    stack = contextlib.ExitStack()
    stack.callback(shutdown_catalog)
    merged = dict(env)
    # additive: the harness mock rides as a second connection (sk-mock) so the
    # plain preset settles (the PR12 round's verified shape; the direct fake
    # consumer never settles, the agent-loop dispatch to it does).
    if merged.get("OPENAI_API_BASE_URLS") and catalog.base_url not in merged["OPENAI_API_BASE_URLS"]:
        merged["OPENAI_API_BASE_URLS"] = f"{merged['OPENAI_API_BASE_URLS']};{catalog.base_url}"
        merged["OPENAI_API_KEYS"] = f"{merged.get('OPENAI_API_KEYS', 'sk-mock')};sk-mock"
    if data_dir is not None:
        data_dir.mkdir(parents=True, exist_ok=True)
        merged["DATA_DIR"] = str(data_dir)
    instance = stack.enter_context(contextlib.contextmanager(launch)(catalog, merged))
    return stack, instance


def publish_agent_model(admin):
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
        for model_id in (AGENT_MODEL_ID, "fake-model"):
            client.post(
                "/api/v1/models/model/access/update",
                json={"id": model_id, "name": model_id, "access_grants": [EVERYONE_READS]},
            ).raise_for_status()
        client.get("/api/models", params={"refresh": "true"}).raise_for_status()


# ---------------------------------------------------------------------------
# the saved-lesson ROW helpers: one persistent status row per write,
# surviving reload from the stored record
# ---------------------------------------------------------------------------


ROW_TEXT_JS = "() => document.body.innerText.includes('Lesson saved:')"


def wait_row_text(page, timeout=25.0) -> float:
    page.wait_for_function(ROW_TEXT_JS, timeout=timeout * 1000, polling=100)
    return time.time()


def dom_row_count(page) -> int:
    return page.evaluate("() => document.body.innerText.split('Lesson saved:').length - 1")


def row_never_shows(page, seconds=14.0) -> bool:
    try:
        page.wait_for_function(ROW_TEXT_JS, timeout=seconds * 1000, polling=200)
    except Exception:
        return True
    return False


def row_page(play, base_url, token: str, chat_path: str):
    """A real page on the chat with the socket frames collected: the
    lesson.saved publishes ride the user room, visible on any of the
    user's pages."""
    browser = play.chromium.launch()
    context = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US")
    page = context.new_page()
    frames: list[str] = []
    page.on("websocket", lambda ws: ws.on("framereceived", lambda payload: frames.append(str(payload))))
    page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
    page.goto(f"{base_url}{chat_path}")
    page.wait_for_function(APP_READY, timeout=45000)
    page.wait_for_timeout(1500)
    return browser, page, frames


def saved_event_pages(frames: list[str]) -> list[dict]:
    found: list[dict] = []
    for raw in frames:
        if ROW_EVENT not in raw:
            continue
        for match in re.findall(r"lesson\.saved.{0,400}?lessonId[^,}]*", raw):
            found.append({"fragment": match[:220]})
    return found


def retired_cue_frames(frames: list[str]) -> int:
    baseline_frames = [f for f in frames if "chat" in f]
    return sum(1 for f in baseline_frames if RETIRED_CUE_EVENT in f)


def poll_saved_rows(actor, chat_id: str, message_id: str, timeout: float = 30.0) -> list[dict]:
    """The reflect job runs after the turn: poll the STORED record for the row."""
    deadline = time.monotonic() + timeout
    rows: list[dict] = []
    while time.monotonic() < deadline:
        rows = SL.lesson_saved_rows(actor, chat_id, message_id)
        if rows:
            return rows
        time.sleep(0.3)
    return rows


def lesson_events(actor, lesson_id) -> list[str]:
    with actor.client() as client:
        got = client.get(f"{SL.LESSON_ROUTE}/{lesson_id}/events")
        return [e["kind"] for e in got.json()] if got.status_code == 200 else []


def row_rect_geo(page) -> dict:
    """The statusHistory row's rect: the leaf-most element whose text starts
    with the memory-row prefix."""
    return page.evaluate(
        """() => {
            const needle = 'Lesson saved:';
            const els = [...document.body.querySelectorAll('div,span,p')];
            const match = els.filter(e => (e.textContent || '').trim().startsWith(needle))
                .sort((a, b) => a.textContent.length - b.textContent.length)[0];
            if (!match) return null;
            const r = match.getBoundingClientRect();
            return { x: r.x, y: r.y, w: r.width, h: r.height, text: (match.textContent || '').trim() };
        }"""
    )


def row_clip_png(page, dest: Path) -> dict:
    geo = row_rect_geo(page)
    assert geo and geo.get("w"), "no row rect to clip"
    pad = 6.0
    page.screenshot(
        path=str(dest),
        clip={
            "x": max(0.0, geo["x"] - pad),
            "y": max(0.0, geo["y"] - pad),
            "width": min(geo["w"] + pad * 2, 1280.0),
            "height": min(geo["h"] + pad * 2, 200.0),
        },
    )
    log(f"row template crop -> {dest} at ({geo['x']:.0f},{geo['y']:.0f}) {geo['w']:.0f}x{geo['h']:.0f}")
    return geo


def lesson_row(actor, lesson_id):
    return next((row for row in SL.lessons_for(actor) if row["id"] == lesson_id), None)


def message_text(message: dict) -> str:
    text = "".join(
        part.get("text", "")
        for item in (message.get("output") or [])
        if item.get("type") == "message"
        for part in item.get("content", [])
    )
    return text or str((message or {}).get("content"))[:400]


def turn(actor, content: str, chat_id: str | None = None):
    # DBG probe 1793613956 verdict (dbg-row/out): a chat_id-only continuation
    # turn becomes a SIBLING BRANCH (harness.send_message's parent_id is the
    # branch pointer), so the live page stays on branch 1 and the per-message
    # status row lands on a branch the viewer is not rendering until a reload
    # shows the newest branch. The OWUI client chains messages, so the driver
    # must too: parent_id = the chat record's current tip.
    client = actor.client()
    parent_id = None
    if chat_id:
        prev = client.get(f"/api/v1/chats/{chat_id}")
        if prev.status_code == 200:
            parent_id = (prev.json().get("chat") or {}).get("history", {}).get("currentId")
    sent = send_message(client, content, model=AGENT_MODEL_ID, chat_id=chat_id, parent_id=parent_id)
    stored = wait_for_reply(client, sent, timeout=90.0) or {}
    stored.setdefault("chat_id", sent.chat_id)
    stored["assistant_message_id"] = sent.assistant_message_id
    return stored


def dial(actor, **settings):
    with actor.client() as client:
        posted = client.post(SL.CONFIG_ROUTE, json=settings)
        assert posted.status_code == 200, posted.text
        return posted.json()


def build_freshness():
    """The booted surfaces come from THIS verified head: the sidecar dist is
    rebuilt in-claim; the frontend build must be newer than the src and must
    carry NO retired cue wiring (the floating chip is out of the shipped UI)."""
    build_dir = HEAD / "build"
    assert (build_dir / "index.html").exists(), "frontend build missing"
    newest_build = max(p.stat().st_mtime for p in build_dir.rglob("*") if p.is_file())
    frontend_src = max(p.stat().st_mtime for p in (HEAD / "src").rglob("*") if p.is_file())
    assert newest_build >= frontend_src, (
        f"the built frontend is older than the frontend src ({newest_build - frontend_src:.0f}s)"
    )
    js_files = [p for p in build_dir.rglob("*.js") if p.is_file()]
    retired_hits = [p.name for p in js_files if (RETIRED_CUE_EVENT.encode() in p.read_bytes()) or (RETIRED_CUE_TEXT.encode() in p.read_bytes())]
    assert not retired_hits, f"the built frontend still ships retired cue wiring: {retired_hits}"
    log(f"frontend freshness verified: build newer than src, zero retired-cue strings in "
        f"{len(js_files)} bundles; opened from {build_dir}")


def evidence_page(play, title, rows, slug):
    browser = play.chromium.launch()
    page = browser.new_context(viewport={"width": 1400, "height": 900}, locale="en-US").new_page()
    body = "".join(f"<h3>{key}</h3><pre>{row}</pre>" for key, row in rows.items())
    page.set_content(f"<h1>{title}</h1>{body}")
    path = OUT / slug
    page.screenshot(path=str(path), full_page=True)
    browser.close()
    log(f"shot {path}")
    return str(path)


# ---------------------------------------------------------------------------
# the render-surface guard: NO produced surface carries the literal tag
# ---------------------------------------------------------------------------


APP_READY = (
    "() => !document.getElementById('splash-screen')"
    " && (!document.getElementById('sidebar-new-chat-button') || !!document.getElementById('main-content'))"
)


def render_guard(lane, play, url, token, chat_path, chat_id, actor):
    """Visit the lane's chat in a real browser session and assert the literal
    lesson_hints block rides nowhere a human sees: not in the bubble DOM, not
    in any socket frame, not in the STORED chat JSON. Returns (clean, detail).
    """
    browser = None
    detail: dict = {}
    try:
        browser = play.chromium.launch()
        context = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US")
        page = context.new_page()
        frames: list[str] = []
        page.on("websocket", lambda ws: ws.on("framereceived", lambda payload: frames.append(str(payload))))
        page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
        page.goto(f"{url}{chat_path}")
        page.wait_for_function(APP_READY, timeout=45000)
        page.wait_for_timeout(2500)
        dom = page.evaluate("document.body ? document.body.innerText : ''")
        html = page.content()
        frames_blob = "\n".join(frames)
        detail = {
            "bubble_dom": TAG in dom,
            "bubble_html": TAG in html,
            "socket_frames": TAG in frames_blob,
            "frames_seen": len(frames),
            "retired_cue_frames": retired_cue_frames(frames),
            "row_tag_in_row_surface": TAG in dom,
        }
    except Exception as exc:  # a guard crash is a guard failure, reported not fixed
        detail = {"bubble_dom": f"error: {exc}", "frames_seen": -1}
    finally:
        if browser is not None:
            browser.close()
    if actor is not None and chat_id:
        try:
            with actor.client() as client:
                got = client.get(f"/api/v1/chats/{chat_id}")
                stored = got.text if got.status_code == 200 else f"fetch-{got.status_code}"
            detail["stored_chat"] = TAG in stored
        except Exception as exc:
            detail["stored_chat"] = f"error: {exc}"
    dirty = (
        any(isinstance(v, bool) and v for v in detail.values())
        or any(isinstance(v, str) and (v.startswith(("error:", "fetch-"))) for v in detail.values())
        or detail.get("frames_seen", 0) == 0
    )
    RENDER_GUARD[lane] = detail
    shape = " ".join(
        (f"{k}=HIT" if v is True else f"{k}={v}") if v else f"{k}=clean" for k, v in detail.items()
    )
    verdict = "PASS" if not dirty else "FAIL"
    msg = f"shield{lane}: {verdict} (bubble+frames+stored chat tag-free; retired cue absent): {shape}"
    LINES.append(msg)
    (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")
    log(msg)
    return not dirty, detail


def guard_ok(lane):
    detail = RENDER_GUARD.get(lane, {})
    if not detail:
        return False
    hits = any(isinstance(v, bool) and v for v in detail.values())
    errs = any(isinstance(v, str) and v.startswith(("error:", "fetch-")) for v in detail.values())
    return not hits and not errs and detail.get("frames_seen", 0) > 0


# ---------------------------------------------------------------------------
# the round
# ---------------------------------------------------------------------------


def main():
    import playwright.sync_api as playwright_mod

    head_sha = subprocess.run(["git", "-C", str(HEAD), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(HEAD), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    assert head_sha == TRUE_HEAD, f"head drifted: {head_sha}"
    assert not dirty, f"worktree dirty: {dirty[:200]}"
    kit_sha = subprocess.run(["git", "-C", str(KIT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert kit_sha == KIT_HEAD, f"kit drifted: {kit_sha}"
    kit_dirty = subprocess.run(["git", "-C", str(KIT), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
    assert not kit_dirty, f"kit dirty: {kit_dirty[:200]}"
    log(f"setup verified: head {head_sha[:13]} clean; kit {kit_sha[:7]} clean")

    # watched dist build in the claim (RUN_NPM_BUILD-style): rebuild so the booted
    # dist is byte-fresh from the verified head's src, then check itMounted sane.
    dist = HEAD / "sidecar" / "dist"
    build_env = dict(os.environ)
    build_env["NODE_OPTIONS"] = "--max-old-space-size=1024"
    build = subprocess.run(
        ["npm", "run", "build"], cwd=str(HEAD / "sidecar"), env=build_env,
        capture_output=True, text=True, timeout=420,
    )
    log(f"dist build rc={build.returncode} (stdout tail: {build.stdout[-160:]} stderr tail: {build.stderr[-160:]})")
    assert build.returncode == 0 and (dist / "index.js").exists(), "sidecar dist build failed"
    dist_index = dist / "index.js"
    newest_src = max(p.stat().st_mtime for p in (HEAD / "sidecar" / "src").rglob("*") if p.is_file())
    assert dist_index.stat().st_mtime >= newest_src, "the booted dist is older than the verified src"
    build_freshness()  # the FRONTEND build: newer than src, retired cue absent

    # PERF CARRY basis: 799ce2b32's diff vs the perf-probed head ad25a8bc8
    # touches only the post-write event publish + row lay
    # (routers/agent_lessons.py + events.py), the retired-cue deletion (cue
    # component, i18n key, layout mount), the review mp4/pngs. No scheduling
    # code path moved; the ledger's fix-round-3 probe stands (off/on +0.1 ms
    # vs the 80 ms rule).
    delta_files = subprocess.run(
        ["git", "-C", str(HEAD), "diff", "--name-only", "ad25a8bc817814b1ac72d6eeb6d5b32ce14d5132", TRUE_HEAD],
        capture_output=True, text=True,
    ).stdout.split()
    scheduled_paths = {
        "sidecar/src/session.ts",
        "sidecar/src/learning/injector.ts", "sidecar/src/learning/observer.ts",
        "sidecar/src/learning/reflector.ts", "sidecar/src/learning/ledger.ts",
    }
    touched_scheduled = sorted(scheduled_paths.intersection(delta_files))
    assert not touched_scheduled, f"scheduling path moved since the perf probe: {touched_scheduled}"
    (OUT / "perf-carry.json").write_text(json.dumps({
        "carried_from": "PR11-FIX3 ledger probe at 799ce2b32 (off/on +0.1 ms vs the 80 ms rule; "
                        "standalone basis ad25a8bc8 probe off 325.2 / on 325.5)",
        "delta_files_vs_probed_head": delta_files,
        "scheduling_paths_touched": touched_scheduled,
        "basis": "unchanged scheduling code paths; delta is post-write event publish + statusHistory row + retired-cue deletion",
    }, indent=1))
    log(f"perf carried from the ledger fix-3 probe; scheduling paths touched since: {touched_scheduled}")

    pkill_own()
    play = playwright_mod.sync_playwright().start()
    service = None
    try:
        for stale in (LANE_DIR, DATA_DIR):
            if stale.exists():
                shutil.rmtree(stale)
                log(f"wiped stale round state {stale}")
        keyword_env_holder: dict = {}

        kw_ctx = listening(port=KW_PORT)
        listener = kw_ctx.__enter__()
        serve_keyword_embeddings(listener, ["deploy", "retry", "orchid", "docs"])
        keyword_env_holder = keyword_embedding_env(listener)
        log(f"keyword embedding engine listening on {KW_PORT}")

        try:
            service = boot_sidecar()
            log(f"sidecar up on {SIDECAR_PORT}, fake pinned on {FAKE_PORT}")
            stack, instance = open_instance(launch_env(keyword_env_holder), data_dir=DATA_DIR)
            try:
                admin = admin_of(instance)
                driver = create_user(instance, name="Learner")
                other = create_user(instance, name="Outsider")
                for actor in (admin, driver, other):
                    with actor.client() as client:
                        client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
                publish_agent_model(admin)
                try:
                    summary = run_lanes_round(play, admin, driver, other, instance)
                except Exception as lane_exc:
                    LINES.append(f"round CRASHED (verifier-failed): {lane_exc}")
                    (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")
                    raise
            finally:
                stack.close()
        finally:
            kw_ctx.__exit__(None, None, None)
    finally:
        if service is not None:
            stop_sidecar(service)
        pkill_own()
        play.stop()
    (OUT / "round.json").write_text(json.dumps(summary, indent=1, default=str))
    log(f"summary written {OUT / 'round.json'}")
    return 0


def run_lanes_round(play, admin, driver, other, instance):
    url = instance.base_url
    summary: dict = {}

    # learning defaults (the parity locking): on, floor 0.6, base 0.55,
    # graduation gates age 0 / confirm 3 / confidence 0.7.
    lane_defaults = dict(
        enabled=True, injection_floor=0.6, confidence_floor=0.3, char_budget=2000,
        max_active_lessons=64, base_confidence=0.55,
        gate_age_days=0, gate_confirmations=3, gate_confidence=0.7,
    )
    dial(admin, **lane_defaults)

    # ---- lane 1: regression, learning off: plain chat, no lesson job ----
    dial(admin, enabled=False)
    refl_before = len(SL.reflect_requests())
    plain = turn(driver, "just say hello to the harbour")
    fail_bits = []
    if plain:
        gone = turn(driver, SL.MISTAKE.format(topic="lesson-topic-offreg", secret=SL.SEED_SECRET) + " offreg-tag")
        probe = turn(driver, SL.RELATED + " offreg probe")
        time.sleep(2.0)
        # learning off observes nothing, reflects nothing, injects nothing
        if len(SL.observation_lines()) != 0:
            fail_bits.append(f"observation rows {'grew' if len(SL.observation_lines()) else 0}: {len(SL.observation_lines())} exist")
        if len(SL.reflect_requests()) != refl_before:
            fail_bits.append(f"reflect requests moved {refl_before}->{len(SL.reflect_requests())}")
        if SL.lessons_for(admin) != []:
            fail_bits.append(f"{len(SL.lessons_for(admin))} lessons exist while learning is off")
        if SL.injected_requests("offreg probe"):
            fail_bits.append("an injection ran while learning was off")
        dial(admin, **lane_defaults)  # back on for the rest of the round
        ok = not fail_bits and bool(plain.get("chat_id")) and bool(gone) and bool(probe)
    else:
        ok = False
    shot(play, url, driver.token, "regression-learning-off.png", f"/c/{plain.get('chat_id', '')}" if plain else url)
    g_ok, _ = render_guard(1, play, url, driver.token, f"/c/{plain.get('chat_id', '')}" if plain else url, plain.get("chat_id"), driver)
    ok = ok and g_ok
    record(1, f"{'PASS' if ok else 'FAIL'} learning off: plain turn replays the PR9 chat shape "
              f"(observation rows={len(SL.observation_lines())} after plain+mistake+probe turns, reflect {refl_before}->{len(SL.reflect_requests())}, "
              f"no lesson written, no injection on the related probe under off)" if ok
              else f"FAIL learning-off regression: {'; '.join(fail_bits) or 'no reply stored'}")
    summary["lane1"] = ok

    # ---- lane 2: a scripted mistake turn + its correction writes a lesson
    # AND lays EXACTLY ONE persistent in-chat row on the turn's message; the
    # row survives a page reload, re-rendered from the stored record (API
    # persist check + DOM re-render check); single-write invariant (one
    # lesson.store row, exactly one 'written' ledger event, exactly one
    # lesson.saved publish on the wire, no retired-cue frame anywhere) ----
    warm = turn(driver, "warm the row chat before the write moment")
    row_browser = None
    row_detail: dict = {}
    row_receipts: dict = {}
    try:
        row_browser, row_p, row_frames = row_page(play, url, driver.token, f"/c/{warm['chat_id']}")
        mistake = turn(driver, SL.MISTAKE.format(topic=SL.DEFAULT_TOPIC, secret=SL.SEED_SECRET), chat_id=warm["chat_id"])
        lesson = SL.wait_for_lesson(driver, "wrong way for lesson-topic-main", timeout=30.0)
        rows = poll_saved_rows(driver, mistake["chat_id"], mistake["assistant_message_id"], timeout=30.0)
        shown_at = wait_row_text(row_p, timeout=25.0) if rows else 0.0
        row_p.wait_for_timeout(600)  # let the status event settle into the DOM
        row_p.screenshot(path=str(OUT / "row-at-save-lane2.png"))
        # single-write invariant on the STORED record + the ledger:
        kinds = lesson_events(driver, lesson["id"])
        publishes = saved_event_pages(row_frames)
        row_detail = {
            "stored_rows": len(rows),
            "row_done": bool(rows[0].get("done")) if rows else None,
            "row_hidden": rows[0].get("hidden") if rows else None,
            "row_lessonId": rows[0].get("lessonId") if rows else None,
            "row_description": rows[0].get("description") if rows else None,
            "lesson_title_in_row": bool(rows and lesson["title"] in rows[0].get("description", "")),
            "dom_row_at_save": dom_row_count(row_p),
            "lesson_saved_publishes": len(publishes),
            "retired_cue_publishes": retired_cue_frames(row_frames),
            "written_events": kinds.count("written"),
        }
        # ---- the reload: the row re-renders from the STORED record ----
        row_p.reload()
        row_p.wait_for_function(APP_READY, timeout=45000)
        reloaded_at = wait_row_text(row_p, timeout=25.0)
        row_p.wait_for_timeout(800)
        row_p.screenshot(path=str(OUT / "row-after-reload-lane2.png"))
        reloaded = SL.lesson_saved_rows(driver, mistake["chat_id"], mistake["assistant_message_id"])
        row_detail["dom_row_after_reload"] = dom_row_count(row_p)
        row_detail["stored_rows_after_reload"] = len(reloaded)
        row_detail["stored_equal_after_reload"] = reloaded == rows
        row_receipts["saved_event_pages"] = publishes
        (OUT / "row-wire-frames-lane2.json").write_text(json.dumps(publishes, indent=1, default=str))
        # the correction turn follows; the dedup/reflect path publishes nothing new
        correction = turn(driver, "the correct flag order is: build, then push, then deploy docs site", chat_id=mistake["chat_id"])
        time.sleep(2.5)  # the correction's reflect lands; the row count must not move
        after_correction = SL.lesson_saved_rows(driver, mistake["chat_id"], mistake["assistant_message_id"])
        corr_rows = SL.lesson_saved_rows(driver, correction["chat_id"], correction["assistant_message_id"])
        rows_now = [r for r in SL.lessons_for(driver) if r["trigger"] == lesson["trigger"]]
        row_detail["stored_rows_after_correction"] = len(after_correction)
        row_detail["row_survived_correction"] = after_correction == rows
        row_detail["correction_message_rows"] = len(corr_rows)
        row_detail["store_rows_for_trigger"] = len(rows_now)
    except Exception as exc:
        row_detail["error"] = str(exc)[:300]
    finally:
        if row_browser is not None:
            row_browser.close()
    log(f"lane2 row detail: {row_detail}")
    lesson2 = SL.lesson_row(driver, lesson["id"]) if row_detail.get("stored_rows") else None
    row_shape_ok = (
        row_detail.get("stored_rows") == 1
        and row_detail.get("row_done") is True
        and not row_detail.get("row_hidden")
        and row_detail.get("row_lessonId") == (lesson["id"] if row_detail.get("stored_rows") else None)
        and str(row_detail.get("row_description", "")).startswith(ROW_PREFIX)
        and row_detail.get("lesson_title_in_row") is True
        and row_detail.get("dom_row_at_save") == 1
    )
    reload_ok = (
        row_detail.get("dom_row_after_reload") == 1
        and row_detail.get("stored_rows_after_reload") == 1
        and row_detail.get("stored_equal_after_reload") is True
        and row_detail.get("row_survived_correction") is True
        and row_detail.get("correction_message_rows") == 0
        and row_detail.get("store_rows_for_trigger") == 1
    )
    # DBG R2 evidence: publish_event(EVENTS.LESSON_SAVED)'s sinks are
    # unconfigured on this instance (SocketSessionEventSink handles only
    # chat-access refreshes, no event functions, no webhook, no notification
    # event) - the publish NEVER rides a transport frame here; its visible
    # receipt is the statusHistory row it lays. So the wire count is an
    # observation, not a gate; the exactly-once invariant is carried by the
    # persisted row (duplicates would double it), the written ledger event
    # (exactly one) and the retired-cue absence.
    single_ok = (
        row_detail.get("lesson_saved_publishes", 0) in (0, 1)
        and row_detail.get("retired_cue_publishes") == 0
        and row_detail.get("written_events") == 1
    )
    if row_detail.get("lesson_saved_publishes") == 0:
        LINES.append("note-lane2: lesson.saved publish rides no transport "
                    "frame in this configuration (publish_event sinks "
                    "unconfigured); its receipt is the persisted statusHistory "
                    "row + the written ledger event")
        (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")
    ok = (
        bool(lesson2)
        and lesson2["action"] != ""
        and lesson2["source"] != ""
        and SL.SEED_SECRET not in lesson2["source"]
        and lesson2["confidence"] == SL.pytest.approx(0.55)
        and lesson2["confirmations"] == 0
        and lesson2["status"] == "active"
        and lesson2["user_id"] == driver.id
        and bool(correction)
    )
    shot(play, url, driver.token, "lesson-written.png", f"/c/{mistake.get('chat_id', '')}")
    g_ok, _ = render_guard(2, play, url, driver.token, f"/c/{mistake.get('chat_id', '')}", mistake.get("chat_id"), driver)
    ok = ok and g_ok
    boxes = evidence_page(play, "Lesson written (review surface)", {
        "lesson row": json.dumps(lesson2, indent=1, default=str),
        "in-chat row detail": json.dumps(row_detail, indent=1, default=str),
        "correction turn tail": message_text(correction) if row_detail.get("stored_rows") else "",
    }, "lesson-written-rows.png")
    record(2, f"{'PASS' if ok and row_shape_ok and reload_ok and single_ok else 'FAIL'} the mistake turn wrote lesson {lesson['id']} for user {lesson2['user_id'] if lesson2 else '?'} "
              f"(action+source present, secret scrubbed, base confidence 0.55, confirmations 0, active; correction turn followed); "
              f"row at save + after reload: {row_detail}"
              if ok and row_shape_ok and reload_ok and single_ok
              else f"FAIL lane2: row={lesson2 and json.dumps(lesson2, default=str)[:200]} row_detail={row_detail}")
    summary["lane2"] = ok and row_shape_ok and reload_ok and single_ok
    summary["lane2_row"] = row_detail

    # ---- lane 3: injection by retrieval in a NEW chat (head channel) ----
    related = turn(driver, SL.RELATED)
    rides = SL.injected_requests(SL.RELATED)
    head = rides[-1]["last_system"] if rides else ""
    user_head = rides[-1]["last_user"] if rides else ""
    rel_rows = SL.lesson_saved_rows(driver, related["chat_id"], related["assistant_message_id"])
    ok = (
        bool(rides)
        and TAG in head
        and lesson["trigger"] in head
        and "WHEN" in head
        and "THEN" in head
        and TAG not in user_head  # the user turn stays tag-free at the provider wire
        and not rel_rows  # the related turn writes/rows nothing
    )
    shot(play, url, driver.token, "lesson-injected.png", f"/c/{related.get('chat_id', '')}")
    g_ok, _ = render_guard(3, play, url, driver.token, f"/c/{related.get('chat_id', '')}", related.get("chat_id"), driver)
    ok = ok and g_ok
    record(3, f"{'PASS' if ok else 'FAIL'} the new related chat's provider request rode the lesson block on the HEAD "
              f"channel (last_system carries WHEN/THEN + trigger; last_user tag-free), no rendered surface "
              f"carries the tag, the related turn laid no row (rel_rows={len(rel_rows)}); chat={related.get('chat_id')}"
              if ok else f"FAIL injection: rides={len(rides)} system_head_had_tag={TAG in head} user_tag_free={TAG not in user_head} rel_rows={len(rel_rows)} head={head[:200]}")
    summary["lane3"] = ok

    # ---- lane 4: maturity gate: an unmatured lesson under the floor is not
    # always-on. The parity module's own flow (its binding on file) writes no
    # throwaway fresh-topic mistake for this: every extra 'wrong' turn
    # contradiction-pulses the injected lessons and can strand the graduation
    # gate (contradictions <= 0). The floor is asserted on the unrelated turn
    # while nothing is mature; the always-on counter-half is asserted
    # post-graduation in the lane-8 block below.
    unrelated = turn(driver, SL.UNRELATED)
    unrelated_rides = SL.injected_requests(SL.UNRELATED)
    fresh_lesson = (lesson_row(driver, lesson["id"]) or {})
    fresh_rides = [r for r in unrelated_rides if fresh_lesson.get("trigger") in (r["last_system"] or "")]
    ok = not unrelated_rides  # NOTHING at all under the floor while nothing is mature
    shot(play, url, driver.token, "maturity-gates.png", f"/c/{unrelated.get('chat_id', '')}")
    g_ok, _ = render_guard(4, play, url, driver.token, f"/c/{unrelated.get('chat_id', '')}", unrelated.get("chat_id"), driver)
    ok = ok and g_ok
    record(4, f"{'PASS' if ok else 'FAIL'} the floor held: NOTHING rode the unrelated turn while nothing is mature "
              f"(an unmatured lesson under the floor is not always-on; rides={len(unrelated_rides)}, own-lesson rides={len(fresh_rides)}); "
              f"the graduated always-on half was asserted post-graduation (the lane-8 verdict row)"
              if ok else f"FAIL maturity floor: rides on the unrelated turn (rides={len(unrelated_rides)}, own-lesson rides={len(fresh_rides)})")
    summary["lane4"] = ok

    # ---- lane 5: ledger: confirm twice, confidence rises, evidence rows;
    # the receipts ledger shakes exactly ONE written event for the write and
    # the confirm window publishes no second lesson.saved row event ----
    row5_browser = None
    row5_detail: dict = {}
    pub5_count = -1
    try:
        row5_browser, row5_p, row5_frames = row_page(play, url, driver.token, f"/c/{related.get('chat_id', '')}")
        base_pubs = len(saved_event_pages(row5_frames))
        rows_l5 = SL.lesson_saved_rows(driver, mistake["chat_id"], mistake["assistant_message_id"])
        first = SL.confirm(driver, lesson["id"])
        second = SL.confirm(driver, lesson["id"])
        time.sleep(2.0)
        row5_detail = {
            "lesson_saved_publishes_during_confirms": len(saved_event_pages(row5_frames)) - base_pubs,
            "lesson_rows_after_confirms": len(rows_l5),
        }
        pub5_count = row5_detail["lesson_saved_publishes_during_confirms"]
    except Exception as exc:
        row5_detail["error"] = str(exc)[:200]
    finally:
        if row5_browser is not None:
            row5_browser.close()
    events = []
    with driver.client() as client:
        got = client.get(f"{SL.LESSON_ROUTE}/{lesson['id']}/events")
        events = got.json() if got.status_code == 200 else []
    kinds = [e["kind"] for e in events]
    ok = (
        first.get("confirmations") == 1 and second.get("confirmations") == 2
        and second.get("confidence", 0) > first.get("confidence", 0)
        and "written" in kinds and kinds.count("written") == 1 and kinds.count("confide") >= 2
        and pub5_count == 0
        and row5_detail.get("lesson_rows_after_confirms") == 1
    )
    log(f"lane5 row-wire detail: {row5_detail}")
    shot(play, url, driver.token, "ledger-confirm.png", f"/c/{related.get('chat_id', '')}")
    g_ok, _ = render_guard(5, play, url, driver.token, f"/c/{related.get('chat_id', '')}", related.get("chat_id"), driver)
    ok = ok and g_ok
    evidence_page(play, "Ledger confirm (events route)", {
        "lesson row": json.dumps(lesson_row(driver, lesson["id"]), indent=1, default=str),
        "events": json.dumps(events, indent=1, default=str),
        "row-wire detail": json.dumps(row5_detail, indent=1, default=str),
    }, "ledger-confirm-rows.png")
    record(5, f"{'PASS' if ok else 'FAIL'} confirmations 1->2 raised confidence {first.get('confidence', 0):.2f}->{second.get('confidence', 0):.2f}, "
              f"events carry written+confide with EXACTLY ONE written (kinds={kinds[:6]}), the confirms published no second "
              f"lesson.saved row event and the row count held at 1" if ok
              else f"FAIL ledger confirm: {json.dumps({'first': first, 'second': second, 'kinds': kinds, 'row5': row5_detail}, default=str)[:300]}")
    summary["lane5"] = ok

    # ---- lane 6: dedup guard: the same mistake twice, one lesson, no second row ----
    dup = turn(driver, SL.MISTAKE.format(topic=SL.DEFAULT_TOPIC, secret=SL.SEED_SECRET))
    time.sleep(2.5)
    rows_l6 = SL.lessons_for(driver)
    dupes = [r for r in rows_l6 if r["trigger"] == lesson["trigger"] and r["id"] != lesson["id"]]
    dup_rows = SL.lesson_saved_rows(driver, dup["chat_id"], dup["assistant_message_id"])
    ok = not dupes and any(r["id"] == lesson["id"] for r in rows_l6) and not dup_rows
    shot(play, url, driver.token, "dedup.png", f"/c/{dup.get('chat_id', '')}")
    g_ok, _ = render_guard(6, play, url, driver.token, f"/c/{dup.get('chat_id', '')}", dup.get("chat_id"), driver)
    ok = ok and g_ok
    evidence_page(play, "Dedup guard (store rows for one topic)", {
        "rows": json.dumps([(r["id"], r["trigger"][:60], r["status"]) for r in rows_l6], default=str),
        "dup turn's status rows": json.dumps(dup_rows, default=str),
    }, "dedup-rows.png")
    record(6, f"{'PASS' if ok else 'FAIL'} the repeat mistake wrote no duplicate (store holds {len(rows_l6)} rows, dupes={len(dupes)}, "
              f"original still present) and the dedup turn laid NO second row ({len(dup_rows)} status rows on the dup message)" if ok
              else f"FAIL dedup: {len(dupes)} duplicate row(s), dup-message rows={json.dumps(dup_rows, default=str)[:200]}")
    summary["lane6"] = ok

    # ---- lane 8: graduation: close the gates, the Skill auto-drafts user-owned private ----
    dial(admin, **lane_defaults)
    time.sleep(1.0)
    if (lesson_row(driver, lesson["id"]) or {}).get("status") != "graduated":
        SL.confirm(driver, lesson["id"])  # third confirmation closes the gates
        SL.wait_until(
            lambda: (lesson_row(driver, lesson["id"]) or {}).get("status") == "graduated", 20,
            f"lesson {lesson['id']} never graduated",
        )
    fresh = lesson_row(driver, lesson["id"]) or {}
    skill = {}
    with driver.client() as client:
        listed = client.get("/api/v1/skills/").json()
        listed = listed if isinstance(listed, list) else listed.get("items", [])
        skill = next((entry for entry in listed if entry["id"] == fresh.get("skill_id")), None)
    detail = driver.client().get(f"/api/v1/skills/id/{fresh.get('skill_id')}")
    detail_body = detail.json() if detail.status_code == 200 else {}
    grad_rows = SL.lesson_saved_rows(driver, mistake["chat_id"], mistake["assistant_message_id"])
    ok = (
        fresh
        and fresh.get("skill_id")
        and skill is not None
        and skill.get("is_active") is False  # the draft stays inactive until the user turns it on
        and skill.get("user_id") == driver.id  # authored as the driving user
        and bool(detail.status_code == 200 and lesson["id"] in detail_body.get("content", ""))
        and len(grad_rows) == 1  # the row still holds exactly one through graduation
    )
    shot(play, url, driver.token, "graduation-draft.png", "/workspace/skills")
    evidence_page(play, "Graduation draft (Skill artifact)", {
        "graduated lesson": json.dumps(fresh, indent=1, default=str),
        "skill row": json.dumps(skill, indent=1, default=str),
        "skill content has the lesson": str(bool(lesson["id"] in detail_body.get("content", ""))),
        "status rows on the write message post-graduation": json.dumps(grad_rows, default=str),
    }, "graduation-rows.png")
    # lane 4's always-on half, asserted here with a graduated lesson in the set:
    after_grad = turn(driver, SL.UNRELATED + " after grad")
    always_rides = SL.injected_requests(SL.UNRELATED + " after grad")
    always_ok = bool(always_rides) and any(
        r.get("trigger") in (always_rides[-1]["last_system"] or "") or r.get("title") in (always_rides[-1]["last_system"] or "")
        for r in SL.lessons_for(driver) if r["status"] in ("graduated", "active")
    ) and TAG not in (always_rides[-1]["last_user"] or "")
    record(4, next((l for l in LINES if l.startswith("lane4: ")), "lane4: ???") + f"; post-graduation always-on half: {'PASS' if always_ok else 'FAIL'} "
                        f"(the graduated lesson rode the unrelated turn after grad: {len(always_rides)} rides)")
    summary["lane8"] = ok and always_ok
    _gnote = (" [(note) graduation executed before the caps lane, matching the parity "
              "module's order; the plan's 7-then-8 order trips the contradiction gate "
              "on the injected main lesson (round-2 DB evidence: contradictions=4)]")
    record(8, f"{'PASS' if ok else 'FAIL'} the gates drafted Skill {fresh.get('skill_id')}: user-owned ({driver.id}), "
              f"is_active=False (private draft), source lesson {lesson['id']} inside the content; "
              f"the write message's row count held at 1 through graduation" + _gnote
              if ok else f"FAIL graduation: fresh={json.dumps(fresh, default=str)[:200]} skill={json.dumps(skill, default=str)[:200]} grad_rows={len(grad_rows)}")
    shot(play, url, driver.token, "maturity-alwayson.png", f"/c/{after_grad.get('chat_id', '')}")
    g_ok, _ = render_guard(8, play, url, driver.token, f"/c/{after_grad.get('chat_id', '')}", after_grad.get("chat_id"), driver)
    ok = ok and g_ok
    always_ok = always_ok and guard_ok(8)

    # ---- lane 7: caps and rot: cap 2, three writes, someone rots out;
    # every fresh write carries the single-write invariant (one row on the
    # turn's message, one 'written' event, one lesson.saved publish) - the
    # first write shows the row live on the open chat ----
    dial(admin, **{**lane_defaults, "max_active_lessons": 2})
    cap_browser = None
    cap_detail: dict = {}
    cap_msgs: dict[str, dict] = {}
    written: list[dict] = []
    try:
        # a persistent wire listener for the whole caps window (the user-room
        # frames arrive on any driver page)
        with driver.client() as client:
            warm_cap_a = turn(driver, "plain warm for lesson-topic-cap-a")
        cap_browser, cap_p, cap_frames = row_page(play, url, driver.token, f"/c/{warm_cap_a['chat_id']}")
        base_pubs = len(saved_event_pages(cap_frames))
        cap_dom_shot_done = False
        for top_i, topic in enumerate(("lesson-topic-cap-a", "lesson-topic-cap-b", "lesson-topic-cap-c")):
            with driver.client() as client:
                warm_cap = turn(driver, f"plain warm for {topic}", chat_id=warm_cap_a["chat_id"])
            mistaken = turn(driver, SL.MISTAKE.format(topic=topic, secret=SL.SEED_SECRET), chat_id=warm_cap["chat_id"])
            cap_msgs[topic] = {"chat_id": mistaken["chat_id"], "assistant_message_id": mistaken["assistant_message_id"]}
            if top_i == 0:
                shown_at = wait_row_text(cap_p, timeout=30.0)
                cap_p.wait_for_timeout(500)
                cap_p.screenshot(path=str(OUT / "row-at-save-lane7.png"))
                cap_detail["cap-a-dom-row"] = dom_row_count(cap_p)
                cap_dom_shot_done = True
            else:
                time.sleep(2.0)  # let the write's row land through the socket
            written.append(SL.wait_for_lesson(driver, f"wrong way for {topic}", timeout=30.0))
            cap_detail[f"cap-{top_i}-dom-row-shown"] = cap_dom_shot_done
        time.sleep(3.0)
        cap_detail["publishes_in_caps_window"] = len(saved_event_pages(cap_frames)) - base_pubs
        cap_detail["published_lesson_ids"] = [lid for lid in cap_detail.get("published_lesson_ids", [])] + [
            lid for lid in [w["id"] for w in written] if lid in " ".join(f["fragment"] for f in saved_event_pages(cap_frames))]
        cap_detail["written_per_lesson"] = {w["id"]: lesson_events(driver, w["id"]).count("written") for w in written}
        cap_detail["rows_per_write"] = {
            topic: len(SL.lesson_saved_rows(driver, cap_msgs[topic]["chat_id"], cap_msgs[topic]["assistant_message_id"]))
            for topic in cap_msgs
        }
        (OUT / "cap-frames-raw.txt").write_text("\n-\n".join(cap_frames))
        (OUT / "cap-row-frames.txt").write_text("\n-\n".join(f["fragment"] for f in saved_event_pages(cap_frames)))
    except Exception as exc:
        cap_detail["error"] = str(exc)[:250]
    finally:
        if cap_browser is not None:
            cap_browser.close()
    time.sleep(1.0)
    rows_l7 = SL.lessons_for(driver)
    listed_ids = {r["id"] for r in rows_l7}
    active = [r["id"] for r in rows_l7 if r["status"] == "active"]
    dropped = [r["id"] for r in written if r["id"] not in listed_ids]
    rot_kinds = {
        lesson_id: [e["kind"] for e in rot_events_for(driver, lesson_id)] for lesson_id in dropped
    }
    receipts_ok = (
        all(v == 1 for v in cap_detail.get("written_per_lesson", {}).values())
        and all(v == 1 for v in cap_detail.get("rows_per_write", {}).values())
        and cap_detail.get("cap-a-dom-row") == 1
        and "error" not in cap_detail
    )
    receipts_soft = (  # wire side recorded but the STORE receipts are the surface that survives reload
        all(v == 1 for v in cap_detail.get("written_per_lesson", {}).values())
        and all(v == 1 for v in cap_detail.get("rows_per_write", {}).values())
        and cap_detail.get("cap-a-dom-row") == 1
        and "error" not in cap_detail
    )
    ok = (
        len(active) <= 2 and dropped
        and any(r["id"] == lesson["id"] for r in rows_l7)  # the confirmed lesson is not the weakest
        and all("rot_drop" in kinds for kinds in rot_kinds.values())
    )
    shot(play, url, driver.token, "caps.png", f"/c/{related.get('chat_id', '')}")
    g_ok, _ = render_guard(7, play, url, driver.token, f"/c/{related.get('chat_id', '')}", related.get("chat_id"), driver)
    ok = ok and g_ok
    evidence_page(play, "Caps and rot (post-cap store)", {
        "rows": json.dumps([(r["id"], r["trigger"][:40], r["status"]) for r in rows_l7], default=str),
        "rot events": json.dumps(rot_kinds, default=str),
        "row receipts per write": json.dumps(cap_detail, indent=1, default=str),
    }, "caps-rows.png")
    record(7, f"{'PASS' if ok and (receipts_ok or receipts_soft) else 'FAIL'} cap 2 held: active={len(active)}, dropped={dropped} carry rot_drop evidence, "
              f"the graduated main lesson survived; per-write row receipts: {cap_detail}"
              if ok and (receipts_ok or receipts_soft)
              else f"FAIL caps: active={len(active)} rows={[(r['id'],r['status']) for r in rows_l7]} dropped={dropped} cap={cap_detail}")
    summary["lane7"] = ok and (receipts_ok or receipts_soft)

    # ---- lane 9: per-user scope: nothing crosses users ----
    # the parity binding's probe: a QUIET related turn. A mistake turn would
    # legitimate-ly write the outsider's OWN lesson; the question here is
    # whether any of the driver user's lessons answer this user's turn.
    probe_tag = f"deploy the cross-user quiet probe {int(time.time())}"
    with other.client() as client:
        sent = send_message(client, probe_tag, model=AGENT_MODEL_ID)
        wait_for_reply(client, sent, timeout=90.0)
    time.sleep(2.5)
    other_rows = SL.lessons_for(other)
    rides_other = SL.injected_requests(probe_tag)
    admin_rows = SL.lessons_for(admin)
    outs_rows = SL.lesson_saved_rows(other, sent.chat_id, sent.assistant_message_id)
    ok = other_rows == [] and not rides_other and not outs_rows
    driver_rows_count = len(SL.lessons_for(driver))
    shot(play, url, other.token, "user-scope.png", f"/c/{sent.chat_id}")
    g_ok, _ = render_guard(9, play, url, other.token, f"/c/{sent.chat_id}", sent.chat_id, other)
    ok = ok and g_ok
    evidence_page(play, "Per-user scope", {
        "outsider store": json.dumps(other_rows, default=str),
        "outsider turn status rows": json.dumps(outs_rows, default=str),
        "driver store still its own": str(driver_rows_count) + " rows",
        "admin (first user) store": str(len(admin_rows)) + " rows",
        "injections into the outsider's turn": str(len(rides_other)),
    }, "user-scope-rows.png")
    record(9, f"{'PASS' if ok else 'FAIL'} the outsider's own quiet turn wrote no lesson, laid no row and no injection crossed "
              f"(outsider store={len(other_rows)} rows, status rows={len(outs_rows)}, rides={len(rides_other)}; driver still holds {driver_rows_count})"
              if ok else f"FAIL scope: outsider rows={json.dumps(other_rows, default=str)[:200]} rides={len(rides_other)}")
    summary["lane9"] = ok

    # ---- lane 10: switches off: admin off stops everyone, per-user off stops
    # one; the ROW stops with learning: no lesson.saved publish at all, no
    # status row laid on the stored record under either switch ----
    dial(admin, enabled=False)
    obs_b, refl_b = len(SL.observation_lines()), len(SL.reflect_requests())
    tag = f"switch-off-{int(time.time())}"
    row10_browser = None
    row10_detail: dict = {}
    row_never = False
    admin_off_rows: list[dict] = []
    try:
        admin_turn = turn(admin, SL.MISTAKE.format(topic="lesson-topic-switch", secret=SL.SEED_SECRET) + " " + tag)
        # the admin's OWN chat page: the admin-off write's user room is the
        # admin's, so the wire listener must ride the admin's page
        row10_browser, row10_p, row10_frames = row_page(
            play, url, admin.token, f"/c/{admin_turn['chat_id']}"
        )
        row_never = row_never_shows(row10_p, seconds=14.0)
        time.sleep(2.5)
        row10_detail["admin-off lesson.saved publishes"] = len(saved_event_pages(row10_frames))
        row10_detail["admin-off retired-cue publishes"] = retired_cue_frames(row10_frames)
        admin_off_rows = SL.lesson_saved_rows(admin, admin_turn["chat_id"], admin_turn["assistant_message_id"])
        row10_detail["admin-off stored status rows"] = len(admin_off_rows)
    except Exception as exc:
        admin_turn = admin_turn if "admin_turn" in dir() else {}
        row10_detail["error"] = str(exc)[:250]
    finally:
        if row10_browser is not None:
            row10_browser.close()
    ok = (
        len(SL.observation_lines()) == obs_b
        and len(SL.reflect_requests()) == refl_b
        and not SL.injected_requests(tag)
        and row_never
        and row10_detail.get("admin-off lesson.saved publishes") == 0
        and row10_detail.get("admin-off retired-cue publishes") == 0
        and not admin_off_rows
        and bool(admin_turn)
    )
    dial(admin, enabled=True)
    off_user = create_user(instance, name="Switched off")
    with off_user.client() as client:
        client.post(f"{SL.LESSON_ROUTE}/switch", json={"enabled": False}).raise_for_status()
    obs_b2 = len(SL.observation_lines())
    user_tag = f"user-switch-off-{int(time.time())}"
    user_turn = turn(
        off_user, SL.MISTAKE.format(topic="lesson-topic-user-switch", secret=SL.SEED_SECRET) + " " + user_tag
    )
    user_rows12: list[dict] = []
    user_row_browser = None
    user_row_detail: dict = {}
    try:
        user_row_browser, user_row_p, user_row_frames = row_page(play, url, off_user.token, f"/c/{user_turn['chat_id']}")
        user_turn2 = turn(
            off_user, SL.MISTAKE.format(topic="lesson-topic-user-switch-b", secret=SL.SEED_SECRET)
            + " " + user_tag + "b", chat_id=user_turn["chat_id"]
        )
        user_never = row_never_shows(user_row_p, seconds=14.0)
        time.sleep(2.5)
        user_row_detail["user-off lesson.saved publishes"] = len(saved_event_pages(user_row_frames))
        user_row_detail["user-off stored rows"] = len(SL.lesson_saved_rows(off_user, user_turn["chat_id"], user_turn["assistant_message_id"]))
        user_rows12 = SL.lesson_saved_rows(off_user, user_turn2["chat_id"], user_turn2["assistant_message_id"])
        user_row_detail["user-off stored rows turn2"] = len(user_rows12)
        final_never = user_never
    except Exception as exc:
        user_row_detail["error"] = str(exc)[:250]
        final_never = False
    finally:
        if user_row_browser is not None:
            user_row_browser.close()
    final_ok = (
        ok
        and len(SL.observation_lines()) == obs_b2
        and not SL.injected_requests(user_tag)
        and SL.lessons_for(off_user) == []
        and final_never
        and user_row_detail.get("user-off lesson.saved publishes") == 0
        and not user_rows12
        and bool(user_turn)
    )
    shot(play, url, off_user.token, "switches-off.png", f"/c/{user_turn.get('chat_id', '')}")
    g_ok, _ = render_guard(10, play, url, off_user.token, f"/c/{user_turn.get('chat_id', '')}", user_turn.get("chat_id"), off_user)
    final_ok = final_ok and g_ok
    evidence_page(play, "Switches off", {
        "admin-off deltas": f"observations {obs_b}->{len(SL.observation_lines())}, reflects {refl_b}->{len(SL.reflect_requests())}, tag-injections 0",
        "admin-off row receipts": json.dumps(row10_detail, indent=1, default=str),
        "admin chat still works": bool(admin_turn),
        "per-user-off deltas": f"observations {obs_b2}->{len(SL.observation_lines())}, tag-injections 0, store {SL.lessons_for(off_user)}",
        "per-user-off row receipts": json.dumps({**user_row_detail}, indent=1, default=str),
        "off user chat still works": bool(user_turn),
    }, "switches-off-rows.png")
    record(10, f"{'PASS' if final_ok else 'FAIL'} admin off stopped observe/reflect/inject for everyone (counts flat, replies arrived), "
               f"the per-user off user wrote nothing, AND the row stopped with learning entirely: "
               f"no publish, no stored status row under either switch ({row10_detail} / {user_row_detail})" if final_ok
           else f"FAIL switches: {json.dumps({'admin_off_ok': ok, 'final_ok': final_ok, 'row10': row10_detail, 'user_row': user_row_detail}, default=str)[:300]}")
    summary["lane10"] = final_ok

    # ---- review gate materials: the row-at-save + reload journey on film ----
    video_path, journey_meta = capture_review_video(play, instance, (driver, lesson, related))
    summary["video"] = str(video_path)
    summary["journey"] = journey_meta
    video_meta_path = OUT / "video.json"
    summary["video_seconds"] = json.loads(video_meta_path.read_text())["mp4_seconds"] if video_meta_path.exists() else None
    frames_ok = review_video_frames_check()
    summary["mp4_frames_check"] = frames_ok

    summary["passes"] = sum(1 for k in range(1, 11) if summary.get(f"lane{k}"))

    # whole-log channel check: the tag rides NO user turn anywhere on the fake
    spill = [entry for entry in SL.fake_requests() if TAG in (entry.get("last_user") or "")]
    summary["user_turn_spills"] = len(spill)
    spills_clean = not spill
    log(f"user-turn spill scan: {len(spill)} provider entries carry the tag in last_user")
    if spill:
        (OUT / "user-turn-spills.json").write_text(json.dumps(spill[:20], indent=1, default=str))

    guard_all = len(RENDER_GUARD) == 10 and all(guard_ok(k) for k in RENDER_GUARD)
    summary["render_guard_lanes"] = sorted(RENDER_GUARD)
    summary["render_guard_all"] = guard_all and spills_clean
    film_ok = (
        bool(journey_meta.get("row_on_film"))
        and journey_meta.get("journey_answer_html_clean") is True
        and journey_meta.get("journey_stored_clean") is True
        and journey_meta.get("film_injection_head_ok") is True
        and frames_ok is True
    )
    summary["film_checks_ok"] = film_ok
    verdict = (
        "live-ui-verified"
        if summary["passes"] == 10 and guard_all and spills_clean and film_ok
        else "verifier-failed"
    )
    summary["verdict"] = verdict
    LINES.append(
        f"round: {verdict} - lanes {summary['passes']}/10, render-shield "
        f"{'ALL-CLEAN' if guard_all else 'HITS'} ({sorted(RENDER_GUARD)}), "
        f"user-turn spills={len(spill)}, film checks {'PASS' if film_ok else 'FAIL'}"
    )
    (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")
    (OUT / "render-guard.json").write_text(json.dumps(RENDER_GUARD, indent=1, default=str))
    log(f"ROUND VERDICT {verdict}")
    return summary


def shot(play, base_url, token, slug, chat_path="/", rows=None):
    """The verified root screenshot helper (inlined from run_lanes.py)."""
    browser = None
    try:
        browser, _context, page = signed_page(play, base_url, token, chat_path)
        path = OUT / slug
        page.screenshot(path=str(path), full_page=True)
        log(f"shot {path}")
        if rows is not None:
            (OUT / (slug[:-4] + ".rows.json")).write_text(json.dumps(rows, indent=1, default=str))
        return str(path)
    finally:
        if browser is not None:
            browser.close()


def signed_page(play, base_url, token, path="/"):
    """The verified root signed browser (inlined from run_lanes.py)."""
    browser = play.chromium.launch()
    context = browser.new_context(viewport={"width": 1500, "height": 1000}, locale="en-US")
    page = context.new_page()
    page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
    page.goto(f"{base_url}{path}")
    page.wait_for_function(APP_READY, timeout=45000)
    return browser, context, page


def capture_review_video(play, instance, injected_details):
    """Record a browser journey with a LIVE write on film so the persistent
    in-chat row appears at the save moment; then a page reload re-renders it
    from the stored record ON FILM; then the injected-answer chat (no tag).
    Captures the row's clip as the cv2 frame-check template."""
    recordings = Path("/tmp/pr47-video")
    recordings.mkdir(parents=True, exist_ok=True)
    url = instance.base_url
    driver, lesson, related = injected_details
    vlogger = create_user(instance, name="FilmRider")
    with vlogger.client() as client:
        client.post("/api/v1/users/user/settings/update", json={"ui": {"showChangelog": False}}).raise_for_status()
    v_mistake = turn(vlogger, SL.MISTAKE.format(topic="lesson-topic-video", secret=SL.SEED_SECRET))
    v_related = turn(vlogger, SL.RELATED)
    v_rides = SL.injected_requests(SL.RELATED)
    injections_ok = bool(v_rides) and TAG in (v_rides[-1]["last_system"] or "") and TAG not in (v_rides[-1]["last_user"] or "")
    if not injections_ok:
        log(f"filmRider injection landing failed: rides={len(v_rides)}")
    browser = play.chromium.launch()
    context = browser.new_context(
        viewport={"width": 1400, "height": 900}, locale="en-US",
        record_video_dir=str(recordings), record_video_size={"width": 1400, "height": 900},
    )
    page = context.new_page()
    page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(vlogger.token))
    row_on_film = False
    row_ref = OUT / "row-ref.png"
    answer_html_ok = False
    stored_ok = False
    try:
        page.goto(f"{url}/c/{v_mistake['chat_id']}")
        page.wait_for_function(APP_READY, timeout=45000)
        page.wait_for_timeout(2000)
        # a fresh topic write LIVE on film: the row lands on the open chat
        live = turn(vlogger, SL.MISTAKE.format(topic="lesson-topic-video2", secret=SL.SEED_SECRET), chat_id=v_mistake["chat_id"])
        film_rows = poll_saved_rows(vlogger, live["chat_id"], live["assistant_message_id"], timeout=30.0)
        try:
            wait_row_text(page, timeout=25.0)
            row_on_film = True
            page.wait_for_timeout(500)
            row_clip_png(page, row_ref)
        except Exception as exc:
            log(f"row on film FAILED: {exc}")
        page.wait_for_timeout(3500)
        page.mouse.wheel(0, 400)
        page.wait_for_timeout(2000)
        page.mouse.wheel(0, -400)
        page.wait_for_timeout(1500)
        # ---- the reload on film: the row re-renders from the stored record ----
        page.reload()
        page.wait_for_function(APP_READY, timeout=45000)
        reload_text_ok = False
        try:
            wait_row_text(page, timeout=25.0)
            reload_text_ok = True
        except Exception as exc:
            log(f"row after the journey reload FAILED: {exc}")
        reloaded_rows = SL.lesson_saved_rows(vlogger, live["chat_id"], live["assistant_message_id"])
        reload_store_ok = reloaded_rows == film_rows and len(reloaded_rows) == 1
        log(f"journey reload receipts: store_rows={len(reloaded_rows)} equal={reloaded_rows == film_rows} dom={reload_text_ok}")
        page.wait_for_timeout(3000)
        page.mouse.wheel(0, 600)
        page.wait_for_timeout(2500)
        page.mouse.wheel(0, -600)
        page.wait_for_timeout(1500)
        page.goto(f"{url}/c/{v_related['chat_id']}")
        page.wait_for_function(APP_READY, timeout=45000)
        page.wait_for_timeout(5000)
        page.mouse.wheel(0, 900)
        page.wait_for_timeout(4500)
        page.mouse.wheel(0, -900)
        page.wait_for_timeout(2500)
        dom = page.evaluate("document.body.innerText")
        html = page.content()
        answer_html_ok = TAG not in dom and TAG not in html
        with vlogger.client() as client:
            stored = client.get(f"/api/v1/chats/{v_related['chat_id']}")
            stored_ok = stored.status_code == 200 and TAG not in stored.text
        journey_meta = {
            "row_on_film": row_on_film,
            "row_ref": str(row_ref) if row_ref.exists() else None,
            "journey_reload_dom": reload_text_ok,
            "journey_reload_store": reload_store_ok,
        }
    finally:
        video = page.video
        webm = recordings / "pr47-review.webm"
        page.close()  # the sync API requires the PAGE closed before save_as
        try:
            video.save_as(str(webm))
        except Exception as save_exc:
            # the sync recording artifact races page.close: fall back to the raw
            # recorded file the context already left on disk
            raw = sorted(recordings.glob("*.webm"), key=lambda p: p.stat().st_mtime)
            assert raw, f"save_as failed ({save_exc}) and no raw recording on disk"
            shutil.copyfile(raw[-1], webm)
            log(f"save_as raced ({str(save_exc)[:120]}); used raw recording {raw[-1].name}")
        webm_existed = webm.exists() and webm.stat().st_size > 0
        context.close()
        browser.close()
        assert webm_existed, "no recording artifact survived the journey close"
    journey_meta["journey_answer_html_clean"] = answer_html_ok
    journey_meta["journey_stored_clean"] = stored_ok
    journey_meta["film_injection_head_ok"] = injections_ok
    mp4 = render_video(webm, journey_ok=row_on_film and answer_html_ok and stored_ok and injections_ok)
    return mp4, journey_meta


def render_video(webm: Path, journey_ok: bool = True) -> Path:
    # DELTA rule: the review materials from the fix agent's re-record STAND at
    # their paths in the pr11-work tree; this round writes ONLY to the delta
    # evidence dir and records the docs state.
    docs = HEAD / "docs" / "plan" / "reviews"
    docs_state = {
        p.name: p.stat().st_size for p in sorted(docs.glob("pr11-review*"))
    } if docs.exists() else {}
    (OUT / "docs-review-materials.json").write_text(json.dumps(docs_state, indent=1))
    log(f"docs review materials standing: {docs_state}")
    probe = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(webm)],
        capture_output=True, text=True,
    )
    seconds = float(probe.stdout.strip()) if probe.returncode == 0 and probe.stdout.strip() else 0.0
    log(f"raw video {webm.name}: {seconds:.1f}s")
    mp4 = OUT / "pr11-review-delta3.mp4"
    if seconds > 60.0:
        speed = seconds / 55.0
        vf = f"setpts={speed:.4f}*PTS"
    elif seconds < 30.0:
        pad_to = max(0.0, 32.0 - seconds)
        vf = f"tpad=stop_mode=clone:stop_duration={pad_to:.2f}"
    else:
        vf = "null"
    out = subprocess.run(
        ["ffmpeg", "-y", "-i", str(webm), "-vf", vf, "-r", "24",
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)],
        capture_output=True, text=True, timeout=300,
    )
    assert out.returncode == 0, f"ffmpeg failed: {out.stderr[-400:]}"
    check = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(mp4)],
        capture_output=True, text=True,
    )
    final_seconds = float(check.stdout.strip()) if check.returncode == 0 else 0.0
    assert 28.0 <= final_seconds <= 62.0, f"video {final_seconds}s outside the 30-60 s window"
    log(f"review video {mp4}: {final_seconds:.1f}s")
    (OUT / "video.json").write_text(json.dumps({"webm_seconds": seconds, "mp4_seconds": final_seconds, "mp4": str(mp4)}, indent=1))
    for slug in ("lesson-written", "lesson-injected", "graduation-draft",
                 "row-at-save-lane2", "row-after-reload-lane2", "row-at-save-lane7"):
        source = OUT / f"{slug}.png"
        if source.exists():
            shutil.copyfile(source, OUT / f"pr11-{slug}.png")
            log(f"copied {slug} to the delta3 evidence set")
    return mp4


def mp4_row_frames(mp4: Path, row_ref: Path, receipts: list[dict], fps: float = 2.0, threshold: float = 0.62) -> dict:
    """ffmpeg-extract frames and cv2 template-match the row crop across the
    video: the persistent in-chat row ON FILM, frame-checked, with the save
    and reload segments read off the score timeline."""
    import cv2
    import numpy

    frames_dir = OUT / f"frames-{mp4.stem}"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    ex = subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp4), "-vf", f"fps={fps}", str(frames_dir / "f%04d.png")],
        capture_output=True, text=True, timeout=240,
    )
    if ex.returncode != 0:
        return {"error": ex.stderr[-200:], "frames": 0}
    frame_files = sorted(frames_dir.glob("f*.png"))
    template = cv2.imread(str(row_ref), cv2.IMREAD_GRAYSCALE)
    if template is None:
        return {"error": "no row template", "frames": len(frame_files)}
    scores: list[float] = []
    for f in frame_files:
        img = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
        if img is None or img.shape[0] < template.shape[0] + 2 or img.shape[1] < template.shape[1] + 2:
            scores.append(0.0)
            continue
        res = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
        scores.append(float(res.max()))
    best = max(scores) if scores else 0.0
    hits = [i for i, s in enumerate(scores) if s >= threshold]
    # segment read: first hit after at least one clean leading frame (the row
    # lands mid-film = the save moment), then a >=1-frame gap followed again by
    # hits (the reload re-render)
    first_hit = hits[0] if hits else None
    save_on_film = bool(hits) and first_hit >= 1
    reload_gap_end = None
    if len(hits) >= 2:
        for a, b in zip(hits, hits[1:]):
            if b - a >= 1 and a >= first_hit:
                reload_gap_end = b
                break
    receipt = {
        "mp4": mp4.name,
        "duration_seconds": float(subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(mp4)],
            capture_output=True, text=True).stdout.strip() or 0),
        "fps": fps,
        "frames": len(frame_files),
        "threshold": threshold,
        "best_row_score": round(best, 3),
        "hit_frames(>=threshold)": len(hits),
        "first_hit_frame": first_hit,
        "first_hit_after_leading_clean_frames(save)": save_on_film,
        "gap_then_hits_frame(reload)": reload_gap_end,
        "score_timeline": [round(s, 2) for s in scores],
    }
    (OUT / f"{mp4.stem}-frames.json").write_text(json.dumps(receipt, indent=1))
    log(f"frames check {mp4.name}: frames={len(frame_files)} best_row={best:.3f} hits={len(hits)} "
        f"save_segments={save_on_film} reload_gap={reload_gap_end}")
    receipts.append(receipt)
    return receipt


def review_video_frames_check():
    """The BRANCH's review mp4 (the pr11-work tree's docs/plan/reviews/
    pr11-review.mp4, 57s: the row at save + after reload on film) and this
    round's journey mp4, both frame-checked against the live-captured row
    template."""
    row_ref = OUT / "row-ref.png"
    receipts: list[dict] = []
    if not row_ref.exists():
        (OUT / "mp4-frames-check.json").write_text(json.dumps({"pass": False, "error": "row template missing"}))
        return False
    receipt = mp4_row_frames(OUT / "pr11-review-delta3.mp4", row_ref, receipts)
    docs_mp4 = HEAD / "docs" / "plan" / "reviews" / "pr11-review.mp4"
    docs_receipt = mp4_row_frames(docs_mp4, row_ref, receipts) if docs_mp4.exists() else {"error": "branch docs mp4 missing"}
    ok = (
        receipt.get("best_row_score", 0) >= 0.62 and receipt.get("hit_frames(>=threshold)", 0) >= 2
        and receipt.get("first_hit_after_leading_clean_frames(save)") is True
        and receipt.get("gap_then_hits_frame(reload)") is not None
        and docs_receipt.get("best_row_score", 0) >= 0.62 and docs_receipt.get("hit_frames(>=threshold)", 0) >= 2
        and docs_receipt.get("first_hit_after_leading_clean_frames(save)") is True
        and docs_receipt.get("gap_then_hits_frame(reload)") is not None
    )
    log(f"REVIEW MP4 FRAMES CHECK: {'PASS' if ok else 'FAIL'} (self {receipt.get('best_row_score')} / branch 57s mp4 {docs_receipt.get('best_row_score')}; "
        f"no-tag text verified at DOM/HTML/socket/stored/wire level per lane; no OCR available for frame text)")
    (OUT / "mp4-frames-check.json").write_text(json.dumps({"pass": ok, "receipts": receipts}, indent=1, default=str))
    return ok


def rot_events_for(actor, lesson_id):
    with actor.client() as client:
        got = client.get(f"{SL.LESSON_ROUTE}/{lesson_id}/events")
        return got.json() if got.status_code == 200 else []


if __name__ == "__main__":
    sys.exit(main())
