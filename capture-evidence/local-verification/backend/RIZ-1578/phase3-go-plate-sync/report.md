# RIZ-1578 第三段代理保存与 Go 当前盘

分支 `riz-1578-phase3-go-plate-sync`，已核对干净起点 `38d0b713d5fb4f741c3fb3a7038221e7cad65570`。产品与测试提交 `1abfb72b53842141098e50064e682447630bc0ef`。输入为 Orca 149、151 及其 DBA 脱敏报告、155 的设计清单。以下数据均为隔离合成样本。

|证据|通过|失败|跳过|首败|
|---|---:|---:|---:|---|
|red.txt，改产品前|0|1|0|同一探针先复现两格 HTTP 400，再复现九格 HTTP 200 后 sim C、Go 成交 A，断言 1 != 3|
|python.txt，最终|96|0|0|无|
|go.txt，bet、admin 顶层测试|89|0|5|无|
|mixed.txt，Go 的 TestMemberPlateMixed 内置 Python|2|0|0|无，旧档样本也在 Python 清单，勿累加|

初次搭夹具时上级设为 3 级却无一级线，下注 HTTP 500。修为 2 级后才采集红证。中间 Python 首轮 76 项中旧 HTTP 桩只有 Status，三项测试产生四条失败记录，首败为分支路由测试。桩已按新协议返回九格和确认，另测 HTTP 200 但业务拒绝或回执缺失。原有部分 Python 用例读取夹具文件有 ResourceWarning，清单仅列测试名与最终结果。五个 Go 跳过为两项官方开奖演练、迁移账户树演练、并发下注回执及并发跨期认领，分别需要额外演练环境或专用库。三项新 Go 测试均执行。

## 验证结果

- PostgreSQL 14.25，私有 Unix socket，listen_addresses 为空，迁移台账 21 条，离线导入项目九游戏目录。通过 sim.handle 代理路由 `/Member/UpdateMemberLimitWater` 保存 2002，经 loopback HTTP 到真实 Go 管理处理器。签发隔离会员桥接会话，Go 校验 cookie 和会话文件。测试使用合成开盘期，数据库真实提交，切盘未直接更新账户指针。
- A→C→A 三阶段逐一核对 2001、2002、2103、2202、2300 的代理重开、资讯单列、GetBetData 及 Go 报价。每阶段每游戏两注，一注普通，另一注顶层及注单项请求 B。末次按 ID 核对全部 30 行游戏、盘口、赔率与退水。2002/201201 实测 A 为 1.9827、0.865%，C 为 1.9227、3.333%，回 A 后历史 C 保留。提交的隐藏 D 为 0.777，sim 旧值 0.1，Go 旧值 0，最终两侧均为 0。未提交 21003 旧值 0.2 保留。
- 首次写入丢响应后同键重发。回 A 时模拟 sim 原子替换失败，Go 拒绝下注及旧请求。重试原请求后模拟两次确认回包丢失，再重试确认，日志未重复，最终仅两张回执。TestConfigWriteMemberPlateAtomic 覆盖身份及分支、授权池、非会员、重复玩法和格、末玩法失败、直属限额与第九格上限、指针更新异常回滚、同键冲突与过期版本。TestMemberPlateConcurrent 通过两个独立请求竞争版本 0，一成一拒。
- 缺格无明确写入初始化规则。155 的按父值或满水补齐是待裁定建议，chain_loader.go 的 resolveWaterRate 注明读时推断，不能据此写历史格。样本为会员 915621、2002/21002，sim 只有 A=0.865，Go 仅 D=0，提交 C=3.333 并夹带 D=0.777。B、E–I 两侧都缺，首缺 B，HTTP 400，sim Status 2，未改盘。测试随后另备齐合成旧格才走成功链。无指针旧档授权和自有盘均为 [5,3] 时 sim 取 C，migrate_sim_to_go.update_set_clause 生成 A，迁移脚本未改，导入前需对账。

## 运行边界

迁移 0021 增加账户待确认标记及回执表。运维需先应用迁移、更新 Go，再更新 sim。旧 Go 会忽略新增协议字段。Go 信任管理令牌保护的 sim 传递授权池及历史格，复核目标、代理祖先、矩阵和上级限制。旧接口仍按原整盘契约，不改指针。未确认期间会员 Go 下注与新配置被阻断。首次落盘失败或持续失联后须重试原内容，成功落盘后下次保存可补确认，无后台自动补偿。Go 按版本拒绝旧写，sim 接受可选 PlateVersion，旧页面若不带版本无法识别过期编辑。文件锁只协调此保存入口，不覆盖其他 sim 写路径。

未验真实站、共享库、完整 nginx 与浏览器登录或带会话前缀路由、全仓回归、生产升级和结算重算。未部署、合并、推送、建 PR 或写 Linear。混合测试清理后合成两账户残留为 0，临时服务退出，私有 PG 已关闭且临时目录确认不存在。

## 复跑

在项目根目录运行 Python。Go 仅使用新建的禁 TCP 私有 PG，socket 目录以 /tmp/daxin-riz1578- 开头。先建 daxin 角色，顺序应用 0001–0021，运行 `python3 tools/import_catalog.py --sql-only "$PRIVATE/catalog.sql"` 并仅导入私库。显式设置 PRIVATE_SOCKET_DSN 指向该实例，结束关闭并清理。

```bash
PYTHONPATH="$PWD/tests" python3 -m unittest -v test_{dobet_write_flow,member_settings_write_flow,agent_config_write_through,agent_account_lifecycle,agent_c6_audit_logs,member11_chain,f4_account_status_effects,migrate_sim_to_go,riz1578_mixed.Legacy,agent_settings_structure,f2_finance_chain,member_quickselect_templates,riz1580_quickselect_id_case}
cd daxin-server
GOPROXY=off DAXIN_RUN_DB_TESTS=1 DAXIN_DATABASE_URL="${PRIVATE_SOCKET_DSN:?private PG required}" /usr/local/go/bin/go test -count=1 -json ./internal/bet ./internal/admin
```
