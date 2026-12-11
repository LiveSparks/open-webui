# PR3 fix round 1 report — lane 8 defect, lane 4 route, one guard

**Status: DONE.** All three fixes verified; the full lane set re-runs to PASS
at the new head. The void `verifier-failed` row at `fe9fcfd81` is superseded by
this round.

- Branch: `feat/agent-event-bridge` (PR 31, open ready, base `dev`)
- New head: `af74fcdf8288c366ec87b25be90a42b4ca1bb71b`
- PR: <https://github.com/LiveSparks/open-webui/pull/31> (fix-round note posted:
  <https://github.com/LiveSparks/open-webui/pull/31#issuecomment-6451931485>)
- Checkout: `/tmp/pr3-work`; trunk unchanged at `39fe70d05`;
  `git merge-tree` against `origin/dev`: **clean** (no rebase needed)
- Tests fork: `LiveSparks/open-webui-tests`, branch `agent-event-bridge-parity`,
  head `1ab8655` (parity module + the upstream-mock task JSON answers + the
  uv.lock 5.16.2 pin)

## Per-fix verdicts

### FIX 1 — lane 8 (real bridge defect): PASS

Root cause held exactly as the lane report described: the agent dispatch in
`generate_chat_completion` fired for every Python-internal call because it
could not tell a task call from a chat turn. Fixed at the root with one
decision:

- `routers/agent.py` — new `is_internal_task_call(metadata)`: every task call
  site (routers/tasks.py title/tags/follow-ups/function calling/image/query/
  autocomplete/emoji/MOA, `utils/middleware.py` function calling,
  `utils/memory.py` memory review, `utils/context_compaction.py`) marks its
  metadata with `task`; a chat turn never does.
- `utils/chat.py` — the dispatch becomes
  `if is_agent_model(model_id) and not is_internal_task_call(...)`; no
  conditional was added at any task call site.

Verified through the production path: a turn with
`background_tasks={title, tags, follow_ups: true}` lands title, meta tags, and
follow-ups via the unchanged `background_tasks_handler` plumbing, the sidecar
session keeps its turns (`_sidecar_session_turns == 1`, no zero-turn fork on
the wire), and the next turn still answers `COUNT_HISTORY` with `history: 2`
(context preserved). Parity:
`test_tasks_keep_their_python_path_and_the_session_its_history`. The upstream
mock (`harness/upstream.py`) now answers the three task templates with their
JSON shape so the task flows land what they parse — the plain "ok" fallback
could never parse, and that was masking the tags/follow-up picture behind the
defect.

### FIX 2 — lane 4 (missing interaction route): PASS

Sidecar (PR3-scoped files only):

