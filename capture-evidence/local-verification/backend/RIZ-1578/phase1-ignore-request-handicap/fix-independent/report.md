# RIZ-1578 第一段返修：独立复验两项

继续在 `local/backend/RIZ-1578/phase1-ignore-request-handicap` 上修，没有换基线。上一证据头 `45d8c835e9c033b0e63ae9d7213ad0361830bde9` 的父提交仍是产品 `ebbe1783f942123a2bb6195d272e324d6d83d3fe`，再往前是 `d83025b6e53819482b15467b6d3d23db63bd6508`。这次的产品提交是 `4dd4d8633b41eb34bbe3048614e216425f2ee980`。没有 push，没有合并，没有访问真实站，没有写 Linear。没有跑完整浏览器。

复验来源只读：`/root/orca/workspaces/other-project/riz-1578-independent-45d8c83/capture-evidence/local-verification/coordinator/RIZ-1578/verify-phase1-45d8c83/report.md`。

## 首败复现

1. Go HTTP DoBet。账户盘 3、缺省、0、10，注单项 `HandicapId` 为 `2.5` 或 `"abc"`，共 8 例，都在 Place 前返回 Status 0「投注参数错误」。解码错误是 `handicapId 必须是整数`。同一轮里 `BetNo` 为 `"abc"`、`BetMoney` 为 `"abc"` 的对照仍然是「投注参数错误」。原文在 `before-decode.txt`、`before-dobet.txt`。

2. 启用 Go 报价覆盖时，sim 当前盘 2 的 2002/201201 下发盘 2、`[2]`、B，赔率却是匿名盘 1 的 1.9827，期望 1.9399。请求 URL 已是 `/api/bet/quotes?game_id=2002&handicap_id=2`，响应盘号是 1，覆盖层仍把赔率写进当前盘。原文在 `before-sim.txt`。

## 修复

Go 的 `PlaceItem` 解码不再读取 `HandicapId` / `handicapId`。整数、小数、字符串和对象都丢掉，注单项盘号保持 0，成交仍用 `accounts.handicap_id`。`betNo`、金额仍走原来的整数和 decimal 校验。

Go 源码没有独立 GetBetData 路由。覆盖层仍请求现有 `/api/bet/quotes`，盘号用 `api_bet_data` 已经按会员算好的当前盘。响应当 `HandicapId` 与这个当前盘不一致时，保留 sim 赔率，也不把这份响应写入该会员、该盘的缓存。缓存键是报价地址、游戏、时间、当前盘和账户。未登录的 Go 报价固定是盘 1，因此不能再套到会员当前盘 2。传输失败在 `DAXIN_GO_QUOTE_STRICT=1` 时仍抛错；盘号不一致不是传输失败。

## 测试

| 命令 | 通过 | 失败 | 跳过 |
|---|---:|---:|---:|
| `python3 tests/test_dobet_write_flow.py -v` | 14 | 0 | 0 |
| `python3 tests/test_member_settings_write_flow.py -v` | 10 | 0 | 0 |
| `python3 tests/test_2202_go_quote_overlay.py -v` | 6 | 0 | 0 |
| `DAXIN_RUN_DB_TESTS=1 go test ./internal/bet/ -count=1` | 80 | 0 | 4 |

dobet 比上一轮多 1 个覆盖合同。Go 比上一轮多 `TestPlaceItemUnmarshalIgnoresIllegalHandicap` 和 `TestDoBetIgnoresIllegalItemHandicap`，后者含 8 个账户盘与非法盘号子测试。4 个跳过仍是 `TestOfficialDrawDrill`、`TestOfficialDrawDrillColdBacklog`、`TestConcurrentConfirmationReceipt`、`TestWayBetPGConcurrentClaimAndRollback`。原文在 `after-*.txt`。没有跑 `tools/run_full_regression.py`。

## 没有提前做的事

没有改个人资讯多盘列，没有改 `api_personal_info`，没有改代理退水回填、结算公式、Gap 或退水格。`shared/sim.py` 这次只动报价覆盖。
