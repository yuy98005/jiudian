# RIZ-1290 / DX-U05：代理 PC 2001 验收

## 结论

初验 12/14。后端 `44261d0` 修复后，测试员2在 group2 独立快照连续两轮复跑 **14/14**。玩法停押回读 `0/21 → 21/21 → 0/21`，自动跳水从 `0.03` 保存并回读为 `0.035`。未出现的状态栏按钮仍标为证据不足，不计作按钮验收通过。

| 项目 | 隔离验证 | 真实证据与边界 |
|---|---|---|
| 游戏开收盘 | `FastClose`/`FastOpen` 后 `GetStatus.IsGameFastClosed` 为 `false → true → false`；2002 不变 | 隔离和已有代理真实状态页均未渲染 `#quickopen/#quickclose`，只能确认 API，不判按钮禁用或权限。真实 `GetStatus` 样本含 `MemberCount`、`IsGameFastClosed`；无成功写响应 |
| 玩法开关 | 初验「关闭」只更新 DOM；修复后冠亚和「关闭」「开启」各返回 `Status=1`，`GetPageInit` 回读 `0/21 → 21/21 → 0/21` | 此控件与状态栏开收盘不同；无真实成功写配对 |
| 快速调赔 | 输入后关闭不发 POST；清空显示必填且不发 POST；保存 `+0.005` 后赔率刷新，一级代理调赔记录新增对应七列日志 | 真实调赔记录仅有只读空态；本地不冒充真实变动样本。行内箭头复用 `agent-oddslog-b11`，不重复抓 |
| 盈亏统计 | 三张合成注单：冠军两行的金额/预计盈亏为 `100/-36`、`80/-31`，API 和页面合计均为 `[180,0,20]`；本页 B 盘发出 `handicapId=2` | 真实 `agent-2001-stat-b10-b4` 为 `ProxyList=null`、`Datas=[]`、`SumMoney=[0,0,0]`。没有非空真实金额对拍；只验证盈亏页 B 盘接线，不重复 RIZ-1279 的即时注单盘口和详情 |
| 系统设置权限与读 | 复测二级代理 `dxqa02` 不显示调赔记录/系统设置；一级代理仅显示自动跳水设置，首行 `0.03` 与 API 一致 | 符合已有 RIZ-1283 和 B9 菜单证据；菜单隐藏不等于服务端拒绝。补货仍延后，不写入 |
| 自动跳水保存 | 必填拦截无 POST；首次提交 `Status=8`，取消安全码层无重试也不改值；设码后提交 `OddsReduce=0.035`，修复后返回 `Status=1` 且全新 GET 回读 `0.035` | 仅验证配置保存，不验证它触发自动调赔；无真实成功写响应 |

## sim / Go 边界

本轮使用 group2 的独立快照和临时 loopback 代理端口，明确禁用 Go 写穿，不改 `18283` 或 nginx。主共享环境此前已验证 sim 调赔会写穿 Go，见 `capture-evidence/backend-odds-write-through/result.json`。后端 `30aa963` 另接入 Go 玩法停押校验，本轮没有复验该写穿。赔率同步失败静默降级以及会员显示/成交读源差异沿 RIZ-1304 跟进；本轮不切路由。

## 复跑与证据

```bash
python3 tools/verify_agent_u05_control_profit_settings_2001.py
```

原始证据落在 `capture-evidence/local-verification/agent-2001-u05-control-profit-settings/`：初验 `run-wtpb0eg3`，复验 `run-1du6dr39`、`run-ye2ujv02`，含结果、截图、响应和回读。验证器将副本固定于开盘期，以免自然封盘掩盖玩法恢复，并等待 iframe 路由初始化后再点击。所有写操作仅发生在临时副本。
