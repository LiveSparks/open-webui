# Session state — pi-engine program, session 0003 (resumable)

Written 2026-11-04 end of session. Read `preferences.md` (standing orders,
now including 20 and 21), `overview.md`, `units.tsv`, `decisions.tsv` (rows
through 2026-11-04T21:05Z), and `gates.md` alongside this. The program PR1-
PR14 is merged; this session was operator-facing live-run support on the
.220 box plus the release channel built during it.

## Where the program stands

- PR1-PR14 are squashed in `dev`; Gate 3 passed; the tree was stamped GREEN
  by the lean verification of record at the pre-pi.3 dev tip (unit, perf,
  wheel; parity shards and wide e2e are deliberate arms only).
- `main` holds the stable-point merges (currently 26891567d); releases ride
  GitHub (`deploy-wheel` workflow, standing order 20) and the box updates via
  `openwebui-pi-update` (now with `--refresh`, PR 82).
- Release history: pi.1 (PR2-era tree), pi.2 (verified full program), pi.3
  (catalog baseUrl + matcher, seeded ladder endpoint, EffortPicker), pi.4
  (builtin-provider auth marker, seed ladder via store, workspace editor
  ladder). The build process for pi.3/pi.4 lives in `deploy-wheel` runs.

## The .220 box (openwebui-pi)

- Operational doc of record: `docs/deploy/lxc-220.md` (committed to dev).
  SSH: key-based only (this box's ed25519 key
  /root/.ssh/id_ed25519 is in the box's authorized_keys; password auth
  removed from storage at the operator's instruction, 2026-11-04).
- State right now: pi.4 content installed by a hand-forced
  `uv tool install --force --refresh` (the updater's stale-cache lesson);
  sidecar healthy on 8930; `PI_WHEEL_URL` pinned to the pi.4 tag URL —
  switch it back to `releases/latest/download/open_webui-0.12.3-py3-none-any.whl`
  when the next release lands for the moving pin.
- The auth-marker feature is proven at the wire on the rig; a real OpenCode
  turn on .220 (operator's credentials) is the last receipt to collect: no
  'No API key found', no MissingSessionID, session JSONL lands under
  `pi_sessions/<chat_id>/`.
- The operator has NOT yet confirmed the UI surfaces on pi.4: seeded `Effort
  Max` on a fresh chat, last-used seed across a model switch, the single
  chevron in Chat Controls, the workspace Model editor ladder. Their first
  live report said effort options appear correct.

## Open work (pick up here)

1. **PR14 lanes 5-10 receipts** (cold boot, family walk, two workers,
   steering, restart, upgrade). The runner stood down at preflight:
   sidecar dist built at `/var/tmp/pr14-lanes/sidecar-head/dist`, lane
   scripts `pr14_lane5910_*.py` not yet authored, artifacts under
   `/var/tmp/pr14-review/` pending. Full lane plans are scoped in the
   stand-down report (inbox/pr14-lanes5to10-milestones.log tail). These
   close the PR14 plan boxes; the operator may treat them as paper or run
   them - their call (ask at the drain point).
2. **Wide-e2e batch-fix pass** (~170 integration reds from the inherited
   0.12.3 surface, banked as the batch backlog, not gates) - release-gate
   evidence work, deliberate arms (`run_wide_e2e=true`).
3. **Operator-requested follow-ups on the effort surface**: watch for a
   repeat of any seeded-state race the store fix did not cover (the wire
   receipt for the sidecar marker was on the rig; the box got pi.4 by a
   hand-forced refresh - a real UI-turn check on the box is due).
4. **Retire the stray `worker@swarm.local` push source** if any session
   still holds this repo open; verified clean as of 2026-11-04 (origin/dev
   lineage PR78 -> 79 -> 80 -> 82; PR81 rebased onto it).
5. The banked shared-boot follow-up (modules all-preserve skip the store
   compare; permitted after-merge candidate, floor rationale in the
   decisions trail) stays optional, not a gate.

## Machine + workflow notes for the next session

- The dev box: 12 GB RAM, 80 GB disk; order 14 (cap all builds), order 20
  (no local release builds - Actions only), order 21 (no blocking CI waits).
- Playwright + chromium live in `/root/open-webui/.venv`; the reproduction
  rig pattern (local backend 8081 + parity-kit fake 8082 + sidecar 8931 +
  vite 5199) is the one used for effort-surface probes; screenshots in
  /var/tmp/owui-fix-check/shots (may not survive a reboot: use /var/tmp per
  the TMPDIR rule).
- ES lint crash on ModelDefaultsPanel.svelte is an environment issue, not
  file state (reproduces on a clean tree).
- svelte-check baseline 5696 errors / 188 warnings; verify NO NEW error
  positions per file (positions shift by line insertions; compare per-file
  error-class position sets).
- The frontend wheel build asserts sidecar dist contents in deploy-wheel;
  the hatch hook builds the sidecar with Node 22 - do not relax the floor.
- Wheel release naming: constant asset name
  `open_webui-0.12.3-py3-none-any.whl`; tag convention `v0.12.3-pi.N`;
  `releases/latest/download/<asset>` is the moving pin the box can use.
