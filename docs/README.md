# 文档索引（先读这份）

> 规则：**业务规则只认 `business-model.md`；数据只认 `data/`；冲突时以这两处为准，其他文档跟着改。**
> 状态：定稿 = 用户确认过；评审 = 写好待用户过目；草稿 = 还在补。

## 功能地图与编辑器入口

从 [大信功能地图](design/feature-map.md) 查端、用户路径和证据，以 [通用技能](../.agents/skills/daxin-feature-verification/SKILL.md) 走本地验收、接口查重和统一对拍流程。编辑器打开仓库根目录。技能列表未显示时，从 [AGENTS.md](../AGENTS.md) 直接打开同一份技能。

[详细功能映射](design/functional-map-20261216.md)维护事实与归属，已纳入仓库；导航索引从它生成。[追溯审查](design/project-traceability-audit-20261219.md)记录工单完整性、依赖、技能和文档冲突的核对范围。[补拍前置](design/interface-capture-readiness.md)列最新样本差额。

| 编辑器 | 仓库入口 |
| --- | --- |
| Codex、Cursor、Devin | `.agents/skills/daxin-feature-verification/SKILL.md` |
| Claude Code | `CLAUDE.md` 导入 `AGENTS.md`，`.claude/skills/daxin-feature-verification-compat/SKILL.md` 转到通用技能 |
| 其他编辑器 | 从此页或 `AGENTS.md` 打开技能文件 |

项目目录兼容说明见 [Codex](https://developers.openai.com/api/reference/cli)、[Cursor](https://cursor.com/docs/skills)、[Devin](https://docs.devin.ai/product-guides/skills) 和 [Claude Code](https://code.claude.com/docs/en/skills)。这里确认仓库入口和链接可读；各编辑器实际加载及执行仍需在对应会话核实，文件存在不算现场已生效。

项目按 [业务块与 E2E 交付](design/delivery-workflow.md) 逐块梳理，先核游戏进入、切换与返回。范围与结论沿原工单回填。

## 阅读顺序
| # | 文档 | 内容 | 状态 |
|---|---|---|---|
| 1 | [`business-model.md`](business-model.md) | 业务总纲：层级、账户、九游戏、盘口赔率退水、占成、结算公式、报表、风控、运营、用户决策、待确认 | 定稿（随取证更新） |
| 2 | [`glossary.md`](glossary.md) | 术语表：页面叫法 / 接口字段 / 统一叫法 | 评审 |
| 3 | [`decisions.md`](decisions.md) | 用户拍板记录 D01–D23 | 定稿（只追加） |
| 4 | [`design/alignment-plan.md`](design/alignment-plan.md) / [`roadmap.md`](roadmap.md) | 当前执行顺序 / 后端工作分块与里程碑 | 执行 / 评审 |
| 5 | [`design/game-catalog.md`](design/game-catalog.md) | 九游戏目录（脚本生成）：设置玩法组、下注玩法映射、九盘赔率/退水、限额、期号 | 定稿（数据来自真实站） |
| 6 | [`design/settlement-spec.md`](design/settlement-spec.md) | 下注校验、实占计算、分账公式、余额、精度、重结算、待查 Q1–Q7 | 评审 |
| 7 | [`design/w1-data-model.md`](design/w1-data-model.md) | 数据库表设计 | 评审 |
| 8 | [`design/api-plan.md`](design/api-plan.md) | 240 个真实接口归属到工作分块（脚本生成）；顺序为 RIZ-1298 → RIZ-1611/DX-AM22 → 统一逐接口同条件对拍 | 定稿（数据）/ 评审（归属） |
| 9 | [`design/acceptance.md`](design/acceptance.md) | 验收标准、黄金数据与第三阶段统一同条件对拍门禁；缺样查重索引见 [RIZ-1309 评论 b7b2323f](https://linear.app/rizhibaocuo/issue/RIZ-1309/dx-c04-产出脱敏契约清单与重放索引#comment-b7b2323f) 和 349 附件 `RIZ-1309-archive-review-20261219.csv`，差额关联 RIZ-1299/1300/1301/1288/1303 原单评论 | 评审 |
| 10 | [`design/admin-walkthrough.md`](design/admin-walkthrough.md) | 管理端功能走查覆盖矩阵（用户亲点记录）：已测/同族推断/延后清单 | 定稿 |

## 数据（`data/`，入 git，已脱敏）
| 文件 | 生成方式 |
|---|---|
| `data/game-catalog.json` | `tools/build_game_catalog.py`（读本地真实证据） |
| `data/api-endpoints.json` | api-contract + 真实抓包/前端补充 |
| `data/golden/*.json` | 真实测试线、实时滚单、公司报表（脱敏） |

原始真实证据在本地 `capture-evidence/`（含账号与真实数据，**不入 git**）。

## 附录与历史
- 证据附录（取证过程）：`daxin-map/admin-backend-rules-20261210.md`、`per-game-backend-settings.md`、`business-semantics-from-frontend.md`、`finance-model-evidence.md`、`period-parameter-matrix.md`
- 前端验收：`daxin-map/frontend-click-acceptance.md`、`daxin-map/project-backlog.md`（UI/QA 细项）
- 公告可见范围与 H5/PC 公告读取口径：`daxin-map/riz1491-announcement-visibility-contracts.md`
- 当前阶段和原工单入口见 [对齐计划](design/alignment-plan.md) 与 [现役角色线](roles/README.md)。首批 2001 排班保存在 [历史工单](work-orders/DX-01-frontend-alignment.md)。
- 历史归档（不作状态依据）：`work-orders/WO-*`、`daxin-map/work-tickets*.md`、`tickets*/`、`audit-report*.md`、`master-gap-list.md`、`gap-register.md`、`alignment-checklist.md` 等
- 操作手册：根目录 `AGENTS.md`；账号纪律：`.devin/skills/daxin-accounts/SKILL.md`

## 维护规则
1. 新的真实证据 → 先改 `business-model.md`（标来源），再改受影响的设计文档
2. 数据类文档（目录、接口清单）只改生成脚本再重新生成，不手改
3. 用户新拍板 → `decisions.md` 追加一行，并同步总纲第十一节
4. 每次改完跑一遍一致性自查（关键数字、待查项是否在各文档一致）；改结算规则后跑 `python3 tools/check_spec_against_golden.py`（当前 162/162）
