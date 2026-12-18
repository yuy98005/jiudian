# RIZ-1581 Go 会员连码回读

冻结起点 `757608e788948dd09fa22fef5d36729c90647bac`，产品与测试 `3479d1515661c05c48d9d18d271192a090b9bd03`。沿用冻结版 PC 的 lianma-detail.js、两份列表模板和 sim 的 Go 账本适配。参考会员 PC 字段追踪、前端交接及[冻结版私库记录](../riz1581-readback/go-pg.txt)。原记录中 12 个样本实时标签为空，历史缺 BetNo、IsSerial。

## 读取合约

- 内部 open 保留单价 BetMoney 和整单 TotalMoney，冻结版 sim 用 TotalMoney 装饰实时行。历史 detail 的 BetMoney、小计、总计均为整单口径。六个玩法按游戏、BetNo 映射。PackageCount 仍为包注字段，不按连码组数赋值。
- 登录会员 GET /App/GetBetChildList 传 betId、gameId、periodNo。使用 Go access token 或已签名且活动的 member 桥接会话。查询绑定会员、游戏、期号和主键，校验会员层级、停用和锁定，桥接账号名存在时也要匹配。无登录返回 401，非本单、错误作用域、失败或已注销、不可用快照统一返回 Status 2。
- Go 的 combination_items 保存成交组合字符串，无独立原始池和逐组结算记录。ChildItem 取已存组合的数字并集，升序、无前导零。ChildDatas 按存储顺序使用成交单价和赔率。校验组合大小、范围、唯一性、组合数、UnitCount 和精确本金。旧单无法核对时 IsSerial=0，仍展示已存整单金额与结算结果。没有重算派彩、回填旧表或推断逐组输赢。

## 私有环境与复核

全新 PostgreSQL 14 集群，禁 TCP，仅临时私有 Unix socket，专库 riz1581，迁移 0001–0021 及 import_catalog.py --sql-only 目录数据（9 游戏、1332 赔率、1441 映射）。仅合成账号与开奖。Go 1.27.5，daxin-server 目录下显式指定 DAXIN_DATABASE_URL 指向私库，DAXIN_RUN_DB_TESTS=1 执行 `go test ./internal/bet -count=1 -v`。去掉 DB 测试开关后执行 `go test ./... -count=1`。

[Go 测试摘录](go.txt) 涵盖 12 组 Place → open、未结 detail、会员明细 → settleOne → 已结 detail、会员明细，核对成交赔率、退水、派彩和净额。将 12 行与冻结版 go-pg.txt 逐行比对，整单金额、赔率、退水率、派彩、退水和净额均未变化。另测同一期同玩法两张单、同会员原生 history、其他会员、未登录、重复参数、错期错游戏、停用锁定、代理层级、桥接身份不一致、失败退款、普通单及旧快照。私库 bet 包顶层 84 通过、6 跳过，跳过项列于摘录。其余包只跑默认测试。

[Chromium 实测](pc.txt) 使用 tools/verify_riz1581_serial.py 的临时外部适配器。每游戏单独启动回环私有 sim、Go httptest 服务与本地反向代理。sim 仅提供登录、页面、赔率与列表适配，临时 bets 为空，严格账本桥接到 Go。代理去掉 PC 会话路径前缀后将 DoBet 与 GetBetChildList 转交 Go 注册的 Gin 路由，其余请求交给 sim。浏览器只访问此代理，未模拟响应。首轮代理默认添加 X-Forwarded-For，合成短密码未进入会员页，改为直连回环语义后通过。使用一次性桥接配置和隔离 state，真实登录两位合成会员，Go 与 sim 的会员 ID 不同，通过账号映射。

从游戏 iframe 取赔率，表单 betParams 送 Go，合成期号和开奖 03、01、02、04、05、06、07、08。按 Go 成交字符串核对组合。每游戏 7 张连码（含同会员同玩法同一期第 2 单）共 63 组 × 10，另有 1 张普通单 10，合计 640。点击下注状况、账户历史日期、状态、按期查看、期号、明细弹窗。实时、未结历史、已结历史共 42 个弹窗、378 格，逐格核对玩法名、号码、赔率、单价及弹窗汇总。另一登录会员在结算前后均被拒绝，结算后实时清空。页面异常 0。

未手点选号及下注确认，未测包注生成或弹窗。冻结版预置包注与纯 sim 验收见[前序记录](../riz1581-readback/report.md)，不计入 Go 结果。临时代理和浏览器适配器未提交。仓库 nginx 默认仍将该明细路径交给 sim，实际切换还需按 Go 账本适用范围分流并处理前缀。未动 sim、前端、nginx 或共享库，未连接真实站、部署、推送、合并或开 PR。
