# PR5 brief — Bind local tools to the selected machine

You are the owner agent for PR5. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. The plan of
record is `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Bind local
tools to the selected machine (PR5)"; it is authoritative and restates the
files, build boxes, the ten live lanes, and the perf rule. Cited decisions:
issue 8 (machine binding) and ADR 0002. Work in poteto style (`/poteto-mode`).

## State you inherit

PR1 through PR4 are merged on the fork's `dev` branch (order 17). Trunk
carries the sidecar, the event bridge, and the loopback tool bridge
(`backend/open_webui/loopback_mcp.py`, signed short-TTL bindings minted in
`routers/agent.py` per turn). Two PR4 facts bind you: the bridge's
`DIRECT_EXPOSURE_TOOLS` is where new direct tools are declared, and the
binding claims carry chat/user/model/tool_ids/files/features. The parity
harness on the tests fork (`LiveSparks/open-webui-tests`) runs from
`/tmp/open-webui-tests` with branch `agent-tool-bridge-parity` as the lane-kit
line; your module joins it. The scripted fixture `/tmp/pr2-agentdir` may need
a rebuild per `evidence-pr2/` samples.

## GOAL

Land PR5: pi's `bash`, `read`, `edit`, `write` built-ins rebind as
`customTools` to the chat's selected machine through an OWUI loopback
executor, with the sidecar learning no machine URL or key, opened as a PR
that stops at code-ready for the root's lanes and verdict.

## SCOPE

May write: `sidecar/src/machineTools.ts` (new),
`backend/open_webui/routers/agent_machines.py` (new),
`backend/open_webui/utils/terminals.py`,
`backend/open_webui/routers/models.py`, and the parity module
`integration/chat/agent_machine_binding.py` on the tests fork. Nothing else.
A forced contract gap outside these files is agreed in your report, never
edited silently.

## BUILD and VERIFY

The plan section is authoritative: per-turn machine binding resolved
server-side from chat metadata, fail-closed when the machine is gone, session
cwd a per-chat directory on the machine, calls routed sidecar to the OWUI
loopback executor into `execute_tool_server`, one machine at a time re-resolved
each turn, admin-configured machines only. Verify, unit: parity module
`agent_machine_binding.py` (executor route, fail-closed, cwd reuse, per-turn
re-resolution) with the harness command from the plan. Verify, live and perf:
the root's swarm runs the ten lanes and the perf probe; your job is headline
proofs yourself in the browser (a bash command lands on the selected machine;
no machine means the local tools are absent without erroring) and lanes that
your setup cannot make runnable get named in your report.

## PR MECHANICS

Branch `feat/agent-machines` off current `origin/dev`. Checks before the
PR-facing push: `ruff format --check backend` plus `pylint backend/` (via
`uvx --with pylint pylint@3`, `-E` with `E0401` disabled), sidecar lint and
typecheck (you touch it), `npm run lint`/`check` only if you touch `src/`.
Open ready, never draft: `gh pr create --repo LiveSparks/open-webui --base
dev` (order 17). Rebase onto current `origin/dev` before the code-ready
report, `git merge-tree` clean. Do not merge; the root runs lanes, verdict,
bugbot triage, and the squash-merge per the plan's Merge section.

## TIMEBOX

10 hours wall clock; on expiry push what exists and report PARTIAL.

## LANE NOTES

12 GB RAM, 80 GB disk, no docker (never reinstall). One build at a time,
`NODE_OPTIONS=--max-old-space-size=5120` before any root build. Python env
`uv sync --frozen --no-install-project -p 3.11`. The parity harness env needs
BOTH `OPEN_WEBUI_CHECKOUT=<checkout root>` and
`OPEN_WEBUI_SOURCE_DIR=<root>/backend`; without the first the sidecar boot
cds to a missing `sidecar` dir. `pkill -f '[o]penai_fake'` before boots; the
boot guard fails fast on squatted fake ports and setup failures leak fakes.
Headless Chromium needs locale en-US. Screenshot proofs to
`/tmp/swarm-pr5/owner/<slug>.png`. Your worktree is yours; one writer per
worktree.
