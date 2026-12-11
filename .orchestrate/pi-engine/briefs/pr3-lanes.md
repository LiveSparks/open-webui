# PR3 lanes brief — run the eleven live lanes and the perf probe

You are the verification agent for PR3 (event bridge). Read the standing
orders at `/root/open-webui/.orchestrate/pi-engine/preferences.md`. Work in
poteto style (`/poteto-mode`). Plan of record:
`/root/open-webui/docs/plan/pi-engine-plan.md`, section "Splice the event
bridge (PR3)", subsections "Verify, live" and "Verify, perf", plus the review
gate. This brief is sized to one run; the plan section is authoritative.

## Fixed facts

- Trunk is the fork's `dev` at `39fe70d05`. Head is PR 31, branch
  `feat/agent-event-bridge`, head SHA `fe9fcfd81420cec92ee830c71690ab6c26603191`,
  already checked out at `/tmp/pr3-work`. PR:
  https://github.com/LiveSparks/open-webui/pull/31
- Scripted agent fixture: `/tmp/pr2-agentdir` (provider `scripted`, model
  `test`). If missing, rebuild per samples in
  `/root/open-webui/.orchestrate/pi-engine/evidence-pr2/`.
- The owner's own proofs are in `/tmp/swarm-pr3/owner/`; do not redo them.
- Machine: 12 GB RAM, 80 GB disk, NO docker. Wheel-path boots only:
  `backend/start.sh` from each checkout, or the packaged `open-webui serve`.
  One build at a time; `NODE_OPTIONS=--max-old-space-size=5120` before any
  root npm/uv build.
- Every `gh` call needs `-R LiveSparks/open-webui`.

## JOB 1 — the eleven live lanes

Run every lane from the plan's "Verify, live" list at the head SHA, in the
plan's order, exactly as written (names: regression-plain-chat, error-frame,
steer-after-stop, approval-card, edit-resend, reload-history, shared-chat,
title-followups, filters, stop-mid-tool, eviction). Lanes 1 and the eviction
lane also need a trunk instance; boot one from a fresh worktree of
`origin/dev`. Save every screenshot to
`/tmp/swarm-pr3/lanes/<slug>.png` and record for each lane PASS/FAIL plus
what you observed. For the eviction lane, record the measured RAM per idle
session and the `GET /health` counts. A lane that is impossible on this
machine is reported IMPOSSIBLE with the reason, never faked.

Known gaps from the owner (expectation-setting, not excuses): approvals ride
the translator but the sidecar has no interaction route yet, so lane 4 may
fail on a missing route — report the failure mode precisely, that decides a
follow-up unit. Redis replay is snapshot-based, so lane 6's mid-stream
reconnect is coarser than trunk's; judge against the lane's pass rule as
written.

## JOB 2 — the perf probe

First record the trunk baseline: first-token latency and streamed tokens/s
for the same scripted replies. Then the head numbers. Probe: the parity
harness sends the same fifty-turn script interleaved, ten turns per side,
against the trunk and head Python instances. Pass rule: head first-token time
must not exceed trunk by more than 300 ms, and head throughput must not fall
below 90 percent of trunk. Report the raw numbers for both sides plus the
deltas, and name what you think limits them.

## JOB 3 — review-gate materials

Copy the lane 2 and lane 3 screenshots to
`/root/open-webui/.orchestrate/pi-engine/evidence-pr3/reviews/` as
`pr3-review-<slug>.png`. Record a 30 to 60 second video of stop then steer
(you may use `ffmpeg` screen capture or a headless-recorder if available; if
no video path works on this box, say so and save a timestamped screenshot
sequence instead). Do NOT commit anything to `docs/plan/reviews/` on any
branch: the verified head SHA must stay immutable, and the docs copy rides a
docs PR after the operator's click.

## FORBIDDEN

No merges, no pushes to any branch under LiveSparks/open-webui, no rebase,
no docker, no edits to PR 31's branch (verification is read-only on the
artifact; a defect gets reported, not patched). No parallel builds.

## TIMEBOX

8 hours wall clock. On expiry, save all evidence collected so far, report
PARTIAL with per-lane status.

## REPORT

Per lane: slug, PASS/FAIL/IMPOSSIBLE, one line of observed evidence, path of
the screenshot. Perf: trunk and head numbers with deltas and the pass/fail
call against the rule. Review materials: paths. Deviations and surprises.
Verdict: is PR 31 verified at head fe9fcfd81 for the coordinator's clean
verdict, yes or no.
