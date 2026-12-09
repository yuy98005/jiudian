# 工单 B9：代理端 9 游戏 setting.* 真实成功 schema 取证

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

## 所属分组：B 组 · 代理端游戏内模块（2001 已闭合，复制其方法论到其余 8 游戏 + 设置/盈亏/调赔）

方法论标杆：`tools/verify_agent_monitor_playtypes.py`（即时注单纵向切片）、`tools/verify_agent_game_switch_business.py`（游戏切换）。每个游戏都要：真实取证→契约比对→修复→真实点击浏览器验收→证据留存。

---

### 代理端 9 游戏 setting.* 真实成功 schema 取证

- 端/模块：代理端 · 系统设置（basic/betlimit/odds/oddsdrop/oddsreduce/oddsreduce2/other/sell）
- 优先级：P1
- 现状：gap-register 显示这些页面大量是 `real_auth_noise_only`/`real_business_error_only`（只抓到登录失效/锁定噪音或业务错误），没有真实成功 schema。
- 目标：对当前一级代理 persona 有权限的设置页，抓到真实成功响应并回写本地 mock；无权限的明确标注权限边界。
- 步骤：真实站低频逐页只读取证 → 区分"真实成功"vs"权限拒绝"vs"业务错误" → 成功 schema 回写 `daxin-agent/mock/data/` → 重启 → 本地渲染验证。
- 风控：设置页敏感，严格单会话低频，失败不重试。
- 依赖：无
