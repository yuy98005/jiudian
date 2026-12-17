# RIZ-1480 缺快照金额占位

产品提交 `966a04bee2eb424a2543adfd37023bb86614dc87`。分支 `local/backend/RIZ-1480/missing-snapshot-amount-placeholder`，基线 `ba08b2821e5c1a2d6d1d85616b3072a8b0a9d6eb`。未 push，未合并，未改 `origin/integration-work`。

## 修复要点

缺快照注单的分账结果和退水不再画成 0。代理端和管理端同一套模板用现有 `MissingShareSnapshotCount` 判断，Go 报表数值类型和约 394、720、745、938、985、1008、1341–1359、1416–1424 行的标记计数语义没有改。API 里缺快照的 `YourResultResultMoney` / `YourResultWaterMoney` 仍是数字 0，页面另显示占位。

占位沿用本次新增的「—」。父层空节点继续走原来的 `format_parent_item`：`Id` 为 0 时显示「-」，不把占位节点的赔率或占成 0 画出来。

- 明细：单注 `MissingShareSnapshotCount > 0` 时，「您的结果」两行都是「—」。真实零值注单仍是 0/0，正常注单仍是金额。下注金额和会员金额照旧。
- 汇总：`MissingShareSnapshotCount == BetCount` 且计数大于 0 时，分账金额列（占成、盈亏、佣金差、上缴、赔率差等）整格为「—」。会员奖金、会员退水、会员盈亏和下注金额不改。
- 混合行：已知分账金额照 API 数字显示，缺的部分没有单独画成 0；行上原有「缺分账快照：N」表示不完整。小计、总计同样：整组都缺才用「—」，混有正常注单则显示已知合计并保留标记。
- `member-summary.html` 只有会员金额，没有分账列，未改文案。`report.js` 不负责这些单元格，未改。

## 测试

```text
unshare --net sh -c 'ip link set lo up && python3 tools/verify_agent_report_missing_snapshot_amount_1480.py'
```

隔离私有 PostgreSQL、Go 报表和一次性代理仿真。夹具是 `daxin-server/cmd/audit1480fixture`（正常注 920001、零值注 920002、缺快照注 920003，另加整线只有缺快照的 920005）。

最近一次：`passed=37 failed=0 skipped=0`。结果文件 `capture-evidence/local-verification/coordinator/RIZ-1480/missing-snapshot-amount/run-v3ddh7bu/result.json`。断言覆盖：缺快照行占位、零值行 0、正常行 20/-0.77、混合小计/总计为已知金额加缺快照标记、纯缺失小计/总计为「—」而不是 0。父层九格为「-」。

仿真登录使用与 webroot 公钥匹配的本机开发 RSA 私钥。该文件在 `.gitignore`，未提交。

## 两端同码

```text
diff -q daxin-agent/webroot/Htmls/Report/list.html daxin-frontend/webroot/Htmls/Report/list.html
diff -q daxin-agent/webroot/Htmls/Report/detail.html daxin-frontend/webroot/Htmls/Report/detail.html
diff -q daxin-agent/webroot/Htmls/Report/member-summary.html daxin-frontend/webroot/Htmls/Report/member-summary.html
diff -q daxin-agent/webroot/Scripts/Report/report.js daxin-frontend/webroot/Scripts/Report/report.js
```

四条都是退出码 0，没有差异输出。`list.html` 和 `detail.html` 两端一起改过。`member-summary.html` 与 `report.js` 未改，仍同码。

## 证据 sha256

| 文件 | sha256 |
|---|---|
| `run-v3ddh7bu/result.json` | `05d287910a960f0a16ac518fab594e5d8db2a031a4326271dc43f5967ef35604` |
| `run-v3ddh7bu/summary-root.png` | `2d31fd16257ffb61b4f942a7d60a3511a4e53199c9cac2cd9201e51b217a9806` |
| `run-v3ddh7bu/summary-pure.png` | `cd66889bacd43ec723fc4fb8a382be4db000288c81f32f84c93f2baf309282ca` |
| `run-v3ddh7bu/detail-pure.png` | `b351ad992a569f21dc3872d8dbe1e6aba6cc1e74d87abdca2765d12a42be28d8` |
| `run-v3ddh7bu/detail-mixed.png` | `8a84227f4a07130a0a70e29d49f3e5b6bb7bdf534e54a402713bcc807047f31b` |

路径相对 `capture-evidence/local-verification/coordinator/RIZ-1480/missing-snapshot-amount/`。
