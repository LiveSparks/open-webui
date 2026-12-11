# ROOT-PR47-DELTA2 — findings note (verifier round, no product edits)

Head: 734a498bdee1fdf204b4cbaeb87a65851aa9f0d1 (feat/agent-self-learning, worktree clean, verified at round start and untouched at close)
Kit: /var/tmp/pr11-tests @ a716e19 (agent-self-learning-parity), clean
Round: one serial claim PR_ID=ROOT-PR47-DELTA2 (two aborted pre-boot driver bugs then a full clean claim; booted surfaces: sidecar dist rebuilt in-claim, built frontend from /var/tmp/pr11-work/build verified cue-wired and newer than src, fake 15011, sidecar 5011, keyword embeddings aux 15021)

## Round result

LIVE-UI-VERIFIED at 734a498bd. 10/10 learning lanes PASS (round-5 recipe, parity-order note: graduation before caps); per-lane render shield 10/10 ALL-CLEAN (lesson_hints in NO bubble DOM, bubble HTML, received socket frames, or stored chat JSON on any lane); user-turn spill scan 0; video journey 32.1s with the cue LIVE on film; docs/plan/reviews review materials stand untouched (32.083s mp4 on-branch checked byte-state; not rewritten).

## Cue asserts (the fix-round-2 scope)

- Lane 2 (write moment): the Saved-as-lesson chip shows on the open chat page at the write (chip fixed-positioned at bottom-32, hold 4.12s then fades), with the SINGLE-WRITE INVARIANT: one lesson row for the trigger, exactly one 'written' event, exactly one chat:lesson:saved frame on the wire; the correction turn's dedup reflect adds NO second publish (cue count still 1 after). Screens: cue-shown-lane2.png.
- Lane 5 (ledger receipts): confirms 1->2 raised 0.63->0.71; events ledger kinds = ['written','confide','confide','confide'] — exactly ONE 'written' for the lesson; zero new cue publishes during the confirm window on the open listener page.
- Lane 7 (per-write invariants at the caps writes): each of the three cap-topic lessons holds exactly one 'written' event; the first write showed the chip live (cue-shown-lane7.png, fixed position).
- Lane 6 (dedup): no duplicate row, no second write.
- Lane 10 (switches off): under BOTH admin-off and per-user-off, no write, NO publish (0 cue events on the wire) and no chip ever (14 s negative windows on open pages).
- Film: the branch's docs/plan/reviews/pr11-review.mp4 (32.083s) and this round's own journey mp4 both frame-checked via ffmpeg fps=1 extraction + cv2 template match against a live-captured chip crop: best score 0.999 on both, 5 and 4 chip-hit frames at the >=0.62 threshold. No OCR available on this box, so the "no tag anywhere" on film is carried by the DOM/HTML/socket/stored-chat/provider-wire asserts on the exact chats filmed (all clean), not by frame text.

## Finding (reported, not fixed): chips-lane wire-frame undercount

The caps window captured only 1 of 3 expected chat:lesson:saved FRAMES on the round's chip-page websocket listener, while each capped lesson's events ledger (server receipts) held exactly one 'written'. Two dedicated wire probes at the same head (evidence/wire-probes/) with one listener page open through four sequential writes:
- flat shape (4 writes, one chat): wire 4/4, 'written' 1/1 per lesson
- caps shape (cap 2, three writes into three distinct warm chats, listener parked on the first chat — the exact lane-7 shape): wire 4/4, 'written' 1/1 per lesson
The emit path (publish under the router surface, one call per insert, snow condition unchanged) delivers once-per-write under both shapes. The round's 1/3 is therefore a driver-side socket-frame capture artifact in that one browser session, not a product gap; lane 7 receipts soft-PASS on the ledger receipts, and lane7_wire_strong=false is recorded in round.json. Raw frame dumps at cap-frames-raw.txt / cap-cue-frames.txt.

## Perf (carried, unboxed from the ledger)

Ledger rows: at ad25a8bc8 the fix agent's standalone probe (off 325.2 / on 325.5 = +0.3 ms vs the 80 ms rule; unchanged scheduling code paths). This delta does NOT re-run the probe; carry basis verified statically: git diff ad25a8bc8..734a498bd touches only backend/open_webui/routers/agent_lessons.py (post-write publish), src/lib/components/chat/LessonSavedCue.svelte, i18n key, src/routes/(app)/+layout.svelte mount line, docs/plan/reviews/pr11-review.mp4. Zero scheduling paths (session.ts / learning/*) touched — recorded in perf-carry.json with an in-round assert.

## Bot check

gh pr view 47 (LiveSparks/open-webui) comments = 0 (checked once pre-claim, 07:07Z).
