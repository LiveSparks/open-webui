# PR1 fix-round brief (round 1)

You are a fresh owner for PR1, fix round 1. Read your standing orders at `/root/open-webui/.orchestrate/pi-engine/preferences.md` and the original brief at `/root/open-webui/.orchestrate/pi-engine/briefs/pr1.md` first; both still apply. Work in poteto style.

## State you inherit
PR 28 on `LiveSparks/open-webui`, branch `feat/pi-sidecar`, head `ce85b46f5beb5f8be38ef9be55071ed977dc4f85`. Unit, gates, and eight of ten live lanes PASS at that head. Two findings need fixes.

## Finding 1 (sidecar code). The version handshake gates only `/health`
Lane 7 proved `POST /sessions` accepts a client with a wrong `x-agent-client-version` and opens a real session; by inspection `prompt`, `steer`, and `abort` never check it either (`sidecar/src/http.ts`, the check lives only in `handleHealth`). The handshake's purpose is bounding drift between the OWUI client and the pinned pi SDK; a silent accept defeats it. Fix: enforce the handshake on every route (hoist it into the shared request handler), with the same 409 body shape. Update the unit specs to cover a rejected prompt and a rejected session-create.

## Finding 2 (tests fork). The boot script's fake port is hardcoded
`agent_sidecar/boot_sidecar.sh` in `LiveSparks/open-webui-tests` starts the fake provider on fixed port 8931. Lane 1's sidecar port is 8931, so concurrent lanes collide and the health probe can read the wrong process. Fix: derive the fake port from the sidecar port argument (for example `18930 + (port - 8930)`), and make the health probe assert the responder is the fake (check the body shape it expects) before declaring the sidecar live. Commit on the fork's `main` and `feat/agent-sidecar-lane-kit`.

## Scope
Only `sidecar/` in the open-webui repo and `agent_sidecar/` in the tests fork. Nothing else.

## Verify before you push
`npm ci && npm run lint && npm run typecheck && npx vitest run` in `sidecar/`, all exit 0. Boot with the fixed script twice concurrently on different ports to prove no collision.

## PR mechanics
Push new commits to `feat/pi-sidecar` (no force-push; this is a normal follow-up commit). Rebase onto current trunk only if trunk moved. Update the PR body's Verification section with the new head SHA and the new vitest summary. Do not merge. Report the new head SHA, what changed, and the commands you ran, per the REPORT shape in the original brief.
