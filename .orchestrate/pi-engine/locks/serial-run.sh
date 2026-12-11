#!/bin/bash
# Gate-8 serial wrapper: ALL heavy rounds machine-wide (pytest lanes, boots,
# npm/svelte builds, shared-venv installs) go through this. Cheap static
# checks (ruff, pylint -E, tsc, eslint) do not.
set -u
LOCK="/root/open-webui/.orchestrate/pi-engine/locks/heavy.lock"
LOG="/root/open-webui/.orchestrate/pi-engine/locks/heavy.log"
WAIT_MIN="${WAIT_MIN:-480}"
export TMPDIR=/var/tmp
printf '%s PR=%s claim=%s\n' "$(date -u +%FT%TZ)" "${PR_ID:-?}" "$*" >> "$LOG"
if [ "${RUN_NPM_BUILD:-}" = "1" ] && [ "${NODE_OPTIONS:-}" = "" ]; then
  NODE_OPTIONS="--max-old-space-size=5120"
  export NODE_OPTIONS
fi
exec flock -w $((WAIT_MIN * 60)) "$LOCK" -c "$(printf '%q ' "$@")"
