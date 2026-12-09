#!/bin/bash
# 会员端 mock 前端启动脚本
cd "$(dirname "$0")"
PORT="${PORT:-18084}"
echo "member frontend on port $PORT ..."
exec python3 server.py
