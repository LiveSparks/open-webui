# PR1 brief — Sidecar scaffold

## GOAL
Land PR1: a Node/TypeScript sidecar in `sidecar/` that wraps the pi coding agent SDK, exposes session lifecycle over HTTP with pi-native SSE, proves the custom-tool bridge seam with an echo tool, and opens as a merge-ready PR on `LiveSparks/open-webui` with unit, live-boot, and perf evidence recorded.

## SCOPE
- May write: `sidecar/**` in the open-webui repo. Nothing else in that repo. No `Dockerfile`, no `backend/`, no `src/` (those belong to later PRs).
- May also write to the new tests fork `LiveSparks/open-webui-tests` (see CONTEXT) to add a scripted OpenAI-shaped provider fake and boot helpers the live lanes need. The zero-edit rule holds: the existing 78 integration and 128 browser modules must not be modified.

## CONTEXT
- Plan of record: `docs/plan/pi-engine-plan.md`, section "Sidecar scaffold (PR1)". Read it in full; the boxes below restate it but the plan is authoritative.
- Read first: `GLOSSARY.md`, `docs/adr/0001-event-bridge-translates-in-python.md`, `docs/research/sidecar-packaging.md`.
- Embedding decision, GitHub issue 3 on `LiveSparks/open-webui`: embed via `createAgentSession` and `session.subscribe`. One pi session per chat id, session files under `DATA_DIR/agent_sessions/<chat_id>/` (env `AGENT_SESSIONS` naming per plan's "You see" box), JSONL resume, `abort()` support.
- Lifecycle decision, issue 9: one shared sidecar process serves many chats concurrently; sessions are independent.
- ADR 0001: the sidecar emits pi-native SSE only. Translation into the OWUI Socket.IO envelope happens in Python in PR3. Do not build envelope translation now.
- The parity tests repository is not yet forked. Fork `open-webui/tests` into `LiveSparks/open-webui-tests` (gh repo fork) before your live-boot work, and put the scripted provider fake there.

## BUILD (from the plan, all boxes)
- `sidecar/package.json` with exact-pinned `pi-coding-agent` SDK dependencies and a committed lockfile. `sidecar/tsconfig.json`, `sidecar/src/index.ts`, `sidecar/src/config.ts`, `sidecar/src/session.ts`, `sidecar/src/http.ts`, `sidecar/vitest.config.ts`, unit specs.
- `config.ts` reads `AGENT_SIDECAR_*` environment variables, holds a version string, refuses to start on incomplete setup.
- `session.ts` wraps `createAgentSession` + `session.subscribe`, one session per chat id, JSONL on disk, resume, `abort()`.
- `http.ts` exposes `POST /sessions`, `POST /sessions/{chat}/prompt`, `POST /sessions/{chat}/steer`, `POST /sessions/{chat}/abort`, `GET /health` with a version handshake, pi-native SSE on the prompt response.
- A `customTools` echo tool proves the bridge seam end to end.
- You-see evidence: `curl localhost:PORT/health` prints the sidecar version; a prompt POST streams a reply frame then a `done` frame; `AGENT_SESSIONS/<chat_id>` shows JSONL on disk.

## VERIFY
- Unit: `sidecar/spec/session.spec.ts` covers create, prompt echo, resume from disk, abort, and the echo custom tool. Run `npx vitest run` in `sidecar/`. Paste the summary into the PR body.
- Live lanes and the perf probe run at the code-ready head, driven by the root coordinator's swarm, not by you. Your job is to make them runnable: the fake provider, a boot script or documented commands per the plan's boot recipe, and a `README` in the fork's new module directory explaining how a lane boots the sidecar. Do not run the ten lanes yourself.
- Repo checks before the PR-facing push: sidecar lint and typecheck from `sidecar/package.json`.

## PR MECHANICS
- Branch `feat/pi-sidecar` off `main`. Commit liberally; order commits to tell the story.
- Open ready, never draft: `gh pr create --repo LiveSparks/open-webui --base main`.
- PR body per `poteto-mode/playbooks/opening-a-pr.md`: `## Why`, `## What changed`, `## Scope`, `## Tradeoffs`, `## Blast Radius`, `## Verification`. Include the vitest summary and the you-see evidence (health output, frame log, JSONL path).
- Run `/deslop` before each commit, `/no-comments` before review.
- After opening, rebase onto current trunk, confirm `git merge-tree` is clean, and report the code-ready head SHA. Then stop and report. Do not merge; the root's swarm verdict gates the merge, and a fresh owner round carries the merge order.

## TIMEBOX
8 hours of wall clock. On expiry, push what exists, open the PR if the scaffold is honest, and report partial status with what remains.

## FORBIDDEN
No `gt`. No rebase of branches other than your own. No force-push. No edits outside SCOPE. No real provider keys anywhere; the fake provider only. No changes to the 78 integration or 128 browser modules in the tests fork. Do not translate pi events into the OWUI envelope (that is PR3). Do not build packaging, Docker, or start.sh changes (that is PR2).

## REPORT
Status (CODE-READY / BLOCKED / PARTIAL), branch, head SHA, PR link, the exact commands you ran and their outcomes, the fork URL, any deviation from this brief with its reason, and suggested follow-ups.

## STANDING
Read `/root/open-webui/.orchestrate/pi-engine/preferences.md` and obey every line. It is pasted into every spawn and resume of this program; you are no exception.
