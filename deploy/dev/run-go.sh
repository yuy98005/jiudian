#!/bin/bash
# 常驻 dev Go 后端（daxin-dev-go.service）。开发环境专用：
# 独立库 daxin_dev、独立端口 19100、local 开奖源、独立令牌。
# 密钥只 source 不打印；DB 密码复用共享运行时密钥文件，库名强制 daxin_dev。
set -euo pipefail
set -a
. /opt/ops/secrets/daxin-go-runtime.env
. /opt/ops/secrets/daxin.env
. /opt/ops/secrets/daxin-dev.env
set +a
export DAXIN_ENV=dev
export DAXIN_PORT=19100
export DAXIN_DRAW_SOURCE=local
export DAXIN_AUTH_ALLOW_EMPTY_PASSWORD=false
export DAXIN_DATABASE_URL="host=127.0.0.1 port=5432 user=daxin password=${DAXIN_DB_PASSWORD} dbname=daxin_dev sslmode=disable"
export DAXIN_BRIDGE_STATE_FILE=/opt/ops/daxin-dev/state.json
exec /opt/ops/daxin-dev/bin/daxin-srv
