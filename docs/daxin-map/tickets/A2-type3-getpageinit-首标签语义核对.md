# 工单 A2：type3 GetPageInit 首标签语义核对

> 大信三端本地 1:1 仿真项目 · 可独立执行工单（本文件已含项目背景与通用纪律，单独复制即可执行）。

## 项目背景（全局底数）

三端总路由 549，真正闭合仅 5；视觉缺失 544、浏览器业务未验收 469、真实 API 证据缺失 304；写操作页面 200（本地闭环 58、待闭环 141）。

## 通用纪律（必须遵守）

1. **项目根**：`/opt/workspaces/other-project`（非 git 仓库，**不要**套用 /opt/cdnfly 的 git 提交流程）。
2. **端口**：管理 18082、代理 18083、会员 18084。进程用 `/proc/<pid>/cwd` 区分：`daxin-frontend`=管理、`daxin-agent`=代理、`daxin-member`=会员。
3. **改完 `shared/sim.py` 必须重启对应端口 server 进程**才生效；三端共用 sim，改动影响面要想清楚。
4. **凭据**只放 `/opt/ops/secrets/daxin.env`，不要把账号密码写进代码/文档/工单。真实站账号见 `.devin/skills/daxin-accounts/SKILL.md`（处理登录/抓取/账号权限先读该 skill）。真实账号：代理=一级代理(Level2)、会员 `huiyuan1111`、管理 `cat66666`（管理端默认只读）。
5. **真实站取证风控**：低频、单会话、不连扫敏感模块、抓完登出、失败不自动重试。真实站写操作只在被授权的测试账号上做，且操作后必须恢复原状。
6. **口径纪律**：回归测试通过 ≠ 业务验收完成；局部烟测不能冒充整体验收；每个结论必须有真实证据，推断必须明确标注"推断"。本地闭环(`local_verified`)不能冒充真实站写成功(`real_and_local_verified`)。
7. **临时输出**放 `/opt/ops/tmp/` 或带语义文件名，**不要**写 `/tmp/a`、`/tmp/b` 等单字符文件（触发主机安全误报）。
8. **证据产出**：浏览器/接口证据存 `capture-evidence/<工单语义目录>/`；验证器存 `tools/verify_*.py`；单元测试存 `tests/test_*.py`。
9. **收尾**：完成后更新 `docs/daxin-map/` 对应账本与 `PROJECT-NOTES.md`，并跑全量回归（`for t in tests/test_*.py; do python3 "$t"; done`），当前基线 32/32。
10. **回复用中文**。

---

## 所属分组：A 组 · 共享数据底座（优先级最高，代理+会员两端同时受益）

三端共用 `shared/sim.py` + `shared/game-blueprints/`。底座错则两端一起错，优先做。

---

### type3 GetPageInit 首标签语义核对

- 端/模块：共享底座 · type3
- 优先级：P1
- 现状：`SumMoney`/`TotalStatData` 已按真实蓝图修过（type3 len 11），但 `GetPageInit` 首标签（默认选中玩法）语义未与真实站逐项核对。
- 目标：type3 各游戏 `GetPageInit` 首标签、玩法分组、SumMoney 顺序与真实站一致。
- 步骤：真实只读取证 2202/2203 `GetPageInit` → 比对本地 → 修蓝图/sim → 重启 → 断言首标签与分组数。
- 依赖：建议 A1 后做

#### 完成状态（2026-12-08）
- 状态：已完成。未重复登录真实站；按风控复用既有代理端只读证据。2202 覆盖 11 个玩法分组，2203 覆盖默认首标签 zhengm；证据索引 `capture-evidence/type3-getpageinit-a2/manifest.json`。
- 修复：`shared/game-blueprints/game2202_GetPageInit.json` 补齐真实首标签蓝图；`shared/sim.py` 修正 type3 裸调/缺省 `GetPageInit` 不再返回 320 行全量盘口，而是首标签正码 26 行；`TotalStatData` 前八行名称修正为“第一球”~“第八球”。
- 已核对语义：首标签=正码/zhengm；SumMoney 顺序=正码、两面盘、第一球~第八球、其他；分组行数=26/78/37/37/37/37/35/35/35/35/6。
- 验证：`tests/test_type3_monitor_pageinit.py` 4/4；18083 HTTP 断言 0 失败（`capture-evidence/type3-getpageinit-a2/after-compare.json`）；浏览器真实点击 2202/2203 各 11 个标签全通过（`capture-evidence/local-verification/agent-type3-monitor-pageinit/result.json`）。
- 回归：并发干净全量 `/opt/ops/tmp/b13-full-regression-final.log` 为 42/42，其中包含本工单新增测试 4/4。
