# PR2 brief — Ship the sidecar in every install shape

You are the owner agent for PR2. Read your standing orders at `/root/open-webui/.orchestrate/pi-engine/preferences.md` first. Read the plan of record `/root/open-webui/docs/plan/pi-engine-plan.md`, section "Ship the sidecar in every install shape (PR2)", and `docs/research/sidecar-packaging.md`. Work in poteto style (`/poteto-mode`). The plan section is authoritative; this brief restates it.

## State you inherit
PR1 merged: trunk now contains the working sidecar (`sidecar/` with `npm run build` emitting `sidecar/dist`, vitest 15 green). Trunk tip is the squash of PR 28. Start from current `origin/main`.

## GOAL
Land PR2: the sidecar builds and starts in every install shape, Docker image, `docker compose`, pip wheel, HF Spaces shape, slim base, arm64, with startup order proven, opened as a merge-ready PR.

## SCOPE
May write: `sidecar/**` (new `sidecar/build.sh`), `Dockerfile`, `backend/start.sh`, `backend/hatch_build.py`, packaging config (`pyproject.toml` only where the wheel build needs it). Nothing else. No `src/`, no `backend/open_webui/` beyond nothing, PR3 owns that tree.

## BUILD (plan boxes)
- `Dockerfile` gains a `node:22-bookworm-slim` stage building `sidecar/` per the packaging decision (issue 26), then COPY lines put `sidecar/dist` into the runtime stage. Verify `libstdc++` is present in the slim base for the bundled Node.
- `backend/start.sh` launches the sidecar next to uvicorn, gated on `AGENT_SIDECAR_*` variables, and waits for the health endpoint before uvicorn serves.
- `backend/hatch_build.py` builds the sidecar during a pip install behind a Node gate per the sidecar packaging research, with hatch `.bin` symlinks verified in a fresh venv.
- `sidecar/build.sh` compiles the bundled Node build to `sidecar/dist`; support a `--check` mode that runs the stage locally and asserts dist exists with the exact pins recorded.
- Operator directive (standing order 15): this deployment runs NO local models, ever. The image never builds or installs torch, torchvision, torchaudio, ollama, whisper, or sentence-transformers, and never pre-warms local model weights. Strip the unconditional `pip3 install torch torchvision torchaudio` (Dockerfile:178-181), the sentence-transformers prewarm that follows it, the `USE_OLLAMA` download logic, and the whisper model env. The RAG local-embedding default is a backend-PR follow-up, not yours.

## VERIFY, unit
`sidecar/build.sh --check` runs the stage locally and asserts dist exists with the exact pins recorded. Run it in the PR and paste output.

## VERIFY, live
The plan's ten live lanes run at the code-ready head via the root's swarm, not by you. Your job is to make them runnable and to prove the headline behaviors yourself: a built container answers `GET /health` on the sidecar endpoint, and `docker compose up` brings the chat stack with no extra service. Check first whether this machine has `docker`; if a lane is impossible here (for example arm64 without qemu), say so explicitly in your report rather than faking it.

## VERIFY, perf
The perf lane measures compressed image size and wheel size at trunk and head. Record the trunk image and wheel sizes first if docker is available; the swarm runs the probe.

## PR MECHANICS
Branch `feat/pi-sidecar-packaging` off current `origin/main`. Checks before the PR-facing push: sidecar lint and typecheck, and `ruff format --check backend` plus `pylint backend/` since you touch `backend/start.sh` and `backend/hatch_build.py`. Open ready, never draft: `gh pr create --repo LiveSparks/open-webui --base main`. PR body per `poteto-mode/playbooks/opening-a-pr.md` with the standard sections. Run `/no-comments` before review; do a manual deslop pass on each commit if `/deslop` is not loadable. Rebase onto current trunk before the code-ready report and confirm `git merge-tree` clean. Do not merge. Then stop and report.

## TIMEBOX
8 hours wall clock. On expiry, push what exists, report PARTIAL with what remains.

## LANE NOTES (box constraints, 2026-10-27)
- Machine now has 12 GB RAM and 80 GB disk. Docker builds run with `--memory 6g --cpu-quota 200000` (raised from order 14's 2 GB after the frontend build OOM-killed at every heap up to 4096 MB; deviation recorded). Wheel builds must set `NODE_OPTIONS=--max-old-space-size=5120` before `python -m build` because hatch_build.py otherwise sets 8192.
- Image builds stay one at a time. Browser lanes and a running build may share the box.
- `docker compose up` PULLS the ghcr image when missing instead of building it. Always `docker tag owui-pr2:head ghcr.io/open-webui/open-webui:main` (or `compose up --build`) before compose lanes, or the lane silently verifies the upstream image (this mistake happened once already).
- Compressed image and wheel sizes go through `docker save | gzip -1` to /var/tmp, never /tmp (tmpfs, eats RAM).
- Trunk baseline image built from origin/main worktree at /var/tmp/owui-trunk, tagged `owui-trunk:main`.

## FORBIDDEN
No `gt`, no force-push, no edits outside SCOPE, no real provider keys, no changes to the tests fork's protected modules, no envelope translation, no backend router changes.

## REPORT
Status (CODE-READY / BLOCKED / PARTIAL), branch, head SHA, PR link, exact commands run with outcomes, which lanes you pre-proved, any impossible lane with its reason, deviations, follow-ups.
