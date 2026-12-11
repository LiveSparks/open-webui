# PR9 verification verdict — b834b2d71

PR: LiveSparks/open-webui#38 (`feat/agent-subagents`), head `b834b2d71`
("fix(machines): the python tool path falls back to the model's pinned
terminal"). Trunk baseline for the perf probe: `9ede111c2`. Head checkout
`/tmp/pr9-work`, trunk `/tmp/perf-trunk`, tests fork checkout
`/tmp/open-webui-tests` on `agent-subagents-parity`.

## Verdict

**CLEAN at b834b2d71.** All ten live lanes pass, the parity module passes, and
the perf rule holds on both readings. Merge stays with the root.

## Round history

The round is a continuation. The first legs (trunk lane 1a and head lanes 1-5)
passed at the 13:18 rerun and stalled at lane 6; the prior verifier traced the
stall to the pinned-machine child being offered no terminal tools, which
produced the head commit b834b2d71 (the python tool-resolution path in
`process_chat_payload` stopped at an explicit selection while the agent bridge
fell back to the model's pinned terminal — the two paths disagreed on the same
turn). This continuation re-ran the suite against that head.

## Lanes

Every lane's PNG is in this directory; the pass lines are the plan's, asserted
in the lane scripts.

| Lane | Pass line | Evidence | Result |
| --- | --- | --- | --- |
| 1a | trunk leg records the delegation shape | `trunk-leg.json`, `lanes_full.log` | PASS (twice) |
| 1 | stored child and result match trunk's shape; sidecar pinned a child session (loaded 0 → 2) | `regression-delegate.png` | PASS (twice) |
| 2 | the parent's next frame follows the child's summary | `foreground-wait.png` | PASS (twice) |
| 3 | over-limit background dispatch errors instantly naming `subagents.max_async`; the busy child still reports | `background-limit.png` | PASS (twice) |
| 4 | child memory write absent from the manifest, refused in the reply, no memory row | `child-stripped.png` | PASS (twice) |
| 5 | child `delegate_task` attempt fails closed; no grandchild session | `child-recursion.png` | PASS (twice) |
| 6 | pinned machine kept across turns; re-resolution only from the child's own view | `machine-pinned.png` | PASS |
| 7 | deleted machine fails the child's next tool rounds closed with the reason | `child-machine-gone.png` | PASS |
| 8 | stopping the parent mid-generation cancels nothing; children finish and enqueue | `stop-no-cancel.png` | PASS |
| 9 | sidecar kill mid-child errors the turn, no orphan; real restart healthy with running 0 | `crash-children.png` | PASS |
| 10 | over-budget summary truncates in the returned copy; the child record keeps full text | `child-truncated.png` | PASS |

Lane 6 specifics this round confirmed with the middleware fix in place: the
pinned-machine child is offered the rebound `bash`/`read`/`edit`/`write`
python tools (the spec-derived `read_file` is gone), both chained reads
executed on the pinned terminal in one execute window (`POST /files/view`
twice), and every execute call carried the child's own `X-Session-Id`
(`agent_machines.py` sets it to the child chat id; the value matched the child
record). Lane 7's fail-closed wording is the verified dead-machine refusal
("Machine operation refused: The selected machine is gone.", the lane-5
shape); the refusal detail carries no machine id, and the reason surfaced both
in the child's answers and through the parent's pending flow. Lane 9's
adjudication for the phantom-orphan question: the child's only pre-restart
provider request carries ts 1793446358824 with 28 of 62 chunks streamed before
the SIGKILL, and no provider request follows the restart.

## Fixture defects found and fixed (tests fork `agent-subagents-parity`)

Each fix is its own commit; all pushed.

- `d6734a8` — the lane matcher accepted only the spec-derived `read_file`;
  the rebound python tool is `read` (picked over `bash` because the chain
  passes a path, not a command).
- `ef6cf05` — the fake provider split `TOOL_CHAIN` steps on a naive `->`, so a
  task that is itself a chain (nested in the `delegate_task` arguments JSON)
  truncated at the first inner arrow: the child saw one read of a two-read
  chain and the parent ran the mangled tail as its own step. The splitter now
  tracks quotes and bracket depth. The same commit added per-request `ts` and
  per-chunk `chunk_ts` to the fake's log (the source side of the frame-lag
  probe), written after the response finishes so aborted streams still log.
