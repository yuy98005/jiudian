# RIZ-1578 第二段后端验收

分支 `riz-1578-phase2-single-handicap`，干净起点 `4f707441df4f6f264ea5721d0123e91ee5f116ec`，产品与测试 `87adb10843c08bbd7b86ba670646584a9257dec5`。仅使用当前工作树、隔离 sim 夹具及新建的 PostgreSQL 14 Unix socket 私有实例。未使用共享库或真实站。

| 证据 | 通过 | 失败 | 跳过 | 首败 |
|---|---:|---:|---:|---|
| red.txt，改产品前 | 0 | 3 | 0 | test_agent_plate_round_trip，代理重开勾选九盘，期望仅 A |
| python.txt，最终 | 87 | 0 | 0 | 无 |
| go.txt，最终按顶层测试计 | 86 | 0 | 5 | 无 |

红证按方法计，包含 8 个参数化子失败，共 10 条失败记录。中间首轮 Go 新测试误用 bet_id，修为 bets.id。Python 首轮 79 项中整单比较一项失败，跨游戏读取可触发模拟结算，现于保存后立即比整单，跨游戏读后再比三项快照。Python 清单仅保留方法和结果，原测试存在未关闭文件和本机桩套接字的 ResourceWarning，进程均已退出。Go 跳过迁移演练、两项开奖演练、并发回执和并发跨期测试，各自需要额外专用夹具或开关。

## 覆盖

- 合成会员在 2002 经代理保存 A→C→A。2001、2002、2103、2202、2300 逐个检查代理单选、会员资讯单列及首格、GetBetData 单盘及样本 gap。对 2002 的 201201，A 为 1.9827、退水 0.865%，C 为 1.9227、退水 3.333%。请求 B 成交 C，回 A 后原值恢复，C 注快照保持，B 和 D–I 旧值均保留。非会员多选另测。
- 旧档若无账户指针，按游戏号排序取首个有效配置中的最小授权盘，未配置默认 A。新保存以 sim 账户 HandicapId 为准。新注在未单设退水时按目录对应格满水回退。
- Go 的 TestRequestHandicapDoesNotOverrideAccountPlate 在回滚事务内直接切同一账户 A→C→A，核对三注赔率和退水，比较九格 account_water 与 odds_matrix 的退水、gap、满水。Go 产品未改，sim 保存同步 Go 账户指针与整盘补齐属于第三段。未验证混合路由端到端、浏览器、真实站、部署或全仓回归。未改结算、监控、调赔及目录。
- 私有 PG 已关闭并清除数据目录。未启动常驻服务。未推送、合并、写 Linear 或建 PR。

## 复跑

```bash
PYTHONPATH="$PWD/tests" python3 -m unittest -v test_{dobet_write_flow,member_settings_write_flow,agent_config_write_through,agent_account_lifecycle,member11_chain,f4_account_status_effects,agent_c6_audit_logs,agent_settings_structure,f2_finance_chain,member_quickselect_templates,riz1580_quickselect_id_case}
# 仅在全新私有 PG 实例创建 daxin 角色、顺序应用 0001–0020，导入 tools/import_catalog.py --sql-only 的 SQL。
# DAXIN_DATABASE_URL 必须显式指向该私有 socket。
cd daxin-server
DAXIN_DATABASE_URL="${DAXIN_DATABASE_URL:?private PG required}" DAXIN_RUN_DB_TESTS=1 /usr/local/go/bin/go test -count=1 -json ./internal/bet ./internal/admin
```
