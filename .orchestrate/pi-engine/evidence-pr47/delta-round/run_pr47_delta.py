"""ROOT-VERIFY PR11 (PR 47) DELTA round: all ten learning lanes at the FIXED
current head ad25a8bc817814b1ac72d6eeb6d5b32ce14d5132 (feat/agent-self-learning
after the fix agent's user-turn -> head-channel move), kit agent-self-learning-parity
a716e19..boot exactly like the verified round-5 recipe, PLUS the channel-delta
asserts: lesson_hints rides the provider HEAD channel (last_system), the user
turn stays tag-free, and NO rendered surface (bubble DOM, socket frames, stored
chat JSON) carries the tag on ANY lane.

One serial claim (PR_ID=ROOT-PR47-DELTA): fresh data dirs, sidecar dist watched
on port 5011, scripted fake pinned to 15011, keyword embedding engine on 15021
(aux). Perf is CARRIED per the brief (fix agent re-ran standalone on the ledger:
off 325.2 / on 325.5 = +0.3 ms vs the 80 ms rule; unchanged surface).
Screenshots: /tmp/swarm-pr47/delta/<slug>.png. docs/plan/reviews/ review
materials stand at their paths (NOT rewritten); the review journey mp4 lands in
delta evidence instead.

Run through the serial wrapper in ONE claim:
  PR_ID=ROOT-PR47-DELTA bash .orchestrate/pi-engine/locks/serial-run.sh \
    /tmp/open-webui-tests/.venv/bin/python /var/tmp/root-verify/pr11/run_pr47_delta.py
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
sys.path.insert(0, "/var/tmp/root-verify/pr8")
os.environ["TMPDIR"] = "/var/tmp"

OUT = Path("/tmp/swarm-pr47/delta")
OUT.mkdir(parents=True, exist_ok=True)

HEAD = Path("/var/tmp/pr11-work")
KIT = Path("/var/tmp/pr11-tests")
TRUE_HEAD = "ad25a8bc817814b1ac72d6eeb6d5b32ce14d5132"
KIT_HEAD = "a716e19dba86c11e017b75a7e5fc03ca73441d7c"
TAG = "lesson_hints"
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
        **keyword_env,
    }


def open_instance(env, data_dir=None):
    os.environ["OPEN_WEBUI_CHECKOUT"] = str(HEAD)
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = str(HEAD / "backend")
    os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"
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


def message_text(message: dict) -> str:
    text = "".join(
        part.get("text", "")
        for item in (message.get("output") or [])
        if item.get("type") == "message"
        for part in item.get("content", [])
    )
    return text or str((message or {}).get("content"))[:400]


def turn(actor, content: str, chat_id: str | None = None):
    client = actor.client()
    sent = send_message(client, content, model=AGENT_MODEL_ID, chat_id=chat_id)
    stored = wait_for_reply(client, sent, timeout=90.0) or {}
    stored.setdefault("chat_id", sent.chat_id)
    return stored


def dial(actor, **settings):
    with actor.client() as client:
        posted = client.post(SL.CONFIG_ROUTE, json=settings)
        assert posted.status_code == 200, posted.text
        return posted.json()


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
    msg = f"shield{lane}: {verdict} (bubble+frames+stored chat tag-free): {shape}"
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
                summary = run_lanes_round(play, admin, driver, other, instance)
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

    # ---- lane 2: a scripted mistake turn + its correction writes a lesson ----
    mistake = turn(driver, SL.MISTAKE.format(topic=SL.DEFAULT_TOPIC, secret=SL.SEED_SECRET))
    lesson = SL.wait_for_lesson(driver, "wrong way for lesson-topic-main", timeout=30.0)
    correction = turn(driver, "the correct flag order is: build, then push, then deploy docs site", chat_id=mistake.get("chat_id"))
    lesson2 = SL.lesson_row(driver, lesson["id"])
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
        "correction turn tail": message_text(correction)[:240],
    }, "lesson-written-rows.png")
    record(2, f"{'PASS' if ok else 'FAIL'} the mistake turn wrote lesson {lesson['id']} for user {lesson2['user_id'] if lesson2 else '?'} "
              f"(action+source present, secret scrubbed, base confidence 0.55, confirmations 0, active; correction turn followed)"
              if ok else f"FAIL lesson write: {json.dumps(lesson2, default=str)[:300]}")
    summary["lane2"] = ok

    # ---- lane 3: injection by retrieval in a NEW chat ----
    related = turn(driver, SL.RELATED)
    rides = SL.injected_requests(SL.RELATED)
    head = rides[-1]["last_system"] if rides else ""
    user_head = rides[-1]["last_user"] if rides else ""
    ok = (
        bool(rides)
        and TAG in head
        and lesson["trigger"] in head
        and "WHEN" in head
        and "THEN" in head
        and TAG not in user_head  # the user turn stays tag-free at the provider wire
    )
    shot(play, url, driver.token, "lesson-injected.png", f"/c/{related.get('chat_id', '')}")
    g_ok, _ = render_guard(3, play, url, driver.token, f"/c/{related.get('chat_id', '')}", related.get("chat_id"), driver)
    ok = ok and g_ok
    record(3, f"{'PASS' if ok else 'FAIL'} the new related chat's provider request rode the lesson block on the HEAD "
              f"channel (last_system carries WHEN/THEN + trigger; last_user tag-free), no rendered surface "
              f"carries the tag; chat={related.get('chat_id')}"
              if ok else f"FAIL injection: rides={len(rides)} system_head_had_tag={TAG in head} user_tag_free={TAG not in user_head} head={head[:200]}")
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

    # ---- lane 5: ledger: confirm twice, confidence rises, evidence rows ----
    first = SL.confirm(driver, lesson["id"])
    second = SL.confirm(driver, lesson["id"])
    events = []
    with driver.client() as client:
        got = client.get(f"{SL.LESSON_ROUTE}/{lesson['id']}/events")
        events = got.json() if got.status_code == 200 else []
    kinds = [e["kind"] for e in events]
    ok = (
        first["confirmations"] == 1 and second["confirmations"] == 2
        and second["confidence"] > first["confidence"]
        and "written" in kinds and kinds.count("confide") >= 2
    )
    shot(play, url, driver.token, "ledger-confirm.png", f"/c/{related.get('chat_id', '')}")
    g_ok, _ = render_guard(5, play, url, driver.token, f"/c/{related.get('chat_id', '')}", related.get("chat_id"), driver)
    ok = ok and g_ok
    evidence_page(play, "Ledger confirm (events route)", {
        "lesson row": json.dumps(lesson_row(driver, lesson["id"]), indent=1, default=str),
        "events": json.dumps(events, indent=1, default=str),
    }, "ledger-confirm-rows.png")
    record(5, f"{'PASS' if ok else 'FAIL'} confirmations 1->2 raised confidence {first['confidence']:.2f}->{second['confidence']:.2f}, "
              f"events carry written + confide (kinds={kinds[:6]})" if ok
              else f"FAIL ledger confirm: {json.dumps({'first': first, 'second': second, 'kinds': kinds}, default=str)[:300]}")
    summary["lane5"] = ok

    # ---- lane 6: dedup guard: the same mistake twice, one lesson ----
    dup = turn(driver, SL.MISTAKE.format(topic=SL.DEFAULT_TOPIC, secret=SL.SEED_SECRET))
    time.sleep(2.0)
    rows = SL.lessons_for(driver)
    dupes = [r for r in rows if r["trigger"] == lesson["trigger"] and r["id"] != lesson["id"]]
    ok = not dupes and any(r["id"] == lesson["id"] for r in rows)
    shot(play, url, driver.token, "dedup.png", f"/c/{dup.get('chat_id', '')}")
    g_ok, _ = render_guard(6, play, url, driver.token, f"/c/{dup.get('chat_id', '')}", dup.get("chat_id"), driver)
    ok = ok and g_ok
    evidence_page(play, "Dedup guard (store rows for one topic)", {
        "rows": json.dumps([(r["id"], r["trigger"][:60], r["status"]) for r in rows], default=str),
    }, "dedup-rows.png")
    record(6, f"{'PASS' if ok else 'FAIL'} the repeat mistake wrote no duplicate "
              f"(store holds {len(rows)} rows, dupes={len(dupes)}, original still present)" if ok
              else f"FAIL dedup: {len(dupes)} duplicate row(s)")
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
    ok = (
        fresh
        and fresh.get("skill_id")
        and skill is not None
        and skill.get("is_active") is False  # the draft stays inactive until the user turns it on
        and skill.get("user_id") == driver.id  # authored as the driving user
        and bool(detail.status_code == 200 and lesson["id"] in detail_body.get("content", ""))
    )
    shot(play, url, driver.token, "graduation-draft.png", "/workspace/skills")
    evidence_page(play, "Graduation draft (Skill artifact)", {
        "graduated lesson": json.dumps(fresh, indent=1, default=str),
        "skill row": json.dumps(skill, indent=1, default=str),
        "skill content has the lesson": str(bool(lesson["id"] in detail_body.get("content", ""))),
    }, "graduation-rows.png")
    # lane 4's always-on half, asserted here with a graduated lesson in the set:
    after_grad = turn(driver, SL.UNRELATED + " after grad")
    always_rides = SL.injected_requests(SL.UNRELATED + " after grad")
    always_ok = bool(always_rides) and any(
        r.get("trigger") in (always_rides[-1]["last_system"] or "") or r.get("title") in (always_rides[-1]["last_system"] or "")
        for r in SL.lessons_for(driver) if r["status"] == "graduated"
    ) and TAG not in (always_rides[-1]["last_user"] or "")
    record(4, next((l for l in LINES if l.startswith("lane4: ")), "lane4: ???") + f"; post-graduation always-on half: {'PASS' if always_ok else 'FAIL'} "
                        f"(the graduated lesson rode the unrelated turn after grad: {len(always_rides)} rides)")
    summary["lane8"] = ok and always_ok
    _gnote = (" [(note) graduation executed before the caps lane, matching the parity "
              "module's order; the plan's 7-then-8 order trips the contradiction gate "
              "on the injected main lesson (round-2 DB evidence: contradictions=4)]")
    record(8, f"{'PASS' if ok else 'FAIL'} the gates drafted Skill {fresh.get('skill_id')}: user-owned ({driver.id}), "
              f"is_active=False (private draft), source lesson {lesson['id']} inside the content" + _gnote
              if ok else f"FAIL graduation: fresh={json.dumps(fresh, default=str)[:200]} skill={json.dumps(skill, default=str)[:200]}")
    shot(play, url, driver.token, "maturity-alwayson.png", f"/c/{after_grad.get('chat_id', '')}")
    g_ok, _ = render_guard(8, play, url, driver.token, f"/c/{after_grad.get('chat_id', '')}", after_grad.get("chat_id"), driver)
    ok = ok and g_ok
    always_ok = always_ok and guard_ok(8)

    # ---- lane 7: caps and rot: cap 2, three writes, someone rots out ----
    dial(admin, **{**lane_defaults, "max_active_lessons": 2})
    written = []
    for topic in ("lesson-topic-cap-a", "lesson-topic-cap-b", "lesson-topic-cap-c"):
        turn(driver, SL.MISTAKE.format(topic=topic, secret=SL.SEED_SECRET))
        written.append(SL.wait_for_lesson(driver, f"wrong way for {topic}", timeout=30.0))
    time.sleep(2.0)
    rows = SL.lessons_for(driver)
    listed_ids = {r["id"] for r in rows}
    active = [r["id"] for r in rows if r["status"] == "active"]
    dropped = [r["id"] for r in written if r["id"] not in listed_ids]
    rot_kinds = {
        lesson_id: [e["kind"] for e in rot_events_for(driver, lesson_id)] for lesson_id in dropped
    }
    ok = (
        len(active) <= 2 and dropped
        and any(r["id"] == lesson["id"] for r in rows)  # the confirmed lesson is not the weakest
        and all("rot_drop" in kinds for kinds in rot_kinds.values())
    )
    shot(play, url, driver.token, "caps.png", f"/c/{related.get('chat_id', '')}")
    g_ok, _ = render_guard(7, play, url, driver.token, f"/c/{related.get('chat_id', '')}", related.get("chat_id"), driver)
    ok = ok and g_ok
    evidence_page(play, "Caps and rot (post-cap store)", {
        "rows": json.dumps([(r["id"], r["trigger"][:40], r["status"]) for r in rows], default=str),
        "rot events": json.dumps(rot_kinds, default=str),
    }, "caps-rows.png")
    record(7, f"{'PASS' if ok else 'FAIL'} cap 2 held: active={len(active)}, dropped={dropped} carry rot_drop evidence, "
              f"the graduated main lesson survived" if ok
              else f"FAIL caps: active={len(active)} rows={[(r['id'],r['status']) for r in rows]} dropped={dropped}")
    summary["lane7"] = ok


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
    ok = other_rows == [] and not rides_other
    driver_rows = SL.lessons_for(driver)
    shot(play, url, other.token, "user-scope.png", f"/c/{sent.chat_id}")
    g_ok, _ = render_guard(9, play, url, other.token, f"/c/{sent.chat_id}", sent.chat_id, other)
    ok = ok and g_ok
    evidence_page(play, "Per-user scope", {
        "outsider store": json.dumps(other_rows, default=str),
        "driver store still its own": str(len(driver_rows)) + " rows",
        "admin (first user) store": str(len(admin_rows)) + " rows",
        "injections into the outsider's turn": str(len(rides_other)),
    }, "user-scope-rows.png")
    record(9, f"{'PASS' if ok else 'FAIL'} the outsider's own quiet turn wrote no lesson and no injection crossed "
              f"(outsider store={len(other_rows)} rows, rides={len(rides_other)}; driver still holds {len(driver_rows)})"
              if ok else f"FAIL scope: outsider rows={json.dumps(other_rows, default=str)[:200]} rides={len(rides_other)}")
    summary["lane9"] = ok

    # ---- lane 10: switches off: admin off stops everyone, per-user off stops one ----
    dial(admin, enabled=False)
    obs_b, refl_b = len(SL.observation_lines()), len(SL.reflect_requests())
    tag = f"switch-off-{int(time.time())}"
    admin_turn = turn(admin, SL.MISTAKE.format(topic="lesson-topic-switch", secret=SL.SEED_SECRET) + " " + tag)
    ok = (
        len(SL.observation_lines()) == obs_b
        and len(SL.reflect_requests()) == refl_b
        and not SL.injected_requests(tag)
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
    final_ok = (
        ok
        and len(SL.observation_lines()) == obs_b2
        and not SL.injected_requests(user_tag)
        and SL.lessons_for(off_user) == []
    )
    shot(play, url, off_user.token, "switches-off.png", f"/c/{user_turn.get('chat_id', '')}")
    g_ok, _ = render_guard(10, play, url, off_user.token, f"/c/{user_turn.get('chat_id', '')}", user_turn.get("chat_id"), off_user)
    final_ok = final_ok and g_ok
    evidence_page(play, "Switches off", {
        "admin-off deltas": f"observations {obs_b}->{len(SL.observation_lines())}, reflects {refl_b}->{len(SL.reflect_requests())}, tag-injections 0",
        "admin chat still works": bool(admin_turn),
        "per-user-off deltas": f"observations {obs_b2}->{len(SL.observation_lines())}, tag-injections 0, store {SL.lessons_for(off_user)}",
        "off user chat still works": bool(user_turn),
    }, "switches-off-rows.png")
    record(10, f"{'PASS' if final_ok else 'FAIL'} admin off stopped observe/reflect/inject for everyone (counts flat, replies arrived) "
               f"and the per-user off user wrote nothing" if final_ok else f"FAIL switches: {json.dumps({'admin_off': ok}, default=str)}")
    summary["lane10"] = final_ok

    # ---- review gate materials: a 30-60 s video of the mistake turn then the injected answer ----
    video_path = capture_review_video(play, url, driver.token, mistake.get("chat_id", ""), related.get("chat_id", ""))
    summary["video"] = str(video_path)
    video_meta_path = OUT / "video.json"
    summary["video_seconds"] = json.loads(video_meta_path.read_text())["mp4_seconds"] if video_meta_path.exists() else None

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
    verdict = (
        "live-ui-verified"
        if summary["passes"] == 10 and guard_all and spills_clean
        else "verifier-failed"
    )
    summary["verdict"] = verdict
    LINES.append(
        f"round: {verdict} - lanes {summary['passes']}/10, render-shield "
        f"{'ALL-CLEAN' if guard_all else 'HITS'} ({sorted(RENDER_GUARD)}), "
        f"user-turn spills={len(spill)}"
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


def capture_review_video(play, url, token, mistake_chat_id, injected_chat_id):
    """Record a browser journey: the mistake chat, then the injected-answer chat,
    then the graduated draft. Convert to mp4 inside the 30-60 s window."""
    recordings = Path("/tmp/pr47-video")
    recordings.mkdir(parents=True, exist_ok=True)
    browser = play.chromium.launch()
    context = browser.new_context(
        viewport={"width": 1400, "height": 900}, locale="en-US",
        record_video_dir=str(recordings), record_video_size={"width": 1400, "height": 900},
    )
    page = context.new_page()
    page.add_init_script("try { localStorage.setItem('token', %s); } catch (e) {}" % json.dumps(token))
    for chat_id in (mistake_chat_id, injected_chat_id):
        page.goto(f"{url}/c/{chat_id}")
        page.wait_for_function(APP_READY, timeout=45000)
        page.wait_for_timeout(9000)
        page.mouse.wheel(0, 600)
        page.wait_for_timeout(3000)
        page.mouse.wheel(0, -600)
        page.wait_for_timeout(2000)
    page.goto(f"{url}/workspace/skills")
    page.wait_for_timeout(6000)
    video = page.video
    webm = recordings / "pr47-review.webm"
    page.close()  # the sync API requires the PAGE closed before save_as
    video.save_as(str(webm))
    context.close()
    browser.close()
    return render_video(webm)


def render_video(webm: Path) -> Path:
    # DELTA rule: the docs/plan/reviews review materials from the fix agent's
    # tagged-free re-record STAND at their paths; this round writes ONLY to the
    # delta evidence dir and records the docs state.
    docs = Path("/root/open-webui/docs/plan/reviews")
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
    mp4 = OUT / "pr11-review-delta.mp4"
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
    for slug in ("lesson-written", "lesson-injected", "graduation-draft"):
        source = OUT / f"{slug}.png"
        if source.exists():
            shutil.copyfile(source, OUT / f"pr11-review-{slug}.png")
            log(f"copied {slug} to the delta evidence set")
    return mp4


def lesson_row(actor, lesson_id):
    return next((row for row in SL.lessons_for(actor) if row["id"] == lesson_id), None)


def rot_events_for(actor, lesson_id):
    with actor.client() as client:
        got = client.get(f"{SL.LESSON_ROUTE}/{lesson_id}/events")
        return got.json() if got.status_code == 200 else []


if __name__ == "__main__":
    sys.exit(main())
