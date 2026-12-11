# PR3 verification report — event bridge, PR 31

Verified at head `fe9fcfd81420cec92ee830c71690ab6c26603191`, branch
`feat/agent-event-bridge`, checkout `/tmp/pr3-work` (clean, no edits, no
commits, no pushes). Trunk baseline from a fresh worktree of `origin/dev` at
`39fe70d05` (`/tmp/pr3-trunk`). Boot recipe as written: scripted provider
`agent_sidecar/openai_fake.py`, built sidecar dist, built frontend from the
checkout's `build/`, browser driven with Playwright per the boot recipe,
API lanes through the documented routes and the socket path.

## Job 1 — the eleven live lanes

| # | slug | verdict | observed | screenshot |
|---|------|---------|----------|------------|
| 1 | regression-plain-chat | PASS | head's stored message matches trunk's content and statusHistory shape; one envelope delta recorded (head stores a zero-token usage object, trunk's mock reply carries none). Tasks quiet; see lane 8's defect for the tasks-on caveat | `/tmp/swarm-pr3/lanes/regression-plain-chat.png` |
| 2 | error-frame | PASS | fake killed mid-SLOW stream; toast "Server connection failed", inline "The agent run failed." under the preserved partial (chunk1-6), done true, composer usable | `/tmp/swarm-pr3/lanes/error-frame.png` |
| 3 | steer-after-stop | PASS | stop mid-stream flushes the partial, the stopped turn is not rebuilt, the next turn answers "echoed: after stop" | `/tmp/swarm-pr3/lanes/steer-after-stop.png` |
| 3b | api-steer (bonus) | PASS | send during an active run posts the steer route, the ack closes done, the running stream completes through chunk60 and the steered turn answers | `/tmp/swarm-pr3/lanes/api-steer.json` |
| 4 | approval-card | FAIL (expected gap) | no approval card: the TOOL_ECHO tool call ran to completion with no approve/deny gate. The sidecar serves only /sessions, /prompt, /steer, /abort, /fork, /health — no interaction route (the owner's known gap) | `/tmp/swarm-pr3/lanes/approval-card.png` |
| 5 | edit-resend | PASS | edited first question resend follows the fork: the fork file holds the rewritten turn and drops the abandoned second question; the original turn stays in the stored chat (version switcher) | `/tmp/swarm-pr3/lanes/edit-resend.png` |
| 6 | reload-history | PASS | LONG streamed, page reloaded mid-stream; the DB copy carries the full 1890-char reply through frame-199, done true; Redis dbsize 6 with no chat keys left | `/tmp/swarm-pr3/lanes/reload-history.png` |
| 7 | shared-chat | PASS | second tab opened the chat mid-stream and mirrored the stream through chunk60; both tabs done | `/tmp/swarm-pr3/lanes/shared-chat.png` |
| 8 | title-followups | FAIL (defect) | background-task completions route into the agent loop: the title task's single-turn payload makes the bridge fork the chat's sidecar session to zero turns (fork keepTurns:0 observed on the wire) and the task never consumes the SSE stream, so no prompt fires. Title falls back to the message text; tags and follow-ups never arrive; the chat's session is left rolled to an empty file, so the next turn loses context. Evidence: `/tmp/swarm-pr3/lanes/title-followups.json`, proxy capture in the run notes, sidecar JSONL `agent_sessions/<chat>/` second file with preamble only | `/tmp/swarm-pr3/lanes/title-followups.png` |
| 9 | filters | PASS | the sidecar turn saw the inlet-rewritten head (INLET-WAS-HERE in the session JSONL) and the stored reply carries the outlet rewrite; history untouched | `/tmp/swarm-pr3/lanes/filters.png` |
| 10 | stop-mid-tool | PASS | stop landed mid-tool (the fake's echo resolves in ms, the race won); the tool turn ended empty and undone, the sidecar registry stayed clean, and the next message answered cleanly | `/tmp/swarm-pr3/lanes/stop-mid-tool.png` |
| 11 | eviction | PASS | 60 chats: cap held at 50 loaded (10 evicted LRU-first); after TTL (8 s lane override) plus a sweep, loaded 0 and evictedSinceBoot 60; the evicted chat rebuilt from disk with history intact (COUNT_HISTORY answered "history: 2 user messages"); guards held (no running session evicted). RAM: 125 MB sidecar idle, 147 MB with 50 loaded (~620 KB per loaded session by boot-delta; ~0 net RSS released on eviction — V8 does not return the pages promptly) | `/tmp/swarm-pr3/lanes/eviction.png` |

## Job 2 — perf probe

Setup: the same fifty-turn script (25 short replies of three chunks, 25 long
replies of 200 chunks), identical reply texts on both sides, ten turns per side
per round, interleaved against the trunk and head Python instances. Trunk
baseline recorded first. Zero-delay fake copy on the head side so both streams
run at the same cadence; without this the stock fake's 50 ms chunk gap scripts
head slower and the number is meaningless.

Rule 1, first-token: trunk median 0.393 s, head median 0.039 s. Delta -0.354 s.
Head is faster, not slower. PASS (limit +300 ms).

Rule 2, throughput: trunk median 357 tokens/s, head median 4455 tokens/s over
the interleaved set. Ratio 12.5. PASS (limit 0.90).

The split explains both numbers:
- Long replies: trunk 5557 t/s, head 11533 t/s. The stream amortizes; head's
  translated Responses frames beat trunk's chunk relay.
- Short replies: trunk 332 t/s, head 120 t/s. On a seven-token reply the fixed
  per-turn tail (SSE teardown, persistence flush, 50 ms done-poll quantum)
  dominates, and head carries the sidecar hop plus bridge flushes. This is the
  limiter to watch if the operator wants short-turn latency budgets.
- Trunk's first-token floor is the scripted 90 ms provider start delay plus the
  OpenAI-router pipeline; head's is the sidecar roundtrip plus the first
  translated frame.

Raw dump: `/tmp/swarm-pr3/lanes/perf-probe.json`. Probe driver:
`/tmp/pr3-tests/perf_probe.py`.

## Job 3 — review-gate materials

- `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/pr3-review-error-frame.png`
- `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/pr3-review-steer-after-stop.png`
- `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/pr3-review.mp4` — 46 s, three stop-then-steer rounds in the browser, recorded via Playwright context video and transcoded with ffmpeg.

Nothing was committed to `docs/plan/reviews/` on any branch. The docs copy
rides the docs PR after the operator's click.

## Environment defects found (not PR3's)

1. The parity venv pins python-socketio 5.17.0 while the fork pins 5.16.2;
   5.17 removed `_get_redis_module_and_error`, which
   `backend/open_webui/socket/redis_room_channels.py` calls, so any
   REDIS-enabled instance crashed its pubsub thread at boot. Downgraded the
   scratch venv to 5.16.2 to run.
2. This box's headless Chromium reports `navigator.languages =
   ['en-US@posix']`, and the app's i18n throws RangeError ("Incorrect locale
   information provided") on it, leaving every chat page on a spinner. Forcing
   the browser context locale to `en-US` fixes it.
3. redis-server was not installed on the box; installed via apt for lane 6.

## Verdict for the coordinator

Nine of the eleven lanes pass, the perf rules both pass. Two lanes fail:
lane 4 on the known missing sidecar interaction route, and lane 8 on a real
bridge defect (background tasks fork the sidecar session and never stream).
PR 31 is NOT fully verified at head `fe9fcfd81` for the clean verdict: the
lane 8 defect decides a follow-up unit before merge-ready.
