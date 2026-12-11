# PR4 perf verification notes — sidecar roundtrip per bridged tool call

Verdict: PASS. Head median 86.8 ms vs trunk median 53.3 ms, delta 33.5 ms, under the 100 ms rule.

## Claim tested

"One scripted tool-call roundtrip over PR4's loopback bridge (head dd205e8ce) costs no more than
100 ms extra on the median than trunk's direct Python execution (dev 391f7775f)."

## Probe design

- Both sides boot from the tests fork's own harness (`/tmp/open-webui-tests`, venv python): same
  instance profile — sqlite scratch data dir, no frontend, one shared zero-delay scripted provider
  fake (port 18948), one workspace tool `shout` (sync Python, `text.upper()`), one model preset
  `tool-loop.test` over the fake, tool_ids on the turn, fresh chat per turn.
- One timed call = one tool-call turn: POST /api/chat/completions with a `TOOL:` prompt until the
  stored assistant message is `done` (20 ms poll). The fake answers tool_calls; the tool executes
  (trunk: in-process via the OWUI tool pipeline; head: sidecar -> loopback MCP with a fresh signed
  binding minted per turn); the fake sees the tool result and replies `tool said: AHOY <n>`, which
  every sampled turn asserts, so a turn that skipped the tool cannot enter the sample.
- N: 100 timed turns per side. Trunk baseline recorded first (10 turns), then 10 rounds x 10 turns
  per side, trunk-then-head each round, so warmup and drift hit both sides.
- Head per-turn shape: fresh chatId per turn means the backend mints a fresh binding and the sidecar
  creates the session and connects the MCP entry (one initialize plus tools/list) every turn — the
  shipped per-turn re-registration cost the PR4 owner note says must ride in the head numbers. It does.

## Numbers

- trunk: median 53.3 ms, p10 51.3, p90 56.7, min 50.3, max 83.4 (100/100 ok).
- head: median 86.8 ms, p10 82.2, p90 115.3, min 78.4, max 477.9 (100/100 ok).
- delta: 33.5 ms on the median. Rule (head may not exceed trunk by >100 ms): PASS.
- Per-round medians drift little: trunk 53.1-53.6 ms, head 86.8-107.8 ms, head warming up over the
  first rounds (sidecar/module caches) — interleaving keeps the comparison fair.
- Repeatability: an earlier 40-turn-per-side smoke run measured 53.9 vs 110.0 ms (delta 56.1 ms),
  same verdict. The gap between runs is smaller than the 100 ms margin.

## What limits the number

- Both medians are dominated by OWUI's own per-turn pipeline (middleware, DB writes, chat save) plus
  the 20 ms storage poll (adds ~10 ms average to both sides alike), not by the tool (sub-millisecond).
- The head-minus-trunk delta (~34 ms) is the bridge's per-turn cost: session create plus MCP
  initialize + tools/list over the loopback (the owner-note cost), the loopback tools/call HTTP hop,
  and the extra backend->sidecar HTTP hop. On 4 cores at load ~1; interleaved so both sides saw the
  same background load.
- Provider fake latency is ~0 (zero chunk delay, verified 2 ms per streamed reply) and identical for
  both sides; it cancels in the delta.

## Verification of the work (checklist Q4/Q7)

- 0 failed turns; every sampled message contains the tool's answer ("AHOY"), so the tool ran.
- Provider request log: exactly 2 requests per tool turn on both sides (tool call, then tool result);
  420 requests = 210 turns x 2 (100 head + 110 trunk incl. the baseline). No silent no-ops.

## Deviations

- The shared fake needed `Connection: close` on its streaming response: without Content-Length on an
  HTTP/1.1 keep-alive stream, OWUI's aiohttp client hangs ~17 s until timeout ("Server Connection
  Error"). The patch applies to both sides equally and only removes a fake artifact. The sidecar's
  fetch (pi) tolerates the old shape, which is why trunk parity never hit it before.
- The fake runs renamed (`pr4_scripted_fake.py`) because other lanes on this box pkill
  `[o]penai_fake` before their boots; renaming plus killing only inside my band (8948/18948) kept
  everyone's providers alive. Two runs (run1/run2 in this dir) were discarded: run1's fake was
  killed mid-run by another lane's pkill, run2/3/4/5 hit boot races (fake bind, missing import),
  all before any timing.
- `uv sync --frozen --no-install-project -p 3.11` was run in /tmp/perf-trunk as instructed; note the
  tests harness boots backends under its own venv (3.12), so the trunk venv was not on the boot path.

## Artifacts

- /tmp/swarm-pr4/perf/perf-probe.json — the report (per-round ms arrays, verdict).
- /tmp/swarm-pr4/perf/probe.py — the probe; pr4_scripted_fake.py — the zero-delay fake.
- /tmp/swarm-pr4/perf/run6.out — full-run console log; fake-requests.jsonl — provider request log.
- /tmp/swarm-pr4/perf/lane/{sidecar,fake}.log — provider stack logs.
