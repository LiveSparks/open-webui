# Standing orders — Open WebUI x pi engine program

1. Every unit works in poteto style; `/poteto-mode` rules apply to all code, prose, commits, and PR bodies.
2. Forge is `gh` on `LiveSparks/open-webui`. No `origin` CLI exists (verified this session). No `gt`, no graphite.
3. Open every PR ready, never draft: `gh pr create --repo LiveSparks/open-webui --base main`. A stack child targets its parent branch.
4. Run the repo's checks once before the PR-facing push. Sidecar: lint and typecheck from `sidecar/package.json`. Backend: `ruff format --check backend` plus `pylint backend/`. Frontend: `npm run lint` plus `npm run check`.
5. Run `deslop` before each commit and `no-comments` before review.
6. File boundaries. PR1 and PR2 touch only `sidecar/`, `Dockerfile`, `backend/start.sh`, `backend/hatch_build.py`, and packaging config. PR4 and later backend PRs touch `backend/open_webui/` plus their own `sidecar/` area agreed with the sidecar owner. PR10 and UI parts touch only `src/`.
7. A PR is verified only when its unit, live, and perf boxes all hold evidence. Tests alone are not verification.
8. The sidecar never learns a machine URL, a provider key, or any credential. Credentials stay in OWUI.
9. Live lanes save screenshots to `/tmp/swarm-<pr-id>/worker-<n>/<slug>.png` and return the paths with the report.
10. Never push to `main` directly. `main` receives only the stable-point merge from `dev`, which gets the release tag; docs and code alike ride PRs into `dev`. Never force-push a shared branch. Never rebase a branch another agent may hold. The one sanctioned force-with-lease was the 2026-10-27 repoint of `origin/dev` onto the fork's working branch, with the old upstream-tracking value preserved behind the new `upstream` remote.
11. Rebase onto current trunk before the code-ready report. Keep that merge base through fix rounds. Rebase again only at merge prep, on a `git merge-tree` conflict with trunk, or on a trunk-caused CI failure.
12. Triage every Bugbot and security-review comment per `poteto-mode/references/bugbot-triage.md`.
13. A completed unit is a queue event. Report status, branch, head SHA, PR link, verdict, what you ran, deviations. Do not wait for review inline.
14. Builds run ONE AT A TIME on this machine, never in parallel, and each build is memory-capped (docker builds: `--memory 2g --cpu-quota 200000`; npm builds: `NODE_OPTIONS=--max-old-space-size=1024` and never two npm processes at once). The box has 8 GB RAM and died under parallel image builds on 2026-05-30. The owner or lane that starts a build watches it to completion (poll or foreground with timeout); never start a build and walk away from it.
16. The ONE deployment install shape is bare metal on a proxmox LXC: `uv tool install` from the fork's published wheel, launched by the packaged `open-webui serve` console script (community-scripts openwebui pattern). Docker images exist and are verified, but they are not acceptance criteria for new units; the wheel + serve path is. Docker imagery is rejected for deployment by operator choice: the deployed instance may need to modify itself in place, and image layers would get in the way.
15. The image never builds torch, torchvision, torchaudio, ollama, whisper, or sentence-transformers, and never pre-warms local model weights. This deployment runs NO local models, ever (operator directive, 2026-05-30). RAG embeddings and providers are external-only. PR2 strips the local-model build paths from the Dockerfile (the unconditional `pip3 install torch torchvision torchaudio` at Dockerfile:178-181, the sentence-transformers prewarm, USE_OLLAMA download logic, whisper model env). The runtime default for RAG embeddings is a backend-PR question, not a packaging one.
17. Branch policy (operator ruling, 2026-10-27): development happens on `dev`. Docs (ADRs, plan, research) and agent support files (`docs/agents/`) live on `dev` only, and every PR targets `dev`. At a stable point `dev` merges into `main` and that merge gets the release tag; `main` keeps no agent support files. Upstream syncs merge from the `upstream` remote (open-webui/open-webui), never from `origin/dev`. Because two remotes could confuse it, every bare `gh` call in this checkout must pass `-R LiveSparks/open-webui`; snapshot-adjacent scripts pin `GH_REPO` instead.
18. Every subagent spawn MUST pass an explicit options.timeoutMs on the subagent call itself. The default in-flight cap is 1800 s and it has terminated three agent runs (PR9 round once, the PR12-fix + PR13 + PR11 wave once each). Parallel waves need it at the CALL level; per-task options are unsupported in tasks[] items.
19. Lesson-saved cues in chat are persistent in-chat messages in the OWUI memory-save event style (EVENTS.* with a message field, published with a data bag into the chat event surface and recorded so they survive reload), not transient floating chips (operator ruling 2026-11-01 on PR11).
20. Builds never run on this box (operator ruling, 2026-11-04, after the
    pip.3 build attempt stalled a 12 GB machine): release and packaging
    artifacts are built on GitHub Actions only. Dispatch
    .github/workflows/deploy-wheel.yml to publish a wheel release
    (inputs: tag, check_ref, notes). Wheels, docker images, frontend
    production bundles: Actions. The local machine's allowed check load is
    verify-local.sh's lint and unit lanes and nothing heavier; no concurrent
    npm/vite/build processes, ever (order 14's caps still apply to whatever
    light commands remain).
21. Never block a reply on a long CI wait (operator ruling, 2026-11-04, after
    a 20-minute `gh run watch`): dispatch the job, do the turn's other work,
    and check with one short query per turn until the run is terminal; report
    status without holding the operator's session hostage.
