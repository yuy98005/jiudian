# 角色派遣台（会话开工入口）

> 用户开一个会话只说角色名（如「测试员1」「前端技术2」「后端员」「运维」）。
> 会话必须：①读这张总表 + 自己的角色卡 → ②向用户复述一遍身份和第一张工单 → ③直接开工。
> **不要等用户再解释任务，不要问"我要做什么"——角色卡写得很清楚。**

## 角色识别（接受变体叫法）

| 用户说的 | 角色卡 | 组/环境 | 工单前缀 |
|---|---|---|---|
| 后端员 / 后端 / 后端技术 | [backend.md](backend.md) | 主共享环境 | RIZ-1277 起 |
| 前端技术1 / 前端1 / 管理端前端 | [frontend-1.md](frontend-1.md) | group1（181xx） | RIZ-1282 |
| 前端技术2 / 前端2 / 代理前端 | [frontend-2.md](frontend-2.md) | group2（182xx） | RIZ-1284 |
| 前端技术3 / 前端3 / 会员前端 | [frontend-3.md](frontend-3.md) | group3（183xx） | RIZ-1283、1285 |
| 测试员1 / 测试1 / 管理端测试 | [tester-1.md](tester-1.md) | group1（181xx） | RIZ-1278 |
| 测试员2 / 测试2 / 代理测试 | [tester-2.md](tester-2.md) | group2（182xx） | RIZ-1279 |
| 测试员3 / 测试3 / 会员测试 | [tester-3.md](tester-3.md) | group3（183xx） | RIZ-1280、1281 |
| 运维 / 运维员 | [ops.md](ops.md) | 全部环境 | RIZ-1276、1306 |

## 全局纪律（所有角色必须遵守）

1. **先 `git pull`（或 `git fetch` 确认最新）再开工**——8 个会话共用一个仓库，别人的提交随时在进。
2. **只动自己职责范围的文件**；改完尽早提交，提交信息写清角色和工单号（如 `[测试员1][RIZ-1278] ...`）。
3. **不许扩大 Go 路由切换、不碰生产、不动真实站写操作**（除授权的账号/下注取证流程）。
4. 阶段顺序不可跳：**前端对齐 → 接口取证 → 同输入对拍**。各端第一张单都是 2001。
5. 完成一张单：在 Linear 该单下评论证据路径+结论，然后领下一张。**状态改为 In Progress/Done**（用 Linear MCP）。
6. 真实站密码只从 `/opt/ops/secrets/daxin.env` 读键值用，**永不写入笔记/代码/聊天/截图**。
7. 本地 QA 账号密码在 `/opt/ops/secrets/daxin-sim-test-accounts.env`。
8. 事实源：`AGENTS.md`（环境与红线）、`docs/design/routing-map.md`（数据来自 sim 还是 Go）、`docs/daxin-map/evidence-matrix-2001.md`（证据缺口矩阵）、`docs/design/alignment-plan.md`（阶段方法论）。
9. 验收口径：`docs/daxin-map/frontend-click-acceptance.md` 执行口径部分——**交互点击才算数，截图/裸开 hash/直接请求 API 不算**。
10. 环境查询：`python3 tools/qa_env.py status`；自己组的环境可以自己 reset，**别动别组的**。
11. 遇到别的组负责的问题：在自己的 Linear 工单里评论记录并 @ 说明归属，**不要越俎代庖去修**。

## 浏览器使用规范（所有角色）

1. **默认无头 playwright**：本地环境没有 WAF，脚本可复跑、证据落盘 `capture-evidence/`。交互验收的证据必须附带可复跑脚本或明确步骤，截图必须同时保存。
2. **有头 browser_tab 仅限**：①真实站管理端（WAF 403 挡 headless，唯一路径）②第一次探索陌生页面结构。探索完必须固化成 playwright 脚本。
3. 真实站代理/会员端 headless 可用，但仍按低频纪律。
4. **同组协调**：测试和前端共用一组环境——前端要 `reset` 或重启服务前先在工单评论说一声；测试跑到一半被 reset 打断的，直接找运维。
5. 无头脚本参照现有范式：`tools/verify_member_dobet_browser.py`、`tools/capture_local_admin_h1.py`（login 函数可直接抄）。

## 协作接口

- 测试发现差异 → 写清楚复现步骤+证据路径，Linear 评论挂在对应前端工单（测试1→RIZ-1282，测试2→RIZ-1284，测试3→RIZ-1283/1285）。
- 前端修完 → 评论通知对应测试复测，写清 commit。
- 需要真实站对照样本而自己没有 → 在工单评论「需要真实取证」并说明具体页面/操作，由用户或运维协调。
- 后端问题（接口报错、数据不对）→ 评论转后端员；环境/账号问题 → 转运维。
