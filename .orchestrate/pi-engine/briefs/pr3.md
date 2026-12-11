# PR3 brief — Splice the event bridge

You are the owner agent for PR3. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. Read the plan
of record `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Splice the
event bridge (PR3)", plus the decisions it cites: issue 6 (event bridge),
issue 27 + ADR 0005 (inlet/outlet contract), issue 4 (chat events inventory),
issue 25 (parity), issue 29 + ADR 0006 (eviction). Work in poteto style
(`/poteto-mode`). The plan section is authoritative; this brief restates it.

## State you inherit

PR1 and PR2 merged: trunk carries the working sidecar shipped in every
install shape. Trunk is the fork's `dev` branch (standing order 17); its tip
is `39fe70d05`. Start from current `origin/dev`. The `open-webui/tests` fork
already exists at `LiveSparks/open-webui-tests`. The scripted agent fixture
from PR2 lives at `/tmp/pr2-agentdir` (models.json provider `scripted`, model
`test`, inert baseUrl; auth.json `{}`); if it is gone, rebuild it per the
samples in `/root/open-webui/.orchestrate/pi-engine/evidence-pr2/`.

## GOAL

Land PR3: a chat in the browser runs on the sidecar through the event bridge
with ordinary streaming, stop, steer, approvals, and edit-resend, opened as a
merge-ready PR that stops at the operator's review gate.

## SCOPE

May write: `backend/open_webui/routers/agent.py` (new), `backend/open_webui/utils/middleware.py`, `backend/open_webui/utils/chat.py`, `backend/open_webui/socket/main.py` (only where the envelope contract needs it), `src/lib/components/chat/Chat.svelte` (only after the steering endpoint exists), and the parity module in `LiveSparks/open-webui-tests`. Nothing else. No packaging files, no `sidecar/` unless the bridge exposes a contract gap — and if so, agree it in your report rather than editing silently.

## BUILD (plan boxes)

- The translator in `routers/agent.py` turns pi-native SSE into the Socket.IO `events` envelope with `chat:completion` Responses-style output items per issue 6, reusing `get_event_emitter` so status, citations, files, and errors keep their shapes.
- `upsert_message_to_chat_by_id_and_message_id`, `save_response_stream`, and the task registry in `backend/open_webui/tasks.py` stay loop-owned Python.
- Stop posts to the sidecar `abort` route and flushes with a `done` frame. Steering posts to the steer route; the UI change lands in PR10.
- Edit-resend calls the sidecar fork-or-restore route per issue 27 and ADR 0005. Inlet runs in Python before the sidecar prompt on the prompt head plus the new turn, with history omitted from its payload. Outlet mutates only the persisted copy.
- Approvals and `request:user_input` ride the translator's interaction callbacks; title, tags, and follow-ups keep their `background_tasks_handler` plumbing.
- The prompt head from `process_chat_payload` hands off wholesale to the sidecar per issue 4.
- Fork `open-webui/tests` is done (`LiveSparks/open-webui-tests`); add the event-translation module on the harness; mapped chat modules run script-first on trunk and head through one harness with a zero-edit rule per issue 25.
- Session eviction per issue 29. The in-memory session registry is a cache over the JSONL, never the source of truth. Evict a session 15 minutes after its last turn ends, with a hard cap of 50 loaded sessions evicted LRU-first. Never evict a session with a running or queued turn, and never a parent while it has background children alive. Eviction deletes the registry entry; the next message rebuilds from JSONL and must land with any between-turn state restored from the chat record, not lost.

## VERIFY, unit

New parity module `integration/chat/agent_event_bridge.py` asserts the envelope output items, the stop path, steering, edit-resend fork, and error frames against the scripted provider. Run `OPEN_WEBUI_SOURCE_DIR=$PWD/backend DATA_DIR=/tmp/scratch/data STATIC_DIR=/tmp/scratch/static WEBUI_SECRET_KEY=test python -m pytest integration/chat/agent_event_bridge.py -q`. Plus the registry eviction spec: idle-TTL eviction, the 50-cap LRU order, the running-and-children guards, and rebuild-from-JSONL preserving prior context and between-turn state.

## VERIFY, live

The plan's eleven live lanes run at the code-ready head via the root's swarm, not by you. Your job is to make every lane runnable and to prove the headline behaviors yourself: a scripted chat answers in the browser with the ordinary streaming bubble, sources, and status pills, and the chat record persists with the message id so reload keeps history. No docker on this machine; lanes are wheel-path first (`backend/start.sh` or the packaged `open-webui serve`).

## VERIFY, perf

The perf lane (first-token latency and tokens/s, trunk vs head, interleaved fifty-turn probe) runs via the root's swarm. Record nothing yourself unless your lane setup changes the measurement story; say so if it does.

## PR MECHANICS

Branch `feat/agent-event-bridge` off current `origin/dev`. Checks before the PR-facing push: `ruff format --check backend` plus `pylint backend/` (pylint via `uvx --with pylint pylint@3`, `-E` with `E0401` disabled), `npm run lint` plus `npm run check` for the one Svelte file, and sidecar lint/typecheck only if you touch it. Open ready, never draft: `gh pr create --repo LiveSparks/open-webui --base dev` (order 17: PRs target `dev`). PR body per `poteto-mode/playbooks/opening-a-pr.md`. Run `/no-comments` before review; manual deslop pass on each commit if `/deslop` is not loadable. Rebase onto current `origin/dev` before the code-ready report and confirm `git merge-tree` clean. Do not merge. The operator review gate (screenshots, video, click) happens after your code-ready report; the root assembles those from the lanes. Then stop and report.

## TIMEBOX

10 hours wall clock. On expiry, push what exists, report PARTIAL with what remains and which build boxes are unchecked.

## LANE NOTES (box constraints, 2026-10-27)

- Machine: 12 GB RAM, 80 GB disk, no docker (purged; do not reinstall, PR3 needs none).
- One build at a time, and `NODE_OPTIONS=--max-old-space-size=5120` before any root npm/uv build (the frontend svelte build dies below 5 GB heap).
- Python side: `.venv` via `uv sync --frozen --no-install-project -p 3.11`.
- Screenshots you take for your own headline proofs go to `/tmp/swarm-pr3/owner/<slug>.png`; the swarm's lane evidence joins them later.
