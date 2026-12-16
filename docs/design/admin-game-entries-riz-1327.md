# RIZ-1327 管理端九游戏入口首验

`python3 tools/verify_admin_game_entries.py` 在 group1 管理端直连执行，真实点击菜单，禁止业务写请求和外站请求。Chromium 视口 1650×950，DPR 1；本地正常登录，无垫片、无直跳。截图只保留游戏菜单条并遮罩金额。构建记录以 JSON 中的 checkout 和运行时实测为准，未核验服务构建版本。

| 游戏 ID | 入口 | iframe URL 游戏 ID | 预期运行时类型 | 实测运行时 ID / 类型 |
| --- | --- | --- | --- | --- |
| 2001 | 主菜单（从 2301 返回） | 2001 | 1 | 2001 / 1 |
| 2002 | 主菜单 | 2002 | 1 | 2001 / 1 |
| 2003 | 主菜单 | 2003 | 1 | 2001 / 1 |
| 2102 | 主菜单 | 2102 | 2 | 2001 / 1 |
| 2103 | 主菜单 | 2103 | 2 | 2001 / 1 |
| 2202 | 主菜单 | 2202 | 3 | 2001 / 1 |
| 2203 | 主菜单 | 2203 | 3 | 2001 / 1 |
| 2300 | 主菜单 | 2300 | 4 | 2001 / 1 |
| 2301 | 悬停「更多游戏」后点击 | 2301 | 4 | 2001 / 1 |

导航和选中态 9/9，游戏上下文 1/9；无页面异常、未捕获业务写请求。第一处偏差出现在重定向之后：`daxin-frontend/server.py` 的 `/g/App/Index` 路由返回同一个 `_pages/game_index.html`，该模板固定声明 `Global.GameId=2001` 和 `Global.GameType=1`。正确的 URL 并不证明模块按该游戏运行；本轮尚未证明接口会串游戏。

证据：`capture-evidence/local-verification/admin-game-entries/20261211T101735632433Z/`。脚本因验收差异返回 1，九条导航/上下文、九张截图和只读检查均落盘。未访问真实站。

待复测：新上下文提交后先复验九游戏，再按 2001 / 2102 / 2202 / 2300 走即时注单标签、开奖/操盘菜单、报表返回和空态。2001 业务基线与视觉引用 `admin-2001-riz-1288.md`、`visual-resources-2001.md`，不以入口截图替代模块证据。

## RIZ-1333 修复后的独立复验

`bf982a6` 在 group1 复跑 `python3 tools/verify_admin_game_entries.py`：九入口导航、选中态、运行时 ID/类型均 **9/9**，包括 2301「更多游戏」和回切 2001。证据：`capture-evidence/local-verification/admin-game-entries/20261211T102706081486Z/result.json`。

四族各从游戏入口真实点击「即时注单」，核 `/Monitor/GetPageInit`。请求没有显式 `GameId`；iframe 的 Referer ID 都正确，响应上期号码数和汇总槽数也与对应游戏族一致。再点可用的第二标签并返回首标签；未点击调赔、导出或其他写控件。

| 游戏 | 上期号码数 / 汇总槽数 | 首标签响应赔率行 | 点击其他标签 |
| --- | --- | --- | --- |
| 2001 | 10 / 4 | 冠亚和 21 行 | 两面盘 54 行，返回 21 行 |
| 2102 | 5 / 1 | 冠亚和 0 行 | 仅一个可见标签 |
| 2202 | 8 / 11 | 冠亚和 0 行 | 两面盘 0 行，返回 0 行；另有无名称的汇总标签 |
| 2300 | 3 / 1 | 冠亚和 0 行 | 仅一个可见标签 |

四族的游戏路由通过，不等于即时注单玩法通过。三个非赛车代表仍以赛车首标签 `guanyh` 发起查询：返回当前游戏的期号/开奖结果，但赔率空表不能当作「没有注单」通过。把这一独立的模块契约差异转 RIZ-1300；RIZ-1327 的操盘、报表返回和空态仍待验。点击复核证据：`capture-evidence/local-verification/riz-1327-monitor-JXr9iSJa/result.json`。没有业务写请求、页面异常或真实站访问。

### 非赛车剩余三款：首屏空赔率的独立对照

在隔离 group1 实点 2103、2203、2301（从「更多游戏」进入）的「即时注单」。三款 iframe 的游戏 ID／类型及请求 Referer 正确，但首个原生 `GetPageInit` 都带 `Link=guanyh` 和赛车玩法 `[2001,2002,2003]`，赔率均为 0 行。用同一浏览器文档再做一次只读对照，每款只删除 `MarketTypeIds`，其余条件不变：2103 返回 92 行、2203 返回 26 行、2301 返回 52 行；上期号码仍为 5／8／3 个。六次均 HTTP 200、`Status=1`。

