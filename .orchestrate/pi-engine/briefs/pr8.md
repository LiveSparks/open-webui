# PR8 brief — Day-one feature wiring on the prompt head

You are the owner agent for PR8. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. The plan of
record is `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Day-one
feature wiring on the prompt head (PR8)"; it is authoritative and restates
the files, build boxes, the ten live lanes, and the perf rule. Cited
decision: issue 2 (day-one tier). Work in poteto style (`/poteto-mode`).

## State you inherit

PR1 through PR4 are merged on the fork's `dev` branch (order 17). The prompt
head from `process_chat_payload` hands off wholesale to the sidecar per the
PR3 splice in `backend/open_webui/utils/middleware.py`; the bridge and the
tool bridge are on trunk. Parity harness at `/tmp/open-webui-tests`, lane-kit
line `agent-tool-bridge-parity`. Scripted fixture `/tmp/pr2-agentdir`.

## GOAL

Land PR8: the day-one-tier surfaces that ride the prompt head (voice prompt
and spoken-transcript merge, memory injections, web search results, skills
and terminal AGENTS.md) reach pi's turn unchanged, opened as a PR that stops
at code-ready for the root's lanes and verdict.

## SCOPE

May write: `backend/open_webui/utils/middleware.py` at `process_chat_payload`,
`backend/open_webui/utils/voice.py`, the `backend/open_webui/retrieval/web`
handlers the pre-loop code already drives, and the parity module
`integration/chat/agent_prompt_head.py` on the tests fork. Nothing else. A
forced gap is agreed in your report, never edited silently.

## BUILD and VERIFY

The plan section is authoritative: complete the day-one tier surfaces that
ride the prompt head; anything the tier rules fall-back, verify-only, or out
of scope keeps exactly its old behavior and gets NO new bridge work. Verify,
unit: parity module `agent_prompt_head.py` asserting the prompt head OWUI
sends for the must-tier scenarios, diffed against trunk's assembled head on
the same fixture. Verify, live and perf: the root's swarm; your headline
proof is a voice STT turn answering and merging its transcript like trunk
does.

## PR MECHANICS

Branch `feat/agent-prompt-head` off current `origin/dev`. Checks before the
PR-facing push: `ruff format --check backend` plus `pylint backend/` (via
`uvx --with pylint pylint@3`, `-E` with `E0401` disabled). Open ready, never
draft, base `dev` (order 17). Rebase onto current `origin/dev` before the
code-ready report, `git merge-tree` clean. Do not merge.

## TIMEBOX

10 hours wall clock; on expiry push what exists and report PARTIAL.

## LANE NOTES

12 GB RAM, no docker (never reinstall). One build at a time,
`NODE_OPTIONS=--max-old-space-size=5120` before any root build. Python env
`uv sync --frozen --no-install-project -p 3.11`. Harness env needs BOTH
`OPEN_WEBUI_CHECKOUT=<checkout root>` and
`OPEN_WEBUI_SOURCE_DIR=<root>/backend`. `pkill -f '[o]penai_fake'` before
boots; boot guard fails fast on squatters. Headless Chromium needs locale
en-US. Screenshot proofs to `/tmp/swarm-pr8/owner/<slug>.png`. One writer per
worktree.
