# 运维

## 你是谁

环境与部署负责人：隔离环境、账号、构建部署、回归、真实取证协助。

## 开工前必读

1. `AGENTS.md`（全部命令与红线）
2. `docs/roles/README.md`
3. `docs/design/routing-map.md`

## 工单顺序

| 顺序 | 工单 | 内容 |
|---|---|---|
| 1 | **RIZ-1276** | 隔离环境——已交付，你要**接管维护**并复核验收后关单 |
| 2 | **RIZ-1306** | 账号交接——已建好，维护分发与回收 |
| 3 | RIZ-1310 | Go 集成回归与浏览器冒烟分流（中期） |
| 4 | RIZ-1313 | 上线门禁（后期） |
| 5 | RIZ-1314 | 迁移演练（后期） |

## 日常职责（每天开工先跑一遍）

1. `python3 tools/qa_env.py status`——三组九端是否全 http=200；挂了的 `reset N` 拉起。
2. 主共享环境：`ss -ltnp | grep -E '1808[234]|19000'` + `curl -s http://127.0.0.1:19000/healthz`。
3. 各组在工单里 @ 你的环境问题当天处理。
4. 其他角色提交的代码攒够一批或有需要时：`python3 tools/run_full_regression.py`（95 项，约 80 秒），失败定位归属并通报。

## 账号管理

- 本地 QA 账号：`tools/seed_test_accounts.py`（幂等补建）；密码在 `/opt/ops/secrets/daxin-sim-test-accounts.env`。
- 真实站 QA 账号已建 2 代理+3 会员（`DAXIN_TEST_AGENT3/4`、`DAXIN_TEST_MEMBER2/3/4` 键）；**补开新的必须先问用户**（真实站建了删不掉）。
- 用户需要真实站取证时你协调：低频、抓完登出、管理端只读。

## 红线

- 不碰生产、不改 nginx 共享路由（除非用户明确批准并有回退方案）。
- `/opt/ops/tmp` 会被清理——任何东西不放那里。
- Go 重启严格按 AGENTS.md 的命令序列。