复现 3/3，验证的是空赔率与首屏筛选参数的关系，不是修复验收，也不是注单数。证据：`capture-evidence/local-verification/riz-1327-tester1-monitor-siblings-20261211T200613530771934Z/`，基线 `2328917`。复跑：`python3 daxin-frontend/verify_monitor_initial_filter.py --siblings <新证据目录>`。无页面异常或业务写请求；未访问真实站。待前端交付各族首屏玩法与实际标签后，再验证原生点击结果。

### 时时彩：「整合」首屏契约诊断

以 `cf7f927` 为运行基线，在隔离 group1 独立复跑 `52c7b23` 的诊断，对 2102、2103 原生实点即时注单。两款首屏均带 `Link=guanyh` 和赛车玩法，返回 0 行。另从同一 iframe 发送独立只读 `Link=zhengh` 请求，均返回 92 行，玩法与号码键逐项匹配本地归档；用候选分组传给当前格式化器，得到 `14+14+14+14+14+22` 行，但输出页签仍为「冠亚和」，现有映射对 92 行均不能命名。首屏需要同时修正请求、分组和文案，不能把候选请求当作页面验收。

复跑：`python3 daxin-frontend/verify_ssc_monitor_first_view_contract.py <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-tester1-ssc-integrated-contract-20261211T205225455597370Z/result.json`。未改写界面请求、替换响应或重绘页面；无页面异常或业务写请求，未访问真实站。

### 时时彩：「整合」首屏与手动刷新

交付 `fdb518b` 后，在隔离 group1 独立实点 2102、2103 的即时注单与刷新。两款 `GetPageInit` 和 `GetPageRefresh` 均为原生 GET，HTTP 200、`Status=1`，Referer 匹配当前游戏，`Link=zhengh`。每次返回并渲染 92 行，玩法、号码、选项文案和顺序均与本地归档一致；六组为 `14+14+14+14+14+22` 行，最后一组包含「前三／中三／后三」标题，刷新后仍选中「整合」。同轮回归 2001「冠亚和」21 行、2202「正码」26 行。

复跑：`python3 daxin-frontend/verify_ssc_monitor_first_view.py <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-tester1-ssc-native-integrated-20261211T205352455848631Z/result.json`，记录的本地资源哈希与运行基线 `fdb518b` 一致。无业务写请求或页面异常；本轮只验本地首屏与手动刷新。

### 快三：「整合」首屏与手动刷新

核对 `7965a87` 交付后，在隔离 group1 独立实点 2300（主菜单）、2301（更多游戏）的即时注单与手动刷新。两款原生 GET 均为 HTTP 200、`Status=1`，使用正确的 Referer、`Link=zhengh` 和 8 个玩法。页面保持「整合」选中并显示 52 行，点数、两面、全骰/围骰、三军/鱼虾蟹、长牌、短牌分别为 `14+4+7+6+15+6` 行。逐行核对玩法、选项及骰子图块；每款首屏和刷新各显示 20 期近期开奖记录，与各自接口响应一致。同轮回归 2103／2202／2001 分别 92／26／21 行。

复跑：`python3 daxin-frontend/verify_k3_monitor_first_view.py <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-tester1-k3-native-integrated-20261212T064528223518698Z/result.json`，运行基线 `6baf340`。无页面异常或业务写请求；本轮未验收换期、注单详情或真实站。

### 快乐彩：非空原生响应仍未渲染赔率

独立补验前端 `dafc86c` 的格式化诊断。隔离 group1 实点 2202、2203 的「即时注单」，仅在首屏 `/Monitor/GetPageInit` GET 去掉 `MarketTypeIds`，保留 `Link=guanyh` 和原游戏上下文，不替换响应、不改渲染代码。两次原生响应均为 HTTP 200、`Status=1`，各有 26 条快乐彩赔率（玩法 4002／4003／4006／4201）；真正的明细表仍各渲染 0 行，首标签仍为「冠亚和」，各有 6 个空标签。这证明仅修请求筛选不足，前端还须匹配快乐彩的首屏分组、玩法名称和标签。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-render-20261211T201613585180Z/`，基线 `dafc86c`。无页面异常或业务写请求。此为诊断，不是修复验收。

### 快乐彩：正码首屏原生复验

前端交付 `23c857a` 后，在隔离 group1 独立运行 `python3 tools/verify_admin_klsf_monitor_rows.py --native`。不改请求、不替换响应。2202、2203 实点「即时注单」后均选中「正码」，首屏与手动刷新均发送 `Link=zhengm` 和玩法 4201／4002／4003／4006，返回 HTTP 200、`Status=1`、26 条；页面实际显示 26 行，选项与服务端的号码和玩法逐项一致。手动刷新保持同一组赔率；2001 回归仍为「冠亚和」21 行。

证据：`capture-evidence/local-verification/riz-1327-klsf-native-retest-20261211T202734748206Z/`。运行 HEAD `5668eb5`，浏览器实际加载了含前端在途改动的工作树脚本，SHA-256 已记录在证据中；不能把本轮结果当成对纯 `23c857a` 构建的验证。无页面异常或业务写请求。已确认两款「两面盘」标签可见但未点击，下轮可独立验证切换与回正码。

### 快乐彩：两面盘切入与回正码

交付 `4021f89` 后，隔离 group1 对 2202、2203 分别实点「正码 → 两面盘 → 正码」。六次原生 `GetPageInit` 均为 HTTP 200、`Status=1`，Referer 游戏与当前入口一致。两面盘发送 `Link=liangm` 和 39 个快乐彩玩法，接口与 DOM 均为 78 条，逐条核对号码与玩法一致；八个球位各 8 行，总数分组 14 行。切回正码后各恢复原有 26 行和正码选中态。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --two-sided`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-two-sided-20261211T203114071764Z/`，基线 `2f57044`，浏览器脚本哈希与该提交一致。无页面异常或业务写请求，本轮未点「第一球」，其独立复验另做。

### 快乐彩：第一球与手动刷新

交付 `2f57044` 后，在隔离 group1 对 2202、2203 实点「第一球」和刷新，不改请求或响应。第一球初始化与刷新均发送 `Link=first` 及 8 个第一球玩法，并各返回 37 条赔率。两款在刷新前后都停留于第一球，号码、玩法、选项文案和页面行均逐项一致；其中号码 1–20 为 20 行，其余 7 个玩法共 17 行。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --first-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-first-ball-20261211T203332288773Z/`。运行开始时 HEAD 为 `55c0b45`，浏览器实际加载的脚本 SHA-256 与复验期间提交的 `78bc191` 一致。无页面异常或业务写请求；本轮未点第二球。