- `69aef64` — lane 7's assert expected the stale "not found + id" wording;
  the execute windows now clear the terminal's resolution noise before the
  chain turns; a failed run can no longer hang at interpreter shutdown (the
  verdict lands in `lanes-log.txt` first and an uncancelled watchdog
  force-exits 45 s after cleanup — two rounds lost 40+ minutes to that park).
- `2252b3c` — lane 10's budget assert measured the fake's `chained: ` wrapper
  along with the summary (137 vs the 128 budget); it now strips the wrapper.
  `run_lanes910.py` added as the lanes 9-10 tail cut.
- `70b098d` — lane 9's orphan check counted the child's own pre-kill request
  as a re-run; the fake's receipt time now bounds the window at the restart.
- `7efaa8b` — the fake's chunk pacing became env-tunable
  (`OPENAI_FAKE_CHUNK_DELAY`, lanes keep the 50 ms default) and
  `scripts/pr9_perf_probe.py` landed.

The lane scripts live in the fork at `scripts/pr9_lanes.py`,
`scripts/pr9_lanes610.py`, `scripts/pr9_lanes910.py`, and
`scripts/pr9_perf_probe.py`; the working copies are `/tmp/pr9-lane-verify/`.

## Perf probe

20 scripted delegations interleaved (trunk baseline first, then alternating),
two fixture pairs on one shared upstream, trunk `9ede111c2` through its
internal request path, head `b834b2d71` through the child session spawn.
Full data: `perf-probe.json`; run log: `perf-probe.log`.

| Metric | Trunk median | Head median | Rule | Result |
| --- | --- | --- | --- | --- |
| Spawn (dispatch → child's first provider request) | 143.0 ms | 133.0 ms | head ≤ trunk + 200 ms | PASS (−10 ms) |
| Child frame lag (session record − last chunk send) | 1.0 ms | 1.0 ms | head ≤ trunk + 20 ms | PASS (Δ 0 ms) |

Measurement notes, recorded because the numbers were interrogated before
trusting them:

- The first paced run showed 51 ms frame lag on **both** legs — exactly the
  fake's 50 ms inter-chunk sleep. A rule that fails the trunk baseline
  identically measures the harness, not the PR, so the probe now runs the
  provider unpaced and the lag collapsed to 1 ms on both legs. Under the
  unpaced instrument the absolute reading (head 1 ms ≤ 20 ms) and the
  regression reading (Δ 0 ms) both pass, so the interpretation no longer
  matters for this verdict; `perf-probe.json` records the reasoning either way.
- Spawn includes the parent's staged turn on both legs by construction; the
  delta is what the rule uses, and head came out 10 ms faster on the median.
- Spawn round 0 on each leg runs ~330 ms (cold registry); rounds 1-9 sit at
  124-170 ms. The medians exclude nothing; the cold round is in the samples.

## Environment and discipline

Serial throughout: one fixture boot at a time, `TMPDIR=/var/tmp` on every
boot, sidecar and fake killed before each boot, no sidecar dist rebuild (the
head commit is backend-only and the boot never complained). No docker work.

## Residual risks

- Lane 6's `X-Session-Id` check asserts presence and a single session id and
  records the value match in the PNG; it asserts the match to the child chat
  id only as evidence, not as a hard assert, so a future header-shape change
  would surface in the PNG rather than fail the lane.
- The frame-lag instrument resolves at the child session's record granularity
  (one sample per provider request), not per streamed frame; a throttling
  layer would still show up in it, but sub-record-millisecond jitter would not.
- The perf probe's spawn metric includes the parent's staged turn (two provider
  round trips) on both legs; a future change that alters the staging shape
  would need the metric re-derived.
