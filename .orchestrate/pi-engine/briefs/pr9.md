# PR9 brief — Sub-agents run on pi

You are the owner agent for PR9. Read your standing orders at
`/root/open-webui/.orchestrate/pi-engine/preferences.md` first. The plan of
record is `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Sub-agents
run on pi (PR9)"; it is authoritative and restates the files, build boxes, the
ten live lanes, the perf rule, and your review gate. Cited decisions: issue 10
(sub-agent mapping), issue 18 (delegation mechanics), issue 29 (eviction
inherited from PR3). Work in poteto style (`/poteto-mode`).

## State you inherit

PR1 through PR6 are merged on the fork's `dev` branch (order 17). Trunk head
`7b01f189e`. On trunk you inherit: the sidecar, the event bridge, the loopback
tool bridge (`DIRECT_EXPOSURE_TOOLS` in the bridge), the machine binding
(AGENTS machines + rebound built-ins, per-chat cwd), and the per-turn model/key
handoff (envelope with `keyUrl`, built-in or synthesized provider). There is no
eviction policy in the sidecar's registry — PR3 shipped resume-from-JSONL; the
TTL/LRU eviction ticket (29) resolution is written in ADR 0006 on `dev` but has
NOT landed yet, and this PR inherits that policy for parents and children (see
Build boxes).

The parity harness lives on the tests fork (`LiveSparks/open-webui-tests`).
Fetch its branches fresh this session. Your unit lane runs from the
`agent-tool-bridge-parity` branch (or `kit-lane-hardening`, its current
head that carries the kit fixes). Kit conventions from PR3-PR6 rounds:

- The parity pytest boots the sidecar from `OPEN_WEBUI_CHECKOUT` and waits for
  its `/health`; the machine lanes use `serving_terminal()` from
  `harness.terminal_server`, the machine registry config POSTs
  `TERMINAL_SERVER_CONNECTIONS`.
- The harness env needs BOTH `OPEN_WEBUI_CHECKOUT=<checkout root>` and
  `OPEN_WEBUI_SOURCE_DIR=<root>/backend`.
- `TMPDIR=/var/tmp` on every pytest and boot in THIS coordinator's rounds; the
  box patrols tmpfs (see gates.md gate 8). Your own runs should mirror it.
- The scripted fake is `agent_sidecar/openai_fake.py` (PR4 probe files show the
  zero-delay copy at evidence-pr4); renamed copies in a band own their ports.

## GOAL

Land PR9: a delegation (`delegate_task` tool) spawns a second in-process pi
session in the sidecar with the parent's model, system messages, and the admin
sub-agent prompt. Recursion banned, memory-mutation tools stripped, the tool
set the full bridge minus delegation and memory mutation. Children pin their
first machine and rebind only from their own view, stored on the child chat
record, fail-closed when gone. Foreground waits; background errors instantly
name the async knob when it would exceed. The parent's `max_iterations` is a
finishTurn hook, default raised to 256. Child events stream unthrottled at the
source; background results return through the unchanged
`process_pending_internal_messages` flow. Children inherit the PR3 eviction
policy (a parent is never evicted while it has background children alive; a
child never while running or queued). Open as a merge-ready PR that stops at
the code-ready report; the root runs lanes, verdict, merge.

## SCOPE

May write: `backend/open_webui/utils/subagents.py` (`delegate` and
`process_pending_internal_messages`), `backend/open_webui/tools/builtin.py`
(`delegate_task`), the sidecar files the delegation needs (child-session spawn,
tool stripping, the finishTurn hook), and the parity module
`integration/chat/agent_subagents.py` on the tests fork lane-kit line. A forced
gap outside these is agreed in your report, never edited silently.

## BUILD and VERIFY

The plan section above is authoritative. Verify, unit: the new parity module
asserts spawn shape, header limits, stripped tools, background return, and the
crash path. Verify, live and perf: the root's swarm runs the ten lanes and the
perf probe; your job is the headline proof yourself in the browser: a
delegation card opens, the child's turns answer in it, a sub-agent result row
appears; screenshots to `/tmp/swarm-pr9/owner/<slug>.png`.

## PR MECHANICS

Branch `feat/agent-subagents` off current `origin/dev` (7b01f189e). Checks
before the PR-facing push: `ruff format --check backend` plus `pylint backend/`
(via `uvx --with pylint pylint@3`, `-E` with `E0401` disabled), sidecar lint
and typecheck (you touch it), `npm run lint`/`check` only if you touch `src/`
(you should not). Open ready, never draft: `gh pr create -R
LiveSparks/open-webui --base dev` (order 17). Rebase onto current `origin/dev`
before the code-ready report, `git merge-tree` clean. Do not merge; the root
runs lanes, verdict, bugbot triage, and the squash-merge.

## TIMEBOX

10 hours wall clock; on expiry push what exists and report PARTIAL.

## LANE NOTES

12 GB RAM, no docker (never reinstall). One build at a time,
`NODE_OPTIONS=--max-old-space-size=5120` before any root build. Python env
`uv sync --frozen --no-install-project -p 3.11`. pkill `[o]penai_fake` before
boots; the boot guard fails fast on port squatters, and a renamed zero-delay
fake (`openai_fake.py`-shaped) survives that pkill — kill by port. Headless
Chromium needs locale en-US. One writer per worktree. Your worktree is
`/tmp/pr9-work` on branch `feat/agent-subagents`.