### 快乐彩：第二球与手动刷新

核对 `78bc191` 的交付和前端本地基线后，在隔离 group1 对 2202、2203 原生实点「正码 → 第二球 → 刷新」。两款均从 26 行正码切换到 37 行第二球；初始化和刷新请求的 Referer 均匹配当前游戏，`Link=second`，玩法 ID 为 `4021,4022,4023,4026,4027,4028,4029,4024`，响应均为 HTTP 200、`Status=1`。页面保持「第二球」选中，刷新前后号码、玩法和选项名称逐行一致。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --second-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-second-ball-20261211T203706940802Z/result.json`。运行基线及浏览器实际加载脚本均对应 `c6d415f`。无页面异常或业务写请求，不代表其他标签或真实站通过。

### 快乐彩：第三球与手动刷新

核对交付 `2de6461` 后，在隔离 group1 对 2202、2203 实点「正码 → 第三球 → 刷新」。两款的第三球初始化和刷新均使用正确的 Referer 游戏 ID、`Link=third` 和玩法 `4031,4032,4033,4036,4037,4038,4039,4034`，均返回 HTTP 200、`Status=1` 和 37 条赔率。页面在刷新前后均选中「第三球」，号码、玩法和选项文案逐行一致。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --third-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-third-ball-20261211T203834500270Z/result.json`。浏览器加载脚本的哈希与运行基线 `ffb8536` 一致。本轮未独立验收第四球或真实站。

### 快乐彩：第四球与手动刷新

核对交付 `c6d415f` 后，在隔离 group1 对 2202、2203 实点「正码 → 第四球 → 刷新」。第四球初始化与刷新均返回 HTTP 200、`Status=1`、37 条赔率；Referer 游戏 ID 正确，`Link=fourth`，玩法为 `4041,4042,4043,4046,4047,4048,4049,4044`。页面保持「第四球」选中，刷新前后号码、玩法和选项文案逐行一致。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --fourth-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-fourth-ball-20261211T204106808955Z/result.json`。浏览器在复验期间加载过 `be6ecba` 和随后仅新增第七球配置的版本，两个脚本哈希均已记录，第四球配置未变。本轮未独立验收第五球或真实站。

### 快乐彩：第五球与手动刷新

核对 `ffb8536` 交付后，在隔离 group1 对 2202、2203 原生实点「正码 → 第五球 → 刷新」。两款的第五球初始化和刷新均为 HTTP 200、`Status=1`，Referer 匹配当前游戏，`Link=fifth`，玩法为 `4051,4052,4053,4056,4057,4058,4059`。各返回并渲染 35 行，不含龙虎两项；刷新前后号码、玩法和选项文案逐行一致，保持「第五球」选中。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --fifth-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-fifth-ball-20261211T204245107920Z/result.json`。运行基线为 `4aee0e5`，浏览器实际加载的是含第七球在途配置的本地脚本，哈希已记录。本轮未独立验收第六球或真实站。

### 快乐彩：第六球与手动刷新

