# Gates awaiting the human

## Gate 8. RESOLVED — no machine changes (operator, 2026-10-30)

The operator ruled: no changes to the machine. The lane protocol absorbs the
hit. Standing for every lane and verification run, series of three:

1. Rounds are serial. One PR verification round at a time, from dispatch to
   verdict, never two lanes in parallel.
2. `TMPDIR=/var/tmp` exported in every pytest, build, and boot invocation so
   instance scratch lands on the 80 GB ext4, not the tmpfs.
3. Each round's log and verdict materials are copied into its
   `evidence-pX/` store dir as the round closes, so a reboot of /tmp loses
   nothing.

Original analysis kept below for the record.

The PR6 round burned 30 hours of wall time because a 12 GB box tried to run a
lane whose entire filesystem path is a 16 GB tmpfs, with the harness's fast
boot disabled. Two options, not mutually exclusive:

1. RAM. Size the box for serial-lane comfort at 32 GB. This is the only fix
   that rescues parallel rounds; the plan's lanes stay python-first otherwise.
2. TMPDIR. `TMPDIR=/var/tmp` in every lane invocation (session signed order in
   session-state.md) puts instance scratch on the 80 GB ext4 with 37 GB free
   and is already exercised. Free, no reboot, but it does not rescue parallel
   lanes.

Cheap fix already applied: threadpoolctl in the lane venv, so the preload
fork-server fast boot engages. Report to the operator with the wheel of the
run: `.orchestrate/pi-engine/evidence-pr6/evb-run.log`.


## Gate 1. MOOT — /loop does not exist in this pi install (operator, 2026-10-28)
The operator checked: this install of pi has no loop tool or skill, so the planned `/loop 1h` audit cadence cannot be armed. The audit runs in-session at drain points instead. Kept for the record; nothing to arm.
The audit runs in-session at drain points instead. Original text kept below for the record, no longer actionable.

<details><summary>Original gate 1 text (unarmable)</summary>

The plan arms the audit cadence as `/loop 1h` with the plan's verbatim tick prompt. I cannot schedule my own future wake-ups; `/loop` is an operator command. Run, in this chat:

```
/loop 1h Re-read the execution playbook from trunk. Audit the operation against it and fix drift in this tick. Probe every active lane and judge progress by side effects only. Stand down a stuck lane and dispatch its replacement now. Then post a short status message to the operator in chat only when the audit found a tracked change that no earlier status message reported, such as a PR opened, a code-ready head, a round launched or closed, a verdict, a merge, a stuck agent and the action taken, a blocker added or cleared, or a decision only the operator can make. Name every such change and nothing else. Do not repeat a table, the merged list, or an unchanged blocker. If the audit found none, end the turn with no reply text. Either way, log this tick's row in your decision trail. The row names the items reported, or none.

</details>
```

Until it is armed, I keep the cadence in-session at each drain point.

## Gate 2. RESOLVED — tracker snapshot machinery exists
The machinery lives on the `tracker/snapshot` branch, checked out at `/tmp/wf-snapshot` (kept on disk for this purpose). `docs/agents/tracker-snapshot.sh` runs and regenerates the snapshot; trunk itself still lacks `docs/agents/`, which is expected. Cleared 2026-10-27. Amended the same day: the fork moved to a dev-branch policy, so `docs/agents/` is now also tracked on `dev`, and the script pins `GH_REPO=LiveSparks/open-webui` because the new `upstream` remote makes bare `gh` resolve the wrong repository.

## Gate 3. Review gates (standing, no action yet)
PR3, PR7, PR10, PR11, and PR14 stop at merge-ready for your click with screenshots and a video in chat.

## Gate 4. Provider keys (standing, no action yet)
PR6 and PR13 lanes use the scripted fake unless you supply real keys.

## Gate 5. RESOLVED — fork wheel published (2026-10-27, session 0003)
Built `open_webui-0.12.3-py3-none-any.whl` (152,388,243 bytes) from clean `origin/dev` at 39fe70d05 with the heap cap, verified it carries the sidecar dist, node_modules, `sidecar_launch.py`, and the `open-webui` console script, then published release `v0.12.3-pi.1` with the asset attached. One-line install: `uv tool install --python 3.11 https://github.com/LiveSparks/open-webui/releases/download/v0.12.3-pi.1/open_webui-0.12.3-py3-none-any.whl`, then `open-webui serve`.

