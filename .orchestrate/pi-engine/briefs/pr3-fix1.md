# PR3 fix round 1 — lane 8 defect, lane 4 route, one guard

You are the owner agent for PR3, fix round 1. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md`. Work in poteto style
(`/poteto-mode`). This round consolidates: the original brief
`/root/open-webui/.orchestrate/pi-engine/briefs/pr3.md`, the lane report
`/root/open-webui/.orchestrate/pi-engine/evidence-pr3/REPORT.md`, and the
directives below. The plan section "Splice the event bridge (PR3)" stays
authoritative.

## State you inherit

PR 31 open ready against `dev` at head `fe9fcfd81`, branch
`feat/agent-event-bridge`, checkout `/tmp/pr3-work`. Lanes: 9/11 pass, perf
passes both rules, but the lane run returned a NO verdict on two failures and
the ledger row `verifier-failed` stands against that SHA. Your fixes move the
head; the row voids and a fresh verification round re-runs.

## FIX 1 — lane 8 (real bridge defect, must fix)

Background tasks (title, tags, follow-ups) route through
`generate_chat_completion`, hit the new agent dispatch, and start sidecar
sessions: they fork the chat's session to zero turns, never consume the SSE
stream, and leave the session rolled empty. Tags and follow-ups never arrive.
Root cause: the agent dispatch in `utils/chat.py` cannot distinguish an
internal Python task call from a user-facing chat turn. Fix at the root so
task-registry calls keep their loop-owned Python path and never touch the
sidecar, per the plan box "title, tags, and follow-ups keep their
`background_tasks_handler` plumbing". A scattered conditional at each task
call site is not the fix; the dispatch needs one decision that is true only
for real chat turns.

## FIX 2 — lane 4 (missing interaction route, must fix)

Approvals and `request:user_input` ride the translator's envelope channel,
but the sidecar has no interaction route, so a scripted tool call auto-runs
and no approval card appears. Implement the sidecar interaction route plus
the translator wiring so an approval request surfaces as the
`chat:completion` interaction item, the browser's approve/deny reaches the
sidecar, and the run resumes with the answer. This is in PR3's plan scope
("Approvals and `request:user_input` ride the translator's interaction
callbacks").

## FIX 3 — minor guard (fold in, one line class)

With empty `metadata.chat_id` the bridge posts `chatId: ""` and the sidecar
answers 500. Guard the boundary: reject with a clean 400 before the session
lookup.

## Constraints

- Scope: same as the original brief (`routers/agent.py`, `utils/chat.py`,
  `utils/middleware.py`, the Chat.svelte steering change only if it was
  already in, sidecar files the two fixes need, the parity module on the
  tests fork). No packaging files, no PR10 UI work.
- Same PR 31, pushed as new commits to `feat/agent-event-bridge`. Do not
  rebase, do not merge, keep the PR ready. Rebase onto `origin/dev` only if
  `git merge-tree` shows a trunk conflict.
- Checks before push: `ruff format --check backend`, `pylint -E --disable=E0401 backend/`
  (56 pre-existing errors is the baseline, add zero), sidecar lint/typecheck/build,
  the 21 eviction specs plus any new specs, and the parity module
  (`integration/chat/agent_event_bridge.py` — extend it to cover the approval
  card path and the task-path fix).
- Environment facts from the lane round: the scratch venv needs
  python-socketio pinned at 5.16.2 (5.17 broke Redis-enabled boots);
  headless Chromium needs a forced locale `en-US` or the i18n crashes; the
  scripted fixture is `/tmp/pr2-agentdir`; `NODE_OPTIONS=--max-old-space-size=5120`
  before any root build, one build at a time.

## Verification you must run before reporting

Lane 4 and lane 8 re-run to PASS at your new head, plus a smoke re-run of
lanes 1 and 2 (the dispatch change touches every turn's path). For lanes 3,
5, 6, 7, 9, 10, 11 report a carry-over claim: name the fix's files and say
why the lane's path is untouched; the coordinator accepts or rejects each
claim. Re-run the perf probe at the new head (fifty-turn interleaved, same
rules: first-token +300 ms, throughput 0.90x). Save new screenshots to
`/tmp/swarm-pr3/fix1/<slug>.png`.

## TIMEBOX

6 hours wall clock. On expiry, push what exists, report PARTIAL with the per-fix
state.

## REPORT

Status, branch, new head SHA, PR link, per-fix verdict, what you ran (exact
commands), carry-over claims per lane, deviations, suggested follow-ups.
