# PR3 delta verification report — approval-gate default flip

Delta round at head `7bdf76dbdb4796b48665d70b24308b28f469d518`
(branch `feat/agent-event-bridge`, PR 31, checkout `/tmp/pr3-work`, worktree
clean, no edits, no commits, no pushes). Prior verified head: `af74fcdf8`
(report: `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/REPORT-af74fcdf.md`).
The delta is exactly one commit touching one file:
`backend/open_webui/routers/agent.py`, `_delivery_mode`'s
`AGENT_TOOL_APPROVAL_MODE` default flipped 'ask' -> 'full' plus its docstring
(confirmed with `git diff af74fcdf8 7bdf76dbd` — nothing else changes).

Lane kit synced first: `/tmp/pr3-tests` on branch `agent-event-bridge-parity`,
fetched and confirmed level with `origin/agent-event-bridge-parity` at
`1ab8655` (the same commit the prior round verified against). Lane scripts
unchanged since that round. Evidence in `/tmp/swarm-pr3/verify2/` (this file's
directory). All runs sequential, one pytest process at a time, no builds
needed (the checkout's `build/` frontend and the sidecar dist from the prior
round are still in place and the delta touches neither).

## Item 1 — parity module 9/9

Command (the prior round's exact command, plus `AGENT_TOOL_APPROVAL_MODE=ask`
because the two approval-gate tests wait for pending cards, which the new
'full' default no longer raises):

```
cd /tmp/pr3-tests
OPEN_WEBUI_CHECKOUT=/tmp/pr3-work AGENT_SIDECAR_LANE_DIR=/tmp/agent_event_bridge-lane \
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend DATA_DIR=/tmp/fix1-data \
STATIC_DIR=/tmp/fix1-data/static WEBUI_SECRET_KEY=test AGENT_TOOL_APPROVAL_MODE=ask \
uv run --no-sync python -m pytest integration/chat/agent_event_bridge.py -q -p no:cacheprovider
```

PASS — `9 passed, 1 warning in 39.23s` (prior round: 9 passed in 39.19s).
The ask-gated approval paths still gate, resume on approve, and reject on deny
when the deployment opts in with the env var. The gate itself did not regress;
only its default moved, which is precisely the delta under test.

## Item 2 — lane 4 run twice

Run A, default full (no `AGENT_TOOL_APPROVAL_MODE` anywhere in the shell env,
verified with `env | grep -i AGENT_TOOL`):

```
cd /tmp/pr3-tests
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend OWUI_TEST_REDIS=1 \
.venv/bin/python -m pytest e2e/chat/test_pr3_lanes.py -q -k test_lane4 -p no:cacheprovider -s
```

Behavior PASS. The lane's own assert (`assert card_visible`, written for the
ask gate) fails under the new default — expected, that is the flip working.
The record the lane dumped before asserting is the proof: `approval_card_visible:
false`, stored last assistant `content: "tool said:
echo:fake-was-here:TOOL_ECHO approve me"`, `done: true`, sidecar `running: 0`.
The screenshot shows the finished turn ("Tool echo done", a completed
"View Result from echo" item, the final answer) with no Allow/Deny buttons.
The tool auto-ran ungated.

- `lane4-default-full-record.json` — the dumped record
- `lane4-default-full.png` — the screenshot

Run B, `AGENT_TOOL_APPROVAL_MODE=ask`:

```
cd /tmp/pr3-tests
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend OWUI_TEST_REDIS=1 AGENT_TOOL_APPROVAL_MODE=ask \
.venv/bin/python -m pytest e2e/chat/test_pr3_lanes.py -q -k test_lane4 -p no:cacheprovider -s
```

PASS — `1 passed, 10 deselected in 31.02s`. The "Allow echo?" card rose under
the "Running tool echo" pill (record: `approval_card_visible: true`, sidecar
`running: 1`, message not yet done — mid-gate), the lane clicked Allow, and the
run resumed to the tool answer; the lane's own assertions (card visible, Allow
clicked, "tool said" lands) hold. Opt-in ask still works end to end.

- `lane4-ask-record.json` — the dumped mid-gate record
- `lane4-ask-card.png` — the card with Allow/Deny buttons

## Item 3 — lane 10 stop-mid-tool under the new default

```
cd /tmp/pr3-tests
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend OWUI_TEST_REDIS=1 \
.venv/bin/python -m pytest e2e/chat/test_pr3_lanes.py -q -k test_lane10 -p no:cacheprovider -s
```

PASS — `1 passed in 31.38s`. Stop clicked and landed during the pending tool
turn (under full the fake resolves the tool instantly, so the stop lands on
the finishing run rather than on a card); the stopped turn finalized empty
with `done: true`, the sidecar registry came back clean (`running: 0`), and
the next message answered `echoed: after midtool stop`, `done: true`. This is
a second PASS under full — the `-k` substring sweep of the smoke run (below)
also re-ran lane 10 and it passed again.

- `lane10-default-full-record.json`, `lane10-default-full.png`

## Item 4 — smoke lanes 1 and 2 under the new default

```
cd /tmp/pr3-tests
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend OWUI_TEST_REDIS=1 \
.venv/bin/python -m pytest e2e/chat/test_pr3_lanes.py -q -k "test_lane1 or test_lane2" -p no:cacheprovider
```

PASS — `4 passed, 7 deselected in 157.42s`. Caveat recorded honestly: pytest's
`-k` is substring matching, so the selector also pulled lanes 10 and 11
(`test_lane10`, `test_lane11`); all four passed. Lane 10's extra pass is
counted above; lane 11 (eviction, no tool gate involved) passed as a bonus.

- Lane 1 PASS: head stored reply `echoed: plain chat regression` equals
  trunk's byte for byte, `statusHistory` absent on both, same one named
  envelope delta as the verified round (head stores a zero-token usage
  object, trunk's mock reply carries none). `regression-plain-chat.png`.
- Lane 2 PASS: fake SIGKILLed mid-SLOW stream; stored record carries the
  preserved partial (chunk1-5), `error.content.content: "The agent run
  failed."`, `done: true`; screenshot shows the "Server connection failed"
  toast and the inline error under the partial. `error-frame.png`. (The
  record's `error_visible_in_browser: false` is a count taken before the
  toast rendered; the screenshot itself shows both surfaces.)

## Read-only accounting

- `/tmp/pr3-work` untouched: worktree clean at `7bdf76dbd` before and after.
- `/tmp/pr3-tests` untouched (its lane scripts are untracked working files
  from the prior round, byte-identical to what ran at `af74fcdf8`).
- Nothing pushed, nothing patched, no branches moved.
- The stale owner-era fake on port 8931 (pid 179380) remains untouched.

## Verdict for the coordinator

**Yes** — head `7bdf76dbd` keeps the clean verdict. The flip changed only
which mode the deployment defaults to, not either mode's behavior: full
auto-runs tools with no card (lane 4 run A, lane 10), ask still raises the
card and resumes on approve (lane 4 run B, parity module's gated tests under
the explicit env), and everything that never touched the gate (parity 9/9,
lanes 1 and 2, lane 11) behaves exactly as verified at `af74fcdf8`.
