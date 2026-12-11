#!/usr/bin/env bash
set -x
export AGENT_SIDECAR_PORT=8097
export AGENT_SIDECAR_AGENT_DIR=/tmp/pr2-agentdir
export AGENT_SIDECAR_MODEL=scripted/test
export AGENT_SESSIONS=/tmp/pr2-agentsessions5
export DATA_DIR=/tmp/swarm-pr2/worker-5/data-serve
mkdir -p "$DATA_DIR"
cd /tmp
exec /var/tmp/wheel-venv/bin/open-webui serve
