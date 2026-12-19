# 大信功能地图

这是仓库内的功能入口索引，覆盖管理端、代理端、会员 PC、会员 H5 和跨端链路共 122 项。编号沿用[详细功能映射](functional-map-20261216.md)，原表维护事实、历史证据和详细缺口。12-19在原120项后补入已有关联工单的开奖纠错、迁移与模块切换两项。本页的工单列用于定位，单项是否完成以原工单验收及其证据为准。

- 当前项目顺序按 [D23 与对齐计划](alignment-plan.md) 执行。四端先完成本地前端与验收，再由 [RIZ-1611](https://linear.app/rizhibaocuo/issue/RIZ-1611) 接接口实现与自测，最后统一对拍。
- 复用接口证据，先查 [RIZ-1309 缺样索引](https://linear.app/rizhibaocuo/issue/RIZ-1309#comment-b7b2323f)、[接口补拍前置清单](interface-capture-readiness.md) 和 [接口归属](api-plan.md)。同端、同角色、同场景的已有样本直接引用。确认缺样后回填原单，等另排原站窗口。
- 新交付按 [验收标准](acceptance.md) 留证。生产取证、合成页面、Go 私库、桌面移动视口和手机模拟器的结论各自记录。

先按 [业务块与第一块审查范围](delivery-workflow.md#按业务块逐块推进) 选择整条用户路径，再按下表查既有证据。

## 从用户路径开始

下列路径可直接用于选测试。先核工单的验收条款、已有场景和当前版本，再选用对应入口。历史证据的版本只覆盖归档中的版本及场景。

| 功能 | 用户入口和动作 | 可观察的验收结果 | 已有证据或可复用入口 |
| --- | --- | --- | --- |
| [1.9、1.10、1.16](#admin) 公司报表与开奖 | 管理端选 2001，进入盈亏统计、开奖结果或操盘记录，按同日同期和角色筛选 | 期号、页签、页码、金额与角色对应。空态显示清楚；合法非空夹具可打开补仓详情并返回 | [RIZ-1288](https://linear.app/rizhibaocuo/issue/RIZ-1288#comment-fdd26839) · [本地 2001 驱动](../../tools/verify_admin_2001_stat_result_oddslog.py) |
| [1.20](#fn-1-20) 自动跳水配置 | 管理端系统设置打开自动跳水，依次看有配置、空 A、空 B、切回 | 空配置清掉上一页残留，切回恢复对应配置 | [RIZ-1286](https://linear.app/rizhibaocuo/issue/RIZ-1286) |
| [1.26、1.27](#admin) 管理员和操作日志 | 管理端进入管理员、登入纪录，从筛选后分页打开明细再返回 | 返回保留筛选和原页码，受限角色单列，空态和业务拒绝分判 | [RIZ-1287](https://linear.app/rizhibaocuo/issue/RIZ-1287) · [RIZ-1299 已有归档](https://linear.app/rizhibaocuo/issue/RIZ-1299#comment-1be841da) |
| [2.2、2.17](#agent) 代理下级详情 | 代理账户列表打开指定下级，查看占成和赔率差，再返回列表 | 显示契约字段，回到原筛选和分页，兄弟分支可见性按角色验证 | [RIZ-1544](https://linear.app/rizhibaocuo/issue/RIZ-1544) |
| [2.25](#fn-2-25) 代理报表下钻 | 代理从总账、占成或分类账打开逐注，再用页面返回两级；直达另验 | 原账户、日期、期号、页码和本注金额一起核对。原生 Back 和页面按钮各留结果 | [RIZ-1547 已有核验](https://linear.app/rizhibaocuo/issue/RIZ-1547#comment-3d3cd86d) · [RIZ-1300 缺样](https://linear.app/rizhibaocuo/issue/RIZ-1300#comment-ad2f226b) |
| [2.3](#fn-2-3)、[3.2](#fn-3-2)、[4.11](#fn-4-11) 游戏切换 | 从当前玩法切换赛车、时时彩，再切回，按端记录换游戏前后 | 玩法、期号、菜单与页面落点属于当前游戏，切回无上一游戏状态残留 | [RIZ-1296](https://linear.app/rizhibaocuo/issue/RIZ-1296) · [代理驱动](../../tools/verify_agent_game_switch_business.py) · [H5 WebKit 驱动](../../tools/verify_member_h5_webkit_game_switch.py) |
| [2.23](#fn-2-23)、[3.5](#fn-3-5) 换期与非空明细 | 从即时注单打开预置非空明细，观察刷新、换期前后和切盘 | 玩法、注单标识和金额同源；换期前保留 B，重新初始化及后续轮询按工单核回 A | [RIZ-1297](https://linear.app/rizhibaocuo/issue/RIZ-1297) · [RIZ-1300 缺样](https://linear.app/rizhibaocuo/issue/RIZ-1300#comment-ad2f226b) |
| [3.8、3.9、3.20](#member-pc) 会员 PC 历史注单 | 会员打开历史与下注状况，按日期、游戏或期号下钻，在窄屏操作返回和错误态 | 页面可读、键盘焦点可追踪、返回条件保留，逐模板和实际 Tab 单列 | [RIZ-1298](https://linear.app/rizhibaocuo/issue/RIZ-1298) · [本地历史驱动](../../tools/verify_member_pc_history_families.py) |
| [4.2、4.3、4.10](#member-h5) H5 双布局窄屏 | 布局 A、B 进入玩法、内联注单及返回，分别验证有证据和邻界视口 | 控件文字可读且不挤压操作，交互可达。桌面视口结果记录宽度；手机模拟器记录平台及版本 | [RIZ-1298](https://linear.app/rizhibaocuo/issue/RIZ-1298) · [RIZ-1503 WebKit 基线](https://linear.app/rizhibaocuo/issue/RIZ-1503#comment-8e10fb25) · [RIZ-1610 设备待验](https://linear.app/rizhibaocuo/issue/RIZ-1610) |
| [4.15](#fn-4-15) H5 方式投 | H5 从正常页面打开既存方案详情 | 成功详情的方案状态和明细同方案对应。空列表与非空详情分别记证 | [RIZ-1301 同源归档与 H5 缺样](https://linear.app/rizhibaocuo/issue/RIZ-1301#comment-f27a11ab) |
| [5.1、5.3](#shared) 登录、协议和退出 | 分端打开入口，登录后按对应协议动作，取消退出后再按原范围确认退出 | 取消后保持会话。确认、回跳、重登分别标版本和端，角色按各自证据记录 | [RIZ-1583 既有证据](https://linear.app/rizhibaocuo/issue/RIZ-1583) |
| [5.21](#fn-5-21) 会员到代理同一注 | 用同一合成注单核会员成交与余额、代理未结、结算、历史及结后两级报表 | 同一注号、期号、盘和玩法可逐段复算，输赢分测，含本金派彩、退水、逐层分账和重结分别核收 | [RIZ-1302](https://linear.app/rizhibaocuo/issue/RIZ-1302) · [RIZ-1303 原站缺项](https://linear.app/rizhibaocuo/issue/RIZ-1303#comment-b1e192bd) · [本地结算金额测试](../../daxin-server/internal/bet/settlement_amounts_test.go) |

## 证据如何回填

每条验收记录包含功能编号、工单、版本或树、端、角色、布局或浏览器、夹具或同样本标识、动作、预期、观察结果、证据链接和剩余缺口。第二阶段登记接口的方法、路径和成功、空态、拒绝结果，第三阶段记录同条件对拍结果。涉及资金与权限时按原工单独立复核。

- **本地通过**用于该版本和该场景。记录夹具、读源与驱动。**历史归档**记录原端、角色和样本条件。**原站补证**沿获准窗口对缺口取证。
- **产品差异**保留第一条失败及应有结果。**环境阻塞**记缺的设备、依赖或夹具与负责线。**未验**按未做的具体步骤保留。
- 有历史夹具或驱动时，先重复使用能覆盖同一条件的部分。需新增时，让它能在隔离环境起跑、产出可读证据并清退。
- 新功能编号和残余归属先回填牵头功能映射，再同步此入口索引。验收证据先落原工单；可复用路径或驱动变化时更新上表。

### 索引同步

本页完整索引由 [同步工具](../../tools/sync_feature_map.py) 从牵头功能映射提取编号、名称和工单。来源文件由维护者显式指定，工具保留用户路径和验收说明。快照摘要只对应这三个索引字段；验收结论仍查原工单。

详细映射随仓库保存，新检出环境也可运行下列命令。发现差异后去掉 `--check` 同步，再核差异。原始证据不随代码克隆，需要时从原工单或受控证据目录取得。

```bash
python3 tools/sync_feature_map.py --source docs/design/functional-map-20261216.md --check
```

验证路径和证据结构参考 Lauren Tan 的 pstack 开放指南。 [功能地图示例](https://github.com/cursor/plugins/blob/main/pstack/skills/create-verification-skill/references/feature-map-example/README.md) · [验证与交付指南](https://github.com/cursor/plugins/blob/main/pstack/docs/guide/06-verify-and-ship.md)

## 完整功能索引

[管理端](#admin) · [代理端](#agent) · [会员 PC](#member-pc) · [会员 H5](#member-h5) · [跨端链路](#shared)

<!-- feature-index:start -->
<!-- feature-index:count=122 sha256=5bd45bdac3181ac8fe63c3012919e2a1262871f28c4389bd4ce8440d125d61dd -->

<a id="admin"></a>

### 管理端（30 项）

用公司或获准操作员身份，从账户管理、即时注单、报表、设置或系统日志进入。

| 编号 | 功能 | 关联工单 |
| --- | --- | --- |
| <a id="fn-1-1"></a>1.1 | 账户管理列表 `account.list` | [RIZ-1493](https://linear.app/rizhibaocuo/issue/RIZ-1493)、[RIZ-1497](https://linear.app/rizhibaocuo/issue/RIZ-1497)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |
| <a id="fn-1-2"></a>1.2 | 账户行操作入口 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1508](https://linear.app/rizhibaocuo/issue/RIZ-1508) |
| <a id="fn-1-3"></a>1.3 | 账户修改/基本信息弹层 | [RIZ-1286](https://linear.app/rizhibaocuo/issue/RIZ-1286)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |
| <a id="fn-1-4"></a>1.4 | 退水设定弹层 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498) |
| <a id="fn-1-5"></a>1.5 | 子管理员弹层 | [RIZ-1497](https://linear.app/rizhibaocuo/issue/RIZ-1497) |
| <a id="fn-1-6"></a>1.6 | 账户日志 | [RIZ-1497](https://linear.app/rizhibaocuo/issue/RIZ-1497)、[RIZ-1288](https://linear.app/rizhibaocuo/issue/RIZ-1288) |
| <a id="fn-1-7"></a>1.7 | 重置/密保确认边界 | [RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1507](https://linear.app/rizhibaocuo/issue/RIZ-1507) |
| <a id="fn-1-8"></a>1.8 | 即时注单/监控 | [RIZ-1283](https://linear.app/rizhibaocuo/issue/RIZ-1283)、[RIZ-1290](https://linear.app/rizhibaocuo/issue/RIZ-1290)、[RIZ-1327](https://linear.app/rizhibaocuo/issue/RIZ-1327) |
| <a id="fn-1-9"></a>1.9 | 盈亏统计 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) |
| <a id="fn-1-10"></a>1.10 | 操盘记录 8 类 | [RIZ-1288](https://linear.app/rizhibaocuo/issue/RIZ-1288)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) |
| <a id="fn-1-11"></a>1.11 | 报表查询表单 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489) |
| <a id="fn-1-12"></a>1.12 | 报表：总账+已结算 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300) |
| <a id="fn-1-13"></a>1.13 | 报表：分类账+已结算 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) |
| <a id="fn-1-14"></a>1.14 | 报表：总账+未结算 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489) |
| <a id="fn-1-15"></a>1.15 | 报表：分类账+未结算 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489) |
| <a id="fn-1-16"></a>1.16 | 开奖结果 | [RIZ-1288](https://linear.app/rizhibaocuo/issue/RIZ-1288)、[RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300) |
| <a id="fn-1-17"></a>1.17 | 系统设置菜单 | [RIZ-1286](https://linear.app/rizhibaocuo/issue/RIZ-1286)、[RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-1-18"></a>1.18 | 基本设定 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-1-19"></a>1.19 | 水位设置 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) |
| <a id="fn-1-20"></a>1.20 | 自动跳水设定 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-1-21"></a>1.21 | 自降赔率 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-1-22"></a>1.22 | 投注限制 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498) |
| <a id="fn-1-23"></a>1.23 | 杂项 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1507](https://linear.app/rizhibaocuo/issue/RIZ-1507) |
| <a id="fn-1-24"></a>1.24 | 一级代理设置 `#!subcompany` | [RIZ-1490](https://linear.app/rizhibaocuo/issue/RIZ-1490) |
| <a id="fn-1-25"></a>1.25 | 公告设定 `#!notice` | [RIZ-1491](https://linear.app/rizhibaocuo/issue/RIZ-1491) |
| <a id="fn-1-26"></a>1.26 | 管理员/管理员组 | [RIZ-1497](https://linear.app/rizhibaocuo/issue/RIZ-1497) |
| <a id="fn-1-27"></a>1.27 | 系统日志 `#!log` | [RIZ-1287](https://linear.app/rizhibaocuo/issue/RIZ-1287) |
| <a id="fn-1-28"></a>1.28 | 跟投 `#!followbet.list` | [RIZ-1492](https://linear.app/rizhibaocuo/issue/RIZ-1492) |
| <a id="fn-1-29"></a>1.29 | 个人中心 | [RIZ-1286](https://linear.app/rizhibaocuo/issue/RIZ-1286)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1507](https://linear.app/rizhibaocuo/issue/RIZ-1507) |
| <a id="fn-1-30"></a>1.30 | 顶部游戏条/全局 Global | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |

<a id="agent"></a>

### 代理端（27 项）

用指定层级进入账户、报表、监控、日志或跟投。记录上级、下级及受限角色，分别验证。

| 编号 | 功能 | 关联工单 |
| --- | --- | --- |
| <a id="fn-2-1"></a>2.1 | 外壳菜单/Global | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |
| <a id="fn-2-2"></a>2.2 | 账户树、列表及返回 | [RIZ-1283](https://linear.app/rizhibaocuo/issue/RIZ-1283)、[RIZ-1328](https://linear.app/rizhibaocuo/issue/RIZ-1328)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |
| <a id="fn-2-3"></a>2.3 | 即时注单、游戏与盘口 | [RIZ-1290](https://linear.app/rizhibaocuo/issue/RIZ-1290)、[RIZ-1296](https://linear.app/rizhibaocuo/issue/RIZ-1296)、[RIZ-1297](https://linear.app/rizhibaocuo/issue/RIZ-1297)、[RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300) |
| <a id="fn-2-4"></a>2.4 | 盈亏统计 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1575](https://linear.app/rizhibaocuo/issue/RIZ-1575) |
| <a id="fn-2-5"></a>2.5 | 调赔记录 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1575](https://linear.app/rizhibaocuo/issue/RIZ-1575) |
| <a id="fn-2-6"></a>2.6 | 报表表单/天数 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547) |
| <a id="fn-2-7"></a>2.7 | 报表：总账 | [RIZ-1283](https://linear.app/rizhibaocuo/issue/RIZ-1283)、[RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547)、[RIZ-1553](https://linear.app/rizhibaocuo/issue/RIZ-1553) |
| <a id="fn-2-8"></a>2.8 | 报表：我的占成 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547)、[RIZ-1553](https://linear.app/rizhibaocuo/issue/RIZ-1553) |
| <a id="fn-2-9"></a>2.9 | 报表：分类账 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547)、[RIZ-1552](https://linear.app/rizhibaocuo/issue/RIZ-1552) |
| <a id="fn-2-10"></a>2.10 | 开奖结果 | [RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300)、[RIZ-1338](https://linear.app/rizhibaocuo/issue/RIZ-1338)、[RIZ-1312](https://linear.app/rizhibaocuo/issue/RIZ-1312) |
| <a id="fn-2-11"></a>2.11 | 系统设置 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1575](https://linear.app/rizhibaocuo/issue/RIZ-1575) |
| <a id="fn-2-12"></a>2.12 | 运营菜单摘要：管理员/管理员组/跟投 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1497](https://linear.app/rizhibaocuo/issue/RIZ-1497)、[RIZ-1492](https://linear.app/rizhibaocuo/issue/RIZ-1492)、[RIZ-1545](https://linear.app/rizhibaocuo/issue/RIZ-1545)、[RIZ-1546](https://linear.app/rizhibaocuo/issue/RIZ-1546)、[RIZ-1576](https://linear.app/rizhibaocuo/issue/RIZ-1576) |
| <a id="fn-2-13"></a>2.13 | 代理自助安全码 | [RIZ-1289](https://linear.app/rizhibaocuo/issue/RIZ-1289)、[RIZ-1490](https://linear.app/rizhibaocuo/issue/RIZ-1490)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1577](https://linear.app/rizhibaocuo/issue/RIZ-1577) |
| <a id="fn-2-14"></a>2.14 | 入口、公告/协议、退出 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1339](https://linear.app/rizhibaocuo/issue/RIZ-1339)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1583](https://linear.app/rizhibaocuo/issue/RIZ-1583) |
| <a id="fn-2-15"></a>2.15 | 个人中心与本账号安全 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1299](https://linear.app/rizhibaocuo/issue/RIZ-1299)、[RIZ-1550](https://linear.app/rizhibaocuo/issue/RIZ-1550)、[RIZ-1577](https://linear.app/rizhibaocuo/issue/RIZ-1577) |
| <a id="fn-2-16"></a>2.16 | 新增下级与首登 | [RIZ-1289](https://linear.app/rizhibaocuo/issue/RIZ-1289)、[RIZ-1314](https://linear.app/rizhibaocuo/issue/RIZ-1314)、[RIZ-1544](https://linear.app/rizhibaocuo/issue/RIZ-1544) |
| <a id="fn-2-17"></a>2.17 | 下级详情与业务参数 | [RIZ-1299](https://linear.app/rizhibaocuo/issue/RIZ-1299)、[RIZ-1370](https://linear.app/rizhibaocuo/issue/RIZ-1370)、[RIZ-1544](https://linear.app/rizhibaocuo/issue/RIZ-1544) |
| <a id="fn-2-18"></a>2.18 | 下级状态与行操作 | [RIZ-1289](https://linear.app/rizhibaocuo/issue/RIZ-1289)、[RIZ-1481](https://linear.app/rizhibaocuo/issue/RIZ-1481)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1544](https://linear.app/rizhibaocuo/issue/RIZ-1544) |
| <a id="fn-2-19"></a>2.19 | 存取款、额度与流水 | [RIZ-1508](https://linear.app/rizhibaocuo/issue/RIZ-1508)、[RIZ-1315](https://linear.app/rizhibaocuo/issue/RIZ-1315)、[RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409) |
| <a id="fn-2-20"></a>2.20 | 行级登录日志/管理日志 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1299](https://linear.app/rizhibaocuo/issue/RIZ-1299)、[RIZ-1544](https://linear.app/rizhibaocuo/issue/RIZ-1544)、[RIZ-1545](https://linear.app/rizhibaocuo/issue/RIZ-1545)、[RIZ-1576](https://linear.app/rizhibaocuo/issue/RIZ-1576) |
| <a id="fn-2-21"></a>2.21 | 管理员、管理员组和受限子号 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1497](https://linear.app/rizhibaocuo/issue/RIZ-1497)、[RIZ-1545](https://linear.app/rizhibaocuo/issue/RIZ-1545)、[RIZ-1576](https://linear.app/rizhibaocuo/issue/RIZ-1576) |
| <a id="fn-2-22"></a>2.22 | 跟投组、明细和日志 | [RIZ-1492](https://linear.app/rizhibaocuo/issue/RIZ-1492)、[RIZ-1546](https://linear.app/rizhibaocuo/issue/RIZ-1546) |
| <a id="fn-2-23"></a>2.23 | 监控行明细 / 实货列表 | [RIZ-1283](https://linear.app/rizhibaocuo/issue/RIZ-1283)、[RIZ-1290](https://linear.app/rizhibaocuo/issue/RIZ-1290)、[RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300)、[RIZ-1493](https://linear.app/rizhibaocuo/issue/RIZ-1493) |
| <a id="fn-2-24"></a>2.24 | 控盘、调赔及补货能力边界 | [RIZ-1290](https://linear.app/rizhibaocuo/issue/RIZ-1290)、[RIZ-1304](https://linear.app/rizhibaocuo/issue/RIZ-1304)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1506](https://linear.app/rizhibaocuo/issue/RIZ-1506)、[RIZ-1575](https://linear.app/rizhibaocuo/issue/RIZ-1575) |
| <a id="fn-2-25"></a>2.25 | 报表原生下钻与返回 | [RIZ-1283](https://linear.app/rizhibaocuo/issue/RIZ-1283)、[RIZ-1315](https://linear.app/rizhibaocuo/issue/RIZ-1315)、[RIZ-1336](https://linear.app/rizhibaocuo/issue/RIZ-1336)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547)、[RIZ-1552](https://linear.app/rizhibaocuo/issue/RIZ-1552)、[RIZ-1553](https://linear.app/rizhibaocuo/issue/RIZ-1553) |
| <a id="fn-2-26"></a>2.26 | 条件报表与表行扩展 | [RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547) |
| <a id="fn-2-27"></a>2.27 | 公告读取/管理与角色菜单 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488)、[RIZ-1491](https://linear.app/rizhibaocuo/issue/RIZ-1491)、[RIZ-1582](https://linear.app/rizhibaocuo/issue/RIZ-1582) |

<a id="member-pc"></a>

### 会员 PC（24 项）

从会员首页进入玩法、下注状况、历史、开奖、设置或个人中心。

| 编号 | 功能 | 关联工单 |
| --- | --- | --- |
| <a id="fn-3-1"></a>3.1 | 登录/协议/公告 | [RIZ-1491](https://linear.app/rizhibaocuo/issue/RIZ-1491)、[RIZ-1582](https://linear.app/rizhibaocuo/issue/RIZ-1582)、[RIZ-1583](https://linear.app/rizhibaocuo/issue/RIZ-1583) |
| <a id="fn-3-2"></a>3.2 | 页面壳/路由 | [RIZ-1329](https://linear.app/rizhibaocuo/issue/RIZ-1329)、[RIZ-1337](https://linear.app/rizhibaocuo/issue/RIZ-1337)、[RIZ-1494](https://linear.app/rizhibaocuo/issue/RIZ-1494)、[RIZ-1586](https://linear.app/rizhibaocuo/issue/RIZ-1586) |
| <a id="fn-3-3"></a>3.3 | 赛车类内部玩法 | [RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502) |
| <a id="fn-3-4"></a>3.4 | 时时彩类内部玩法 | [RIZ-1296](https://linear.app/rizhibaocuo/issue/RIZ-1296)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502) |
| <a id="fn-3-5"></a>3.5 | 快乐彩类内部玩法 | [RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502)、[RIZ-1581](https://linear.app/rizhibaocuo/issue/RIZ-1581) |
| <a id="fn-3-6"></a>3.6 | 快三类内部玩法 | [RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502) |
| <a id="fn-3-7"></a>3.7 | 更多游戏/2301 | [RIZ-1329](https://linear.app/rizhibaocuo/issue/RIZ-1329)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502) |
| <a id="fn-3-8"></a>3.8 | 下注状况 `#!betdetail` | [RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409)、[RIZ-1367](https://linear.app/rizhibaocuo/issue/RIZ-1367)、[RIZ-1511](https://linear.app/rizhibaocuo/issue/RIZ-1511) |
| <a id="fn-3-9"></a>3.9 | 账户历史 `#!history` | [RIZ-1315](https://linear.app/rizhibaocuo/issue/RIZ-1315)、[RIZ-1367](https://linear.app/rizhibaocuo/issue/RIZ-1367)、[RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409) |
| <a id="fn-3-10"></a>3.10 | 开奖结果 `#!result` | [RIZ-1300](https://linear.app/rizhibaocuo/issue/RIZ-1300) |
| <a id="fn-3-11"></a>3.11 | 个人资讯 `#!info` | [RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498)、[RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) |
| <a id="fn-3-12"></a>3.12 | 游戏规则 `#!rule` | [RIZ-1293](https://linear.app/rizhibaocuo/issue/RIZ-1293)、[RIZ-1301](https://linear.app/rizhibaocuo/issue/RIZ-1301) |
| <a id="fn-3-13"></a>3.13 | 修改密码 `#!password` | [RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501) |
| <a id="fn-3-14"></a>3.14 | 显示游戏设置 | [RIZ-1321](https://linear.app/rizhibaocuo/issue/RIZ-1321)、[RIZ-1542](https://linear.app/rizhibaocuo/issue/RIZ-1542) |
| <a id="fn-3-15"></a>3.15 | 网络测速 | [RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509) |
| <a id="fn-3-16"></a>3.16 | 在线客服 | [RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509) |
| <a id="fn-3-17"></a>3.17 | 投注快捷/一般/预设与辅助控件 | [RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509)、[RIZ-1511](https://linear.app/rizhibaocuo/issue/RIZ-1511)、[RIZ-1541](https://linear.app/rizhibaocuo/issue/RIZ-1541) |
| <a id="fn-3-18"></a>3.18 | 首页、在线状态与钱包 | [RIZ-1367](https://linear.app/rizhibaocuo/issue/RIZ-1367)、[RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409)、[RIZ-1315](https://linear.app/rizhibaocuo/issue/RIZ-1315) |
| <a id="fn-3-19"></a>3.19 | 选注、确认层、提交前取消与拒绝 | [RIZ-1511](https://linear.app/rizhibaocuo/issue/RIZ-1511)、[RIZ-1541](https://linear.app/rizhibaocuo/issue/RIZ-1541)、[RIZ-1301](https://linear.app/rizhibaocuo/issue/RIZ-1301) |
| <a id="fn-3-20"></a>3.20 | 日期/游戏/期号明细及原生返回 | [RIZ-1329](https://linear.app/rizhibaocuo/issue/RIZ-1329)、[RIZ-1311](https://linear.app/rizhibaocuo/issue/RIZ-1311)、[RIZ-1326](https://linear.app/rizhibaocuo/issue/RIZ-1326)、[RIZ-1548](https://linear.app/rizhibaocuo/issue/RIZ-1548)、[RIZ-1581](https://linear.app/rizhibaocuo/issue/RIZ-1581) |
| <a id="fn-3-21"></a>3.21 | 方式投方案与状态 | [RIZ-1292](https://linear.app/rizhibaocuo/issue/RIZ-1292)、[RIZ-1301](https://linear.app/rizhibaocuo/issue/RIZ-1301)、[RIZ-1549](https://linear.app/rizhibaocuo/issue/RIZ-1549)、[RIZ-1579](https://linear.app/rizhibaocuo/issue/RIZ-1579) |
| <a id="fn-3-22"></a>3.22 | 个人安全（非改密） | [RIZ-1293](https://linear.app/rizhibaocuo/issue/RIZ-1293)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1550](https://linear.app/rizhibaocuo/issue/RIZ-1550)、[RIZ-1577](https://linear.app/rizhibaocuo/issue/RIZ-1577) |
| <a id="fn-3-23"></a>3.23 | 个人快选与限制表 | [RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498)、[RIZ-1542](https://linear.app/rizhibaocuo/issue/RIZ-1542)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502) |
| <a id="fn-3-24"></a>3.24 | 同游戏 B 盘重初始化 | [RIZ-1541](https://linear.app/rizhibaocuo/issue/RIZ-1541)、[RIZ-1337](https://linear.app/rizhibaocuo/issue/RIZ-1337)、[RIZ-1494](https://linear.app/rizhibaocuo/issue/RIZ-1494)、[RIZ-1578](https://linear.app/rizhibaocuo/issue/RIZ-1578) |

<a id="member-h5"></a>

### 会员 H5（17 项）

在合成会员下分别从布局 A 和 B 进入游戏、快选、注单、方式投或个人中心。

| 编号 | 功能 | 关联工单 |
| --- | --- | --- |
| <a id="fn-4-1"></a>4.1 | 入口/协议 | [RIZ-1295](https://linear.app/rizhibaocuo/issue/RIZ-1295)、[RIZ-1484](https://linear.app/rizhibaocuo/issue/RIZ-1484)、[RIZ-1583](https://linear.app/rizhibaocuo/issue/RIZ-1583) |
| <a id="fn-4-2"></a>4.2 | 布局 A（玩法投注） | [RIZ-1484](https://linear.app/rizhibaocuo/issue/RIZ-1484)、[RIZ-1503](https://linear.app/rizhibaocuo/issue/RIZ-1503) |
| <a id="fn-4-3"></a>4.3 | 布局 B（主页模式） | [RIZ-1484](https://linear.app/rizhibaocuo/issue/RIZ-1484)、[RIZ-1503](https://linear.app/rizhibaocuo/issue/RIZ-1503) |
| <a id="fn-4-4"></a>4.4 | 菜单可见性 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |
| <a id="fn-4-5"></a>4.5 | 底部游戏/开奖/未结/快选 | [RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498)、[RIZ-1543](https://linear.app/rizhibaocuo/issue/RIZ-1543)、[RIZ-1580](https://linear.app/rizhibaocuo/issue/RIZ-1580) |
| <a id="fn-4-6"></a>4.6 | 菜单子页 | [RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498) |
| <a id="fn-4-7"></a>4.7 | 快选配置 | [RIZ-1322](https://linear.app/rizhibaocuo/issue/RIZ-1322)、[RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498)、[RIZ-1542](https://linear.app/rizhibaocuo/issue/RIZ-1542) |
| <a id="fn-4-8"></a>4.8 | 两面长龙 | [RIZ-1551](https://linear.app/rizhibaocuo/issue/RIZ-1551)、[RIZ-1580](https://linear.app/rizhibaocuo/issue/RIZ-1580) |
| <a id="fn-4-9"></a>4.9 | 公告 | [RIZ-1491](https://linear.app/rizhibaocuo/issue/RIZ-1491)、[RIZ-1582](https://linear.app/rizhibaocuo/issue/RIZ-1582) |
| <a id="fn-4-10"></a>4.10 | 窄屏/WebKit/真机 | [RIZ-1503](https://linear.app/rizhibaocuo/issue/RIZ-1503) |
| <a id="fn-4-11"></a>4.11 | 外层大厅、游戏/玩法 Picker 与返回 | [RIZ-1308](https://linear.app/rizhibaocuo/issue/RIZ-1308)、[RIZ-1330](https://linear.app/rizhibaocuo/issue/RIZ-1330)、[RIZ-1484](https://linear.app/rizhibaocuo/issue/RIZ-1484)、[RIZ-1503](https://linear.app/rizhibaocuo/issue/RIZ-1503)、[RIZ-1586](https://linear.app/rizhibaocuo/issue/RIZ-1586) |
| <a id="fn-4-12"></a>4.12 | A/B 投注、确认与退出草稿 | [RIZ-1543](https://linear.app/rizhibaocuo/issue/RIZ-1543)、[RIZ-1503](https://linear.app/rizhibaocuo/issue/RIZ-1503) |
| <a id="fn-4-13"></a>4.13 | 未结、今日已结与两周报表下钻 | [RIZ-1543](https://linear.app/rizhibaocuo/issue/RIZ-1543)、[RIZ-1367](https://linear.app/rizhibaocuo/issue/RIZ-1367)、[RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409)、[RIZ-1580](https://linear.app/rizhibaocuo/issue/RIZ-1580) |
| <a id="fn-4-14"></a>4.14 | 快选弹层、组合草稿与日志显隐 | [RIZ-1542](https://linear.app/rizhibaocuo/issue/RIZ-1542)、[RIZ-1551](https://linear.app/rizhibaocuo/issue/RIZ-1551)、[RIZ-1580](https://linear.app/rizhibaocuo/issue/RIZ-1580) |
| <a id="fn-4-15"></a>4.15 | 方式投方案与触控 | [RIZ-1294](https://linear.app/rizhibaocuo/issue/RIZ-1294)、[RIZ-1301](https://linear.app/rizhibaocuo/issue/RIZ-1301)、[RIZ-1549](https://linear.app/rizhibaocuo/issue/RIZ-1549)、[RIZ-1579](https://linear.app/rizhibaocuo/issue/RIZ-1579) |
| <a id="fn-4-16"></a>4.16 | 个人安全与资讯回读 | [RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409)、[RIZ-1550](https://linear.app/rizhibaocuo/issue/RIZ-1550)、[RIZ-1577](https://linear.app/rizhibaocuo/issue/RIZ-1577)、[RIZ-1578](https://linear.app/rizhibaocuo/issue/RIZ-1578) |
| <a id="fn-4-17"></a>4.17 | 规则、测速、退出与动态资源 | [RIZ-1295](https://linear.app/rizhibaocuo/issue/RIZ-1295)、[RIZ-1307](https://linear.app/rizhibaocuo/issue/RIZ-1307)、[RIZ-1338](https://linear.app/rizhibaocuo/issue/RIZ-1338)、[RIZ-1503](https://linear.app/rizhibaocuo/issue/RIZ-1503)、[RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509)、[RIZ-1583](https://linear.app/rizhibaocuo/issue/RIZ-1583) |

<a id="shared"></a>

### 跨端链路（24 项）

按同角色、同条件和共同业务键选取证据，留存各端入口和读源。

| 编号 | 功能 | 关联工单 |
| --- | --- | --- |
| <a id="fn-5-1"></a>5.1 | 登录链路 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1293](https://linear.app/rizhibaocuo/issue/RIZ-1293)、[RIZ-1295](https://linear.app/rizhibaocuo/issue/RIZ-1295)、[RIZ-1313](https://linear.app/rizhibaocuo/issue/RIZ-1313)、[RIZ-1583](https://linear.app/rizhibaocuo/issue/RIZ-1583) |
| <a id="fn-5-2"></a>5.2 | iframe/域名机制 | [RIZ-1308](https://linear.app/rizhibaocuo/issue/RIZ-1308)、[RIZ-1337](https://linear.app/rizhibaocuo/issue/RIZ-1337)、[RIZ-1494](https://linear.app/rizhibaocuo/issue/RIZ-1494)、[RIZ-1586](https://linear.app/rizhibaocuo/issue/RIZ-1586) |
| <a id="fn-5-3"></a>5.3 | 登出 | [RIZ-1291](https://linear.app/rizhibaocuo/issue/RIZ-1291)、[RIZ-1293](https://linear.app/rizhibaocuo/issue/RIZ-1293)、[RIZ-1295](https://linear.app/rizhibaocuo/issue/RIZ-1295)、[RIZ-1339](https://linear.app/rizhibaocuo/issue/RIZ-1339)、[RIZ-1583](https://linear.app/rizhibaocuo/issue/RIZ-1583) |
| <a id="fn-5-4"></a>5.4 | 公告分级 | [RIZ-1491](https://linear.app/rizhibaocuo/issue/RIZ-1491)、[RIZ-1507](https://linear.app/rizhibaocuo/issue/RIZ-1507)、[RIZ-1582](https://linear.app/rizhibaocuo/issue/RIZ-1582) |
| <a id="fn-5-5"></a>5.5 | 报表天数 | [RIZ-1489](https://linear.app/rizhibaocuo/issue/RIZ-1489)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547) |
| <a id="fn-5-6"></a>5.6 | 安全码/安全密码 | [RIZ-1490](https://linear.app/rizhibaocuo/issue/RIZ-1490)、[RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501) |
| <a id="fn-5-7"></a>5.7 | 管理端写接口共同模式 | [RIZ-1286](https://linear.app/rizhibaocuo/issue/RIZ-1286)、[RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495)、[RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1507](https://linear.app/rizhibaocuo/issue/RIZ-1507) |
| <a id="fn-5-8"></a>5.8 | 改密加密契约 | [RIZ-1501](https://linear.app/rizhibaocuo/issue/RIZ-1501)、[RIZ-1507](https://linear.app/rizhibaocuo/issue/RIZ-1507) |
| <a id="fn-5-9"></a>5.9 | 自动跳水 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-5-10"></a>5.10 | 自降赔率 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-5-11"></a>5.11 | 帐号锁定 | [RIZ-1495](https://linear.app/rizhibaocuo/issue/RIZ-1495) |
| <a id="fn-5-12"></a>5.12 | 跟投彩种组 | [RIZ-1492](https://linear.app/rizhibaocuo/issue/RIZ-1492)、[RIZ-1546](https://linear.app/rizhibaocuo/issue/RIZ-1546) |
| <a id="fn-5-13"></a>5.13 | 枚举三类编号 | [RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496)、[RIZ-1502](https://linear.app/rizhibaocuo/issue/RIZ-1502) |
| <a id="fn-5-14"></a>5.14 | 角色能力开关 | [RIZ-1488](https://linear.app/rizhibaocuo/issue/RIZ-1488) |
| <a id="fn-5-15"></a>5.15 | 隐藏/保留游戏 ID | [RIZ-1496](https://linear.app/rizhibaocuo/issue/RIZ-1496) |
| <a id="fn-5-16"></a>5.16 | 真实成交、取消与错误证据 | [RIZ-1511](https://linear.app/rizhibaocuo/issue/RIZ-1511)、[RIZ-1541](https://linear.app/rizhibaocuo/issue/RIZ-1541)、[RIZ-1543](https://linear.app/rizhibaocuo/issue/RIZ-1543)、[RIZ-1301](https://linear.app/rizhibaocuo/issue/RIZ-1301) |
| <a id="fn-5-17"></a>5.17 | 在线客服 | [RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509) |
| <a id="fn-5-18"></a>5.18 | 网络测速 | [RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509) |
| <a id="fn-5-19"></a>5.19 | 快选/限制 | [RIZ-1498](https://linear.app/rizhibaocuo/issue/RIZ-1498)、[RIZ-1322](https://linear.app/rizhibaocuo/issue/RIZ-1322)、[RIZ-1542](https://linear.app/rizhibaocuo/issue/RIZ-1542) |
| <a id="fn-5-20"></a>5.20 | 规模 | [RIZ-1493](https://linear.app/rizhibaocuo/issue/RIZ-1493)、[RIZ-1608](https://linear.app/rizhibaocuo/issue/RIZ-1608) |
| <a id="fn-5-21"></a>5.21 | 同注全链与读源 | [RIZ-1315](https://linear.app/rizhibaocuo/issue/RIZ-1315)、[RIZ-1409](https://linear.app/rizhibaocuo/issue/RIZ-1409)、[RIZ-1302](https://linear.app/rizhibaocuo/issue/RIZ-1302)、[RIZ-1303](https://linear.app/rizhibaocuo/issue/RIZ-1303)、[RIZ-1304](https://linear.app/rizhibaocuo/issue/RIZ-1304)、[RIZ-1543](https://linear.app/rizhibaocuo/issue/RIZ-1543)、[RIZ-1547](https://linear.app/rizhibaocuo/issue/RIZ-1547)、[RIZ-1553](https://linear.app/rizhibaocuo/issue/RIZ-1553) |
| <a id="fn-5-22"></a>5.22 | 资源、会话和外联 | [RIZ-1307](https://linear.app/rizhibaocuo/issue/RIZ-1307)、[RIZ-1335](https://linear.app/rizhibaocuo/issue/RIZ-1335)、[RIZ-1338](https://linear.app/rizhibaocuo/issue/RIZ-1338)、[RIZ-1509](https://linear.app/rizhibaocuo/issue/RIZ-1509)、[RIZ-1510](https://linear.app/rizhibaocuo/issue/RIZ-1510) |
| <a id="fn-5-23"></a>5.23 | 官方开奖、漏期与已结纠错 | [RIZ-1312](https://linear.app/rizhibaocuo/issue/RIZ-1312)、[RIZ-1323](https://linear.app/rizhibaocuo/issue/RIZ-1323)、[RIZ-1324](https://linear.app/rizhibaocuo/issue/RIZ-1324) |
| <a id="fn-5-24"></a>5.24 | 迁移、模块切换与回退 | [RIZ-1314](https://linear.app/rizhibaocuo/issue/RIZ-1314)、[RIZ-1305](https://linear.app/rizhibaocuo/issue/RIZ-1305)、[RIZ-1313](https://linear.app/rizhibaocuo/issue/RIZ-1313)、[RIZ-1306](https://linear.app/rizhibaocuo/issue/RIZ-1306) |

<!-- feature-index:end -->
