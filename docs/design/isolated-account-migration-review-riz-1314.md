# RIZ-1314 合成账户迁移：测试员 1 独立复核

复跑运维的 `capture-evidence/local-verification/sim-to-go-migration/account-review.md`。交接清单 5 项 SHA-256 全部匹配；导入脚本指纹为 `0777d60de510ff0e84211264beebb5d0ec98a9253146e1f71422e64fafad64bd`，复核脚本指纹为 `1a75388797050e29ab1e3c7364ae962587af18a4b9fbbe43ffa053389785254a`。两个数据库演练分别在仅有 loopback 的独立网络命名空间内运行；只用临时 Unix socket 连接各自的私有 PostgreSQL，没有连接共享库。

证据目录：`capture-evidence/local-verification/riz-1314-tester1-account-review-20261212T070509720874248Z/`。

| 检查 | 预期 | 独立复跑 |
| --- | --- | --- |
| 循环预检 | 合成两节点循环返回 1，不执行导入 | 通过，`cycle-preflight.txt` |
| 三层账户首次导入与重跑 | 逐户保留原始账号、别名、上下级、六位余额和显式零额度；每户一条准确期初流水，重跑无变化 | 6/6，`valid-tree-apply.json` |
| 账户和流水恢复 | 迁移前备份恢复到另一新库，逐行等于迁移前；已导入库不变 | 6/6，`restore.json` |

首个不一致项：无。首跑和重跑使用运维指纹清单固定的在途脚本，schema 取 `f515e04`；备份恢复使用 `f515e04` 的已提交脚本，不代表在途脚本已通过恢复。请运维主责将独立对账证据纳入交接记录；未结注单的标识映射与扣款口径、完整切换回退均不在本轮验收范围。
