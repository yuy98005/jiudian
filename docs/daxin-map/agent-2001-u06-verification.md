# RIZ-1291 / DX-U06：代理 PC 2001 入口与运营菜单

补验使用 group2 的独立快照，在临时本地端口运行。10 项检查通过 8 项；group2 原始数据未变，未访问真实站或共享 Go。

| 项目 | 实测 | 结论 |
|---|---|---|
| 操作员菜单 | 仅有盈亏查看权限的夹具中，`OperatorView`、`OperatorGroupView`、`FollowBetView` 都为 `false`，三个入口仍可见 | 本地菜单未按权限隐藏；本轮不推断 API 权限，也无同权限真实操作员配对 |
| 退出 | 取消不发 POST，受保护页仍可访问；确认后受保护页要求重新登录 | 会话退出通过，但 shell 仍发起前往 `hhg5589.net` 的导航；脚本拦截该请求，验证器将非同源退出记为失败 |
| 公告 | 点击页脚「更多」发出 `DataLimit=4`，响应 4 行与弹层一致 | 复用 `agent-notice-readonly-20261209` 的真实只读证据、前端 `26c64e6` 的无权限写拦截，以及 `agent-notice-business-browser.json` 的旧隔离发布/修改/删除证据；不把旧证据当本轮重新写入 |
| 管理员与组 | 管理员组页出现夹具组，账号查询可复现空态及单条命中 | 本轮实际点击；复用前端 `26c64e6` 的 7 页与权限勾选回读，不重复管理员组写操作 |
| 日志 | 从命中行点「登入纪录」；API 和页面均显示刚才的 `手动退出` | 实际运营回读通过。公告日志在真实一级代理样本为无权限（`agent-system-logs-real-c6-20261209`），不冒充空态 |
| 个人设置、跟投 | 复用前端入口冒烟、`agent-c7-personal-security`、`agent-followbet-browser.json` 与 `agent-followbet-log-browser.json` | 个人设置写入和跟投日志旧验证保留；真实跟投对照位于 `agent-followbet-visual-20261209`，本轮不新增真实写证据 |
| 测速 | 本地 `net-test.html` 返回 200、面板可打开和关闭 | 外部 CDN、百度、HiNet 请求在隔离取证中被阻断；不判外部可用性，也不把它们计为本地资源 404 |

```bash
python3 tools/verify_agent_u06_entry_operations_2001.py
```

明细与截图在 `capture-evidence/local-verification/agent-2001-u06-entry-operations/run-*/`。工单保持 In Progress；前端修复后复测权限菜单和退出跳转。
