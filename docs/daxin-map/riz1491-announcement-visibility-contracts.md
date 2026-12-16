# 公告可见范围与 H5/PC 公告读取口径（RIZ-1491）

来源：2026-12-16 牵头逐页梳理（`capture-evidence/real-site-survey-20261216/notes.md`）、本地归档的真实响应与页面快照、
2026-12-16 本轮隔离回环实测（`capture-evidence/local-verification/coordinator/RIZ-1491/result.json`）。
本文只写脱敏后的结构与规则，不抄公告原文、不记账号与凭据。

## 一、数据模型（真实管理端「公告设定」列 = 字段）

| 页面列 | 字段 | 含义 |
|---|---|---|
| 编号 | `NoticeId` | 公告编号 |
| 公告时间 | `CreatedTime` | 发布/最后保存时间（`Y-m-d H:i:s`） |
| 公告详情 | `NoticeContent` | 正文（真实表单上限 1024） |
| 管理员 | `IsOperatorEnabled` | 公司/管理端可见 |
| 一级~九级代理 | `IsLv1Enabled` … `IsLv9Enabled` | 对应代理层级可见（代理 `MemberLevel` 2~10） |
| 会员 | `IsMemberEnabled` | 会员可见 |
| 显示次序 | `ShowOrder` | 排序权重 |
| 有效 | `IsUsed` | 停用的公告对所有受众都不出现 |
| 操作 | — | 修改 / 拷贝新建 / 删除（`Privileges.NotifyUpdate` 控制） |

字段与层级对应关系以真实页面勾选语义为准：`IsLv1Enabled` = 一级代理（`MemberLevel=2`），
`IsLv9Enabled` = 九级代理（`MemberLevel=10`）；公司/总控（`MemberLevel` 0/1 或操作员会话）走 `IsOperatorEnabled`；
会员（`MemberLevel=11`）走 `IsMemberEnabled`。

## 二、可见范围规则（本轮实现，`shared/sim.py`）

读取入口只有两个：`/Notice/GetLatestNotices`（列表/跑马灯）与 `/Notice/GetUpdateData`（增量轮询）。
两者都先按 `IsUsed` 过滤，再按**当前登录身份**取对应字段：

| 会话 | 判定来源 | 取用字段 |
|---|---|---|
| 管理端（`end=admin`，公司/操作员） | 会话类型 | `IsOperatorEnabled` |
| 代理端（`end=agent`，`MemberLevel` 2~10） | 会话账号 `MemberLevel` | `IsLv{MemberLevel-1}Enabled` |
| 代理端操作员会话（不在代理树上） | 会话类型 | `IsOperatorEnabled` |
| 会员 PC / H5（`MemberLevel=11`） | 会话类型 | `IsMemberEnabled` |

- 排序：`ShowOrder` 大者靠前，同次序按 `NoticeId` 倒序（本地结构推断，见第四节未验项）。
- 未取到会话层级时沿用本地一级代理 persona（`IsLv1Enabled`），保持既有行为不回退。
- 管理端列表（`/Notice/GetNoticeList`）不过滤受众，按勾选原样展示；维护权限：管理端公司身份可用，
  代理端仍按本地开关 `agent_notice_write_enabled` 与安全码两段式（真实一级代理 `Global.Privileges` 无 `NotifyUpdate`）。

## 三、PC 与 H5 的读取口径

### 会员 PC

| 面 | 请求 | 条数 | 触发 |
|---|---|---|---|
| 登录后协议页公告弹层 | 服务端渲染进页面（本地 `notice_rows(3,'member')`） | 3 | 打开 `Member/GetAgreement` |
| 顶栏跑马灯 | `GET /Notice/GetLatestNotices?DataLimit=1` | 1 | 进入 shell 及每 30 秒轮询 |
| 「更多公告」弹层 | `GET /Notice/GetLatestNotices`，`DataLimit=4` | 4 | 用户点击 |
| 新公告提醒 | `GET /Notice/GetUpdateData`，首查不带 `BeginTime` 只建基线，之后带上次 `DataTime` | 增量 | 与跑马灯同轮询 |

过滤 `IsUsed` + `IsMemberEnabled`；排序同上。真实归档佐证（2026-12-07 会员 PC 抓包）：
`GetLatestNotices?DataLimit=1` 返回 1 条、`CreatedTime` 2022-11-25 02:59:49，正是基线中最新一条会员可见公告；
`GetUpdateData` 首查 `Details=[]`、带 `DataTime`，与上述契约一致。

### 会员 H5

| 面 | 请求 | 条数 | 触发 |
|---|---|---|---|
| 协议页公告弹层 | **不请求接口**，页面内嵌 `latestNotices` 数组 | 3 | 打开 `H5/Member/GetAgreement` |
| 其余 H5 面 | 无 `/Notice/*` 请求 | — | — |