核对 `be6ecba` 交付后，在隔离 group1 对 2202、2203 实点「正码 → 第六球 → 刷新」。两款的第六球初始化和刷新均为 HTTP 200、`Status=1`，Referer 匹配当前游戏，`Link=sixth`，玩法为 `4061,4062,4063,4066,4067,4068,4069`。各返回并渲染 35 行，不含龙虎两项；刷新前后号码、玩法和选项文案逐行一致，保持「第六球」选中。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --sixth-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-sixth-ball-20261211T204404620162Z/result.json`。浏览器实载脚本哈希与运行基线 `15f1983` 一致。本轮未独立验收第七球或真实站。

### 快乐彩：第七球与手动刷新

核对 `15f1983` 交付后，在隔离 group1 对 2202、2203 实点「正码 → 第七球 → 刷新」。两款的第七球初始化和刷新均为 HTTP 200、`Status=1`，Referer 匹配当前游戏，`Link=seventh`，玩法为 `4071,4072,4073,4076,4077,4078,4079`。各返回并渲染 35 行，不含龙虎两项；刷新前后号码、玩法和选项文案逐行一致，保持「第七球」选中。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --seventh-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-seventh-ball-20261211T204522165288Z/result.json`。浏览器实载脚本哈希与运行基线 `5357165` 一致。本轮未独立验收第八球或真实站。

### 快乐彩：第八球与手动刷新

核对 `5357165` 交付后，在隔离 group1 对 2202、2203 实点「正码 → 第八球 → 刷新」。两款的第八球初始化和刷新均为 HTTP 200、`Status=1`，Referer 匹配当前游戏，`Link=eighth`，玩法为 `4081,4082,4083,4086,4087,4088,4089`。各返回并渲染 35 行，不含龙虎两项；刷新前后号码、玩法和选项文案逐行一致，保持「第八球」选中。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --eighth-ball`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-eighth-ball-20261211T204711112018Z/result.json`。进程启动时 HEAD 为 `7263b6b`，浏览器实载脚本哈希与复验期间提交的 `a2964a6` 一致。本轮未独立验收「其他」或真实站。

### 快乐彩：「其他」与手动刷新

核对 `a2964a6` 交付后，在隔离 group1 对 2202、2203 实点「正码 → 其他 → 刷新」。初始化和刷新均为 HTTP 200、`Status=1`，Referer 匹配当前游戏，`Link=other`，玩法为 `4310,4330,4350,4360,4320,4340`。两款均返回并渲染 6 行，文案依次为任选二、任选三、任选四、任选五、任选二连组、选三前组；刷新后行与选中态保持一致。无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --other-tab`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-other-tab-20261211T204913991965Z/result.json`，浏览器实载脚本哈希与运行基线 `7e38380` 一致。首次脚本按精确可访问名称定位超时，改用页签路由定位后复跑通过；未修改应用或替换响应。本轮未覆盖从「其他」切到赛车再返回的场景。

### 即时注单：快乐彩与赛车切换隔离

在隔离 group1 的同一个浏览器会话，分别从 2202、2203「其他」切到 2001，再返回原游戏打开即时注单。2001 两次都只显示「冠亚和、两面盘、1-5、6-10」，首屏 `Link=guanyh`、赛车玩法 `2001,2002,2003`、21 行，没有快乐彩的「其他」或「第八球」页签。回到原游戏后默认选中「正码」，「其他」重新可见；首屏和手动刷新均使用 `Link=zhengm`、快乐彩正码玩法并渲染 26 行。所有监控 GET 的 Referer 匹配当前游戏，无页面异常或业务写请求。

复跑：`python3 tools/verify_admin_klsf_monitor_rows.py --cross-family`。证据：`capture-evidence/local-verification/riz-1327-klsf-native-cross-family-20261211T205056940854Z/result.json`。浏览器实载脚本哈希与运行基线 `52c7b23` 一致；结论仅限本地验证的游戏与切换路径。

### 即时注单：四族换期重载（**已按真实契约更正**）

早期在隔离 group1 的复验（基线 `a8f651a`）记录 2102「整合」、2202「两面盘」、2300「整合」、2001「冠亚和」换期后保留「B 盘＋虚货」，重载 `GetPageInit` 发送 `handicapId=2`、`statMoney=0`。该结果验证的是 `9f70c75`/`b0b5eea` 在管理端资源里注入的参数，不是真实契约：真实管理端唯一 `GetPageInit` 样本不带 `handicapId`，`statMoney` 为实货 1；原始管理端资源与代理侧逐字节相同。注入已回退，`docs/design/admin-riz-1327-frontend-handoff.md` 的对应验收项同步撤回。

按真实契约，换期重载只回放页面参数，页面回到 A 盘、`statMoney` 取页面参数（实货 1）；换期前的 `GetPageRefresh` 仍序列化当前选择，后续刷新发送回到 A 后的选择。复跑：`python3 daxin-frontend/verify_monitor_handicap_period_rollover.py --virtual <新证据目录>`。历史证据：`capture-evidence/local-verification/riz-1327-tester1-four-family-rollover-20261212T070205321973378Z/result.json`（仅作历史记录，不再作为通过依据）。只验前端换期重载和请求参数，不证明服务端自然换期或非空虚货数据。

### 即时注单：换期修复后九款原生首屏和刷新