## Gate 6. RESOLVED — docs live on dev (operator ruling, 2026-10-27)
The operator drew the branch line: development happens on the fork's `dev` branch. Docs and agent support files live on `dev`; every PR targets `dev`; a stable merge carries `dev` into `main` and that merge gets the release tag; `main` receives nothing directly, docs or code, from now on, and keeps no agent support files. The earlier direct docs commits on main (d63291994, b73f83a75, 5f193e15b, 6c908539e, 7136037a5) stand as history; nothing was rewritten. Going forward, docs ride PRs into `dev` like code. Standing order 10 amended to match.

## Gate 7. RESOLVED — ADR 0007 lives on dev (2026-10-27)
`dev` was built from local `main` at cab5a2537, so ADR 0007 rides in `dev`'s history (pushed through 39fe70d05). Local `main` was reset to `origin/main`, leaving the release branch without the ADR until the first stable merge. Never push to `main` directly, so that is where it stays until then.

## Gate 9. PARKED — reflector cross-lesson contradiction pulses (banked, not a gate)

Plain-language restatement (the operator asked for one). After every turn,
the reflector "grades" the lessons it injected into that turn. Right now it
also penalizes (lowers confidence on) a lesson even when the turn's mistake
had nothing to do with that lesson — e.g. you fixed a deploy-order mistake,
but a previously injected lesson about file naming also lost confidence.
What the operator saw was: rows appearing in chat; not this. This is a
confidence-ledger behavior. Options: (a) fix - only the lesson that the
correction actually contradicts gets the pulse (small sidecar change,
`sidecar/src/learning/reflector.ts`, `injectedLessonIds` loop); (b) keep -
broadened decay is intended. The lane kit currently films with
`injection_floor=0.99` to route around it; harmless for one lane. No program
block on either; PR14 can proceed without the answer. Filed by the fix round
3 note; default: keep as-is (b) unless the operator says otherwise.

## Gate 9 AMENDED 2026-11-01T09:30Z — research routed

The operator answered "that behavior sounds wrong" and directed the decision be researched online (continuous-learning framing: new lessons may be related or unrelated to any prior lesson). A background research agent is producing docs/research-notes/lessons-contradiction-credit-assignment.md (primary sources: Letta/MemGPT, mem0, Zep, Anthropic memory tool, LangGraph memory, A-Mem) with a comparison table and a minimal-change recommendation for reflector.ts. Gate 9 closes when: (1) the file lands, (2) it rides a docs PR into dev, (3) the operator picks (a) apply the researched minimal change as a PR11-sidecar fix unit, or (b) keep as-is. Default if no answer: keep as-is.

## Gate 9. RESOLVED-BY-RESEARCH — apply the minimal reflector fix (operator engagement + research, 2026-11-02)

The operator called the cross-lesson pulse wrong and directed online
research. The research note is now on dev at
docs/research-notes/lessons-contradiction-credit-assignment.md (PR 48,
squash-merged): all six surveyed memory systems (Letta/MemGPT, mem0, Zep,
Anthropic memory tool, LangGraph, A-Mem) gate memory updates by retrieval
overlap, target addressing, or contradiction-pair resolution — NONE lets
co-presence in context move memory status, and the RL/CBR literature (Sutton
& Barto; Aamodt & Plaza) confirms credit must flow only to contributors.

RULING (from the operator's "sounds wrong" + the research): adopt the
minimal change (a) + (b) from the note's section 3: floor-gate the negative
pulses inside reflector.ts l.137-143 behind a retrieval-overlap floor
computed from the correction/error text vs the injected lesson text
(BM25-overlap is enough, mem0-style); correction contradicts only lessons it
actually contradicts. Keep the weekly half-life decay; keep the positive
clean confirm as-is (optional second-pass). Item (c)s content-update-on-
repeated-contradiction (the mem0/Zep UPDATE/DELETE write when a lesson keeps
failing) is banked as the same fix unit's scope: after a contradictions
threshold of 2-3, write a revised/retracted lesson instead of infinite
number-dropping.

DISPOSITION: a banked FIX UNIT for session 0010 — sidecar-only change
(sidecar/src/learning/reflector.ts + a kit parity round proving the bystander
lesson keeps its confidence on an unrelated correction turn, plus a
repeat-contradiction content revision case). It rides the same closing
session as PR14 (operator directed PR14 start in a new session; run this
unit's owner after PR14's dispatch or in the same wave - it is independent
of PR14's files).
