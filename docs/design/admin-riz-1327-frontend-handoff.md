# RIZ-1327 管理端前端复验清单

前端交付基线 `5225bb8`。本页只索引本地 `group1` 证据，不替代测试员1独立验收；不外推到 Go、真实站或账务结果。

## 本地已验证

证据路径均相对 `capture-evidence/local-verification/`。

| 项目 | 实测范围 | 证据 |
| --- | --- | --- |
| 即时注单九款入口、首屏与刷新 | 两次换期修复后的当前代码 9/9 通过。赛车 21 行、时时彩 92 行、快乐彩 26 行、快三 52 行；请求及页面均保持游戏上下文，含 2301「更多游戏」。 | `admin-riz-1327-post-rollover-nine-game-regression-20261212T064339Z/result.json` |
| 测试员1独立复验快三首屏与刷新 | `19848d2`：2300／2301 各 52 行赔率、20 期近期开奖记录，含 2301「更多游戏」。同轮回归 2103／2202／2001；证据中的 4 项资产 SHA-256 与当前工作区一致。未覆盖换期或详情。 | `riz-1327-tester1-k3-native-integrated-20261212T064528223518698Z/result.json` |
| 盘口与实货／虚货换期（**已撤回，不作为验收项**） | 早期结果 4/4 来自 `9f70c75`/`b0b5eea` 注入的 `handicapId`/`statMoney` 重载参数，真实管理端 `GetPageInit` 从不带 `handicapId`；注入已回退，真实契约是重初始化回 A 盘、`statMoney` 取页面参数（实货 1）。见 `capture-evidence/local-verification/coordinator/RIZ-1327/review-injected-handicapid-statmoney-vs-real-admin-sample.md`。 | `admin-riz-1327-monitor-stat-money-rollover-fix-20261211T212152Z/result.json`（仅作历史记录） |
| 注单行详情 | 赛车、时时彩、快乐彩原生空态 6/6；关闭后仍在原页签。快三两款另验原生空态和合成非空渲染，未验证后端非空查询。 | `admin-riz-1327-monitor-row-detail-cross-family-20261211T212409Z/result.json`、`admin-riz-1327-k3-row-detail-cross-family-regression-20261211T212409Z/result.json` |
| 开奖、报表返回与操盘记录 | 引用测试员1已有证据：四族开奖 4/4、汇总报表返回 5/5、三款同日非空一级代理操盘记录共 50 条，不合并认定整单通过。 | `riz-1327-draw-retest-QtkIgg6K/result.json`、`admin-report-family-back/20261211T104344038408Z/result.json`、`riz-1327-odds-game-isolation-20261211T173916Z/result.json` |

## 独立复验与缺证

- 下一项独立复验：在隔离 `group1` 用 `python3 daxin-frontend/verify_monitor_handicap_period_rollover.py --virtual <新目录>` 核对 2102、2202、2300、2001 换期后的选择及 `GetPageInit`／`GetPageRefresh`。按真实契约，换期重载 `GetPageInit` 不带 `handicapId`、`statMoney` 取页面参数（实货 1），页面回到 A 盘；换期前的 `GetPageRefresh` 仍序列化当前选择（`handicapId=2`、`statMoney=0`），后续刷新发送回到 A 后的选择。九款整轮的独立复验可沿用 `python3 daxin-frontend/verify_nine_game_monitor_first_views.py <新目录>`；本轮已收到的快三专项不需单独重跑。验证脚本自行持有槽位锁，不需要重置环境或新增注单。
- 混合报表明细回切「全部」已有独立通过证据 `riz-1327-tester1-report-all-tab-20261211T185544397141385Z/result.json`。单游戏标签的界面与请求正确，但先前原生响应仍返回两款游戏，见 `riz-1327-mixed-report-mixed-filter-20261211T174826120415Z/result.json`；该响应过滤差异不能用前端回切通过关闭。
- 历史非空操盘对照仍缺已有的同条件脱敏管理端响应。归档审计：`admin-riz-1327-historical-odds-log-archive-20261211T212724Z.json`。本地非空记录不替代归档，不要求新增真实站取证。
