# Overview — Open WebUI x pi engine program (append-only)

- Program armed on the operator's go. Plan: `docs/plan/pi-engine-plan.md`. Playbook: `poteto-mode/playbooks/orchestrate.md`.
- Forge resolved to `gh` (no `origin` CLI). Swarm worker model: `grok-4.7-xhigh-fast` (no pstack rule present).
- Drift found at arm time: `docs/agents/` absent on trunk, so the tracker-snapshot step cannot run. Parked as Gate 2 in `gates.md`.
- Store: `/root/open-webui/.orchestrate/pi-engine/`. Trail: `decisions.tsv`. Units: `units.tsv`. Standing orders: `preferences.md`.
- Dependency graph: PR1 → (PR2, PR3) → PR4 → (PR5, PR6, PR7, PR8, PR12, PR13; PR9 after PR4+PR5) → PR10 after PR6+PR9 → PR11 after PR4+PR9 → PR14 last.
- Review-gated PRs: 3, 7, 10, 11, 14 wait for the operator's click with screenshots and video.
