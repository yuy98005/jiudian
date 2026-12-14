#!/bin/bash
# 常驻 dev sim（daxin-dev-sim@admin|agent|member.service）。
# 代码树由 code.env 的 DAXIN_DEV_CODE 决定（dev_env.py use 切换）；
# 状态文件固定 /opt/ops/daxin-dev/，桥接与写穿全部指向 dev Go 19100，不碰共享 19000。
set -euo pipefail
end="${1:?usage: run-sim.sh admin|agent|member}"
set -a
. /opt/ops/secrets/daxin-go-runtime.env
. /opt/ops/secrets/daxin.env
. /opt/ops/secrets/daxin-dev.env
set +a
. /opt/ops/daxin-dev/code.env
export DAXIN_SHARED_STATE_EXPLICIT=1
export DAXIN_STATE_FILE=/opt/ops/daxin-dev/state.json
export DAXIN_BETS_FILE=/opt/ops/daxin-dev/bets.json
export DAXIN_GO_BASE_URL=http://127.0.0.1:19100
export DAXIN_GO_QUOTE_BASE=http://127.0.0.1:19100
export DAXIN_GO_LEDGER_BASE=http://127.0.0.1:19100
export DAXIN_GO_READ_SOURCE=1
# 即时注单注额取 Go 账房真值（与共享环境发布后一致）
export DAXIN_GO_MONITOR_SOURCE=1
export PYTHONDONTWRITEBYTECODE=1
# 与共享环境一致：只有会员端开严格模式，代理/管理端 fail-soft
case "$end" in
  member) export DAXIN_GO_QUOTE_STRICT=1 DAXIN_GO_LEDGER_STRICT=1 DAXIN_GO_READ_STRICT=1 ;;
esac
cd "$DAXIN_DEV_CODE"
case "$end" in
  admin)  PORT=18682 exec python3 -u daxin-frontend/server.py ;;
  agent)  PORT=18683 exec python3 -u daxin-agent/server.py ;;
  member) PORT=18684 exec python3 -u daxin-member/server.py ;;
  *) echo "unknown end: $end" >&2; exit 2 ;;
esac
