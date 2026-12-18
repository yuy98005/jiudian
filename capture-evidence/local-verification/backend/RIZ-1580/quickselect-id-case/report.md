# RIZ-1580 B2 快选 QuickSelectId 大小写

归属：sim 查询键解析。页面和真实请求已经发出 `QuickSelectId`。`shared/sim.py` 的 `api_quickselect` 原先只读 `quickSelectId` 或 `quickSelectId[]`，缺值转整数失败就返回空 `BetNoOddsData`，并且发生在 `period_info` 盘态处理之前。请求进 sim 之前没有被改成别的键。不是前端丢字段，也不是驱动误判，也不是响应契约要改名。

基线：`git fetch origin integration-work` 之后 `HEAD` 与 `origin/integration-work` 都是 `1532658580ab03a278f014cb0331269b5cd056d3`。分支 `local/backend/RIZ-1580/quickselect-id-case`。产品提交 `86dab082600a4ba3f56cd3b917c70a4d128fcc77`，父提交就是这个基线。没有 push，没有合并，没有开 PR，没有部署，没有重启共享服务，没有改 nginx，没有访问真实站，没有写 Linear，没有改 `/opt/workspaces/other-project`。

## 对照过的样本

只读，没有改这些文件。

| 样本 | 请求键逐字 | 响应 |
|---|---|---|
| `/opt/workspaces/other-project/capture-evidence/local-verification/coordinator/RIZ-1580/closure-audit-20261218.md` | 审计 B2：`GetQuickSelectBetOddsData?QuickSelectId=1` | 本地 `Status` 1、`Data.BetNoOddsData` 空；同进程小写字段返回 3 项 |
| `.../closure-audit-20261218/current/events.jsonl` 第 20、29 行 | `query` 键是 `QuickSelectId`，值是 `["1"]` | 第 21、30 行 `{"Status": 1, "Data": {"BetNoOddsData": []}}` |
| 同文件第 23 行 | 小写对照，未注入页面 | `BetNoOddsData` 三项，键是 `MarketTypeId`、`BetNo`、`Odds`、`IsPaused`；`IsPaused` 为 0 |
| `.../h5-local-only-verification-960f8f9/first/events.jsonl` 第 19、28 行 | 键同样是 `QuickSelectId`，值 `["1"]` | 第 20、29 行空数组 |
| `.../h5-local-only-verification-960f8f9/repeat/events.jsonl` 第 20、30 行 | 键同样是 `QuickSelectId`，值 `["1"]` | 第 21、31 行空数组；第 23 行小写对照三项，键与上表相同 |
| `.../index.jsonl` 第 385 行 | 真实 URL 查询串是 `QuickSelectId=1` | HTTP 200，响应体未保存；真实行数依据页面 3 行 |

当前未封盘样本（`current/events.jsonl` 第 22 行页面仍是封盘倒计时，不是「已封盘」）里，小写对照三项是：

```text
MarketTypeId 2002, BetNo 200202, Odds 1.7817, IsPaused 0
MarketTypeId 2012, BetNo 201202, Odds 1.9827, IsPaused 0
MarketTypeId 2022, BetNo 202202, Odds 1.9827, IsPaused 0
```

外层保持 `Status` 1，`Data.BetNoOddsData` 为数组。没有新增键，没有改名。

## 代码核对

H5 四个布局包都按这个键发请求，例如 `daxin-member/webroot/_h5_assets/type1/Scripts/bundle.js`：

```text
url:"/Member/GetQuickSelectBetOddsData",data:{QuickSelectId:t.QuickSelectId}
```

`daxin-member/server.py` 用 `urllib.parse.parse_qs` 得到查询字典，`mock_api` 里 `sim_query = dict(query)` 后原样交给 `sim.handle`。`parse_qs` 保留键的大小写，所以 `QuickSelectId=1` 进 sim 时是 `{"QuickSelectId": ["1"]}`。这和 events.jsonl 记录的 `query` 一致。路由 `/Member/GetQuickSelectBetOddsData` 只是转发到 `api_quickselect(query, gid)`，没有改键。

PC `daxin-member/webroot/g/Scripts/Bet/bet.js` 仍发 `quickSelectId`。这个小写键保留。

## 修复

`api_quickselect` 按顺序读取 `quickSelectId`、`quickSelectId[]`、`QuickSelectId`、`QuickSelectId[]`。列表值仍取第一项，再 `strip` 后转整数。缺值、空串、非整数仍返回 `{'Status': 1, 'Data': {'BetNoOddsData': []}}`，不挑任意一项。盘态、赔率和 `IsPaused` 计算没有改。

## 测试

修复前：

```text
python3 tests/test_riz1580_quickselect_id_case.py -v
```

通过 1，失败 1，跳过 0。失败点是只带 `QuickSelectId=1` 得到空 `BetNoOddsData`，而只带 `quickSelectId=1` 在未封盘桩下得到上面三项且 `IsPaused` 为 0。不带 id、空值和非法 id 当时已经是空数组。原文在 `unit-before.txt`。

修复后：

```text
python3 tests/test_riz1580_quickselect_id_case.py -v
python3 tests/test_member_2001_playtypes.py -v
python3 tests/test_member_quickselect_templates.py -v
python3 tests/test_member_2001_browser_verifier.py -v
```

| 命令 | 通过 | 失败 | 跳过 |
|---|---:|---:|---:|
| `tests/test_riz1580_quickselect_id_case.py` | 2 | 0 | 0 |
| `tests/test_member_2001_playtypes.py` | 5 | 0 | 0 |
| `tests/test_member_quickselect_templates.py` | 4 | 0 | 0 |
| `tests/test_member_2001_browser_verifier.py` | 5 | 0 | 0 |
| 合计 | 16 | 0 | 0 |

原文在 `unit-after.txt`。未封盘路径由测试把 `period_info.is_closed` 钉为 false，并把 state 设为 `open` true、`paused` false、`fast_closed` 空。只带 `QuickSelectId=1`（字符串和 `parse_qs` 列表两种）与只带 `quickSelectId=1` 的结果一致，且 `IsPaused` 为 0。不带任何 id 仍是空数组。没有跑 `tools/run_full_regression.py`。

## 没做的事

- 没有改前端渲染，没有改 H5 bundle。
- 没有改 B5、C3、D3，没有改长龙、未结、报表。
- 没有改响应外层，没有给行增加键。
- 没有 push、合并、PR、部署、重启、nginx、真实站、Linear，也没有改主工作区。
