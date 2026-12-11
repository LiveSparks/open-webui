# Gate 9 close-out — lesson-credit minimal fix (sidecar-only micro PR)

You are the Gate 9 fix owner. This is a banked decision: the operator ruled
the cross-lesson contradiction pulse wrong, resolved it by research, and
banked the minimal fix. No further operator input is needed to build it.

## Spec

- Operative spec: in your worktree read
  `docs/research-notes/lessons-contradiction-credit-assignment.md` — section
  3 names exactly the lines: `sidecar/src/learning/reflector.ts`, the
  `injectedLessonIds` loop in `drain()` (floor-gate negative pulses behind
  retrieval overlap against the correction text; `recordInjection` stays
  side-effect-free), and the note's minimal-change paragraph.
- The gate: BM25/keyword overlap, no vector dependency, computed inside the
  reflector from the observation's correction text (userText with the
  correction regex match context) vs the injected lesson's stored text.
  Floor value: pick a defensible one, name it, and say what it tunes. A
  correction must still land on the lesson the store itself implicated (the
  reflect reply's `lessonId`) — that one keeps today's full pulse.
- Keep the low-magnitude `clean` confirm as-is (cheap, capped, slows decay
  only). Error-only pulses (tool error, no user correction) ride the same
  floor gate as corrections.
- Content-update path (the mem0/Zep model): a lesson whose contradictions
  reach the threshold (pick 2 or 3, name and document the pick) must not
  keep paying in numbers — the reflector composes a revised/retracted
  lesson instead. Sidecar only: the backend loopback surface (`prepare`,
  `reflect`, `ledger`) is frozen for you. Use what the surface already
  gives (the reflect reply can carry a new lesson whose trigger/action
  text revises the contradicting one; the ledger/status surface can mark
  the superseded lesson). Name the exact mechanism in your report. If the
  surface truly cannot compose a revision, implement the retracted half
  (drop from injection and mark retracted in the ledger state) and report
  the revision as a forced gap — do not touch backend files.

## May-write

- `sidecar/src/learning/reflector.ts` (and, if the mechanism needs it,
  `sidecar/src/learning/ledger.ts` — say why).
- Sidecar tests under `sidecar/src/learning/` (or your kit parity cases).
- Nothing in `backend/`, nothing in `src/`.

## Your checkout

- Detached worktree `/var/tmp/gate9-work` at `origin/dev` f03dda3e2. Branch:
  `git switch -c fix/lesson-credit-floorgate`.

## Verification

- Sidecar checks (cheap, no wrapper): `tsc --noEmit`, eslint, and the
  sidecar vitest suite (`npm test` scope: the learning specs). The diff must
  keep the existing suite green — the duplicate-own-lesson exemption and the
  written-lesson adoption path must survive untouched.
- Parity kit cases (the operator banked both), one branch of your own on
  your own clone of the tests fork:

```
git clone --branch agent-self-learning-parity --single-branch \
  https://github.com/LiveSparks/open-webui-tests.git /var/tmp/gate9-tests
```

  1. Bystander keep: an unrelated injected lesson KEEPS its confidence on a
     correction turn whose text shares nothing with it.
  2. Content revision at threshold: a repeat-mistake same-lesson lane
     produces the revised/retracted lesson instead of another numeric
     decrement.
  - Heavy rounds (anything >60 s incl. kit boots) through
    `bash /root/open-webui/.orchestrate/pi-engine/locks/serial-run.sh`,
    `WAIT_MIN=240`. Kit interpreter:
    `/tmp/open-webui-tests/.venv/bin/python -m pytest` from inside YOUR
    clone with `OPEN_WEBUI_CHECKOUT=/var/tmp/gate9-work` and
    `OPEN_WEBUI_SOURCE_DIR=/var/tmp/gate9-work/backend` exported.
  - Port 15049 for any fake; kill only `pkill -f '[o]penai_fake.*15049'`.
  - `TMPDIR=/var/tmp` everywhere. One build at a time.

## Machine rules (binding)

- ALL heavy rounds through the serial wrapper (see kit rules above). Cheap
  static checks (tsc, eslint, vitest-unit scope, git) do not.
- Milestones: one line per milestone (setup, floor gate done, content path
  done, kit cases, PR open) to
  `/root/open-webui/.orchestrate/pi-engine/inbox/gate9-milestones.log`.
  A silent file reads as a stuck worker.

## PR and report

- Rebase onto current `origin/dev` if trunk moved before code-ready.
- PR READY against `dev` on the fork: `gh pr create -R LiveSparks/open-webui
  --base dev`. Deslop before commit.
- STOP after opening the PR (merge waits for the coordinator's report to the
  operator). Report: status, branch, head SHA, PR link, the floor constant
  and its tuning story, the threshold pick, the exact content-update
  mechanism, kit commands and exit states, forced gaps, follow-ups.
