# 工单 A3：9 游戏 GetBetData 蓝图完整性审计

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

### 9 游戏 GetBetData 蓝图完整性审计

- 端/模块：共享底座 · 全部 9 游戏
- 优先级：P0
- 现状：仅 2001 数据较完整，其余游戏蓝图来自零散取证，未系统审计赔率行数、marketType 覆盖是否齐全（A1 是已暴露的个案）。
- 目标：产出 9 游戏 `GetBetData` 赔率行数/marketType 清单对照表（真实 vs 本地），标出每个游戏的缺口；能当场修的就修。
- 步骤：逐游戏真实只读取证 `GetBetData` → 与本地蓝图逐行比对 marketType/赔率字段 → 生成缺口表 → 修复 → 重启 → 每游戏断言行数。
- 涉及：`shared/game-blueprints/game*_GetBetData.json`、`shared/sim.py`
- 证据：9 游戏对照表 + 修复 diff + 行数断言
- 依赖：无（与 A1 可合并同类项）
