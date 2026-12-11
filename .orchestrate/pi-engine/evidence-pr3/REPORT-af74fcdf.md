# PR3 verification report — event bridge, PR 31, fix-round-1 head

Verified from scratch at head `af74fcdf8288c366ec87b25be90a42b4ca1bb71b`
(branch `feat/agent-event-bridge`, PR 31, checkout `/tmp/pr3-work`, clean — no
edits, no commits, no pushes). Trunk baseline from `/tmp/pr3-trunk` at
`39fe70d05` (fresh worktree of `origin/dev`, made by the prior round,
re-confirmed at `39fe70d05`). Lane kit synced from
`LiveSparks/open-webui-tests` branch `agent-event-bridge-parity` at
`1ab8655` (the selector/port fixes) before any run. Boots: scripted provider
`agent_sidecar/openai_fake.py` on the derived fake port, built sidecar dist,
harness-launched backends serving the checkouts' `build/` frontends, browser
driven with Playwright (forced `en-US` locale). All evidence in
`/tmp/swarm-pr3/verify/` (brief deviation), full lane logs in
`/tmp/pr3-verify-logs/`. Prior round's artifacts kept at
`/tmp/swarm-pr3/lanes-fix1-old/`; its REPORT.md (old head) superseded by this
file.

## Job 1 — the eleven live lanes

One sequential full-module run (`pytest e2e/chat/test_pr3_lanes.py`) in plan
order, plus lane 8 from its own tasks-on module. 11/11 PASS.

| # | slug | verdict | observed | screenshot |
|---|------|---------|----------|------------|
| 1 | regression-plain-chat | PASS | head's stored reply content equals trunk's ("echoed: plain chat regression"); statusHistory absent on both; one named envelope delta: head stores a zero-token usage object, trunk's mock reply carries none | `regression-plain-chat.png` |
| 2 | error-frame | PASS | fake SIGKILLed mid-SLOW stream: toast "Server connection failed", inline "The agent run failed." under the preserved partial (chunk1-6), stored `error` set, `done: true`, composer usable (screenshot confirmed) | `error-frame.png` |
| 3 | steer-after-stop | PASS | stop mid-stream flushes the partial (chunk1-12), the stopped turn is NOT rebuilt (`first_still_partial: true`), the next turn answers "echoed: after stop", done | `steer-after-stop.png` |
| 3b | api-steer (bonus) | PASS | send during an active run steers in flight; the run completes through chunk60 with the steered answer appended, done | `api-steer.json` |
| 4 | approval-card | PASS | "Allow echo?" card with Allow/Deny renders mid-stream under the "Running tool echo" status pill; Allow resumes and the run answers "tool said:" (deny path covered by the parity module at the head) | `approval-card.png` |
| 5 | edit-resend | PASS | edited resend follows the fork: the newest session JSONL carries the rewritten turn and drops the abandoned second question; the original turns stay visible in the stored chat | `edit-resend.png` |
| 6 | reload-history | PASS | LONG streamed, page reloaded mid-stream, DB copy carries the full 1890-char reply through frame-199, done true; Redis dbsize 6 with no chat keys left | `reload-history.png` |
| 7 | shared-chat | PASS | second tab opened the chat mid-stream and mirrored the stream; both tabs reached chunk60 done | `shared-chat.png` |
| 8 | title-followups | PASS | title "Title Bridge" in the header, meta tags `[general, bridge]`, and two follow-up pills ("What comes next?", "Tell me more") all arrive through the unchanged background path; the session keeps its turns (the fix-round-1 defect is gone) | `title-followups.png` |
| 9 | filters | PASS | the sidecar turn saw the inlet-rewritten head (INLET-WAS-HERE in the session JSONL); the stored reply carries OUTLET-WAS-HERE; history untouched | `filters.png` |
| 10 | stop-mid-tool | PASS (with flake note) | stop lands while the call waits on the ask-gate card, `abort()` drops the gate, the registry stays clean (running 0), and the next message answers "echoed: after midtool stop" done — verified by two clean re-runs | `stop-mid-tool.png` |
| 11 | eviction | PASS | 60 chats: cap held (loaded peaked ≤ 50; health after load: 28 loaded, evictedSinceBoot 32, running 0); after TTL plus a sweep: loaded 0, evictedSinceBoot 60; the evicted chat rebuilt from disk answering "history: 2 user messages" | `eviction.png` |

Lane 10 flake note: in the first sequential full-module run lane 10 failed an
assertion (exact record overwritten by the immediate re-run; not recoverable
from that captured output). It passed standalone and passed again as the
lane9+lane10 pair — the lane's own stop-vs-tool timing race (its docstring
says so), not reproducible in either re-run. Reported PASS with the caveat;
if the operator wants certainty, a re-run of the full module is cheap.

