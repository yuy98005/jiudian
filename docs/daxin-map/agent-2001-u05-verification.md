# RIZ-1290 / DX-U05：代理 PC 2001 验收

## 结论

本轮 14 项检查通过 12 项。两处写接口返回 `Status=1`，但重新读取未反映操作。RIZ-1290 不应标为验收通过。

| 项目 | 隔离验证 | 真实证据与边界 |
|---|---|---|
| 游戏开收盘 | `FastClose`/`FastOpen` 后 `GetStatus.IsGameFastClosed` 为 `false → true → false`；2002 不变 | 隔离和已有代理真实状态页均未渲染 `#quickopen/#quickclose`，只能确认 API，不判按钮禁用或权限。真实 `GetStatus` 样本含 `MemberCount`、`IsGameFastClosed`；无成功写响应 |
| 玩法开关 | 即时注单的冠亚和「关闭」提交 `isPaused=1`、`marketTypeIds=["2001","2002","2003"]`。21 行加上 `status-stop`，但 `GetPageInit` 回读仍是 0/21 停押；「开启」也返回 `Status=1` | 此控件与状态栏开收盘不同。sim 未实现 `/Monitor/UpdateStatus`，会走通用成功 fallback；不判为已持久化，也无真实成功写配对 |
| 快速调赔 | 输入后关闭不发 POST；清空显示必填且不发 POST；保存 `+0.005` 后赔率刷新，一级代理调赔记录新增对应七列日志 | 真实调赔记录仅有只读空态；本地不冒充真实变动样本。行内箭头复用 `agent-oddslog-b11`，不重复抓 |
| 盈亏统计 | 三张合成注单：冠军两行的金额/预计盈亏为 `100/-36`、`80/-31`，API 和页面合计均为 `[180,0,20]`；本页 B 盘发出 `handicapId=2` | 真实 `agent-2001-stat-b10-b4` 为 `ProxyList=null`、`Datas=[]`、`SumMoney=[0,0,0]`。没有非空真实金额对拍；只验证盈亏页 B 盘接线，不重复 RIZ-1279 的即时注单盘口和详情 |
| 系统设置权限与读 | 复测二级代理 `dxqa02` 不显示调赔记录/系统设置；一级代理仅显示自动跳水设置，首行 `0.03` 与 API 一致 | 符合已有 RIZ-1283 和 B9 菜单证据；菜单隐藏不等于服务端拒绝。补货仍延后，不写入 |
| 自动跳水保存 | 必填拦截无 POST；首次提交 `Status=8`，取消安全码层无重试也不改值；设码成功后带安全码提交 `OddsReduce=0.035`，返回 `Status=1`，回读仍为 `0.03` | 设置写缺少 sim 业务 handler，落通用成功 fallback；安全码通过不等于写后回读通过。无真实成功写响应 |

## sim / Go 边界

本轮使用 group2 的独立快照和临时 loopback 代理端口，明确禁用 Go 写穿，不改 `18283` 或 nginx。主共享环境此前已验证 sim 调赔会写穿 Go，见 `capture-evidence/backend-odds-write-through/result.json`。剩余风险是同步失败会静默降级，以及会员展示赔率仍读 sim、下注走 Go；见 `docs/design/routing-map.md` 和 RIZ-1304。本轮不对共享环境重做写入，也不切路由。

## 复跑与证据

```bash
python3 tools/verify_agent_u05_control_profit_settings_2001.py
```

原始证据落在 `capture-evidence/local-verification/agent-2001-u05-control-profit-settings/run-*/`，包含 `result.json`、截图、提交响应与回读。只要回读缺口未修复，验证器就返回非零。保存的证据不包含登录凭据或安全码。
