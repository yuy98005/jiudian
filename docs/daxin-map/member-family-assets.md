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

## 九款索引与历史脚本选择

下表索引[逐款 HTTP 文件和哈希清单](../../capture-evidence/local-verification/member-family-assets-qa.json)与[实际浏览器核心脚本](../../capture-evidence/local-verification/member-family-browser-assets-qa.json)；前者的玩法、历史 HTML 和 CSS 是直接请求字节核对，不是实点加载记录。`P<N>` 是 `game-assets/type<N>/` 的 `Scripts/{app,module}.js`、`Styles/default.css`、`Htmls/Bet/` 和 `Htmls/History/`；`H<N>` 是 `_h5_assets/type<N>/` 的 `Scripts/bundle.js`、`Styles/default.css`。游戏壳各自独立：PC `_pages/games/game<ID>_index.html`，H5 `_pages/h5/game<ID>.html`。

| 游戏 | PC 族资源 | H5 族资源 | 变体必须保留的断言 |
|---|---|---|---|
| 2001 | P1 | H1 | 赛车代表；PC 与 H5 分开验，不能把 H5 报表的默认选项当成当前游戏 |
| 2002 | P1 | H1 | 极速赛车身份、75 秒、4 位期号尾码 |
| 2003 | P1 | H1 | 飞艇身份、300 秒、3 位期号尾码 |
| 2102 | P2 | H2 | 时时彩代表；分组、日期和详情游戏上下文 |
| 2103 | P2 | H2 | 极速时时彩身份、75 秒、4 位期号尾码 |
| 2202 | P3 | H3 | 快乐彩代表；连码与 PC 首次明细渲染单验 |
| 2203 | P3 | H3 | 极速快乐彩身份、75 秒、4 位期号尾码；与 2202 同实现但不同输入 |
| 2300 | P4 | H4 | 快三代表；H5 按实际入口可见性核对，不继承前三族快选/长龙 |
| 2301 | P4 | H4 | PC「更多游戏」入口、极速快三身份、75 秒、4 位期号尾码；H5 独立选择 |

**PC：同字节 HTML，不同初次加载配置。** 四族 `history/date/period/detail.html` 可复用选择器和「历史 → 日期 → 期号 → 明细 → 逐级返回」脚本。四族 `Scripts/app.js` 都将明细指到 `/Member/GetBetDateDetail`，但 P3 的初次明细路由及 `betprint` 未挂 `G.format.historydetail`，P1/P2/P4 挂了它；四族 `Scripts/module.js` 的明细重新取数逻辑仍调用该 formatter。不能从模板哈希推断首次加载与筛选/翻页渲染等价；如需进一步核对分组标记，选 P3 代表与另一个有 formatter 的族，用不同 `PrintTime` 的多行样本对照首次加载和重新取数。现有固定合成浏览器证据覆盖 4/4 的单条唯一明细、空筛和逐级返回，不覆盖该多行差异；`BetMoney` 与 `TotalBetMoney` 在此种子中相等，不裁定金额字段。

**H5：分型包不同，历史走同形路由而非 PC 的期号页。** 四包均将 `/weekstat`、`/WeekStatDate`、`/WeekStatDetail` 导向对应组件；当前四包未见独立 `WeekStatPeriod` 或 `/Member/GetBetPeriodSummary`。报表默认「全部彩种」`0`；日期跳转使用显式选择值 `gameid`，明细跳转使用日期行数据的 `GameId`，并传日期、结算态，明细读取再带 `WinLoseStatus` 和 `pageindex`。可复用 H5 专用的导航/空态断言结构，但要明确选中游戏，并分别断言外壳、iframe、日期请求和明细请求的游戏上下文；不要用 PC 期号路径或仅用外壳游戏号代替。此处只确认已编译路由与取数结构相同，不认定组件字节相同、非空明细已验或双布局交互等价。

**布局与待验分离。** H5 两布局共用外壳 `common` 和 `game-entry.js`，分型 bundle/CSS 按游戏族选择，不是按布局各选一套文件；`Areas/H5/Styles/app.css` 属外壳，不是分型 iframe 样式。PC 使用独立外壳和分型模块，不套用 H5 布局断言。复用下面的已有切换、窄屏和草稿证据时保持原范围：H5 历史非空、两布局返回及原站对照不得由静态签名或普通切换证据补齐；PC group3 固定非空、金额契约也仍按独立证据判断。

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