核对 `9f70c75`、`b0b5eea` 和 `6baf340` 索引的前端基线后，在隔离 group1 同一浏览器会话交错进入四族九款，从「更多游戏」进入 2301，最后回到 2001。9/9 通过：iframe、运行时游戏 ID/类型、18 次原生 GET 的 Referer、`Link` 和有序 `MarketTypeIds` 均匹配；均为 HTTP 200、`Status=1`。首屏和手动刷新均保持各族默认页签，页面赔率行数及玩法／号码与响应一致：赛车 2001/2002/2003「冠亚和」`guanyh` 各 21 行，时时彩 2102/2103「整合」`zhengh` 各 92 行，快乐彩 2202/2203「正码」`zhengm` 各 26 行，快三 2300/2301「整合」`zhengh` 各 52 行。

复跑：`python3 daxin-frontend/verify_nine_game_monitor_first_views.py <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-tester1-nine-game-post-rollover-20261212T083623392459337Z/result.json`（同目录有九张入口截图），运行基线 `ac400cc`，记录的五项本地资产 SHA-256 与前端基线一致。没有页面异常、业务写请求或响应替换；只验证换期修复后的本地原生首屏和刷新，不等同于自然换期、行详情或整单验收。

### 即时注单：赛车、时时彩、快乐彩行详情空态

核对空态修复 `68a6662` 和三族前端基线 `9b7b886` 后，在隔离 group1 实点 2102「整合」、2202「两面盘」、2001「冠亚和」各两条不同玩法的赔率行详情。6/6 原生 `GET /Monitor/GetBetList` 均返回 HTTP 200、`Status=1`；`Action=monitor.detail`、`BetNo` 和 Referer 匹配点击，响应 `GameList` 仅含当前游戏，记录数和列表长度均为 0。六个「注单列表」弹窗都显示单行空态，关闭后仍在原页签，分别保留 92、78、21 行赔率。

复跑：`python3 daxin-frontend/verify_k3_monitor_row_detail.py --cross-family <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-tester1-cross-family-monitor-detail-20261212T083735634703695Z/result.json`（同目录六张弹窗截图），运行基线 `b3cbbc3`，详情模板 SHA-256 与前端基线一致。无页面异常、业务写请求或响应替换；不覆盖快三或非空注单详情。

### 即时注单：快三两款行详情原生空态

核对 `cbc52b7`、空态修复 `68a6662` 及前端 4/4 原生基线后，在隔离 group1 从主菜单进入 2300、从「更多游戏」进入 2301。两款各打开「整合」中的 `1300104`、`1302100` 行详情。4/4 原生 `GET /Monitor/GetBetList` 均为 HTTP 200、`Status=1`；`Action=monitor.detail`、`BetNo` 和 Referer 匹配点击，响应 `GameList` 仅含当前游戏且记录数为 0。四个「注单列表」弹窗均显示单行空态，关闭后仍可见原点击行和 52 行监控赔率。

复跑：`python3 daxin-frontend/verify_k3_monitor_row_detail.py <新证据目录>`（不带回放参数）。证据：`capture-evidence/local-verification/riz-1327-tester1-k3-native-monitor-detail-20261212T083845918513485Z/result.json`（同目录四张弹窗截图），基线 `82a18db`，详情模板 SHA-256 与前端基线一致。本轮不验证非空详情，无响应替换、页面异常或业务写请求。

### 即时注单：快三非空详情回放后切回原生空态

核对前端回放交付 `745f708` 和本地基线后，在隔离 group1 对 2300、2301 各打开两条「整合」赔率行。只在浏览器内为 `1300104` 的 `GET /Monitor/GetBetList` 返回两条合成数据：两款均正确显示注单编号、选项名称、合成账号、金额 12 和 25、表尾合计 37，未显示空态。关闭后打开 `1302100`，两款均由原生接口返回 0 条，弹窗只显示一行「暂无数据」，没有沿用合成行；关闭后监控表仍有 52 行。

复跑：`python3 daxin-frontend/verify_k3_monitor_row_detail.py --replay-nonempty <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-tester1-k3-monitor-detail-replay-20261212T083948886684236Z/result.json`（同目录四张弹窗截图），基线 `d724bfb`。两次回放和两次原生空态均通过；无下注、业务写请求或页面异常。不验证后端非空查询或真实站行为。

## 四族操盘日志：入口、筛选调用与空态

group1 管理端用 2001 / 2102 / 2202 / 2300 同条件点击：切游戏 → 盈亏统计 → 操盘记录 → 打开日期选择器点 `2026-12-10` → 从期号下拉选首项 → 分类切到「一级代理赔率变化」。16/16 个预期 GET 返回 HTTP 200、`Status=1`，均无显式 GameId，Referer 中的游戏 ID 正确；分类结果的四张表均显示「暂无数据」。玩法下拉项数（含不限）分别为 39 / 22 / 71 / 9，未逐项验词或点击玩法过滤。

四个代表均为 180 秒期号，历史日期返回同样的 300 期，不能单凭相同结果判断串线。另实点 2301（75 秒）作区分对照，同日返回 720 个四位后缀期号，而非 300 个三位后缀期号，确认历史期号响应会随游戏变化。该数量是 sim 的自然日历史查询结果，不等于真实营业期数验收。

