# Parallel-run protocol — PR8 + PR10 + PR12 (coordinator dispatch, 2026-10-31)

Three owner agents run in parallel this session. These rules bind all three.
They exist because this box has 12 GB RAM and the gate 8 lane protocol still
stands. Read alongside your unit brief and the standing orders.

## Heavy rounds are serial (gate 8)

Every pytest/parity lane, browser boot, openwebui boot, npm build, svelte
build, and ANY long >60 s compile runs through the serial wrapper:

```
bash /root/open-webui/.orchestrate/pi-engine/locks/serial-run.sh <your command...>
```

The wrapper takes `flock` on `locks/heavy.lock`, sets `TMPDIR=/var/tmp`,
and logs your claim to `locks/heavy.log`. Serial means one round machine-wide,
not one per PR: your wait behind another PR's round is normal. Wrapper default
wait is 8 h; set `WAIT_MIN=<minutes>` for shorter attempts and retry the call
instead of folding. Cheap checks that do NOT need the wrapper: `ruff`,
`pylint -E`, `tsc --noEmit`, `eslint`, `npm run check` and `npm run lint`,
`git` operations. If a pip/uv install into a shared venv happens, it goes
through the wrapper too and you note it in your report.

## The parity kit: one clone per worker, the shared venv only for running

Do NOT write to `/tmp/open-webui-tests` except reading. Your kit:

```
git clone --branch agent-subagents-parity --single-branch \
  https://github.com/LiveSparks/open-webui-tests.git /var/tmp/prX-tests
```

(replace X with your PR number). You own that clone; commit only your own
module changes on your own branch there. Run pytest with the shared harness
interpreter, which has the pinned deps:

```
/tmp/open-webui-tests/.venv/bin/python -m pytest ...
```

from inside YOUR clone, with `OPEN_WEBUI_CHECKOUT=/var/tmp/prX-work` and
`OPEN_WEBUI_SOURCE_DIR=/var/tmp/prX-work/backend` exported, heavy rounds
through the wrapper. If your module needs a dep the shared venv lacks,
install it into `/tmp/open-webui-tests/.venv` via the wrapper and name the
package in your report — that is the one sanctioned shared-venv write.

## Ports and fakes

Bind any fake/mock you start on `15000 + <your PR number>`
(PR8 → 15008, PR10 → 15010, PR12 → 15012). Before boots, pkill ONLY your own
fake pattern (`pkill -f '[o]penai_fake.*1500X'`); the boot guard fails fast on
squatters. Screenshots go to `/tmp/swarm-prX/owner/<slug>.png` and durable
copies to your report at the close of the round.

## Milestones

Append one line per milestone to
`/root/open-webui/.orchestrate/pi-engine/inbox/prX-milestones.log` (ISO
timestamp, what happened, head SHA or command where relevant): after setup,
after each unit lane, before/after each heavy round, after rebase, after PR
open. The watchdog reads that file; a silent file reads as a stuck worker.

## Worktree

Your checkout is `/var/tmp/prX-work`, a detached worktree at `origin/dev`
created by the coordinator. Create your branch there
(`git switch -c feat/agent-<your-slug>`) and never write outside it.
Conflicts with sibling units are impossible by file scope; if you find
yourself needing a file outside your brief's may-write list, that is a forced
gap — report it, do not edit silently and do not send a task at a sibling.

## Report

Status (CODE-READY or PARTIAL), branch, head SHA, PR link, self-reported
verify evidence (commands run, exit states, screenshot paths), kit clone path
and kit branch name, deviations and forced gaps, suggested follow-ups. Push
and open the ready PR against `dev` before reporting code-ready. Do not
merge. Do not run lanes beyond your unit verify; the coordinator's serialized
root swarm owns live and perf.

## Amendment (2026-10-31, observed drift)

A boot is a heavy round, not a preamble. The uvicorn/preload boot and the
sidecar dist launch are the expensive part of a test round. Boot + test run
together INSIDE one serial-run.sh claim; never boot first and claim the lock
afterwards, and never hold a pre-warmed boot across a lock handoff. A
pre-warmed-but-unlocked boot is exactly the drift this protocol exists to
prevent.
