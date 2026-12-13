#!/bin/bash
# Shared sim launched by daxin-sim@<end>.service from the pinned release directory.
# Code comes from /opt/ops/daxin-release/current; state stays in the one shared file pair.
set -euo pipefail
end="${1:?usage: run-sim.sh admin|agent|member}"
set -a
. /opt/ops/secrets/daxin-go-runtime.env
. /opt/ops/secrets/daxin.env
set +a
export DAXIN_SHARED_STATE_EXPLICIT=1
export DAXIN_STATE_FILE=/opt/workspaces/other-project/shared/state.json
export DAXIN_BETS_FILE=/opt/workspaces/other-project/shared/bets.json
cd /opt/ops/daxin-release/current
case "$end" in
  admin)  PORT=18082 exec python3 -u daxin-frontend/server.py ;;
  agent)  PORT=18083 exec python3 -u daxin-agent/server.py ;;
  member) PORT=18084 exec python3 -u daxin-member/server.py ;;
  *) echo "unknown end: $end" >&2; exit 2 ;;
esac
