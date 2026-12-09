# 工单 E1：H5 真实登录初始化（替换 mock DoLogin）

> 大信三端本地 1:1 仿真项目 · 第二轮可独立执行工单（本文件已含项目背景与通用纪律，单独复制即可执行）。

## 项目背景

第一轮 53 工单审查（audit-report-20261209.md）：约 28 个完成（A/B/C 组全部、D1/D2、F2主干、F7），约 25 个未完成。本轮只做的确未完成项 + INFRA 并发污染根治，已完成项不要重复。测试/共享 state 并发污染是本项目已确认的真实工程问题，所有写 state 的测试/验证器必须用 DAXIN_STATE_FILE 隔离。全量回归当前基线 52/52。

## 通用纪律（必须遵守）

1. **项目根**：`/opt/workspaces/other-project`（非 git 仓库，**不要**套用 /opt/cdnfly 的 git 提交流程）。
2. **端口**：管理 18082、代理 18083、会员 18084。进程用 `/proc/<pid>/cwd` 区分：`daxin-frontend`=管理、`daxin-agent`=代理、`daxin-member`=会员。
3. **改完 `shared/sim.py` 必须重启对应端口 server 进程**才生效；重启后**必须**用 `/proc/<pid>/cwd` + `ss -ltnp` 验证真实监听进程（不能只看 pid 文件，旧进程可能仍占端口）。
4. **凭据**只放 `/opt/ops/secrets/daxin.env`，不要把账号密码写进代码/文档/工单。真实站账号见 `.devin/skills/daxin-accounts/SKILL.md`。真实账号：代理=一级代理(Level2)、会员 `huiyuan1111`、管理 `cat66666`（管理端默认只读）。
5. **真实站取证风控**：低频、单会话、不连扫敏感模块、抓完登出、失败不自动重试。真实站写操作只在被授权的测试账号上做，且操作后必须恢复原状。
6. **口径纪律**：回归测试通过 ≠ 业务验收完成；局部烟测不能冒充整体验收；每个结论必须有真实证据，推断必须明确标注"推断"；本地闭环(`local_verified`)不能冒充真实站写成功(`real_and_local_verified`)；权限拒绝/真实空 schema 不能伪造非空数据。
7. **临时输出**放 `/opt/ops/tmp/` 或带语义文件名，**不要**写 `/tmp/a`、`/tmp/b` 等单字符文件（触发主机安全误报）。
8. **证据产出**：浏览器/接口证据存 `capture-evidence/<工单语义目录>/`；验证器存 `tools/verify_*.py`；单元测试存 `tests/test_*.py`。
9. **收尾**：完成后更新 `docs/daxin-map/` 对应账本与 `PROJECT-NOTES.md`，并跑全量回归（`for t in tests/test_*.py; do python3 "$t"; done`），**当前基线 52/52**。
10. **回复用中文**。

### 第一轮教训（验收/验证时必须遵守）

11. **测试与共享 state 并发污染（本项目已确认的真实问题）**：`shared/state.json`/`shared/bets.json` 是全局文件，多个测试/验证器并行写会互相污染，导致"单跑通过、串行/并行偶发失败"。**任何会写共享 state 的新测试/验证器，必须用 `DAXIN_STATE_FILE` 指向隔离文件**（参考 `tools/verify_agent_operator_pages_c4.py` 与 `tests/` 现有隔离写法），播种后尽快执行、关键步骤加探针快照。发现异常先 `pgrep -af` 查是否有并行验证进程，不要急于改实现。
12. **Playwright 验证器陷阱**：`response` 事件回调里不能同步解析 body（改为事件外惰性 hydration）；sync 模式不能只用 `time.sleep` 等网络（必须用 `wait_for_timeout` 泵事件）；`Frame.screenshot` 在当前版本不存在（用整页截图）。
13. **不用裸 hash 冒充真实点击**：玩法/导航验收要像用户一样从 shell/入口真实点击进去，记录真实点击路径。
14. **投注 iframe 别认错**：正确投注 iframe 是 `/App/Index?...#!...`，不要把 `GetLatestDrawResult` 期号状态小 iframe 当投注 iframe。

---

## 所属分组：P0 组 · 端级硬伤（三端 1:1 仿真的关键缺口）



---

> **执行批次：第 1 批** · 轨道C+A（改sim实现 + 真实站取证；占同批改sim与真实站两个名额）
> 批次说明：改sim登录状态机 + 真实站取证；H5一切业务前提
> 并发规则：每批最多 1 个改sim(C) + 1 个真实站(A) + 2~3 个纯本地(B)；批次间按依赖串行。详见 `INDEX.md`。

### H5 真实登录初始化（替换 mock DoLogin）

- 端/模块：会员 H5 · 登录/初始化
- 优先级：P0
- 现状：`/H5/Member/DoLogin` 仍接受任意 `Info=x` mock 成功，未接真实登录、初始化、安全状态机。H5 是双层 Vue（外层 shell + 内层游戏 iframe），与 PC 的 G.map 完全不同。注意：sim 的 `place_bet` 已统一 PC/H5 提交格式，H5 下注数据层有基础，缺的是登录初始化链。
- 目标：真实站 H5 登录→`/H5/Member/GetAgreement`→`/H5/App/Index` 初始化契约取证，本地复刻真实初始化流程（会话、MemberInfo、游戏列表、game_sid）；DoLogin 不再无脑 mock 成功。
- 步骤：①真实低频取证 H5 登录初始化全链响应（含 MemberInfo、游戏列表、外层/内层跳转）；②本地实现真实初始化状态机；③验证初始化数据正确；④错误凭据/未完成初始化按真实拒绝。
- 涉及：`daxin-member/server.py`、`daxin-member/webroot/_h5_assets`、`shared/sim.py`
- 证据：真实初始化响应 + 本地配对 + 登录状态机断言
- 依赖：无（H5 一切业务的前提，E2~E5 都依赖它）
