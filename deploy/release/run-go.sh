#!/bin/bash
# Shared Go backend launched by daxin-go.service. Secrets are sourced, never printed.
set -euo pipefail
set -a
. /opt/ops/secrets/daxin.env
. /opt/ops/secrets/daxin-go-runtime.env
set +a
export DAXIN_BRIDGE_STATE_FILE=/opt/workspaces/other-project/shared/state.json
exec /opt/ops/bin/daxin-srv
