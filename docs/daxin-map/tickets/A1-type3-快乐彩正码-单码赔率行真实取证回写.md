# 工单 A1：type3 快乐彩正码/单码赔率行真实取证回写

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

### type3 快乐彩正码/单码赔率行真实取证回写

- 端/模块：共享底座 · type3（2202/2203 快乐彩）
- 优先级：P0
- 现状：代理游戏切换验收已确认 type3 `GetBetData` 蓝图（78 行）缺正码(4201)与各球单码赔率行；`shared/game-blueprints/game2203_GetPageInit.json` 里有 4201 正码 20 行（共 26 行），但 `GetBetData` 蓝图未覆盖，导致正码页只有 6 行（应为 20 号码+两面）。
- 目标：2202/2203 正码、各球单码赔率行与真实站一致；正码页渲染行数正确。
- 步骤：①按风控真实站低频只读抓取 2202/2203 `GetBetData`（含正码 4201、各球单码 MarketType）；②回写 `shared/game-blueprints/game2202_GetBetData.json`/`game2203_GetBetData.json`；③核对 sim 分发逻辑；④重启 18083/18084；⑤浏览器验证正码页行数与 marketType 归属。
- 涉及：`shared/game-blueprints/`、`shared/sim.py`、`tools/verify_agent_game_switch_business.py`（参考）
- 证据：真实抓取 JSON + 本地配对截图 + 行数断言
- 依赖：无

#### 完成状态（2026-12-08）
- 状态：已完成。真实响应证据复用 `capture-evidence/member-pc` 已落盘低频只读取证，并固化索引到 `capture-evidence/type3-getbetdata-a1/manifest.json`；未重复登录真实站。
- 结果：2202/2203 `GetBetData` 各 320 行；正码 26 行、first~fourth 37 行、fifth~eighth 35 行。会员/代理浏览器 36/36 通过，证据 `capture-evidence/local-verification/type3-betdata-browser/result.json`。

