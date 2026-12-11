# PR11 fix round 1 — inject into the head channel, never the user turn

You are the fix agent for PR11 (unit landed as PR 47, head 47950f5d83be,
branch feat/agent-self-learning). The operator saw literal
`<lesson_hints>`…`</lesson_hints>` brackets in the chat surface (the review
video frames the diagnostic captured). Read
`/root/open-webui/.orchestrate/pi-engine/preferences.md` and
`briefs/parallel-protocol.md` first (binding: heavy rounds via
`locks/serial-run.sh` with PR_ID=PR11-FIX, kit clone `/var/tmp/pr11-tests`
branch `agent-self-learning-parity`, fake 15011, sidecar 5011, milestone log
`inbox/pr11-fix-milestones.log`).

## DEFECT (diagnostic evidence `evidence-pr47/diag-lesson-tags/`)

`sidecar/src/session.ts:728` prepends the composed lesson block INTO THE
USER TURN TEXT (`text = block + text`) before `session.prompt()`. The plan
says lessons are "injected per turn by retrieval … injected into the head";
PR3/PR8 establish the head as the system-side channel. Riding the user turn
means: the block logs into the session JSONL as user content, rides the
provider request as last-user text, and anything that echoes user content
(test fake `echoed:` fallback, echoing models, tool summaries) writes the
tag into the assistant bubble, the socket frames, and the stored chat record
(it re-renders on reload). `injector.ts:85` composes the block correctly;
the placement is wrong.

## ROUTE THE FIX AT THE ROOT

1. Move the injection OFF the user turn and INTO the same head channel the
   PR3/PR8 prompt head rides (the sidecar's per-turn system/head context
   feeding `session.prompt(...)`), preserving the exact char budget and
   content from `composeLessonBlock`. Keep `prepareInjection`'s contract
   (what it returns) intact; change the consumer site in session.ts and, if
   the head assembly needs a structured per-turn injection slot, thread
   minimal plumbing through the existing head builder rather than inventing
   a second mechanism. Smallest change that makes the head channel carry it;
   NO backend changes, NO src/ changes.
2. Confirm in the session JSONL after the fix: the lesson block no longer
   appears as a user message; the provider request still carries it
   (head/system); the assistant bubble is clean in the kit's echo turn.

## VERIFY (red-first is already banked in the diagnostic evidence)

Re-run through the serial wrapper: (a) the full parity suite
`agent_self_learning.py` — update the kit assertions that read
`fake_requests.last_user` for the tag so they assert the HEAD channel
(kit-side edits sanctioned, note each one); (b) perf probe test
(`test_learning_on_adds_at_most_80ms_on_the_median`, off-baseline first)
since the injection surface moved; (c) sidecar tsc + eslint; ruff/pylint
untouched backend files not needed (no backend edits expected). Then
re-record the review journey: scripted mistake → correction → related
follow-up, NEW screenshots for lanes 2/3/8 into
`docs/plan/reviews/pr11-review-<slug>.png` replacing the tagged-frame ones,
and a NEW 30-60 s `pr11-review.mp4` WITHOUT the tag in any bubble.

## REPORT

FIXED-READY or PARTIAL: branch, new head SHA, before/after probe table
(user message contains tag? bubble contains tag? head contains tag?), kit
edits named, checks you ran with counts, new review-material paths. Push to
the SAME branch (no force, no rebase); PR 47 updates in place. Timebox 4h.
