# RIZ-1547 分类账投注项下钻

分支 `riz-1547-ledger-item-drilldown`，独立干净起点。仅本地合成回放。

|版本|commit|tree|
|---|---|---|
|基线|d2bb6bbeeaf89223cdc084a3530ff6a7822017cd|593750b42611930f6550b34ab724abbdaed16980|
|产品与测试|867761cda083d3482e63e0fea649d2c39bc102a1|f52d79c7a64a477a51eda71dca88d89d08102649|

事项 252 的 SHA256SUMS 全部 16 项通过。先用原 run.sh 从基线导出并插桩，三次点击均保留分类及投注项。first-difference.txt 按 SQL 书写顺序累积计数，连接 5 行，首个会员条件将代理 4330041 当作投注会员后归零。原逐注也没有分类和投注项条件。实际会员 4330043 的已结正控返回 1552002、1552001，未结返回 1552003。

再用相同 fixture_sql、禁网 Chromium 最小 DOM 和固定身份 Go httptest，分别从两提交导出，去掉插桩。沿用 e1624 的 extract.py 和 probe.go，run.py 在原三次点击外补入下表末两项和 L3 查 201301 空集。可按 http.jsonl 的 viewer 和 get 逐对输入探针。每次新建禁 TCP PostgreSQL 14 私有集群，迁移后导入五行，探针只读。fixture.log 记录 SQL 摘要。两次各 29 个请求，逐一比较解析后的完整响应，只有下表五项变化，均 HTTP 200，RecordCount 0 → 1。http.jsonl 仅保留关键字段，排除 BetId 0 合计行。另线指定会员仍为 L3 403、L2 200。

|查看者|游戏|分类|投注项|状态|修前 BetId|修后 BetId|
|---|---|---|---|---|---|---|
|4330041|2001|2011|201101|已结|空|1552001|
|4330041|2001|2012|201201|已结|空|1552002|
|4330041|2001|2011|201101|未结|空|1552003|
|4327465|2001|2013|201301|已结|空|1552004|
|4330041|2300|13001|1300101|已结|空|1552005|

仅非会员目标、reportType=1、childtype=12、单一有效 gameIds、正分类与投注项进入该路径。复用分类账归属、查看者、历史回退、分支和映射分类，再按投注项限制，沿用逐注的查看者结果、排序、计数、分页和合计。指定会员仍走原路径。

## Go 回归

Go 1.27.5。独立私有 socket 库 riz1547，按序迁移，显式 DAXIN_DATABASE_URL。初次仅迁移时 4 个既有顶层测试缺游戏及映射。用 tools/import_catalog.py --sql-only 生成并向该私库导入仓库目录后重跑。tests.json 按顶层及新增子例分别统计。

- 基线导出加最终测试文件，DAXIN_RUN_DB_TESTS=1 go test ./internal/report -run '^TestLedgerItemDetail$' -count=1，35 子例中 15 失败、20 通过。
- 产品 DAXIN_RUN_DB_TESTS=1 go test ./internal/report -count=1，22 顶层全部通过，含新增 35/35 子例。Go 测试用独立树模拟五笔，另加同分类不同项、跨页、历史注和映射冲突，原样五笔以 HTTP 回放为准。
- go test ./... -count=1 常规模式顶层 99 通过、96 跳过、0 失败。go build ./cmd/server 输出至临时目录成功。未跑其他包的 PG 全套、完整站点登录、浏览器整页及跨页返回、真实站或部署。清理见 cleanup.log。
