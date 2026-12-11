# RIZ-1287 管理端运营外壳补证

离线复核 2026-12-11 的真实管理端 H1 归档，与此前 group1 的 27 步点击证据配对。本轮没有登录真实站、没有重新运行仿真，也没有修改业务数据。

| 模块 | 新归档：真实管理端 | 已有 group1 点击证据 | 判断 |
| --- | --- | --- | --- |
| 公告设定 | `GET /Notice/GetNoticeList` HTTP 200，业务 `Status=1`，第一页共 9 条 | 同入口 `Status=2`，提示无操作权限 | 真实有数据与本地权限拒绝不是同一状态，归 RIZ-1299 接口/身份样本 |
| 系统日志 | `GET /SystemLog/GetNoticeLogs` HTTP 200，业务 `Status=1`，`RecordCount=0` | 同入口 `Status=2`，提示无操作权限 | 真实成功空态不能用本地拒绝替代，归 RIZ-1299 |
| 跟投 | `GET /FollowBet/GetFollowBetList` HTTP 200，业务 `Status=1`，`Details=[]` | 打开、手动刷新均为 `Status=1`、`Details=[]` | 列表空态可配对；本地刷新已取证，真实归档未做刷新或详情 |

归档 `capture-evidence/admin-visual-real-h1-20261211/`：`result.json` 的 `notice`、`log-system`、`followbet-list` 三个场景；`shots/` 下同名截图均为 1500×950；`index.jsonl` 中三个 GET 对应的响应体校验过 SHA-256。归档仅证明一次菜单点击和后续各路由渲染，不证明三条导航分别从菜单逐项点击；已记录的 XHR/fetch POST 仅为登出。原归档包含会话相关 URL，不在报告中复制。

本地证据：`capture-evidence/local-verification/admin-2001-operations/result.json` 及同目录 `api/`。RIZ-1287 仍缺真实一级代理关键词与第二页样本、管理员停用/关键词/登入纪录及返回样本，也仍缺可验证受限角色的本地 fixture。

这批归档不含 2001 游戏 iframe 的开奖与日历截图，也没有即时注单开收盘状态、游戏盈亏/操盘筛选交互证据，不用于关闭 RIZ-1278、RIZ-1288 或 RIZ-1307。
