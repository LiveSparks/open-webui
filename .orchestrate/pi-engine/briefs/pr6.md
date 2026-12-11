# PR6 brief — Hand the model, keys, and headers to pi each turn

You are the owner agent for PR6. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. The plan of
record is `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Hand the
model, keys, and headers to pi each turn (PR6)"; it is authoritative and
restates the files, build boxes, the ten live lanes, and the perf rule. Cited
decisions: issue 22 (model handoff), issue 23 (headers), issue 20 (effort).
Work in poteto style (`/poteto-mode`).

## State you inherit

PR1 through PR4 are merged on the fork's `dev` branch (order 17). The event
bridge and the loopback tool bridge are on trunk; the sidecar consumes the
loopback MCP server per session (see `sidecar/src/session.ts` after PR4) and
bindings carry chat/user/model claims. The parity harness runs from
`/tmp/open-webui-tests` on branch `agent-tool-bridge-parity` as the lane-kit
line. The scripted fixture `/tmp/pr2-agentdir` may need a rebuild per
`evidence-pr2/` samples.

## GOAL

Land PR6: every turn's model, provider synthesis, and header map resolve
fresh in OWUI and hand to pi, with keys never leaving OWUI, opened as a PR
that stops at code-ready for the root's lanes and verdict.

## SCOPE

May write: `sidecar/src/providers.ts` (new),
`backend/open_webui/routers/agent_runtime.py` (new),
`backend/open_webui/utils/payload.py`, and the parity module
`integration/chat/agent_model_handoff.py` on the tests fork. Nothing else. A
forced contract gap (likely `sidecar/src/session.ts` or `config.ts`) is
agreed in your report, never edited silently.

## BUILD and VERIFY

The plan section is authoritative: everything resolves fresh per message;
built-in provider pair when pi ships it, synthesized custom provider entry
otherwise; the sidecar never holds a key (order 8); attribution headers
override pi's own templates; a mid-turn model change is the next turn;
thinking-effort levels come from pi catalogs onto model metadata riding the
`effort` param into between-turn state; Chat Controls params cross through
pi's payload-rewrite hook. Verify, unit: parity module
`agent_model_handoff.py` (model transport, key rotation, header maps, effort
levels, mid-chat switch) with the harness command. Verify, live and perf: the
root's swarm; your headline proofs in the browser are the picker switch
changing the next turn's provider requests and the effort control changing
the request the scripted provider records.

## PR MECHANICS

Branch `feat/agent-providers` off current `origin/dev`. Checks before the
PR-facing push: `ruff format --check backend` plus `pylint backend/` (via
`uvx --with pylint pylint@3`, `-E` with `E0401` disabled), sidecar lint and
typecheck (you touch it), `npm run lint`/`check` only if you touch `src/`.
Open ready, never draft, base `dev` (order 17). Rebase onto current
`origin/dev` before the code-ready report, `git merge-tree` clean. Do not
merge; the root runs lanes, verdict, bugbot triage, and the squash-merge.

## TIMEBOX

10 hours wall clock; on expiry push what exists and report PARTIAL.

## LANE NOTES

12 GB RAM, no docker (never reinstall). One build at a time,
`NODE_OPTIONS=--max-old-space-size=5120` before any root build. Python env
`uv sync --frozen --no-install-project -p 3.11`. Harness env needs BOTH
`OPEN_WEBUI_CHECKOUT=<checkout root>` and
`OPEN_WEBUI_SOURCE_DIR=<root>/backend`. `pkill -f '[o]penai_fake'` before
boots; boot guard fails fast on squatters; setup failures leak fakes.
Headless Chromium needs locale en-US. Screenshot proofs to
`/tmp/swarm-pr6/owner/<slug>.png`. Your worktree is yours; one writer per
worktree.
