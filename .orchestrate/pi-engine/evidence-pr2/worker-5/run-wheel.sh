#!/usr/bin/env bash
set -x
V=/var/tmp/wheel-venv/lib/python3.11/site-packages/open_webui
export WEBUI_STATIC_DIR=$V/frontend
export WEBUI_SECRET_KEY=whl-test
export AGENT_SIDECAR_PORT=8097
export AGENT_SIDECAR_AGENT_DIR=/tmp/pr2-agentdir
export AGENT_SIDECAR_MODEL=scripted/test
export AGENT_SESSIONS=/tmp/pr2-agentsessions
export AGENT_SIDECAR_ENTRYPOINT=$V/sidecar/dist/index.js
export DATA_DIR=/tmp/swarm-pr2/worker-5/data
mkdir -p "$DATA_DIR"
cd /tmp
exec /var/tmp/wheel-venv/bin/open-webui serve
