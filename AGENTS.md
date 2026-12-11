# Agents

This file orients agent sessions working in this repo. It is a local working copy — do not commit, it's not part of the project.

## Branches and how work is stored

Development happens on the `dev` branch. All docs (ADRs, the implementation plan at `docs/plan/pi-engine-plan.md`, research) and the agent support files (`docs/agents/`) live on `dev`; check it out first. Every PR targets `dev`. At a stable point `dev` merges into `main` and that merge gets the release tag; `main` has no agent support files and receives nothing directly — never push to `main` directly.

Upstream syncs merge from the `upstream` remote (`open-webui/open-webui`), whose fetching your first session should set up if absent, never from `origin/dev` (which is this fork's working branch). The tracker snapshot tooling lives on the `tracker/snapshot` branch, checked out at `/tmp/wf-snapshot`.

Execution of the locked decisions runs on an orchestrate program (PR1 through PR14 per `docs/plan/pi-engine-plan.md`); its session store is the local directory `.orchestrate/pi-engine/` (session state, gates, standing orders, decision trail). The store coordinates sessions; the durable record lives in PR bodies, ADRs, and the map.

`gh` calls in this checkout must pass `-R LiveSparks/open-webui` (or the script's `GH_REPO` pin) because the checkout now holds a second remote named `upstream`, and without it `gh` resolves the wrong repository.

## Working style

Standing project preference: every session works in poteto style. Do all implementation and all code fact-finding via poteto-mode — read `/poteto-mode` (SKILL.md at /root/.pi/agent/skills/poteto-mode) and any principle leaf it triggers before acting. This applies to all work on this repo, including all wayfinder tickets.

## Agent skills

Matt Pocock's engineering skills are installed for this environment; they read this repo's configuration from `docs/agents/`:

### Issue tracker

Issues and specs live as GitHub issues on `LiveSparks/open-webui` (via `gh` CLI with `-R LiveSparks/open-webui`; issues were enabled by this setup; PRs are not a triage surface). See `docs/agents/issue-tracker.md` (it lives on `dev`; the running copy of the tooling is at `/tmp/wf-snapshot/docs/agents/`).

### Domain docs

Single-context layout: `GLOSSARY.md` at the repo root + `docs/adr/` for decisions; read them before exploring per `docs/agents/domain.md`.

## Builds

Release artifacts are never built on this machine (operator ruling, standing order 20): dispatch `.github/workflows/deploy-wheel.yml` for wheel releases. Local work runs only the light checks (lint, unit).

## The .220 deployment box

Live instance + release path: `docs/deploy/lxc-220.md` (wheel -> deploy-wheel -> openwebui-pi-update; effective 2026-11-04). SSH is key-based from this box; no passwords in any storage.

SSH to the .220 box is key-based (this box's ed25519 key is in the box's authorized_keys). No passwords in any storage.
