# RIZ-1286 失败① 自动跳水切换诊断

归属：sim/读路径缺陷。页面和探针都已经把 `SubCompanyId=2810526` 发到 `GET /SettingOddsReduce/GetSettingOddsReduce`，管理端 sim 不接这条路径，`daxin-frontend/server.py` 落到静态样例，样例忽略查询参数，响应 `SubCompanyId` 和两行 `Main` 都是公司 `2141`。不是前端把选中值丢掉，也不是驱动把公司响应误判成切换失败。

基线：`integration-work` `e64ef5376e7d2a800b2acc58878386945d66fb73`（RIZ-1579）。分支 `local/backend/RIZ-1286/autodive-switch`。未 push，未合并，未部署，未重启共享服务，未改 nginx，未访问真实站，未写 Linear，未改 `/opt/workspaces/other-project`。个人资讯（矩阵 18）和安全码未改。

## 复现

命令（本工作区，临时 state，只听 `127.0.0.1` 随机端口）：

```text
python3 capture-evidence/local-verification/backend/RIZ-1286/autodive-switch/reproduce.py capture-evidence/local-verification/backend/RIZ-1286/autodive-switch/before.json
```

修复前 `before.json`：

| 请求 | sim 是否接住 | HTTP `SubCompanyId` | `Main` 的 `SubCompanyId` |
|---|---|---|---|
| `/g/SettingOddsReduce/GetSettingOddsReduce?SubCompanyId=2810526&GameId=2001` | 否 | 2141 | 2141, 2141 |
| `/SettingOddsReduce/GetSettingOddsReduce?SubCompanyId=2810526` | 否 | 2141 | 2141, 2141 |
| `SubCompanyId=2141` 与不带该参数 | 否 | 2141 | 2141, 2141 |
| `SubCompanyId=4324837` | 否 | 2141 | 2141, 2141 |
| 兄弟接口 `GetSettingOddsAutoReduce?SubCompanyId=2` | 是 | 2 | 空 |
| 兄弟接口 `GetSettingOddsAutoReduce?SubCompanyId=1` | 是 | 1 | 空 |

`server_file` 与 `sim_file` 都在本工作区，`state_isolated` 为 true。

## 三条路径

1. 探针。`closure-38ff/probe.py` 对 008 请求的就是 `/g/SettingOddsReduce/GetSettingOddsReduce?SubCompanyId=2810526&GameId=2001`。`read.json` 的 008：`selected_request_matches=false`，`returned=2141`，`main_ids=[2141, 2141]`。本次隔离 HTTP 复现了同一结果。
2. 页面。`daxin-frontend/webroot/g/Scripts/Setting/oddsreduce.js` 在 `select[name=SubCompanyId]` 的 change 里请求 `/SettingOddsReduce/GetSettingOddsReduce`，`param` 是 `{ SubCompanyId: this.value }`。旧驱动步骤 `auto-jump-select-second-company-readonly` 的网络记录是 `GET /SettingOddsReduce/GetSettingOddsReduce?SubCompanyId=2810526`，正文文件 `capture-evidence/local-verification/admin-2001-settings/api/008-auto-jump-select-second-company-readonly-SettingOddsReduce_GetSettingOddsReduce__SubCompanyId_2810526.txt` 的 `Data.SubCompanyId` 仍是 2141。页面和探针是同一条读接口，差别只是探针多了 `GameId=2001` 和 `/g` 前缀。
3. sim 与静态回退。修复前 `shared/sim.py` 的 `_handle` 只在管理端且游戏 2001 时接管 `GetSettingOddsAutoReduce` 和 `GetExtraSetting`，`GetSettingOddsReduce` 返回 `None`。`daxin-frontend/server.py` 的 `mock_api` 在 sim 返回空时按路径读 `mock/data/SettingOddsReduce/GetSettingOddsReduce.json`，该文件写死 `SubCompanyId` 2141，两行 `Main` 也是 2141，不看查询参数。

## 真实站归档

没有找到「`GetSettingOddsReduce` 带非公司 `SubCompanyId`」的成功样本，因此不能把「接口本来就回公司 id」当成停止条件。已核对的默认读都是公司对象本身：

- `capture-evidence/admin-full-20261209/system-settings.json`：`GET /SettingOddsReduce/GetSettingOddsReduce?link=oddsreduce`，字段写的是 `SubCompanyId=2141`，目录里包含 `bb33bb=2810526`。这是未切换的公司读。
- `capture-evidence/real-site-survey-20261216/round2-admin-system-settings-notes.md` 第 49–51 行：同一 `?link=oddsreduce`，下拉默认公司后台 `MemberId` 2141，本轮未点新增、删除、复制、修改，没有切换请求。
- `capture-evidence/real-site-admin-full-20261218/08c-autodrop.json`：只有页面文字摘要，没有接口正文，也没有 `SubCompanyId`。
- `capture-evidence/admin-browse-20261210/findings.md` 第 81 行：说明可以选择公司或一级代理，给出的数值是公司样例（2011 为 25555/0.03），没有非公司查询串。
- `capture-evidence/local-verification/coordinator/RIZ-1290`：没有 `GetSettingOddsReduce`。`u05-rerun-pass/result.json` 里的 `SubCompanyId: 0` 是调赔日志，不是这条设置读。
- `capture-evidence/local-verification/coordinator/RIZ-1511`：没有 `GetSettingOddsReduce`。方式投归档是会员下注，不是管理端自动跳水。

## 兄弟接口

`shared/sim.py` 的 `_admin_2001_auto_reduce_fixture`：目录里有该 id 就返回该 id，否则退回默认公司；`Main` 和 `Details` 为空，不复制另一份已保存数值。隔离复现里请求 `2` 得到 `2`，请求 `1` 得到 `1`。

自动跳水只有公司 `2141` 这份静态存档。目录中的 `2810526`、`4324837` 没有各自的存档。修复按同一语义：选中目录内对象时返回该 id，并给出空的 `Main`/`Details`，不把公司的 25555/0.03 抄过去；目录外 id 退回公司存档。没有新增字段。

## 修复后

同一复现命令写出 `after.json`。sim 接住上述自动跳水请求。`2810526` 的响应 `SubCompanyId` 是 2810526，`Main` 为空；`2141` 和不带参数仍是 2141，两行 `Main` 仍是 2141；`4324837` 切过去是 4324837，单测再切回 2141 后公司存档（含 `HoldMoney` 25555）还在，再请求 4324837 仍是 4324837。自降 `1`/`2` 不变。代理端、会员端和其他游戏的这条 GET 仍返回 `None`，继续走原静态回退。

测试：

- 改产品前，新用例 `test_odds_reduce_switch_uses_requested_subcompany` 失败：`None !=` 公司存档。同文件的范围回退用例通过。计数：通过 1，失败 1，跳过 0。
- 改产品后：`python3 -m unittest discover -s tests -p 'test_riz1286_admin*.py' -v`，日志 `unit-after.txt`。通过 9，失败 0，跳过 0。其中个人资讯身份 4 项通过，自动跳水切换与范围回退通过，自降和杂项原用例通过。
- 安全码代码未改，未单独重跑安全码套件。

残留：`daxin-frontend/webroot/g/Scripts/app.js` 的 `G.format.oddsreduce` 会把 `Main.length` 设为 2。没有存档的对象现在返回空 `Main`，页面格式化如果按两行去读，表格不会得到公司金额，也可能没有可渲染的行。这次没有补零行，避免把空配置伪装成真实明细。矩阵 18 个人资讯和其他未验项未处理。
