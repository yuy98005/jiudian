# 生产环境清单（cdn30-2h4g · 2026-12-09 搭建）

> 为"接 Go 后端上线运营"搭建的生产基础环境。机器：Ubuntu 22.04 / 4C / 15G / 128G 可用 / root。

## 组件清单

| 组件 | 版本 | 路径/连接 | 状态 |
|---|---|---|---|
| **Go** | 1.27.5 | `/usr/local/go/bin/go`（独立路径，系统 `/usr/bin/go` 1.18 保留不影响） | 编译验证 OK |
| **PostgreSQL** | 14.25 | `127.0.0.1:5432`，库 `daxin`、用户 `daxin` | active，已 enable |
| **Redis** | 6.0.16 | `127.0.0.1:6379` | active（PONG），已 enable |
| **nginx** | 1.18.0 | 反代入口 | 已装 |
| Python | 3.10.12 | 仿真/工具链 | 已装 |

## Go 环境使用

```bash
export PATH=/usr/local/go/bin:$PATH   # 后端开发/编译用新版 Go
go version                             # go1.27.5
```
> 注意：`/usr/local/go` 曾混入 2023 旧文件导致编译错（hashkey undefined），已干净重装。系统旧版 1.18 在 /usr/bin/go 未动。

## PostgreSQL

- 库：`daxin`，owner：`daxin`
- 密码：约定从环境变量读（`DAXIN_DB_PASSWORD`），**不写进文档/代码/日志**
- 连接测试：`PGPASSWORD=$DAXIN_DB_PASSWORD psql -h 127.0.0.1 -U daxin -d daxin -c 'SELECT 1'`
- 仅绑定本地，不对外开放 5432

## Redis

- 仅本地 6379；`redis-cli ping` → PONG
- 用途：期号状态、赔率热点、session、WebSocket 推送通道

## 启动/停止

```bash
systemctl start|stop|status postgresql redis-server
systemctl enable postgresql redis-server   # 已设开机自启
```

## 后续（待做）

- [ ] 后端项目骨架 `daxin-server/`（go mod init + Gin/GORM 依赖）
- [ ] 数据库 migrations（按 backend-blueprint 的 schema 建表）
- [ ] nginx 反代配置（前端三端 + Go 后端）
- [ ] Go 后端与现有仿真并行：仿真继续跑在 18082/18083/18084，Go 后端用独立端口灰度
