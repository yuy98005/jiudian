# 共享环境发布与常驻

- 代码：`/opt/ops/daxin-release/<短提交>` 是固定提交的 git 分离工作区；`current` 符号链接指向在用版本。
- Go：`/opt/ops/daxin-release/artifacts/daxin-srv-<短提交>` 安装为 `/opt/ops/bin/daxin-srv`，`vcs.modified=false`。
- 状态：sim 仍读写唯一共享文件 `/opt/workspaces/other-project/shared/{state,bets}.json`，通过 `DAXIN_SHARED_STATE_EXPLICIT=1` 显式指定，不进入隔离模式，因此 Go 写穿保持开启。Go 的 `DAXIN_BRIDGE_STATE_FILE` 指向同一 `state.json`。
- 本机密钥文件（`local_rsa_*`、`local_session_secret`）在发布目录中为指向主工作区的符号链接，不进仓库。
- 服务：`daxin-go.service`、`daxin-sim@admin|agent|member.service`，日志看 `journalctl -u <unit>`。
- 会员灰度：`/opt/ops/daxin-release/member.env` 只放非秘密的 `DAXIN_GO_*` 白名单变量。
- 三端裁决一致：`agent.env`/`admin.env` 仅含 `DAXIN_GO_READ_SOURCE=1` 与 `DAXIN_GO_LEDGER_BASE`（不含 STRICT，fail-soft）。三端 sim 共享同一 state.json，结算/信用重置对 Go 管辖账户的短路必须在任意一端执行时口径一致；代理/管理端前端不调用会员桥接路径，行为无其他变化。

## 升级

1. `git worktree add --detach /opt/ops/daxin-release/<新短提交> <提交>`，补三个本机密钥符号链接。
2. 在新目录构建 Go 到 `artifacts/`，核对 `vcs.modified=false` 和 SHA-256。
3. 备份 `/opt/ops/bin/daxin-srv` 与当前 `current` 指向，切换 `current`、安装新二进制，`systemctl restart daxin-go daxin-sim@admin daxin-sim@agent daxin-sim@member`。
4. 做只读探针：`/healthz`、`/readyz`、三端首页、未登录报表 401。

## 回退

把 `current` 指回上一目录、恢复上一 Go 二进制，重启四个服务。若需完全回到旧方式：`systemctl disable --now` 四个服务后，在会话里运行 `/opt/ops/daxin-go-start.sh` 与 `/opt/ops/daxin-start.sh admin|agent|member`。
