# 工单 INFRA1：测试/仿真共享 state 并发污染根治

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

## 所属分组：INFRA 组 · 基础设施（最高优先，是本轮所有工单并行执行的前提）



---

> **执行批次：第 0 批** · 轨道C（改 shared/sim.py，与同批其他改sim工单互斥，同批最多1个）
> 批次说明：并发污染根治；无依赖，必须第一个单独完成
> 并发规则：每批最多 1 个改sim(C) + 1 个真实站(A) + 2~3 个纯本地(B)；批次间按依赖串行。详见 `INDEX.md`。

### 测试/仿真共享 state 并发污染根治

- 端/模块：基础设施 · 测试与仿真 state 隔离
- 优先级：**P0（最高）**
- 现状：`shared/state.json`/`shared/bets.json` 是全局单文件，所有测试/验证器/三端 server 共享读写。审查已复现：并行写后 `test_settlement_history` 等失败；第一轮各工单回归数字 42/42~52/52 不一、多名"有红但隔离复跑通过"，根源就是并发污染。`DAXIN_STATE_FILE` 隔离机制目前只有 1 个验证器在用，未铺开。
- 目标：让测试/验证器可安全并行、全量回归结果稳定可信，不再有"顺序依赖/并发偶发红"。
- 步骤：①审计所有 `tests/test_*.py` 与 `tools/verify_*.py`，标出哪些读写共享 state/bets；②把 `DAXIN_STATE_FILE`（及对应的 bets 隔离，若 sim 把 bets 路径独立化）统一接入测试基类/验证器公共登录骨架，让每个测试/验证器默认用隔离副本而非全局文件；③三端 server 生产态仍用真实共享文件，隔离只用于测试/验证；④写一个并发压力验证脚本：同时跑 5+ 个写 state 的测试，断言全过且全局 `shared/state.json`/`bets.json` 不被污染；⑤连续跑 3 遍全量回归，结果须稳定一致。
- 验收标准：任意并行/串行组合下全量回归稳定通过；测试不再依赖执行顺序；新增测试默认继承隔离。
- 涉及：`shared/sim.py`（state/bets 路径可注入化）、`tests/`、`tools/verify_*.py`
- 证据：并发压力验证结果 + 3 遍稳定全量回归日志 + 隔离机制说明
- 依赖：无；**强烈建议最先做，否则本轮并行跑工单仍会互相污染**
