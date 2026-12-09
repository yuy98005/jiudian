# 工单 B10：代理端 stat 盈亏统计取证与本地对齐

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

### 代理端 stat 盈亏统计取证与本地对齐

- 端/模块：代理端 · stat.stat / stat.detail（盈亏/货量统计）
- 优先级：P1
- 现状：`/Stat/GetBetData`、`/Stat/SellDetailInitial` 有 schema 但业务数值未与注单对账。
- 目标：盈亏统计页面渲染正确，且数值能与共享 `bets.json` 注单对平。
- 步骤：真实只读取证 → 比对本地 → 种入已知注单 → 验证统计数值与注单一致。
- 依赖：与 F2（数值对账）协同


## 完成记录（2026-12-08）

状态：**本地闭环完成；真实非空数值口径仍标记为推断，待 F2 接层级资金模型。**

- 真实只读取证：type1 当前账号 `/Stat/GetBetData` 为空统计 schema（`Level=2`、`ProxyList=null`、`SumMoney` 长度 3、`Datas=[]`）；type3/type4 既有真实证据分别确认 `SumMoney` 长度 7/5；裸 `/Stat/SellDetailInitial` 精确返回 `Status=2 / 传入的期号错误：0`。
- 本地实现：`shared/sim.py` 新增 `/Stat/GetBetData` 与 `/Stat/SellDetailInitial` 动态分支，不再落回冻结静态 mock；按游戏类型保留 type1/type3/type4 schema 差异，当前期、上期开奖、长龙/近期开奖、封盘状态与共享注单联动。
- 数值口径：`BetCount/BetMoney/AvgOdds` 直接由共享 `bets.json` 对平；`RiskMoney` 默认按旧非空 schema 样本反推的 5% 占成计算，可用 `state.finance.stat_share_rate` 覆盖；`MaxLoss=RiskMoney*AvgOdds`，`ProfitMoney=RiskMoney-MaxLoss`，`PreProfitMoney=同 MarketType 总占成+总退水-本项 MaxLoss-DiffMaxLoss`。当前无赔率历史差/真实补货链路，`DiffMaxLoss/AllSellMoney` 不冒充真实；退水仅在注单显式带费率时计入。
- 边界：普通会员注单不进入补仓明细；只有显式 `IsSell`/`IsCompanyOuterBet` 注单进入 `stat.detail`。撤单、往期单、跨游戏注单均不计入当前 stat。
- 验证：`tests/test_agent_stat_reconciliation.py` 5/5 通过；`tools/verify_agent_stat_b10.py` 浏览器/API 19/19 通过，证据在 `capture-evidence/local-verification/agent-stat-b10/`（含 stat/stat.detail 截图）。验证后共享 state/bets 已恢复，18083 当前空统计与真实空 schema 对齐。
- 限制：真实站未抓到当前账号非空 `Datas` 行，因此占成 5%、顶部 `SumMoney` 是否原始货量、`TodayProfit` 公式均属证据外推断；不能声称为真实站字段级一致，F2 需要用真实层级/资金证据替换。