两次独立真实抓包（2026-12-11、2026-12-14）的 H5 协议页都是同 3 条 2022 年公告：
四份归档页面**内嵌公告数组的 SHA-256 相同**（`1f14dba4…`），但**整页 HTML 的 SHA-256 各不相同**
（13251 / 13253 字节，外壳与资源引用有差异）。页面里没有 `/Notice/GetLatestNotices` 或
`/Notice/GetUpdateData` 的请求字面量，只加载公告图片资源。

### 两端差异的原因（可证与不可证分开写）

- **可证**：两端**传递方式不同**——PC 通过 `/Notice/*` 接口取数，H5 协议页把公告列表内嵌在页面里。
- **不可证**：页面内嵌**不等于**构建期静态。现有归档既不能排除「每请求服务端渲染」，
  也不能证明「管理员更新公告后 PC 变、H5 不变」。四份归档内嵌列表相同只说明这些样本内容一致，
  不足以断言会员可见集合自 2022 年以来没变（缺同期的管理端公告设定样本）。
- 因此「H5 与 PC 公告集不一致」的**原因仍未知**。跨时样本（PC 侧较新、H5 侧 2022 年）
  不是同一会员、同一公司、同一时点的配对，既不能证明同时点逻辑冲突，也不能证明两端过滤规则相同。
- 本地实现：两个协议页都由服务端按会员可见注入（`daxin-member/server.py`），所以本地 H5 与 PC 同源同集；
  这只是本地替身行为，不构成对真实 H5 取数方式的结论。若真实 H5 确为静态，本地在公告更新后会比真实站更及时，
  属需产品决策的差异，本轮未改产品资源。

## 四、未验与无法解释项（不得当已覆盖）

1. **会员 PC 观测差异（原因未知）**：牵头 2026-12-16 记录称会员 PC 显示 2025-01-25 等较新公告，而 2026-12-07 真实会员抓包
   同一接口返回 2022-11-25 02:59:49。两者是不同时点/不同条件的样本，**不能据此判定逻辑冲突**，
   也未判定是公司范围差异、管理员后来改了勾选，还是观测时看的是管理端公告。
   需要同一会员、同一时刻的 `GetLatestNotices` 响应与该公司公告设定同采。
2. **真实 H5 列表性质**：静态内嵌还是每请求服务端渲染，现有归档（内嵌数组同哈希、整页哈希不同）无法区分；
   也不能据此断言会员可见集合自 2022 年以来未变。
3. **真实会员端是否严格按 `IsMemberEnabled` 过滤**：只有 1 条同条件样本，且该样本恰为会员可见，不足以证明反向用例。
4. **排序方向**：真实基线 9 条 `ShowOrder` 全为 0，无法从证据判断升序还是降序；本地按「大者靠前、同次序编号倒序」推断并固定行为。
5. **公告的公司作用域**：真实管理端 `Level=0` 有「选择发布公司」与 `CompanyId` 参数，本地未建模多公司公告集；
   本地公告集为单公司。
6. **受限管理员组**：真实按 `Privileges.NotifyUpdate` 控制公告维护；本地操作员权限模型未含该权限项，
   管理端按公司身份直接放行，受限组场景仍由测试夹具（RIZ-1287）在测试层模拟。

## 五、本轮验证证据

- 驱动：`tools/verify_notice_level_visibility_1491.py`（隔离回环 admin/agent/member，临时 state 与端口；
  `DX_BROWSER=chromium|webkit` 选内核，`DX_OUT_DIR` 指定输出目录）。
- 结果：`capture-evidence/local-verification/coordinator/RIZ-1491/result.json`（实现轮 Chromium 13/13、0 页面错误）。
  覆盖管理端逐级勾选展示、编辑弹层回读、保存后排序、一级/二级/九级代理各自只看到自己勾选的那条、
  会员 PC 弹层与接口只返回会员可见、H5 弹层同集。
- 独立复验（tester-3，2026-12-16）曾 BLOCKED：H5 登录停在 `/H5/Member/Login`，根因是**测试夹具**只替换
  `RSAKeyPair(...)` 参数里的内联公钥，漏了 H5 `Secret.js` 的 `const pk` 变量写法；产品逻辑未改。
  报告：`capture-evidence/local-verification/coordinator/RIZ-1491/verify-announcement-visibility-and-h5-pc-sets-on-006da0c.md`。
- 夹具修复后（`frontend-3`，本单）：Chromium 与 WebKit 各 13/13、0 页面错误，
  证据 `capture-evidence/local-verification/frontend-3/RIZ-1491/fix-h5-notice-rsa-fixture-and-contract-evidence/`。
- 单测：`tests/test_agent_notice_visibility_1491.py`（6 例：逐级隔离、会员/公司字段、显示次序与有效、增量轮询、会话层级解析、管理端维护边界）；
  `tests/test_ephemeral_rsa_fixture.py`（8 例：两种公钥写法的替换、旧规则负对照、未知写法 fail-fast、四端登录入口脚本覆盖、夹具重入幂等）。
