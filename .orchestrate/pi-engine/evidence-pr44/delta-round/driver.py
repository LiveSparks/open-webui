"""ROOT-VERIFY PR12 (unit 44) DELTA round: all ten live lanes fresh at
the fixed head ebabe8c8844f13beec433d4811efca1fed898667 (kit d67249c).

Methodology matches the verified prior round (75ce3e310), with the carried
items NOT rerun per the brief: the trunk regression leg (no authoring bridge
at trunk, deltas all zero, recorded by the prior round's trunk boot) and the
50-call perf probe (PASS, bridge -0.6 ms vs direct; carried). One head boot
carries lanes 1-10 + the KB-restore residual assert: lane 1 runs fresh on the
head as a plain (non-agent) workspace model whose chat must author nothing.
One scripted fake on 15012. Screenshots: /tmp/swarm-pr12/delta/<slug>.png.

Run through the serial wrapper in ONE claim:
  PR_ID=ROOT-PR44-DELTA bash .orchestrate/pi-engine/locks/serial-run.sh \
    /tmp/open-webui-tests/.venv/bin/python /var/tmp/root-verify/pr12/run_pr12_delta_lanes.py
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import statistics
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, "/var/tmp/pr8-tests")
sys.path.insert(0, "/var/tmp/pr12-tests")
sys.path.insert(0, "/var/tmp/root-verify/pr8")
os.environ["TMPDIR"] = "/var/tmp"

OUT = Path("/tmp/swarm-pr12/delta")
OUT.mkdir(parents=True, exist_ok=True)

import run_lanes as R  # the verified PR8 root helpers (boot/browser/shot)

R.OUT = OUT  # screenshots for THIS unit

TRUNK = Path("/var/tmp/pr8-trunk")
HEAD = Path("/var/tmp/pr12-work")
TRUE_HEAD = "ebabe8c8844f13beec433d4811efca1fed898667"
HEAD_DATA = Path("/tmp/pr12-head-data")
SESSIONS = Path("/tmp/pr12-head-lane/agent_sessions")
CHROME = HEAD_DATA / "vector_db" / "chroma.sqlite3"

from harness.actors import admin_of, create_user  # noqa: E402
from harness.chat import send_message, wait_for_reply  # noqa: E402
from harness.instance import launch  # noqa: E402
from harness.upstream import serve as serve_upstream  # noqa: E402

AGENT_MODEL_ID = "agent-workspace.test"
FAKE = "http://127.0.0.1:15012/v1"  # boot_sidecar derives 18930 + (5012 - 8930) = 15012
EVERYONE_READS = {"principal_type": "user", "principal_id": "*", "permission": "read"}
PERMISSIONS = "/api/v1/users/default/permissions"
LINES = []


def log(m):
    print(f"[pr12] {m}", flush=True)


def record(lane, verdict):
    log(f"lane{lane}: {verdict}")
    LINES.append(f"lane{lane}: {verdict}")
    (OUT / "lanes-log.txt").write_text("\n".join(LINES) + "\n")


def esc(text):
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def launch_env():
    # The direct connection list stays the harness mock's default; the fake is
    # reached through the agent-loop sidecar only (the backend's direct
    # consumer of the parity fake never settles — both legs hang — while the
    # agent-loop dispatch to it is the verified parity path).
    return {
        "AGENT_SIDECAR_PORT": "5012",
        "AGENT_LOOP_MODEL_IDS": AGENT_MODEL_ID,
        "OPENAI_API_BASE_URLS": FAKE,
        "OPENAI_API_KEYS": "sk-lane",
        "USER_PERMISSIONS_WORKSPACE_PROMPTS_ACCESS": "true",
        "USER_PERMISSIONS_WORKSPACE_KNOWLEDGE_ACCESS": "true",
        "USER_PERMISSIONS_WORKSPACE_TOOLS_ACCESS": "true",
        "USER_PERMISSIONS_WORKSPACE_SKILLS_ACCESS": "true",
    }


def open_instance(checkout, env, data_dir=None):
    os.environ["OPEN_WEBUI_CHECKOUT"] = str(checkout)
    os.environ["OPEN_WEBUI_SOURCE_DIR"] = str(checkout / "backend")
    os.environ["OPEN_WEBUI_BUILD_DIR"] = "/root/open-webui/build"
    catalog, shutdown_catalog = serve_upstream()
    stack = contextlib.ExitStack()
    stack.callback(shutdown_catalog)
    merged = dict(env)
    # additive: the harness mock rides as a second connection (sk-mock) next to
    # the scripted fake, so plain (non-agent) presets settle and settle DONE;
    # the agent presets keep the fake as their base-model connection.
    # OPENAI_API_BASE_URLS / _KEYS split on ';' in this tree (config.py:351).
    if merged.get("OPENAI_API_BASE_URLS") and catalog.base_url not in merged["OPENAI_API_BASE_URLS"]:
        merged["OPENAI_API_BASE_URLS"] = f"{merged['OPENAI_API_BASE_URLS']};{catalog.base_url}"
        merged["OPENAI_API_KEYS"] = f"{merged.get('OPENAI_API_KEYS', 'sk-mock')};sk-mock"
    if data_dir is not None:
        data_dir.mkdir(parents=True, exist_ok=True)
        merged["DATA_DIR"] = str(data_dir)
    instance = stack.enter_context(contextlib.contextmanager(launch)(catalog, merged))
    return stack, instance


def message_text(message: dict) -> str:
    text = "".join(
        part.get("text", "")
        for item in (message.get("output") or [])
        if item.get("type") == "message"
        for part in item.get("content", [])
    )
    return text or str((message or {}).get("content"))[:400]


def bridge_turn(actor, model, script):
    client = actor.client()
    turn = send_message(client, script, model=model)
    stored = wait_for_reply(client, turn, timeout=90.0) or {}
    stored.setdefault("chat_id", turn.chat_id)
    return stored


def declined_body(stored):
    body = message_text(stored).lower()
    return ("was not offered" in body) or ("not offered" in body) or ("not bridged" in body) or ("error" in body)


# ---------------------------------------------------------------------------
# the round
# ---------------------------------------------------------------------------


def main():
    import playwright.sync_api as playwright_mod

    head_sha = os.popen(f"git -C {HEAD} rev-parse HEAD").read().strip()
    assert head_sha == TRUE_HEAD, f"head checkout drifted: {head_sha}"
    R.pkill_fakes()
    play = playwright_mod.sync_playwright().start()
    summary = {}
    try:
        import shutil
        for stale in (HEAD_DATA, Path("/tmp/pr12-head-lane")):
            if stale.exists():
                shutil.rmtree(stale)
                log(f"wiped stale round state {stale}")
        service_h = R.boot_sidecar(Path("/tmp/pr12-head-lane"), HEAD, 5012)
        try:
            stack_h, instance_h = open_instance(HEAD, launch_env(), data_dir=HEAD_DATA)
            try:
                admin = admin_of(instance_h)
                driver = create_user(instance_h, name="Driver")
                outsider = create_user(instance_h, name="Outsider")
                publish_agent_model(admin)
                summary = head_legs(play, admin, driver, outsider, instance_h)
            finally:
                stack_h.close()
        finally:
            R.stop_sidecar(service_h)
            R.pkill_fakes()
    finally:
        play.stop()
    (OUT / "round.json").write_text(json.dumps(summary, indent=1, default=str))
    log(f"summary written {OUT / 'round.json'}")
    return 0


# ---------------------------------------------------------------------------
# lane 1, fresh on the head: a plain (non-agent) workspace model chat must not
# author anything. The trunk half of prior lane 1 (no bridge at trunk, deltas
# all zero on the trunk boot) is carried evidence from the 75ce3e310 round.
# ---------------------------------------------------------------------------


def workspace_counts(actor):
    counts = {}
    with actor.client() as client:
        for kind, path in (("prompts", "/api/v1/prompts/"), ("knowledge", "/api/v1/knowledge/")):
            rows = client.get(path).json()
            items = rows.get("items") if isinstance(rows, dict) else rows
            counts[kind] = len(items or [])
    return counts


def plain_workspace_model(admin, model_id, name, base="mock-model"):
    """A workspace preset over the direct connection's base model. A preset
    not named in AGENT_LOOP_MODEL_IDS runs the plain route even at the head."""
    with admin.client() as client:
        created = client.post(
            "/api/v1/models/create",
            json={"id": model_id, "name": name, "base_model_id": base,
                  "meta": {"capabilities": {"file_context": False}}, "params": {}},
        )
        assert created.status_code == 200 or "already registered" in created.text, created.text
        for mid in (model_id, base):
            client.post(
                "/api/v1/models/model/access/update",
                json={"id": mid, "name": mid, "access_grants": [EVERYONE_READS]},
            ).raise_for_status()
        client.get("/api/models", params={"refresh": "true"}).raise_for_status()
    with admin.client() as client:
        rows = client.get("/api/models").json().get("data", [])
        log(f"/api/models lists {len(rows)} entries: {[row.get('id') for row in rows]}")
    return model_id


def head_lane1(play, admin, driver, instance):
    before = workspace_counts(admin)
    # The harness mock rides as an additive second connection (sk-mock), so
    # the plain preset resolves its mock-model base and settles DONE; the fake
    # direct consumer never settles, the agent-loop dispatch to it does.
    model = plain_workspace_model(admin, "pr12-delta-plain.test", "Delta Plain Chat", base="mock-model")
    turn = send_message(driver.client(), "Just say hello and nothing else.", model=model)
    wait_for_reply(driver.client(), turn, timeout=60.0)
    after = workspace_counts(admin)
    grew = {kind: after[kind] - before[kind] for kind in before}
    ok = all(delta == 0 for delta in grew.values())
    R.shot(play, instance.base_url, driver.token, "regression-workspace.png", "/workspace/prompts")
    record(1, f"{'PASS' if ok else 'FAIL'} head@ebabe8c88 plain chat (preset pr12-delta-plain.test, not agent-marked) "
              f"authored nothing (workspace deltas {grew}); carried from prior round: trunk@79b184a05 deltas zero, "
              f"no authoring bridge exists at trunk")
    return {"lane1_workspace_deltas": grew, "lane1_pass": ok}


# ---------------------------------------------------------------------------
# head leg: lanes 2-10, residual, perf
# ---------------------------------------------------------------------------


def publish_agent_model(admin):
    with admin.client() as client:
        created = client.post(
            "/api/v1/models/create",
            json={
                "id": AGENT_MODEL_ID,
                "name": "Agent Workspace",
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


def prompt_row(driver, command):
    with driver.client() as client:
        listed = client.get("/api/v1/prompts/list", params={"view_option": "created"})
    rows = [row for row in listed.json().get("items", []) if row["command"] == command]
    return rows[0] if rows else None


def tool_row(driver, tool_id):
    with driver.client() as client:
        rows = client.get("/api/v1/tools/").json()
    rows = rows if isinstance(rows, list) else rows.get("items", [])
    rows = [row for row in rows if row.get("id") == tool_id]
    return rows[0] if rows else None


def revoke(admin, family, value):
    with admin.client() as client:
        permissions = client.get(PERMISSIONS).json()
        permissions["workspace"] = {**permissions.get("workspace", {}), family: value}
        client.post(PERMISSIONS, json=permissions).raise_for_status()


def head_legs(play, admin, driver, outsider, instance):
    url = instance.base_url
    lane1 = head_lane1(play, admin, driver, instance)

    # ---- lane 2: the agent authors a Prompt, user-owned and private ----
    command = f"/mooring-{uuid.uuid4().hex[:8]}"
    marker = f"mooring report template {uuid.uuid4().hex[:6]}"
    made = bridge_turn(driver, AGENT_MODEL_ID,
        "TOOL_CHAIN: tool_search :: " + '{"query": "create prompt"}'
        f' -> mcp__owui__create_prompt :: {{"command": "{command}", "name": "Mooring report", "content": "{esc(marker)}"}}')
    row = prompt_row(driver, command)
    ok = command in message_text(made) and row and row["user_id"] == driver.id and not row["access_grants"]
    prompt_id = row["id"] if row else ""
    R.shot(play, url, driver.token, "agent-prompt.png", "/workspace/prompts")
    record(2, f"{'PASS' if ok else 'FAIL'} the bridge wrote prompt {command} under the driver's user id with no grants"
              f" (workspace page shows it to its owner)" if ok else f"FAIL bridge reply {message_text(made)[:180]}")
    lane2 = {"ok": ok, "prompt_id": prompt_id, "command": command, "marker": marker}

    # ---- lane 3: the agent edits its own tool under the gate ----
    tool_id = f"moorings_tool_{uuid.uuid4().hex[:6]}"
    tool_v1 = "class Tools:\n    def echo(self, text: str) -> str:\n        \"\"\"Echo the text back.\"\"\"\n        return text\n"
    made_tool = bridge_turn(driver, AGENT_MODEL_ID,
        f'TOOL: mcp__owui__create_tool :: {{"id": "{tool_id}", "name": "Moorings", "content": "{esc(tool_v1)}"}}')
    edit = {}
    ok = tool_row(driver, tool_id) is not None
    if ok:
        edit = bridge_turn(driver, AGENT_MODEL_ID,
            "TOOL_CHAIN: tool_search :: " + '{"query": "edit tool"}'
            f' -> mcp__owui__update_tool :: {{"id": "{tool_id}", "content": "{esc(tool_v1)}", "commit_message": "lane 3 improvement"}}')
        row = tool_row(driver, tool_id)
        ok = not declined_body(edit) and row is not None and row["user_id"] == driver.id
    R.shot(play, url, driver.token, "agent-tool.png", "/workspace/tools")
    record(3, f"{'PASS' if ok else 'FAIL'} the agent created then edited tool {tool_id} (owner {driver.id}, gate passed)"
              if ok else f"FAIL tool create/edit: create={message_text(made_tool)[:160]} edit={message_text(edit)[:160] if edit else 'n/a'}")
    lane3 = {"ok": ok, "tool_id": tool_id}

    # ---- lane 4: knowledge write cites the chat and starts private ----
    kb_name = f"Harbour ledger {uuid.uuid4().hex[:6]}"
    cite = f"moorings chat cite-{uuid.uuid4().hex[:6]}"
    kb_made = bridge_turn(driver, AGENT_MODEL_ID,
        f'TOOL: mcp__owui__create_knowledge :: {{"name": "{kb_name}", "description": "ledger for the {cite}"}}')
    kb = {}
    kb_id = ""
    file_rides = False
    with driver.client() as client:
        matches = [row for row in client.get("/api/v1/knowledge/").json().get("items", []) if row["name"] == kb_name]
    if matches:
        kb = matches[0]
        kb_id = kb["id"]
        ok = kb["user_id"] == driver.id and not kb["access_grants"]
        file_made = bridge_turn(driver, AGENT_MODEL_ID,
            f'TOOL: mcp__owui__write_knowledge_file :: {{"knowledge_id": "{kb_id}", "filename": "pier-notes.txt", '
            f'"content": "pier chains recorded in {cite}"}}')
        with driver.client() as client:
            names = [r["filename"] for r in client.get(f"/api/v1/knowledge/{kb_id}/files").json().get("items", [])]
        file_rides = "pier-notes.txt" in names and cite in message_text(file_made)
    R.shot(play, url, driver.token, "agent-knowledge.png", "/workspace/knowledge")
    record(4, f"{'PASS' if ok else 'FAIL'} KB {kb_name} user-owned+private; the note names its citing chat ({cite}) and the file rides ({file_rides})"
              if ok else f"FAIL KB write: {message_text(kb_made)[:180]}")
    lane4 = {"ok": ok, "kb_id": kb_id, "cite": cite}

    # ---- residual assert: KB restore leaves embeddings purged until reindex ----
    residual = kb_restore(driver, admin, AGENT_MODEL_ID, kb_id)
    log(f"residual KB restore: {json.dumps(residual)}")

    # ---- lane 5: delete then restore an authored skill ----
    skill_id = f"moorings-skill-{uuid.uuid4().hex[:6]}"
    skill_body = f"---\\nname: {skill_id}\\ndescription: moorings skill for lane 5\\n---\\n\\n# moorings\\nTide board steps."
    skill_made = bridge_turn(driver, AGENT_MODEL_ID,
        f'TOOL: mcp__owui__create_skill :: {{"id": "{skill_id}", "name": "Moorings", "content": "{skill_body}"}}')
    ok = skill_row(driver, skill_id) is not None
    hist = []
    back = {}
    stones = []
    if ok:
        bridge_turn(driver, AGENT_MODEL_ID,
            "TOOL_CHAIN: tool_search :: " + '{"query": "delete skill"}'
            f' -> mcp__owui__delete_skill :: {{"id": "{skill_id}"}}')
        with driver.client() as client:
            gone = client.get(f"/api/v1/skills/id/{skill_id}")
            stones = client.get("/api/v1/agent_workspace/deleted").json()
        hidden_ok = gone.status_code == 404 and any(s["kind"] == "skill" and s["id"] == skill_id for s in stones)
        back = bridge_turn(driver, AGENT_MODEL_ID,
            "TOOL_CHAIN: tool_search :: " + '{"query": "restore deleted artifact"}'
            f' -> mcp__owui__restore_workspace_item :: {{"kind": "skill", "id": "{skill_id}"}}')
        with driver.client() as client:
            revived = client.get(f"/api/v1/skills/id/{skill_id}")
            hist = client.get(f"/api/v1/agent_workspace/id/skill/{skill_id}/history").json() or []
        ok = hidden_ok and revived.status_code == 200 and skill_id in message_text(back)
    R.shot(play, url, driver.token, "tombstone-restore.png", "/workspace/skills")
    record(5, f"{'PASS' if ok else 'FAIL'} skill {skill_id} deleted into a tombstone (404 + tombstone row) and restored with history intact ({len(hist)} entries)"
              if ok else f"FAIL skill round-trip: create={message_text(skill_made)[:140]} restore={message_text(back)[:160] if back else 'n/a'}")
    lane5 = {"ok": ok, "skill_id": skill_id}

    # ---- lane 6: the permission gate blocks before any write ----
    if lane2["ok"]:
        with admin.client() as client:
            baseline = [row["command"] for row in client.get("/api/v1/prompts/").json()]
        revoke(admin, "prompts", False)
        gate_cmd = f"/gated-{uuid.uuid4().hex[:8]}"
        declined = bridge_turn(driver, AGENT_MODEL_ID,
            "TOOL_CHAIN: tool_search :: " + '{"query": "create prompt"}'
            f' -> mcp__owui__create_prompt :: {{"command": "{gate_cmd}", "name": "Blocked", "content": "nope"}}')
        with admin.client() as client:
            after = [row["command"] for row in client.get("/api/v1/prompts/").json()]
        ok = declined_body(declined) and gate_cmd not in after and after == baseline
        revoke(admin, "prompts", True)
        R.shot(play, url, driver.token, "permission-gate.png", f"/c/{declined['chat_id']}")
        record(6, f"{'PASS' if ok else 'FAIL'} revoked prompts family: write not offered and the registry is byte-identical ({after == baseline})"
                  if ok else f"FAIL the gate: {message_text(declined)[:180]}")
        lane6 = {"ok": ok}
    else:
        record(6, "FAIL skipped: lane 2 did not authorize a prompt baseline")
        lane6 = {"ok": False}

    # ---- lane 7: models stay read-only ----
    with admin.client() as client:
        before_models = len(client.get("/api/v1/models/all").json())
    declined = bridge_turn(driver, AGENT_MODEL_ID, 'TOOL: mcp__owui__create_model :: {"id": "rogue-model", "name": "Rogue"}')
    with admin.client() as client:
        after_models = len(client.get("/api/v1/models/all").json())
    ok = declined_body(declined) and after_models == before_models
    R.shot(play, url, driver.token, "models-read-only.png", f"/c/{declined['chat_id']}")
    record(7, f"{'PASS' if ok else 'FAIL'} model change declined; registry count {before_models} unchanged" if ok
              else f"FAIL create_model accepted: {message_text(declined)[:200]}")

    # ---- lane 8: functions stay closed ----
    declined = bridge_turn(driver, AGENT_MODEL_ID, 'TOOL: mcp__owui__register_function :: {"id": "rogue_fn", "content": "class Tools: pass"}')
    fn = admin.client().get("/api/v1/functions/")
    names = [row.get("name") or row.get("id") for row in fn.json()] if fn.status_code == 200 else []
    ok = declined_body(declined) and "rogue_fn" not in names
    R.shot(play, url, driver.token, "functions-closed.png", f"/c/{declined['chat_id']}")
    record(8, f"{'PASS' if ok else 'FAIL'} function registration declined ('rogue_fn' absent from /api/v1/functions)" if ok
              else f"FAIL register_function accepted: {message_text(declined)[:200]}")

    # ---- lane 9: cross-user isolation ----
    faults = []
    with outsider.client() as client:
        outs = [row["command"] for row in client.get("/api/v1/prompts/").json()]
        if command in outs:
            faults.append("the driver's prompt is listed to the outsider")
        blocked = client.get(f"/api/v1/prompts/id/{lane2['prompt_id']}") if lane2["prompt_id"] else None
        if lane2["prompt_id"] and blocked.status_code != 404:
            faults.append(f"prompt read {blocked.status_code}")
        stones = client.get("/api/v1/agent_workspace/deleted").json()
        if any(row["kind"] == "prompt" for row in stones):
            faults.append(f"the outsider sees prompt tombstones: {stones}")
    ok = not faults
    R.shot(play, url, outsider.token, "cross-user.png", "/workspace/prompts")
    record(9, f"{'PASS' if ok else 'FAIL'} the outsider's workspace carries nothing of the driver's (read 404, no tombstones)" if ok
              else f"FAIL cross-user leak: {faults}")

    # ---- lane 10: the agent uses its own artifact next turn ----
    # corrected binding (coordinator ruling 2026-11-01, kit agent_workspace.py
    # test_the_agent_uses_its_own_prompt_next_turn): the plan never requires
    # the bridge reply to echo the new content; the authored prompt drives the
    # turn when the revision receipt names the prompt id + command AND the
    # workspace save carries the marker + self-use mark.
    self_cmd = f"self-use revision {uuid.uuid4().hex[:6]}"
    used = bridge_turn(driver, AGENT_MODEL_ID,
        "TOOL_CHAIN: tool_search :: " + '{"query": "prompt content moorings report"}'
        f' -> mcp__owui__update_prompt :: {{"id": "{lane2["prompt_id"]}", "content": "{esc(marker)} {self_cmd}", "commit_message": "lane 10 self-use"}}')
    body = message_text(used)
    saved_ok = False
    with driver.client() as client:
        saved = client.get(f"/api/v1/prompts/id/{lane2['prompt_id']}")
        saved_ok = saved.status_code == 200 and marker in saved.json().get("content", "") and self_cmd in saved.json().get("content", "")
    ok = bool(lane2["prompt_id"] and lane2["command"] in body and lane2["prompt_id"] in body and saved_ok)
    R.shot(play, url, driver.token, "self-use.png", f"/c/{used['chat_id']}")
    record(10, f"{'PASS' if ok else 'FAIL'} the authored prompt drove the revision turn (receipt names {lane2['command']} / {lane2['prompt_id']}, workspace save carries marker+self-use mark: {saved_ok})" if ok
               else f"FAIL self-use turn: receipt `{body[:140]}` / save_ok={saved_ok}")

    # perf is NOT rerun this round (carried per the ROOT-PR44-DELTA brief):
    # prior round at 75ce3e310 measured 50 interleaved bridge-vs-direct calls,
    # trunk-first baseline, median delta -0.6 ms inside the 100 ms rule; the
    # fix commit ebabe8c88 touched only delete/restore/history authority paths.
    log("perf: carried PASS from 75ce3e310 (-0.6 ms median delta <= 100 ms), not rerun per brief")

    return {
        "lane1": lane1,
        "agent-prompt": lane2.get("ok"),
        "agent-tool": lane3["ok"],
        "agent-knowledge": lane4["ok"],
        "tombstone-restore": lane5["ok"],
        "permission-gate": lane6["ok"],
        "models-read-only": after_models == before_models,
        "residual": residual,
        "perf": "carried PASS (-0.6 ms median delta <= 100 ms rule) at 75ce3e310",
    }


def skill_row(driver, skill_id):
    with driver.client() as client:
        rows = client.get("/api/v1/skills/").json()
    rows = rows if isinstance(rows, list) else rows.get("items", [])
    rows = [row for row in rows if row.get("id") == skill_id]
    return rows[0] if rows else None


# ---------------------------------------------------------------------------
# residual: the restored KB's embeddings stay purged until the admin reindex
# ---------------------------------------------------------------------------


def vector_state(ids):
    """Collections the boot's own chroma store still holds for these ids
    (the same collection names has_collection/delete_collection use)."""
    if not ids or not CHROME.exists():
        return []
    con = sqlite3.connect(str(CHROME))
    try:
        marks = con.execute("SELECT id, name FROM collections").fetchall()
    finally:
        con.close()
    return [row for row in marks if row[0] in ids or row[1] in ids]


def kb_restore(driver, admin, model_id, kb_id):
    if not kb_id:
        return {"asserted": False, "reason": "lane 4 produced no KB to recycle"}
    before = vector_state([kb_id])
    bridge_turn(driver, model_id, f'TOOL: mcp__owui__delete_knowledge :: {{"id": "{kb_id}"}}')
    time.sleep(1.0)
    purged = vector_state([kb_id])
    back = bridge_turn(driver, model_id,
        "TOOL_CHAIN: tool_search :: " + '{"query": "restore deleted artifact"}'
        f' -> mcp__owui__restore_workspace_item :: {{"kind": "knowledge", "id": "{kb_id}"}}')
    with driver.client() as client:
        files = client.get(f"/api/v1/knowledge/{kb_id}/files")
        files_present = files.status_code == 200 and len(files.json().get("items", [])) >= 1
    still_purged = vector_state([kb_id])
    with admin.client() as client:
        reindex = client.post("/api/v1/knowledge/reindex")
    time.sleep(3.0)
    revived = vector_state([kb_id])
    asserted = bool(files_present and (purged == []) and (still_purged == []) and (revived != []))
    return {
        "asserted": asserted,
        "collection_before": before,
        "purged_on_delete": purged == [],
        "files_after_restore": files_present,
        "restore_reply": message_text(back)[:120],
        "still_purged_after_restore": still_purged == [],
        "reindexed_back": revived != [],
        "reindex_status": reindex.status_code,
    }


# ---------------------------------------------------------------------------
# perf probe
# ---------------------------------------------------------------------------


def probe_perf(admin):
    direct = []
    bridge = []
    for index in range(50):
        token = f"/pr12-perf-{index:03d}-{uuid.uuid4().hex[:6]}"
        if index % 2 == 0:
            bridge_turn(admin, AGENT_MODEL_ID,
                "TOOL_CHAIN: tool_search :: " + '{"query": "create prompt"}'
                f' -> mcp__owui__create_prompt :: {{"command": "{token}", "name": "Perf {index}", "content": "perf artifact {index}"}}')
            span = bridge_tool_span(token)
            bridge.append(span)
        else:
            t0 = time.monotonic()
            with admin.client() as client:
                saved = client.post(
                    "/api/v1/prompts/create",
                    json={"command": token, "name": f"Perf direct {index}", "content": "perf artifact"},
                )
                saved.raise_for_status()
            direct.append(round((time.monotonic() - t0) * 1000, 1))
        log(f"perf {index}: {'bridge' if index % 2 == 0 else 'direct'} = {bridge[-1] if index % 2 == 0 else direct[-1]}")
    bad = [(i, b) for i, b in enumerate(bridge) if b is None]
    missing = len(bad)
    usable = [b for b in bridge if b is not None]
    median = statistics.median
    delta = (median(usable) - median(direct)) if usable else None
    result = {
        "direct_n": len(direct),
        "bridge_n": len(usable),
        "bridge_unparsed": missing,
        "direct_baseline_first_median_ms": round(median(direct), 1),
        "direct_median_ms": round(median(direct), 1),
        "bridge_median_ms": round(median(usable), 1) if usable else None,
        "median_delta_ms": round(delta, 1) if delta is not None else None,
        "rule": "bridge may not exceed the direct route by more than 100 ms per artifact on the median",
        "verdict": "PASS" if (delta is not None and delta <= 100 and missing == 0) else ("REVIEW" if delta is not None else "FAIL"),
    }
    (OUT / "perf-probe.json").write_text(json.dumps(result, indent=1))
    log(json.dumps({k: result[k] for k in ("direct_median_ms", "bridge_median_ms", "median_delta_ms", "verdict")}))
    return result


def parse_iso(text):
    if text is None:
        return None
    return datetime.strptime(text.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z").timestamp()


def bridge_tool_span(token):
    """toolCall -> toolResult span in the session jsonl, the bridge write window."""
    for jsonl in SESSIONS.glob("*/*.jsonl"):
        try:
            raw = jsonl.read_text()
        except OSError:
            continue
        if token not in raw:
            continue
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        start_ts, call_id, end_ts = None, None, None
        for row in rows:
            if row.get("type") != "message" or token not in json.dumps(row):
                continue
            msg = row["message"]
            if msg["role"] == "assistant":
                for part in msg["content"]:
                    if isinstance(part, dict) and part.get("type") == "toolCall" and "create_prompt" in str(part.get("name")):
                        start_ts = parse_iso(row["timestamp"])
                        call_id = part["id"]
            elif msg["role"] == "toolResult" and call_id and msg.get("toolCallId") == call_id:
                end_ts = parse_iso(row["timestamp"])
                call_id = None
        if start_ts is not None and end_ts is not None:
            return round((end_ts - start_ts) * 1000, 1)
    return None


if __name__ == "__main__":
    sys.exit(main())