- `sidecar/src/session.ts` — per-session interaction gate: an inline extension
  (path `<inline:owui-tool-gate>`) registered at `get()`; in `ask` mode it
  emits `owui_interaction` through the prompt stream from inside pi's
  `tool_call` hook and blocks the call on the decision; `full` mode never
  fires (trunk's ungated behavior). `interact()` resolves the gate; a pending
  gate is dropped (call denied) by `abort()` so a stop cannot hang the run.
- `sidecar/src/http.ts` — `POST /sessions/{chat}/interact {id, action}`
  (400 on a bad action, 409 when no gate waits), and
  `POST /sessions/{chat}/prompt` takes `toolApproval: 'ask' | 'full'`.
- Default gate mode for the bridge is **ask**; `AGENT_TOOL_APPROVAL_MODE=full`
  mirrors trunk's ungated mode. (`_delivery_mode` in agent.py.)

Bridge wiring (`routers/agent.py`, `utils/middleware.py`):

- The translator stamps the just-emitted function-call item `pending` on
  `owui_interaction` and marks a direct event; the agent handler persists the
  card with `done: false` and emits the completion frame — the trunk
  `ToolCallDisplay` card renders It with the Allow/Deny buttons mid-stream
  (screenshot: the approval card is visible and the resume continues).
- Approve/deny are delivered by the existing trunk route
  `POST /api/v1/chats/{id}/messages/{message_id}/resolve`: `process_chat_payload`
  no longer hands agent-model resume turns to `resume_tool_calls` (the Python
  tool registry must never execute an agent call), the resume turn re-enters
  `generate_agent_chat_completion`, `resolve_agent_interaction` reads the
  persisted decision and posts it to the sidecar gate, and the resume turn's
  response lands nothing — the run's own still-open stream carries the verdict
  and finalizes the message. Deny lands the `rejected` card and the run answers
  "tool said: Tool call rejected by the user."
- A gated call the run ends without resolving lands `rejected` at finalize (the
  stop path's approval-card semantics); a held gate dies with `abort()`.

Parity: `test_tool_call_gates_on_the_approval_card_and_the_approve_verdict_resumes`
(pending card on the wire + stored, no error while gated, approve resumes with
the tool result, output items consistent) and
`test_the_deny_verdict_reaches_the_sidecar_and_lands_a_rejected_card`. Sidecar
specs: four gate specs (approve/deny/full/abort-drops-gate) plus the
interact-route spec.

### FIX 3 — minor guard: PASS

`generate_agent_chat_completion` rejects an empty `metadata.chat_id` with
`400 chat_id is required for the agent loop.` before any sidecar call
(previously `chatId: ""` reached the session lookup and the sidecar answered
500). Parity: `test_the_bridge_refuses_an_empty_chat_id_with_a_clean_400`.

## What ran (exact commands)

Backend checks at the new head:

```
uvx ruff@latest format --check backend                                      # 292 files already formatted
uvx --with "pylint>=3" pylint -E --disable=E0401 backend                    # 60 errors, identical set at fe9fcfd81 (zero added)
cd sidecar && npm run lint && npm run typecheck && npm test && npm run build # 26 specs pass
```

(No frontend files changed, so `npm run lint` / `npm run check` did not run —
order 6 ties them to `src/` edits; none in this round.)

Parity module (9 tests):

```
OPEN_WEBUI_CHECKOUT=/tmp/pr3-work AGENT_SIDECAR_LANE_DIR=/tmp/agent_event_bridge-lane \
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend DATA_DIR=/tmp/fix1-data \
STATIC_DIR=/tmp/fix1-data/static WEBUI_SECRET_KEY=test \
uv run --no-sync python -m pytest integration/chat/agent_event_bridge.py -q -p no:cacheprovider
# 9 passed
```

Live lanes (from `/tmp/pr3-tests`, sidecar on 8995 via boot_sidecar.sh):

```
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend OWUI_TEST_REDIS=1 \
NODE_OPTIONS=--max-old-space-size=5120 \
.venv/bin/python -m pytest e2e/chat/test_pr3_lanes.py -q -p no:cacheprovider -k <lane>
.venv/bin/python -m pytest e2e/chat/test_pr3_lane8.py -q -p no:cacheprovider
```

| lane | verdict |
|---|---|
| 1 regression-plain-chat | PASS (re-run, was PASS) |
| 2 error-frame | PASS (re-run, was PASS) |
| 3 steer-after-stop | PASS (re-run, was PASS) |
| 3b api-steer | PASS (re-run, was PASS) |
| 4 approval-card | **PASS (re-run, was FAIL)** — card renders "Allow echo?" with Allow/Deny mid-stream, approve resumes, "tool said:" lands |
| 5 edit-resend | PASS (re-run, was PASS) |
| 6 reload-history | PASS (re-run, was PASS) |
| 7 shared-chat | PASS (re-run, was PASS) |
| 8 title-followups | **PASS (re-run, was FAIL)** — title "Title Bridge", meta tags, and follow-up pills all arrive |
| 9 filters | PASS (re-run, was PASS) |
| 10 stop-mid-tool | PASS (re-run, was PASS; see behavior note below) |
| 11 eviction | PASS (re-run, was PASS) |
| perf probe | PASS (re-run): first-token delta −354 ms (rule +300 ms), throughput ratio 10.1 (rule 0.90); same split story as the prior round (long replies 11509 vs 5569 t/s, short replies 123 vs 335 t/s on a seven-token reply) |

New screenshots + raw data: `/tmp/swarm-pr3/fix1/` (approval-card.png,
title-followups.png, stop-mid-tool.png + the smoke lanes' slugs,
perf-probe.json). The lane PNGs in `/tmp/swarm-pr3/lanes/` were overwritten by
these re-runs, so they are the new-head artifacts too.

## Carry-over claims per lane (the brief asked; the re-runs supersede)

I re-ran every lane at the new head, so no lane rides on a carry-over claim.
For the record, per lane, the fix's touched files vs the lane's path:

- **Lane 3 (steer-after-stop)** — `utils/chat.py` dispatch guard (shared with
  the lanes 1/2 smoke), translator tool-call item tracking only. The steer
  branch, abort post, and done-flush untouched. Verified by re-run.
- **Lane 5 (edit-resend)** — fork decision and fork client untouched; only the
  entry guard and the resume-turn return precede them. Verified by re-run.
- **Lane 6 (reload-history)** — persistence/undo of the stream snapshot
  untouched; the only new persist is the pending-card branch that fires on
  `chat:interaction:pending`, which lane 6's stream never carries. Verified by
  re-run.
- **Lane 7 (shared-chat)** — emitter/redis machinery untouched. Verified by
  re-run.
- **Lane 9 (filters)** — inlet/outlet untouched. Verified by re-run.
- **Lane 10 (stop-mid-tool)** — behavior note: the lane's old "the fake's echo
  resolves in ms, the stop races the tool" story is gone; with the default
  `ask` gate the stop now lands while the call waits on the approval card,
  `abort()` drops the gate, the run ends aborted, the card lands
  `rejected`/incomplete, the registry stays clean, and the next message is
  clean — the lane's assertions all still hold (verified by re-run). If the
  operator wants the old race back, boot the lane with
  `AGENT_TOOL_APPROVAL_MODE=full`.
- **Lane 11 (eviction)** — eviction registry untouched; `abort()` only gained
  the gate drop, which fires nothing when no gate waits. Verified by re-run.

## Environment fixes carried from the lane round (still required)

- python-socketio pinned 5.16.2 in the scratch venv (uv.lock on the tests fork
  now carries the pin — committed as part of `1ab8655`).
- Headless Chromium needs the forced `en-US` locale (the lane kit already
  does this in `open_page`).

## Deviations

1. **Gate default is `ask` for the bridge** (env `AGENT_TOOL_APPROVAL_MODE`),
   not a per-chat `tool_approval_mode` read. Reason: trunk's effective mode is
   `full` unless `chat.tool_permissions.enable` is switched on, so reading the
   metadata param first would have left lane 4 ungated at a stock boot. The
   param-first behavior is listed as a follow-up.
2. **Lane kit updates committed outside the PR branch.** The lane scripts and
   the harness mock live in `LiveSparks/open-webui-tests` (order 6 boundary is
   the open-webui repo; the tests fork is the sanctioned home for harness
   changes). I changed there:
   - `harness/upstream.py` — task-template JSON answers (`task_reply_for`); the
     prior "ok" fallback could never satisfy title/tags/follow-up parsing.
   - lane 4's selector: the card buttons are the trunk card's **"Allow"/"Deny"**
     (`ToolCallDisplay`, i18n'd); the lane script's `name="Approve"` can never
     match. Script updated to `.tool-call-allow-button`.
   - lane 8: boot port now reads the shared `sidecar` fixture (8943 was
     hardcoded against a fixture booting 8995 → every run died with
     "agent sidecar unreachable"), and the tags assert now reads meta from the
     response envelope (`GET /api/v1/chats/{id}` returns meta as a sibling of
     `chat`, not inside the blob — its old read could never see tags).
   - parity module rework on branch `agent-event-bridge-parity` (pushed).
3. **`middleware.py` `pending_assistant_message` branch**: agent-model resume
   turns skip `resume_tool_calls` entirely (fall through to generation). Every
   other model keeps the old flow verbatim.
4. I touched no `src/` and no packaging files; scope stayed at
   `routers/agent.py`, `utils/chat.py`, `utils/middleware.py`, and the sidecar
   files the fixes need (plus their specs).

## Suggested follow-ups

1. Read the per-chat `tool_approval_mode` (with trunk's
   `chat.tool_permissions.enable` gate) in `_delivery_mode` once the operator
   wants chat-level control over the agent gate.
2. `request:user_input` (ask_user-style answers) should ride the same
   interact route; the sidecar gate currently carries approve/reject only, and
   pi's only user-input surface is still the tool-call hook.
3. `resolve_tool_call_output`'s transient `queued`/`approved` state is visible
   after a mid-pause reload (the card shows "Executing..." until the run
   finalizes); a follow-up could refresh the card from the gate's live state.
4. The short-reply throughput gap (123 vs 335 t/s on seven-token replies)
   predates this round; worth a look if a short-turn latency budget lands.
5. Lane 10's script could grow a second variant booted with
   `AGENT_TOOL_APPROVAL_MODE=full` so both stop stories (mid-tool race and
   mid-gate drop) stay asserted.
