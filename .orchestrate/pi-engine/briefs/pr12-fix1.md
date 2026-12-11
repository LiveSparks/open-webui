# PR12 fix round 1 — tombstone the skill and knowledge deletes

You are the fix agent for PR12 (the unit landed as PR 44 at head 75ce3e310).
The independent verification round found a real product defect and you own
the fix. Read `/root/open-webui/.orchestrate/pi-engine/preferences.md` and
`briefs/parallel-protocol.md` first (binding: heavy rounds via
`locks/serial-run.sh` with PR_ID=PR12-FIX, your kit clone is the existing
`/var/tmp/pr12-tests` on branch `agent-workspace-parity`, your fake binds
15012, milestone log `inbox/pr12-fix-milestones.log`).

## DEFECT (verifier finding, evidence `evidence-pr44/` + `/var/tmp/root-verify/pr12/`)

Bridge `delete_skill` (→ `routers/skills.py:539`) and `delete_knowledge`
(→ `routers/knowledge.py:1703`) converge on HARD deletes
(`models/skills.py:529`, `models/knowledge.py:853`). The tombstone
machinery for skill/knowledge is dead code: restore 401s "no tombstone"
even for the owner; tombstone lists are empty in both scopes. Prompts and
tools got the tombstone treatment and are parity-proven; skills and
knowledge did not. Lane 5 FAIL, lane 10 inconclusive on this gap.

## GOAL

Route both delete paths through the workspace tombstone flow exactly like
prompts/tools already do — soft delete (deleted_at), history + access
grants preserved, restore with collision check, 30-day reap/purge honored,
recently-deleted/restore REST surface承认 knowledge — so lane 5 passes and
lane 10's tombstone assertions surface. Root cause first: make the calls
plainly follow the shared flow rather than adding a parallel mechanism
(laziness protocol: smallest change that makes the dead code live).

## SCOPE

May write: `backend/open_webui/routers/skills.py` (delete path only),
`backend/open_webui/routers/knowledge.py` (delete path only),
`backend/open_webui/models/skills.py`, `backend/open_webui/models/knowledge.py`,
`backend/open_webui/models/workspace_tombstones.py` and
`backend/open_webui/tools/builtin.py` ONLY insofar as the two families'
bridge delete tools and restore surface join the fix (small, same shape as
prompts/tools). Nothing else. middleware.py (PR8) and src/ (PR10) untouched.

## VERIFY and REPORT

Fix root causes with a red-first proof: reproduce the 401/empty list BEFORE
the fix (screenshot or JSON row), re-run the owner-isolation probe after.
Then: kit parity module branch run for lane 5's scenario (author → delete →
tombstone list → restore with history) plus lane 10's scripted update echo,
and the regression set `agent_tool_bridge.py` + `integration/workspace` +
`integration/migrations` through the wrapper. `ruff format --check backend`
plus `pylint -E` on touched files. Deslop before each commit. Push to the
same branch `feat/agent-workspace` (PR 44 updates in place; no rebase, no
force-push, merge-tree clean hold). REPORT: status FIXED-READY or
PARTIAL, branch, new head SHA, red-first proof paths, what you ran with
exit counts, deviation named. Timebox 4 hours.
