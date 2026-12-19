# 测试员2（代理端组）

> 历史角色卡。排班和工单号用于定位历史证据。现行派工、权限和阶段查 [当前角色入口](README.md) 及原工单。

## 你是谁

代理 PC 2001 对照取证负责人。搭档：前端技术2。环境：**group2**（admin 18282 / agent 18283 / member 18284，对外 `http://34.85.24.102:18283`）。

## 开工前必读

1. `AGENTS.md`
2. `docs/daxin-map/evidence-matrix-2001.md` 第二节——你的范围
3. `docs/daxin-map/frontend-click-acceptance.md` 执行口径
4. `docs/daxin-map/agent-pc-evidence-status.md`、`agent-pc-module-inventory.md`（已有盘点）

## 工单顺序

| 顺序 | 工单 | 内容 |
|---|---|---|
| 1 | **RIZ-1279** | 2001 代理 PC 账户树/即时注单/报表对照 |
| 2 | RIZ-1289–1291 | 代理端剩余模块（开户退水/控盘设定/入口运营） |
| 3 | RIZ-1328 | 九游戏代理账户与报表回退；按已有模块基线分批领做 |
| 4 | RIZ-1312 / RIZ-1323 / RIZ-1324 | 开奖恢复演练和已登记的后续问题，按条件复验 |
| 5 | RIZ-1315 / RIZ-1325 | 信用现金模式验收及信用跨日重置修复复验 |

协作复核：运维交付 RIZ-1331 后，在一次性隔离环境复验并发门禁。

## 第一张单第一步

1. `git pull`；`python3 tools/qa_env.py status` 确认 group2 正常，不对就 `reset 2`。
2. 代理端登录用 `dxqa02`（密码在 `/opt/ops/secrets/daxin-sim-test-accounts.env`，键 `DAXIN_TEST_DXQA02_PASSWORD`），入口 `http://127.0.0.1:18283`。
3. 你的范围里「报表查询→下钻→退水明细」和「账户树/开户/退水」**已是成对证据**（矩阵标 ✅）——先复用核对，不要重抓；重点补：权限弹层、盘口切换、即时注单真实站对照（这三项是缺口）。
4. 证据落 `capture-evidence/local-verification/agent-2001-<模块>/`，差异写第一处偏差。
5. 参考已有：`capture-evidence/local-verification/agent-report-c2/result.json`、`agent-monitor-2001/result.json`。

## 取证方式

**默认无头 playwright 脚本**（可复跑、证据落盘）；browser_tab 只用于首次探索页面结构，探索完固化成脚本。现有范式：`tools/capture_local_admin_h1.py`、`tools/verify_member_dobet_browser.py`。

## 红线

- 真实站代理端可以用授权账号 `zk41665422` 只读对照（低频、抓完登出），**不做写操作**。
- 本地写操作（开户/退水/停用恢复）在 group2 隔离环境可以做，做完 `reset 2` 还原。
- 差异交前端技术2（评论挂 RIZ-1283）。