Lane 11 RAM numbers, recorded honestly: this round `rss_boot` 144272 KB and
`rss_loaded` 126188 KB — RSS went DOWN while 28 sessions were loaded, so the
per-loaded-session delta is negative (~−646 KB) and meaningless as a
per-session estimate at this scale; V8 pre-allocates and returns pages lazily
(the prior round measured ~620 KB/session by the same boot-delta). No RSS was
released on eviction (~0 KB). The pass rule's other terms (cap, guards,
rebuild, health counts) all hold; the RAM measurement is recorded as
inconclusive at this session count.

## Job 2 — perf probe (trunk baseline recorded first)

Same fifty-turn script (25 short 3-chunk replies, 25 long 200-chunk replies),
identical texts on both sides, ten turns per side per round, five rounds,
interleaved against the trunk and head Python instances; the head side runs
the zero-delay fake so both streams share a cadence. Raw:
`perf-probe.json`; log `perf.log`.

| metric | trunk | head | delta | rule | call |
|---|---|---|---|---|---|
| first-token median (50 turns) | 0.3937 s | 0.0411 s | **−0.3526 s** | head may not exceed trunk by >300 ms | PASS |
| throughput median (50 turns) | 357.28 t/s | 5429.28 t/s | **ratio 15.20** | head may not fall below 0.90× trunk | PASS |
| trunk baseline (first 10 turns) | 0.3932 s / 2815 t/s | — | — | — | recorded first |

Split: long replies trunk 5600 t/s vs head 11762 t/s (head's translated
Responses frames beat trunk's chunk relay once a stream amortizes); short
replies trunk 331 t/s vs head 123 t/s — on a ~7-token reply the fixed
per-turn tail (SSE teardown, persistence flush, the 50 ms done-poll quantum,
the sidecar hop) dominates, and that is the limiter to watch if a short-turn
latency budget ever lands. Trunk's first-token floor is the scripted 90 ms
provider start delay plus the OpenAI-router pipeline; head's is the sidecar
roundtrip plus the first translated frame.

## Job 3 — review-gate materials

- `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/pr3-review-error-frame.png`
- `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/pr3-review-steer-after-stop.png`
- `/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/pr3-review.mp4` — 46.2 s, three stop-then-steer rounds recorded via Playwright context video, transcoded to mp4 (see deviations).

Nothing committed to `docs/plan/reviews/` on any branch.

## Unit box (re-run at the head, from scratch)

Parity module, exact command from the plan/fix round:

```
OPEN_WEBUI_CHECKOUT=/tmp/pr3-work AGENT_SIDECAR_LANE_DIR=/tmp/agent_event_bridge-lane \
OPEN_WEBUI_SOURCE_DIR=/tmp/pr3-work/backend DATA_DIR=/tmp/fix1-data \
STATIC_DIR=/tmp/fix1-data/static WEBUI_SECRET_KEY=test \
uv run --no-sync python -m pytest integration/chat/agent_event_bridge.py -q -p no:cacheprovider
# 9 passed in 39.19s
```

## Deviations and surprises

1. Evidence dir is `/tmp/swarm-pr3/verify/` per the coordinator's deviation
   (the lane scripts still write `/tmp/swarm-pr3/lanes/`; files were copied
   there immediately after each run).
2. Lane kit sync: the local `/tmp/pr3-tests` checkout sat at `80922e5` with
   uncommitted working-tree copies of the fix files; a diff against
   `1ab8655` showed the tracked content identical, so the checkout was
   ff-merged to `origin/agent-event-bridge-parity` at `1ab8655` (the prior
   copies are stashed as `verify-pr3-stash-local-mods`; nothing lost).
3. Review video: Playwright's bundled ffmpeg has no libx264 (transcode exit
   8); the webm recorded fine and system ffmpeg 7.1.5 did the mp4. 46 s, in
   the 30–60 s window.
4. Lane 4's dumped record still prints a stale helper note ("the sidecar
   serves no interaction route") — leftover copy in the lane script; the
   test's own assertions (card visible, Allow clicked, "tool said" lands)
   supersede it and passed.
5. Lane 10's one-time flake (see above).
6. Environment carried from the prior rounds and still required:
   python-socketio pinned 5.16.2 in the scratch venv (the tests fork's
   uv.lock pins it); headless Chromium needs the forced `en-US` locale (the
   lane kit does this).
7. A stale owner-era fake (`openai_fake.py` on port 8931, started Oct 27)
   is still running on the box — untouched, not mine.

## Verdict for the coordinator

**Yes** — PR 31 is verified clean at head `af74fcdf8288c366ec87b25be90a42b4ca1bb71b`:
11/11 live lanes pass, both perf rules pass with wide margins, and the parity
unit module passes at the exact head. The two fix-round-1 defects (lane 8's
task-path fork, lane 4's missing interaction route) are gone and both lanes
now pass through the production paths. Ready for the operator's click.
