# 读统一主线 commit 标记对照说明（2026-12-14）

## 事实

2026-12-14 及之前，「账户资金读取统一」主线的 commit 使用了 `RIZ-1283:` 前缀。
**RIZ-1283 在 Linear 实际是「[DX-F02] 修复代理 PC 2001 前端差异」前端单，与本线无关。**

主线真实工单：**RIZ-1409 [DX-R01] 账户资金读取统一：四端读路径收口 Go/PostgreSQL**（2026-12-14 建立）。

## 对照表（误标 commit → 实际归属 RIZ-1409）

| commit | 内容 | release |
|---|---|---|
| c797461 | R7 会员注单明细接 Go | b6cbcb3 |
| d966b68 | R3 waybet/followbet 三道闸门 | 3cd96f9 |
| f304fe1 | R1/R2 sim 结算/信用重置短路 | 1fd3d1f |
| c0d78a6 | R4-B 代理端账户树金额桥接 | ba45e96 |
| 232b670 / 7f6b7c4 等 | 上述配套文档更新 | — |

merge commit（integration-work）：b6cbcb3、3cd96f9、1fd3d1f、ba45e96 同属本线。

## 规则

- 历史 commit 不改写（integration-work 已合并，重写不可行）。
- 自本说明之日起，本线 commit 一律使用 `RIZ-1409:` 前缀。
- 检索本线历史时按上表对照，不要去 RIZ-1283 工单下找语境。
