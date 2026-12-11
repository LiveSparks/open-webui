# PR11 fix round 2 — a user-facing "lesson saved" cue

You are the fix agent for PR11 (PR 47, branch feat/agent-self-learning, head
ad25a8bc8). Read `/root/open-webui/.orchestrate/pi-engine/preferences.md` and
`briefs/parallel-protocol.md` first (binding: serial-run.sh with
PR_ID=PR11-FIX2, kit `/var/tmp/pr11-tests` branch
`agent-self-learning-parity`, fake 15011, sidecar 5011, milestone log
`inbox/pr11-fix2-milestones.log`).

## FINDING (operator review round, no red artifact to pin beyond the current review video)

When a lesson is written (mistake turn + reflect), the chat surface shows
nothing at all. The lesson only surfaces later in the lesson list. The plan
says lessons must be visible to users ("%YouSee% a lesson appears in the
list"), but a turn whose outcome writes a lesson should give a quiet,
immediate indication at save time.

## FIX SHAPE (experience first, smallest change)

1. Check whether the backend already emits a lesson-written event to the
   session's socket channel (`backend/open_webui/models/lessons.py` publish
   points and lane-5's "written/confide" receipts). If it does, drive the cue
   from that event; if not, add ONE publish under the user-scoped channel
   from your own router surface (backend/open_webui is in your unit scope;
   keep the event chat-scoped and per-user, no payload beyond the lesson id
   and topic slug).
2. UI: a new self-contained component
   `src/lib/components/chat/LessonSavedCue.svelte` - a small fade-in chip
   ("Saved as lesson", sensible i18n key) that appears once per actual
   lesson-write for that chat (dedup against repeat hits for the same
   ReflectId), holds ~4s, then fades out. Match the existing dark/light palettes
   and text sizing of nearby chips (the steer strip is a visual sibling; do not
   modify it).
3. Mount: ONE component line in
   `src/routes/(app)/+layout.svelte` listening for the event. CONFLICT NOTE
   (binding): PR10's branch already touches +layout.svelte and Chat.svelte.
   Do NOT touch Chat.svelte, MessageInput.svelte, or
   RunningSubAgents.svelte - scope your mount to +layout.svelte's own mount
   point so the eventual merge conflict is only in that file and already
   understood by the coordinator. If the event needs a per-chat window and
   +layout.svelte only gives you a global listener, accept scoping by
   active-chat-id at the server event's metadata.

## VERIFY

Red-first: the current review video is the red (no cue at any point after a
lesson-write). Then through the serial wrapper: kit mistake→correction
browser journey with the cue visible at the write moment (screenshot
`/tmp/swarm-pr11/fix2/cue-shown.png`), the lesson list still reflects the
same lesson (no double-write from the UI wiring), switches-off lanes
re-checked quickly (cue stops too with observe off), sidecar specs
untouched (no TS edits are expected beyond event listeners - if any are
needed, run its tsc/eslint), `npm run lint` + `npm run check` at zero new
errors, a BUILT frontend through the wrapper, and a NEW 30-60s review video
`docs/plan/reviews/pr11-review.mp4` where the cue is visible at the write
moment and the injected answer later shows no tag anywhere. Deslop each
commit. Push to the SAME branch (no force/no rebase). REPORT: status FIXED-
READY or PARTIAL, new head SHA, event path (existing vs added - code
reference), component code summary, screenshots + video path, checks with
counts, kit/clone state. Timebox 4h.