四族分类切换均回到当天及当前期；本轮只记录此行为，不断言真实站也会复位。历史非空操盘样本、逐玩法过滤和同状态原站样本仍未验。报表返回仍待单独验收。证据：`capture-evidence/local-verification/riz-1327-oddslog-uCKh2tnQ/` 的 `result.json`、`fast-period-control.json` 和四张遮罩表体截图。无业务写请求、页面异常或真实站访问。

## 四族开奖列表分流：`8122ec7` 独立复验

group1，1650×950、DPR 1。按 2102 → 2202 → 2300 → 2001 从游戏菜单切换，每次先点「盈亏统计」再点「开奖结果」触发全新查询。只接受 Referer 的游戏 ID 与当前一致的 `/DrawResult/GetResultList` 响应。首行同一期号 `20261211372`：号码数分别为 5 / 8 / 3 / 10，DOM 顺序与各自 API 一致；时时彩的重复号码也未去重。家族表头可见，实际号码图块可解码，快三的鱼虾蟹图块号码顺序也正确。

四款均用「查询」按钮命中首期（仅一行），再查询不存在的期号，确认接口返回空数组、界面显示「暂无数据」。复验 **4/4**；每款保存列表和空态两张 iframe 截图。证据：`capture-evidence/local-verification/riz-1327-draw-retest-QtkIgg6K/result.json`。无业务写请求、页面异常或真实站访问。该结果关闭本地赛车模板误用差异，不替代 RIZ-1307 真实同状态视觉配对；报表返回和即时注单玩法差异仍未验收。

## 四族报表：单游戏查询与列表返回

运行 `python3 tools/verify_admin_report_family_back.py`，group1 管理端 shell 点击「报表」，等待九款游戏复选框加载，再点「全部不选择」、单选目标游戏、输入起止日、点「查询」和列表自带的「返回」。此模块在 shell 上，通过表单 `gameIds` 选游戏，不依赖 iframe 游戏选择。

五次 `GET /Report/GetReportSummary` 均为 HTTP 200、`Status=1`，日期和 `gameIds` 与表单一致；五次均从 `#!report.list` 返回 `#!report`，日期回到当天（不是保留查询日期）。2026-12-10 的 2001 / 2102 / 2202 为空；同日 2300 有 3 个 `DataList` 元素（不是 3 笔注单），另用 2026-12-08 验证 2300 空态。非空表体截图已遮罩。

证据：`capture-evidence/local-verification/admin-report-family-back/20261211T104344038408Z/`。无页面异常、业务写请求或真实站访问。通过的是汇总列表返回和空态渲染，不代表逐级下钻返回或跨游戏账务对拍；2001 下钻继续引用 RIZ-1278 基线。即时注单玩法差异仍在 RIZ-1300。

## 2300 非空报表：下钻保留查询上下文

运行 `python3 tools/verify_admin_report_2300_drilldown.py`。隔离 group1 从报表表单单选 2300，查询 `2026-12-10`，实点汇总首条会员链接，再点会员按日汇总中的日期。汇总、会员汇总、注单明细三次原生 GET 均为 HTTP 200、`Status=1`，均只带 `gameIds=2300` 和同日起止日期。会员汇总仅含指定日期；明细排除合计后有 1 条，返回日期和游戏均匹配，页面实际显示 1 条。

证据：`capture-evidence/local-verification/riz-1327-2300-report-drilldown-20261211T174257466661Z/`，运行基线 `35bba59`。截图只截不含账号和注单的游戏标签；报表阶段 8 项资源响应正常，无页面异常、业务写请求或真实站访问。仅覆盖本地单会员、单日、单游戏下钻，不证明代理层级、明细返回或账务正确性。明细中的 2300 标签已确认可见，标签主动筛选另验。

### 2300 注单明细：主动选择游戏标签

运行 `python3 tools/verify_admin_report_2300_drilldown.py --verify-game-tab`。沿用同一非空样本进入明细，初始「全部」选中。实点 2300 后重新发出 `GET /Report/GetReportBetDetail`，带 `gameId=2300`、`pageindex=1`，仍保留 `gameIds=2300` 和 `2026-12-10` 起止日期。响应 HTTP 200、`Status=1`、`CurrentGameId=2300`；返回同一条记录，旧 DOM 行已被替换，2300 标签选中且新行可见。

证据：`capture-evidence/local-verification/riz-1327-2300-report-detail-game-tab-20261211T174419249169Z/`，基线 `0279515`。无页面异常、资源失败或业务写请求。初始样本仅包含 2300，因此验证标签请求和重绘，不证明混合游戏结果被过滤；已确认明细自身的「返回」可见，返回行为另验。

### 2300 注单明细：无可点击面包屑时返回表单

