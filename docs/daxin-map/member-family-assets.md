# 会员 PC/H5 四族复用边界（RIZ-1335）

复跑：`env -u DAXIN_MEMBER_LOCAL python3 tools/compare_member_family_assets.py`。输出包含九款的文件路径、SHA-256、游戏参数及 HTTP 字节核对。检查使用一次性本地仿真，不登录原站、不执行下注；PC/H5 游戏壳按本地文件和现有入口浏览器证据识别，本次未重新登录取壳响应。

| 族模板 | 代表 / 变体（每期秒数 / 期号尾位） | PC 玩法差异范围 | H5 必验点 |
|---|---|---|---|
| `type1` 赛车 | 2001 180/3；2002 75/4；2003 300/3 | `ball`、`guany`、`liangm` | 代表验两套布局的玩法、快选/两面长龙入口及返回；2002、2003 单验游戏身份、期号和不同倒计时 |
| `type2` 时时彩 | 2102 180/3；2103 75/4 | `guoguan`、`sebo`、`zhengh`、`zongh` 等 | 代表验玩法分组与触控；2103 单验高速周期、期号及入口切换 |
| `type3` 快乐彩 | 2202 180/3；2203 75/4 | `lianm`、`zhengm` 等；连码交互不沿用赛车结论 | 代表验连码选择/关闭以及历史明细；2203 单验高速周期及实际游戏上下文 |
| `type4` 快三 | 2300 180/3；2301 75/4 | `yuxx`、`zhengh`；2301 另验「更多游戏」入口 | 两款各验对应游戏与期号；族包未发现独立 `QuickSelect.vue`、`DoubleDragons.vue`，仍按真实可见性验入口，不套用前三族 |

**同文件。** 同一平台、同一族的游戏指向同一套静态玩法资源。PC 请求表面都走 `/g/`，按 iframe 游戏上下文分发到 `game-assets/typeN/`；H5 游戏壳直接引用 `/_h5_assets/typeN/`。H5 外层另有共用 `common` 包及 `game-entry.js`；PC 外层也独立于游戏模块。两端不可相互替代。

**不同文件、字节相同。** PC 四族的 `history/date/period/detail` 模板逐文件一致，可共用下钻脚本，但仍要用每族样本核对游戏参数、非空与空态、逐级返回。四族 `Htmls/Bet/quick-set.html` 也同字节，可复用模板断言；快选入口是否可见、保存和回读仍须分别验证，不能套用 H5 快选结论。`Bet/order.html` 只有 type1 和 type2 互相一致，type3 和 type4 各为独立版本；相同订单模板不代表玩法组件或选择语义相同。

**同族模板、不同参数。** 九款各有独立游戏壳文件；除了 `GameId`、标题和资源版本，周期长度、期号位数和开封盘时点也可能不同。每款仍需核入口、切换、标题、游戏上下文与该款期号；不要按族代表复制期号和赔率。PC 刷新行为与 H5 深链保留分开验。

**不同渲染资源。** PC 四族的 `module.js`、H5 四族的游戏 `bundle.js` 都各不相同，玩法模板和布局验收按族代表深测。H5 的 `WeekStat`、`WeekStatDate`、`WeekStatDetail` 都位于各族包；这里只核对组件存在和整包字节，不证明组件彼此相同，也不证明在两套布局都显示。

**浏览器实际加载。** 测试员 3 在一次性本地仿真登录并逐款切换，捕获 `ifr_main` 收到的核心脚本：PC `module.js` 9/9、H5 `bundle.js` 9/9。前端复核了响应路径、游戏 ID、族编号和 SHA-256，与当前文件及资源清单一致。证据为 `capture-evidence/local-verification/member-family-browser-assets-qa.json`。这只验证核心脚本，不包含登录后壳响应字节、完整请求图或历史组件交互。

## 可复用的浏览器证据

下列证据路径相对于 `capture-evidence/local-verification/`。这些是独立于资源哈希的交互结果；复用时保留各自的环境和范围。

| 范围 | 已有结果与证据 | 仍需单验 |
|---|---|---|
| PC 外壳、变体（RIZ-1329） | `verify_member_pc_shell_games.py` 九款切换；`member-pc-1329-qa/sibling-period-markets.json` 五款变体的期号与代表玩法 5/5 | 切换后刷新缺原站同输入对照（RIZ-1337）；不从 H5 推断 PC 行为 |
| PC 历史（RIZ-1329） | `verify_member_pc_history_families.py` 一次性仿真四族非空下钻 4/4；`member-pc-1329-qa/group3-history/empty-date-checks.json` 为 group3 四族空日期与返回 4/4 | group3 同一测试会员的四族固定已结样本，以及对应的期号、明细和逐级返回 |
| H5 入口与切换（RIZ-1308、RIZ-1330） | 复用 RIZ-1308 九款入口及深链证据；`member-h5-1330-qa/game-switch.json` 在 390×844 双布局逐款切换 18/18 | 切换结果不代表每款所有玩法或四档视口均已逐款深验 |
| H5 选择器、规则触控与返回（RIZ-1330） | `member-h5-1330-qa/ordered-entry-recheck-complete/family-narrow.json` 按原四视口顺序单轮 32/32；此前 `family-narrow.json` 与 `family-narrow-430.json` 合并去重也是 32/32；前端侧可复跑 `verify_member_h5_rule_touch.py` | 首轮 430×932 有初始化超时；后续单轮及定向复验 `member-h5-1330-qa/entry-timing.json` 未复现，原因仍未知 |
| H5 草稿关闭、重开及清空（RIZ-1330） | `member-h5-1330-qa/order-cancel.json`（360×640）与 `order-cancel-{375,390,430}.json`：四族 × 双布局 × 四视口 32/32，0 次 `/Bet/DoBet` 请求尝试 | 仅验证普通选注的取消闭环；不替代快乐彩连码选择/组合校验、提交路径或真机软键盘 |

快选保存仍跟踪 RIZ-1322，PC 排序回读跟踪 RIZ-1321。以上结果均不替代原站逐款成对交互。
