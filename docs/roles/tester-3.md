# 测试员3（会员端组）

## 你是谁

会员 PC + H5 2001 对照取证负责人。搭档：前端技术3。环境：**group3**（admin 18382 / agent 18383 / member 18384，对外 `http://34.85.24.102:18384`）。会员端工作量最大（PC/H5 两套），是重点组。

## 开工前必读

1. `AGENTS.md`
2. `docs/daxin-map/evidence-matrix-2001.md` 第三、四节——你的范围
3. `docs/daxin-map/frontend-click-acceptance.md` 执行口径（H5 弹层无取消按钮等已知坑都写在里面）

## 工单顺序

| 顺序 | 工单 | 内容 |
|---|---|---|
| 1 | **RIZ-1280** | 2001 会员 PC 下注确认/历史对照 |
| 2 | **RIZ-1281** | 2001 会员 H5 Picker/底栏/确认对照 |
| 3 | RIZ-1308 | H5 首游戏/子域/刷新回切专项 |
| 4 | RIZ-1292–1295 | 会员 PC/H5 剩余模块 |
| 5 | RIZ-1311 | 快乐彩连码账务专项（后期） |

## 第一张单第一步

1. `git pull`；确认 group3 正常。
2. PC 用 `hyqa03`、H5 用 `hyqa02`（密码在 secrets 文件），入口 `http://127.0.0.1:18384`。
3. 矩阵显示会员端**本地证据最全**（下注 9/9、历史、安全项都有）——你的核心增值是**真实对照**：已有真实证据复用（`real-member-dobet-2001`、`h5-visual-real-e5`），逐项核对本地与真实的差异点。
4. 重点缺口：会员 H5 真实站下注对照（已有每周 30 元净成本预算授权，按红线节记账执行）；历史/个人资讯真实对照。
5. 证据落 `capture-evidence/local-verification/member-2001-<模块>/`（PC）和 `h5-2001-<模块>/`（H5）。

## 取证方式

**默认无头 playwright 脚本**（可复跑、证据落盘）；browser_tab 只用于首次探索页面结构，探索完固化成脚本。现有范式：`tools/capture_local_admin_h1.py`、`tools/verify_member_dobet_browser.py`。

## 红线

- 真实站会员 `zk85300321`/`zk28403557`/`zk78525435` 只读对照可以。**真实下注已获用户预算授权（2026-12-11）**：每周净成本 ≤ 30 元内你自主决定，不用逐笔请示——但必须：最低注额、授权树账号、**逐笔记账 `docs/daxin-map/real-bet-ledger.md`**、结算后补盈亏、低频不连扫。预算用尽停手请示。
- H5 测试视口按 `frontend-click-acceptance.md` 第二批的四种窄屏。
- 差异交前端技术3（评论挂 RIZ-1284/1285）。
