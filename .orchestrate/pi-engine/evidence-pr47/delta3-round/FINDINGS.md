# ROOT-PR47-DELTA3 findings (head 799ce2b32, kit agent-self-learning-parity 151dd24) — reported, never fixed

Round verdict: live-ui-verified — 10/10 lanes PASS in one serial claim
(PR_ID=ROOT-PR47-DELTA3-R3; R1/R2 claims of the same driver are archived, with
their console logs, in this evidence dir: the round needed two verifier-driver
corrections before the clean run; product state was IDENTICAL across all three
claims — worktree and kit never moved off 799ce2b32 / 151dd24, never dirty).

## FINDING-1 (live-page row rendering is branch-flat; driver-usage pattern, NOT a product fault)
DBG probe (dbg-r1/): a chat-completions continuation sent with `chat_id` but no
`parent_id` becomes a SIBLING BRANCH of the chat (harness.send_message uses
parent_id as the branch pointer). The live viewer stays on the currently
selected branch — dbg-r1/dbg-sibling-branch-1of2.png shows the open page
rendering branch 1 of 2 while the mistake turn (and the row laid on it) sits on
branch 2; a reload renders the newest branch and the row appears. The socket
frames for the lesson_saved status event DID arrive on the open page
(dbg-r1/v1-frames.txt: user-room + shared copies) — the row machinery behaves
exactly like the memory pattern; only the branch the viewer displays matters.
Driver correction (turn() chains parent_id = the chat record's current tip)
made the live page render the row at save (dom_row_at_save=1) and after reload
(dom_row_after_reload=1). Implication for any future message-local UI assert
(lanes or kit): continuations must chain or the per-message surface will not be
live; the store record has always been correct.

## FINDING-2 (lesson.saved publish reaches NO transport in this configuration; receipt is the row)
publish_event(EVENTS.LESSON_SAVED) fans to EVENT_SINKS (backend events.py:1229:
SocketSessionEventSink, EventFunctionSink, WebhookEventSink,
NotificationEventSink). At this instance's configuration none of them transport
lesson.saved: the socket sink handles only chat-access refresh events, no event
functions are registered, no webhook is configured, and lesson.saved is not a
NOTIFICATION_EVENT. Empirically zero 'lesson.saved' socket frames on the open
user pages on every lane ( lanes 2/5/7/10 receipts), while the persist side of
the same lay_lesson_saved_row call generates the statusHistory row every time.
So the publish's visible receipt IS the row it lays (plus the one 'written'
ledger event); a wire-level receipt like fix-round-2's chat:lesson:saved
frame no longer exists by construction unless an event function or webhook is
configured. Not a compliance break of preference order 19 (the ruling requires
publish + data bag + recorded row that survives reload — all present in the
statusHistory row: action lesson_saved, lessonId, description, done=true, read
back equal after reload). Banked for the coordinator: does the operator want a
transport-visible lesson.saved receipt (event function / webhook) or is the row
receipt the contract?

## FINDING-3 (re-confirms the BANKED REVIEW QUESTION; lane round needed no floor dial)
The reflector cross-lesson contradiction pulse stays banked for the coordinator
(ledger fix-round-3 row). Where the parity kit uses the fixture dial: the
kit's row-film test dials injection_floor=0.99 before the fresh write
(integration/chat/agent_self_learning.py:392, test_the_saved_lesson_lays_a_row_
that_survives_reload) precisely so the fresh write's turn cannot inject the
older lessons the module already reflected — every injected lesson eats the
turn's correction signal as a contradiction (ledger.ts, ADR 0004) and can
strand the graduation gates. The LIVE lane round needed no such dial: lane 2's
write IS the simple case the fix asks to simulate — a fresh user whose first
lesson (no older lessons to inject; store rows for one trigger = 1,
written_events = 1). The later lanes (caps three fresh writes while older
lessons exist, floor at the canonical 0.6) wrote cleanly: written_per_lesson
1/1/1, rows_per_write 1/1/1, graduation closed with the main lesson surviving.
So the bug pattern is latent (older lessons + same-vocabulary writes) and stays
with the owner/coordinator as the banked question; the recorded evidence line
is where the kit hides it (row-film test only).

## FINDING-4 (parity lane order, carried from the live round)
Graduation (lane 8) executed BEFORE caps (lane 7) per the parity module's
binding; the plan's 7-then-8 order remains strandable (caps-lane mistakes
contradiction-pulse the injected main lesson). Carried note, no product edit.

## Carry, not findings
- PERF CARRIED per ledger: fix-3 probe at 799ce2b32 off/on +0.1 ms (rule 80 ms;
  standalone basis ad25a8bc8 off 325.2 / on 325.5). In-claim assert
  (perf-carry.json): the diff vs the probed head touches only
  backend/open_webui/events.py + backend/open_webui/routers/agent_lessons.py +
  docs/plan/reviews materials (the retired cue component/mount/i18n key nets to
  zero against the probed head) — zero scheduling paths.
- Render-shield: on all 10 lanes the literal lesson_hints tag appeared NOWHERE
  (bubble DOM, bubble HTML, socket frames, stored chat JSON); user-turn spill
  scan over the whole fake request log: 0. Retired cue ('chat:lesson:saved' +
  'Saved as lesson'): 0 frames, absent from built bundles.
- Bot check once pre-round: gh pr view 47 → comments=0, head=799ce2b32, OPEN.
- Branch mp4 (57s): frame-checked via ffmpeg 2 fps + cv2 template match against
  a live-captured crop of the row: best 0.779, 39 hit frames (>=0.62), the
  save segment (first hit after clean leading frames) and the reload segment
  (gap of missing-hit frames then hits again) BOTH true; the round's own
  journey mp4: best 0.993, 34 hits, save + reload segments true. No OCR on box;
  no-tag carried by the DOM/wire asserts per lane.
- The 57s mp4 was recorded by the fix agent at 4ecbdc6a6 (code state identical
  to 799ce2b32 minus the docs commit; fix-3 out/summary.json agrees).
