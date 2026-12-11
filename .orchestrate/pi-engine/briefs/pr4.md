# PR4 brief — Tool bridge onto pi

You are the owner agent for PR4. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. Read the plan
of record `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Tool bridge
onto pi (PR4)", plus the decisions it cites (issue 7, the tool bridge
decision). Work in poteto style (`/poteto-mode`). The plan section is
authoritative; this brief restates it.

## State you inherit

PR1, PR2, and PR3 are merged. Trunk is the fork's `dev` branch (order 17). It
carries the working sidecar, the no-local-model packaging, and the agent event
bridge in `backend/open_webui/routers/agent.py` with approvals shipping
default `full` (`AGENT_TOOL_APPROVAL_MODE=ask` opts into the card). The
scripted agent fixture from PR2 lives at `/tmp/pr2-agentdir` (models.json
provider `scripted`, model `test`, inert baseUrl; auth.json `{}`); if it is
gone, rebuild it per the samples in `evidence-pr2/`. The tests fork is
`LiveSparks/open-webui-tests` with the parity harness from PR3
(`integration/chat/agent_event_bridge.py` on branch `agent-event-bridge-parity`).
Known trunk context: issue 32 (steer-after-run-end 409) is being fixed on
`dev`; rebase onto current `origin/dev` at code-ready and confirm
`git merge-tree` clean.

## GOAL

Land PR4: the sidecar reaches Open WebUI's own capabilities through a loopback
MCP server instead of guessing, opened as a PR that stops at code-ready for
the root's lanes and verdict.

## SCOPE

May write: `backend/open_webui/loopback_mcp.py` (new), `sidecar/src/session.ts`,
`backend/open_webui/utils/tools.py`, and the parity module
`integration/chat/agent_tool_bridge.py` on the tests fork. Nothing else. Any
other file a contract gap forces you to touch, agree it in your report
instead of editing silently.

## BUILD (plan boxes)

- `loopback_mcp.py` hosts the loopback MCP server per the tool bridge decision
  (issue 7): memory, knowledge base, chat files, web search, image generation,
  `execute_code`, the Tools module registry, and the MCP relay.
- Auth through a short-TTL signed session binding. Credentials never leave
  Open WebUI; the sidecar learns no machine URL, key, or credential (order 8).
- Exposure follows the bridge decision: the everyday spine is direct, big
  inventories stay deferred, code-mode is on, mutating memory tools go out
  unguarded with ownership scoping only.
- `sidecar/src/session.ts` consumes the loopback server per session through
  the MCP extension config.
- `tools.py` gains the sync-tool offload guard carried from the local patch
  (`asyncio.to_thread` around plain-Python tool functions), closing the
  sync-tool deadlock noted in the map.
- Tool results stream back into the envelope in the shapes the frontend
  already renders.

## VERIFY, unit

New parity module `integration/chat/agent_tool_bridge.py` asserts each
bridged family through the scripted provider, the signed binding, and the
denial path. Run
`OPEN_WEBUI_SOURCE_DIR=$PWD/backend DATA_DIR=/tmp/scratch/data STATIC_DIR=/tmp/scratch/static WEBUI_SECRET_KEY=test python -m pytest integration/chat/agent_tool_bridge.py -q`
from the tests fork clone, and re-run the PR3 module to prove no regression.

## VERIFY, live

The plan's ten live lanes run at the code-ready head via the root's swarm, not
by you. Your job is to make every lane runnable and to prove the headline
behaviors yourself in the browser: a web-search tool call with citations in
one turn, and the agent reading an attached chat file through the bridge and
citing it. No docker on this machine; lanes are wheel-path first
(`backend/start.sh` or the packaged `open-webui serve`).

## VERIFY, perf

The perf lane (sidecar roundtrip per bridged tool call in ms, trunk's direct
Python execution vs head's loopback route, 100 scripted calls, fail over
trunk by more than 100 ms on the median) runs via the root's swarm. Record
nothing yourself unless your lane setup changes the measurement story; say so
if it does.

## PR MECHANICS

Branch `feat/loopback-tool-bridge` off current `origin/dev`. Checks before the
PR-facing push: `ruff format --check backend` plus `pylint backend/` (via
`uvx --with pylint pylint@3`, `-E` with `E0401` disabled), sidecar lint and
typecheck from `sidecar/package.json` since you touch session.ts, `npm run
lint` plus `npm run check` only if you touch `src/`. Open ready, never draft:
`gh pr create --repo LiveSparks/open-webui --base dev` (order 17: PRs target
`dev`). PR body per `poteto-mode/playbooks/opening-a-pr.md`. Run `/no-comments`
before review; manual deslop pass on each commit if `/deslop` is not
loadable. Rebase onto current `origin/dev` before the code-ready report and
confirm `git merge-tree` clean. Do not merge. The root runs the lanes and the
independent verdict; bugbot triage, a final rebase at merge prep, and the
squash-merge follow the verdict per the plan's Merge section.

## TIMEBOX

10 hours wall clock. On expiry, push what exists, report PARTIAL with what
remains and which build boxes are unchecked.

## LANE NOTES (box constraints, carried from PR3)

- Machine: 12 GB RAM, 80 GB disk, no docker (do not reinstall).
- One build at a time, and `NODE_OPTIONS=--max-old-space-size=5120` before any
  root npm/uv build.
- Python side: `.venv` via `uv sync --frozen --no-install-project -p 3.11`.
- Headless Chromium needs forced locale en-US.
- Screenshots you take for your own headline proofs go to
  `/tmp/swarm-pr4/owner/<slug>.png`; the root's lane evidence joins them later.
- Your worktree is yours; coordinate nothing with sibling worktrees. One
  writer per worktree.
