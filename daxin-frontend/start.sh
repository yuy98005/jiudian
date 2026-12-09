#!/bin/bash
# 大信 mock 前端启动脚本
cd "$(dirname "$0")"
PORT="${PORT:-18082}"
echo "starting on port $PORT ..."
exec python3 server.py
