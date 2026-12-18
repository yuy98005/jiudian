# RIZ-1581 默认会员网关连码同源回读

分支 `riz-1581-gateway-serial-source`。干净起点 `341291c9087f5bef156438dd33823c0d8e35cc93` 的直接父提交是 Go 产品 `3479d1515661c05c48d9d18d271192a090b9bd03`，仅新增三份证据。PC+sim 集成 `86bdf1f9a260649d1cd10fb007c98e12de0bc93c` 不是祖先，但它与 Go 产品父提交 `757608e788948dd09fa22fef5d36729c90647bac` 的树仅代理首页不同。PC、sim 与前序测试已保留，无需补丁。产品及测试提交 `996ea52fe05c21256fa79136327e7f956a408ecc`。

## 首败和处理

参考 Orca item 219 的报告及回环夹具。修前使用本地 Go 原生会员路由、严格账本、白名单和默认反代。2202 实时页 8 行，首个连码点击返回 Status 2，Go 收到 open，明细请求数为 0。首败即停，见 [red.txt](red.txt)。

列表行附加 SerialSource，PC 在原接口携带 serialSource。签名绑定会话、身份、三键、账本地址、政策、实际来源及 5 分钟期限。分进程随机密钥，重启或跨进程可能要求刷新。点击重新取得当前政策，模式不同、裁决不明、凭据无效或上游拒绝时提示刷新。明确 Go 政策下账本软失败的 sim 列表只读 sim。独立 sim 保留三键查询。混合环境旧页无签名需要刷新。Go 仅接收同一有效会话的会员桥接 cookie 和三键，未改 nginx、Go 接口或库表。

## 私有验证

临时 PostgreSQL 14 集群关闭 TCP，仅用私有 Unix socket。独立库应用 migrations 及 import_catalog.py --sql-only，事务内创建两位合成会员、读源策略和合成开奖。使用 Go 测试 overlay 启动 httptest，注册实际 Gin 投注、会员账本和读源处理器。会员端使用 local_sim_harness 的独立副本、一次性密钥和回环监听。nginx -p 使用仓内 hq888888.conf，重定位 include、监听与上游，未改 location 或 rewrite。Chromium 仅允许当前数字游戏域，映射至回环动态端口，其他请求阻断。

临时适配 tools/verify_riz1581_serial.py 的页面断言。Go 组在 iframe 用 betParams 经默认 DoBet 入账，调用 settleOne 结算。sim 组用隔离 api_do_bet 预置，推进合成时间结算，未把网关下注改给 sim。点击下注状况、账户历史日期、状态、按期和期号，核对父行、总额、逐组号码、赔率、单价、弹窗合计及结后实时清空。每游戏每来源包含 431000 至 436000、同玩法第二单、普通单。连码组数依次为 6、6、10、4、15、21、1，单价 10。

| 来源 | 游戏 | 实时、未结、已结行数 | 各阶段合计 | 弹窗 | 格数 | 刷新提示 |
|---|---|---|---|---|---|---|
| Go | 2202、2203 各 | 8、8、8 | 640 | 21 | 189 | 3 |
| sim | 2202、2203 各 | 9、9、9 | 670 | 21 | 189 | 3 |

[浏览器及路由记录](browser.txt) 中斜线开头的是 Go 中间件实际收到的路径和 HTTP 状态，nginx 汇总按接口与上游去标识。每个 Go 组 37 次网关明细均先到 sim，Go 收到 24 次，含 21 次弹窗、两次同单正查和一次锁定拒绝。锁定时 sim 已放入同会员同三键异组单，仍返回 Status 2。切到 sim 后旧链接被拒，实时和历史均读到 11、12、13 三组，切回 Go 后 sim 链接被拒，Go 仍是六组。每个 sim 组 28 次网关明细，Go 明细为零。四组共 84 个成功弹窗、756 格、12 次破坏行标记后可见刷新提示。四组 GetPackageBets 均保留一笔预置包注，sim 列表保留原入口，Go 列表不混入。未测试包注创建或旧包注弹窗。

[Python](python.txt) 用 PYTHONPATH=tests python3 -B -m unittest -v test_riz1581_serial test_bet_details_go_bridge test_bet_details_pagination test_2202_go_ledger_overlay，34 项通过。并行列表不同来源按交错顺序回放，软失败、超时、过期、裁决失败以单测注入。 [Go 私库](go.txt) 显式设置私库 DAXIN_DATABASE_URL 与 DAXIN_RUN_DB_TESTS=1，执行 go test ./internal/bet -count=1 -run '^TestSerial' -v，3 项顶层通过，含 12 个玩法子例。

## 边界

每组进入目标游戏前均记录一次跨域 iframe doc 访问异常。四组并跑时 2202 Go 曾在实时列表前额外出现一次 null.html 错误，页面核对完成但错误计数断言失败。sim 夹具首轮退出等待超时，改为显式发送退出命令后复跑。另一次 2202 Go 重跑在结算后出现 read-source 和 heartbeat 500，历史期号等待超时，未定位根因。换回首轮私库并放宽等待后复核，详见 [中途记录](attempts.txt)。最终取通过的四组，进入目标游戏后未捕获页面异常。未定位跨域或偶发错误的根因。未手点选号、未验 H5、多进程及真实站点。临时浏览器与 Go 启动适配器未纳入产品。没有共享库、部署、推送、合并或 Linear 写入。