运行 `python3 tools/verify_admin_report_2300_drilldown.py --verify-detail-back`。沿用 2300 / `2026-12-10` 非空样本，选中明细的 2300 标签后，实点明细自身的「返回」。原生 `PathInfo.NodeList` 只有一个不可点击的根节点，DOM 无面包屑链接。按钮回到 `#!report` 查询表单，未重新请求汇总或明细数据；九游戏全选和起止日 `2026-12-11` 均恢复为进入报表时的默认值，没有保留原查询条件。

证据：`capture-evidence/local-verification/riz-1327-2300-report-detail-back-20261211T174601798248Z/`，基线 `e0bb685`。无页面异常、资源失败或业务写请求。只验证隔离 group1 的根节点回退，不外推有上级面包屑时的逐级返回。

### 混合游戏明细：标签切换但接口未过滤

运行 `python3 tools/verify_admin_report_2300_drilldown.py --verify-mixed-filter`。隔离 group1 复选 2001、2103，查询 `2026-12-09` 后点击汇总会员行和日期。初始明细「全部」返回并显示 3 条实际记录（2001 两条、2103 一条），不计合计行。

两次标签点击均重新发送 `GET /Report/GetReportBetDetail`，保留 `gameIds=2001,2103` 与起止日期，分别发送 `gameId=2001`、`gameId=2103`，均为第 1 页。两个标签各自正确选中且旧行被重绘。响应 HTTP 200、`Status=1`，`CurrentGameId` 都正确，但 `RecordCount` 都是 3，响应和页面仍各包含两款游戏。过滤验收 0/2，此脚本预期以非零退出复现差异。第一处偏差在响应：`shared/reporting.py` 的 `detail()` 仅用 `gameId` 标记当前标签，取行使用 `gameIds` 集合。待后端让明细行及记录数按所选标签收窄，同时保留查询游戏集合与「全部」基线。

证据：`capture-evidence/local-verification/riz-1327-mixed-report-mixed-filter-20261211T174826120415Z/`，基线 `5bea152`。2300 单游戏下钻、标签和根节点返回回归通过。无页面异常、资源失败或业务写请求；未访问真实站。

### 混合游戏明细：「全部」标签修复复验

独立复跑前端候选 `3a5dbeb`：隔离 group1 沿用 2001 / 2103 的 `2026-12-09` 样本，实点 2103 再点「全部」。此次「全部」发出原生明细 GET，`gameId=0`、`pageindex=1`，仍保留原游戏集合及起止日期；HTTP 200、`Status=1`，回到「全部」选中态并重绘原来 3 条记录。前端回切验证通过，但 2103 单游戏响应仍含两款游戏，不能据此判定服务端过滤已修复。

证据：`capture-evidence/local-verification/riz-1327-tester1-report-all-tab-20261211T185544397141385Z/`。复跑：`python3 daxin-frontend/verify_report_mixed_tab_reset.py <新证据目录>`。无页面异常或业务写请求。

### 混合游戏明细：单游戏响应过滤修复复验

核对 `a483244` 的仿真报表过滤后，先对已有 group1 进程原生复测：该进程早于修复启动，两个标签依旧各返回混合 3 条，结果 0/2（`capture-evidence/local-verification/riz-1327-mixed-report-mixed-filter-20261212T084054858756Z/result.json`）。未重启该进程。随后以 group1 QA 数据的临时副本，在只有回环网络的独立命名空间启动当前代码 `f196bc6` 的管理端，执行相同浏览器点击。

复跑 `python3 tools/verify_admin_report_2300_drilldown.py --verify-mixed-filter`：`2026-12-09` 的「全部」仍有 3 条；切 2001 后接口与页面均只剩两条 2001，切 2103 后均只剩一条 2103；`RecordCount` 对应为 2 和 1。请求保留 `gameIds=2001,2103`、起止日期和第一页，两个标签过滤 2/2 通过。证据：`capture-evidence/local-verification/riz-1327-mixed-report-mixed-filter-20261212T084135277640Z/`（`result.json`、`environment.txt` 及两张截图）。无响应替换、业务写请求或页面异常。结论只适用于新启的仿真进程；本轮未验证过滤后再次切回「全部」、Go 或真实站。

### 混合游戏明细：实际过滤后切回「全部」

核对 `3a5dbeb`、`a483244` 和上轮的过滤证据后，继续用 group1 QA 临时副本及仅回环的独立管理端（`95b062b`）。实点「全部 → 2103 → 全部」：初始是 2001 两条、2103 一条；选择 2103 后，原生响应及页面均收窄为一条；切回时原生 `GetReportBetDetail` 发送 `gameId=0`、`pageindex=1`，保留 `gameIds=2001,2103` 和 `2026-12-09` 起止日期，HTTP 200、`Status=1`。页面重绘，原三条记录的 ID、游戏及响应顺序完整恢复。

复跑在上述隔离环境执行 `python3 daxin-frontend/verify_report_mixed_tab_reset.py <新证据目录>`，并核对输出的 `selected_game_counts` 实际为 `{"2103": 1}`（旧脚本单独不要求过滤通过）。证据：`capture-evidence/local-verification/riz-1327-tester1-mixed-report-all-after-filter-20261212T084244430196Z/`，包含 `result.json`、`isolated-verification.json` 和回切截图。无响应替换、业务写请求或页面异常；不外推 Go、原有 group1 进程或真实站。

