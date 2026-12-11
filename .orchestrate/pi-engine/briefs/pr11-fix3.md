# PR11 fix round 3 — the lesson-saved line becomes a persistent in-chat message (memory-save style)

You are the fix agent for PR11 (PR 47, branch feat/agent-self-learning, head
734a498bd). Read `/root/open-webui/.orchestrate/pi-engine/preferences.md`
(order 19 in there is the operator's ruling), `briefs/parallel-protocol.md`
(binding: serial-run.sh with PR_ID=PR11-FIX3, kit `/var/tmp/pr11-tests`
branch `agent-self-learning-parity`, fake 15011, sidecar 5011, milestones
`inbox/pr11-fix3-milestones.log`), then this brief.

## FINDING (operator review ruling, 2026-11-01)

The floating "Saved as lesson" chip (LessonSavedCue + the `chat:lesson:saved`
socket event, round 2) is rejected. The save of a lesson must surface as a
PERMANENT, in-chat message row rendered in the chat history the same way
OWUI's existing memory-save notices render — visible on reload, not a
transient toast.

## STEP 1 — find the memory pattern (root cause first)

Trace how OWUI's memory-save notice is born and rendered BEFORE touching
anything: `backend/open_webui/events.py` defines `EVENTS.MEMORY_UPDATED`
(name `memory.updated`, message `"Memory updated"`), published via
`publish_event(...)` with a data bag (`content_preview`, `type`, `path`) from
`routers/memories.py`. Find where such an event becomes a USER-VISIBLE,
PERSISTENT chat row in this fork: candidates are a message-history entry
(`chat_messages.py`/message `meta`/`events` array), a middleware-emitted
system row via `event_emitter`, or a timestamped activity record the svelte
side renders inside the message list. Name the exact file+line that stores
it and the exact component that renders it, then mirror that machinery for
lessons: same event-definition style (add `LESSON_SAVED` with a `message`
field), same publish shape with a data bag (topic slug, lesson id, chat),
and the same persistence (a row in the chat record that reloads).

## STEP 2 — refactor

- Replace the transient cue path: `LessonSavedCue.svelte` and its
  `+layout.svelte` mount line are REMOVED (the operator rejected the chip).
  The reflect path stops emitting `chat:lesson:saved` emits from round 2 or
  reuses the mirrored event instead (your call on reuse; keep chat-scoped
  and per-user). The event-message row content in en-US is style-consistent
  with the memory row (e.g. "Lesson saved: <topic>"; add the i18n key the
  same way the memory row does if it uses one).
- Keep everything else: the head-channel injection, northward vectorization,
  dedup, caps, graduation, switches.

## VERIFY

Through the serial wrapper: (1) the mistake→correction journey at the head
writes the lesson AND lays down the in-chat row; reload the chat and assert
the row is re-rendered from the stored record (persistence proof, red-first
contrast: the round-2 chip was reload-gone); (2) full parity suite
`agent_self_learning.py` (17 tests if the cue asserts change — update kit
asserts to the new row shape, kit-side sanctioned); (3) switches-off (row
absent, learn path silent); (4) npm lint/check zero-new baseline discipline,
a built frontend for a browser journey; sidecar tsc/eslint untouched unless
you needed TS edits; ruff/pylint on.backend files touched. (5) NEW review
mp4 30-60s where the in-chat row is visible at the save moment AND after
reload, no tag anywhere, and the injected answer stands.
DESLOP each commit.

## REPORT

FIXED-READY or PARTIAL: new head SHA, the memory pattern you mirrored (file
+ line references both sides), what persisted (table before/after: chip vs
in-chat row at save + reload), kit edits named, checks with counts, video
path + duration. Push to the SAME branch (no force, no rebase); PR 47
updates in place. Timebox 4h.
