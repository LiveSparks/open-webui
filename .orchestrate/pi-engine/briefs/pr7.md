# PR7 brief — Code execution through execute_code

You are the owner agent for PR7. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. The plan of
record is `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Code
execution through execute_code (PR7)"; it is authoritative and restates the
files, build boxes, the ten live lanes, the perf rule, and your review gate.
Cited decision: issue 11 (code interpreter). Work in poteto style
(`/poteto-mode`).

## State you inherit

PR1 through PR4 are merged on the fork's `dev` branch (order 17). The loopback
tool bridge is on trunk; `execute_code` already bridges through it
(`DIRECT_EXPOSURE_TOOLS`), and the bridge returns tool results in the shapes
the frontend renders. PR4's parity kit on the tests fork includes a fake
Jupyter kernel you can extend. Harness at `/tmp/open-webui-tests`, lane-kit
line `agent-tool-bridge-parity`. Scripted fixture `/tmp/pr2-agentdir`.

## GOAL

Land PR7: bridged `execute_code` results render as the native
`open_webui:code_interpreter` item ("Analyzed" block) with streamed deltas,
stdout, stderr, result, and base64 image extraction, opened as a merge-ready
PR that STOPS at the operator's review gate.

## SCOPE

May write: `sidecar/src/codeInterpreter.ts` (new), the translation surface in
`backend/open_webui/routers/agent.py`, and the parity module
`integration/chat/agent_code_interpreter.py` on the tests fork. A prompt-head
phase-1 section may ride the translation per the plan. Nothing else. Forced
gaps are agreed in your report, never edited silently.

## BUILD and VERIFY

The plan section is authoritative: native item shapes with streamed code
deltas, stdout, stderr, result, image extraction; the phase-1 prompt-head
section telling the agent which surface it used, where it runs, and how
isolated the effects are; pyodide rides the bridge's browser `execute:python`
event-call on direct connections, Jupyter is the server surface otherwise.
Verify, unit: parity module `agent_code_interpreter.py` (item shapes, deltas,
image extraction). Verify, live and perf: the root's swarm; your headline
proof is the "Analyzed" block with code, output, and an inline image in the
browser.

## REVIEW GATE (binding)

This PR is review-gated. After code-ready and the root's clean verdict, copy
the lane 3 and lane 10 screenshots into `docs/plan/reviews/pr7-review-<slug>.png`,
record a 30 to 60 second video of one run streaming as
`docs/plan/reviews/pr7-review.mp4`, and the root posts them in chat. The
merge waits for the operator's click.

## PR MECHANICS

Branch `feat/agent-code-interpreter` off current `origin/dev`. Checks before
the PR-facing push: `ruff format --check backend` plus `pylint backend/` (via
`uvx --with pylint pylint@3`, `-E` with `E0401` disabled), sidecar lint and
typecheck (you touch it). Open ready, never draft, base `dev` (order 17).
Rebase onto current `origin/dev` before the code-ready report, `git
merge-tree` clean. Do not merge.

## TIMEBOX

10 hours wall clock; on expiry push what exists and report PARTIAL.

## LANE NOTES

12 GB RAM, no docker (never reinstall). One build at a time,
`NODE_OPTIONS=--max-old-space-size=5120` before any root build. Python env
`uv sync --frozen --no-install-project -p 3.11`. Harness env needs BOTH
`OPEN_WEBUI_CHECKOUT=<checkout root>` and
`OPEN_WEBUI_SOURCE_DIR=<root>/backend`. `pkill -f '[o]penai_fake'` before
boots; boot guard fails fast on squatters. Headless Chromium needs locale
en-US. Screenshot proofs to `/tmp/swarm-pr7/owner/<slug>.png`. One writer per
worktree.