## 四族操盘记录：公司赔率变化的玩法筛选

group1，1650×950，checkout `ceb8e45`。实点游戏菜单切 2102 → 2202 → 2300 → 2001，经「盈亏统计 → 操盘记录」进入默认「赔率变化」。用日历选 `2026-12-10`，等当日下拉与默认首期查询都返回后，选 `20261210255`，再选玩法及清回「全部」。

| 游戏 | 实选玩法 | 选中 / 清除请求 `MarketType` | 响应行数（选中 / 清除） |
| --- | --- | --- | --- |
| 2102 | 总和大小 | `1002` / `0` | 0 / 0 |
| 2202 | 总数大小 | `4002` / `0` | 0 / 0 |
| 2300 | 点数 | `13001` / `0` | 0 / 0 |
| 2001 | 冠亚和 | `2001` / `0` | 0 / 0 |

四款运行时 ID/类型正确；8/8 个筛选与清除 GET 为 HTTP 200、`Status=1`，Referer 游戏正确，日期和期号均不变。八次都显示「暂无数据」。这证明玩法控件和请求参数联动，不证明后端剔除了不匹配的记录。下一步可用已核实仍存在的 group1 `2001 / 20261210255` 一级代理赔率变化样本验证非空筛选（42 条，三种玩法）；不得当作真实站非空对照。

复跑：`python3 tools/verify_admin_odds_log_play_type.py <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-odds-play-filter-20261211T173447Z/` 的 `result.json` 及八张入口/筛选截图。无业务写请求、页面异常或真实站访问。

## 2001 一级代理赔率变化：非空玩法过滤

group1，1650×950，checkout `2fd98f2`。实点 2001 游戏菜单 → 盈亏统计 → 操盘记录 →「一级代理赔率变化」，选择 `2026-12-10`、期号 `20261210255`。「全部」基线 42 条。浏览器调用原生 `GET /SystemLog/GetSubCompanyAdjustOddsData`，不回放、不写入日志。

| 操作 | 返回总数 | 页面 / 行数 |
| --- | --- | --- |
| 玩法 `2001` 并点下一页 | 34 | 第 1 页 30 行 → 第 2 页 4 行，记录 ID 无重复 |
| 从第 2 页改选 `2002` | 4 | 第 1 页，4 行 |
| 改选 `2003` | 4 | 第 1 页，4 行 |
| 改选无匹配玩法 `2011` | 0 | 第 1 页，显示「暂无数据」 |
| 清回「全部」 | 42 | 第 1 页，30 行 |

六次筛选/翻页/清除均 HTTP 200、`Status=1`，日期/期号及 Referer 游戏正确。单玩法的每条响应记录 `MarketTypeId` 均等于请求值；界面投注选项列与响应顺序一致。无业务写请求、页面异常或真实站访问。只证明本地该分类按玩法过滤，不代表按一级代理账号过滤，也不是现网非空日志对照。

复跑：`python3 tools/verify_admin_odds_log_play_type.py --subcompany <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-odds-subcompany-filter-20261211T173701Z/` 下的 `result.json` 和四张遮罩截图。下一步可在同一天、期号选「全部」的同条件下，对照 group1 已有的 2001、2003、2102 三组非空日志，核对实际返回记录的游戏归属。

## 一级代理赔率变化：同日非空记录的跨游戏隔离

group1，1650×950，checkout `a73fce7`。按 2003 → 2102 → 2001 实点游戏菜单，每款进入「盈亏统计 → 操盘记录 → 一级代理赔率变化」，日历同选 `2026-12-10`，期号选「全部」且玩法保留「全部」。对比的是相同筛选条件下的原生 `GetSubCompanyAdjustOddsData` 响应，不是用不同期号制造天然隔离。

| 游戏 | 总数及分页 | 所有记录的 `GameId` | 实际记录期号 |
| --- | --- | --- | --- |
| 2003 | 6，第 1 页全部 | 2003 | `20261210055` |
| 2102 | 2，第 1 页全部 | 2102 | `20261210480` |
| 2001 | 42，第 1 页 30、第 2 页 12 | 2001 | `20261210255` |

四页共 50 条，日期均与选择一致，游戏内跨页记录 ID 无重复；界面投注选项顺序与响应一致。四页均为 GET、HTTP 200、`Status=1`，Referer 和运行时游戏正确。无页面异常、业务写请求或真实站访问。通过的是三个有样本游戏的本地日志隔离，不外推其它游戏、不同代理线或真实站日志。

复跑：`python3 tools/verify_admin_odds_log_play_type.py --game-isolation <新证据目录>`。证据：`capture-evidence/local-verification/riz-1327-odds-game-isolation-20261211T173916Z/` 下的 `result.json` 与遮罩截图。
