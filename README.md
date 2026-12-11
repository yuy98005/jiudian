# 大信三端项目 · 总入口（START HERE）

> 这是全项目唯一的"当前事实源"入口。任何接手的人先读这份，再按文档地图找细节。
> 整理时间：2026-12-10（业务总纲 + 项目规划重排）。

## 一、项目是什么（一句话）

**复制大信平台三端（管理/代理/会员 PC+H5）的前端与接口（100% 对齐），用户接自己的 Go 后端，在合法国家独立上线运营一套自有博彩平台。**

- 仿真引擎 = 过渡替身 + 后端业务蓝本，**不是终点**
- 用户是**带大信现成业务搬家**的人（管理端 cat66666=公司级），现有代理树/会员/信用余额要整体迁移到新平台
- 目标：**快、能用、100% 一样**——核心运营链路正确性优先，视觉像素级并行

## 二、运营模式（用户定案，不得推断）

- **纯信誉记账**：不接支付，平台只做余额 +-，资金线下结算
- **信用模式**：每天开门重置额度；**现金模式**：用完即止不重置
- **分销机制**：占成/退水/补货/限红照抄大信（真实规则已取证）
- **开奖**：接官方（开发期本地生成，DrawSource 可插拔），漏了补奖重结算不卡后续期
- **后置项**（用户拍板）：安全攻防、域名防封、数据备份——先保业务落地

## 三、技术路线（定稿）

- **后端栈：Go + PostgreSQL + Redis**（Gin/GORM/Asynq/WebSocket）
- **后端蓝图**：`docs/daxin-map/backend-blueprint.md`（可直接照开发，含 DrawSource 抽象、期号 goroutine actor、资金事务、数据迁移方案）
- 迁移路径：契约文档 → OpenAPI → Gin 骨架 → sim 蓝本翻译 → 三端灰度

## 四、真实站边界（纪律，必须遵守）

| 端 | 权限 |
|---|---|
| 管理端 | **严格只读**，禁止任何数据修改 |
| 代理端 zzkk688888 / 会员端 huiyuan1111 | 授权树下允许完整真实操作（可逆测试写） |

- 真实站取证：**管理端只能有头浏览器+拦截器**（headless/xvfb 被 WAF 403）；低频单会话、抓完登出
- 凭据只从 `/opt/ops/secrets/daxin.env` 读，不落盘/日志/笔记
- 详见 `.devin/skills/daxin-accounts/SKILL.md`

## 五、当前状态快照

| 层 | 状态 |
|---|---|
| 会员 PC/H5、代理 PC | 本地仿真九游戏下注 9/9 通过（PC+H5）、布局/取消分支/资源验收通过；真实站仅 2001 直接下注、2002 方式投有证据 |
| 管理端 | 2001 主流程走查、部分游戏抽样；待补原站与本地的视觉/交互配对。管理/代理已把部分报表路径切到 Go，非整页验收。 |
| 接口契约 | 三端 240 个发现条目已归属到工作分块（`docs/design/api-plan.md`）；路径存在不等于有真实成功样本。 |
| Go 后端 | 已有会员和各级分账、主报表及监控读取实现；**逐注赔率差待取证、会员读写未统一、调赔未联动**。 |
| 回归 | Python `95/95` 是 sim 测试；Go 集成测试、真实对照和部署浏览器链路另计。 |

## 六、现在该做什么（执行入口）

0. **[文档索引](docs/README.md)**：全部文档的阅读顺序、状态、维护规则。
1. 先读 **[业务总纲](docs/business-model.md)**：全部业务规则的唯一事实源。
2. 再读 **[当前对齐计划](docs/design/alignment-plan.md)**：先对齐前端，再补齐接口证据，最后对拍（D22）。[项目规划](docs/roadmap.md)保留后端工作分块与历史进度。
3. 前端逐控件验收仍按 [点击验收清单](docs/daxin-map/frontend-click-acceptance.md)；UI/QA 类细项在 [总待办](docs/daxin-map/project-backlog.md)。

## 七、文档地图

### 当前有效（以这些为准，按阅读顺序）
| 文档 | 内容 |
|---|---|
| `README.md`（本文件） | 总入口 |
| `docs/business-model.md` | **业务总纲**：层级、账户、九游戏、盘口赔率退水、占成、结算、报表、风控、运营管理、用户决策、待确认 |
| `docs/roadmap.md` | **项目规划**：现状盘点、Go 缺口、W1–W9 工作分块、M1–M5 里程碑 |
| `AGENTS.md` | 操作手册：环境、命令、架构真相、红线、陷阱 |
| `.devin/skills/daxin-accounts/SKILL.md` | 账号、权限、真实站取证纪律 |
| `docs/daxin-map/project-backlog.md` | UI / QA 细项待办 |
| `docs/daxin-map/frontend-click-acceptance.md` | 三端逐控件点击验收映射 |
| `docs/daxin-map/backend-blueprint.md` | Go 技术栈与工程结构（业务规则以总纲为准） |
| `docs/daxin-map/api-contract.{json,md}` | 接口契约骨架（完整清单见 `docs/data/api-endpoints.json`） |

### 业务证据附录（取证过程，冲突处以总纲为准）
`admin-backend-rules-20261210.md`（管理端浏览结论）、`per-game-backend-settings.md`（九游戏设置对照）、`business-semantics-from-frontend.md`（模板语义）、`finance-model-evidence.md`（报表字段推导）、`period-parameter-matrix.md`（期号参数）；原始真实数据在本地 `capture-evidence/`（不入 git）。

### 历史归档（过程产物，不再作为状态依据）
第一~三轮工单与审计报告（`work-tickets*.md`、`tickets*/`、`audit-report*.md`）、`master-gap-list.md`、`gap-register.md`、`alignment-checklist.md`、视觉配对类、`schema-evidence-gaps.md` 等；`PROJECT-NOTES.md` 是全过程流水账，只查证用。

## 八、工程速查

- **端口**：管理 18082 / 代理 18083 / 会员 18084（公网 34.85.24.102 同端口）
- **重启**：改 sim 后重启对应 server；`member` 必须 `PORT=18084` 启动；重启后 `/proc/<pid>/cwd` + `ss -ltnp` 验证
- **build**：改 build 源后必须重新 build + 跑 `test_build_idempotent`
- **回归**：`python3 tools/run_full_regression.py`（可加 `--jobs 8` 并行）；发布验收另核对跳过项和隔离数据库结果
- **测试隔离**：用 `tests/daxin_test_isolation.py` / `tools/local_sim_harness.py`
- **QA 槽位冲突**：看到 `QA groupN is busy` 先等待当前门禁结束，不要删除锁文件；排查、恢复和并行复验见[路由图的浏览器门禁小节](docs/design/routing-map.md)。
- **核心代码**：三端 `server.py` + `shared/sim.py`（业务蓝本 8400 行）+ `shared/game-blueprints/`
- **Go 后端**：`cd daxin-server && PATH=/usr/local/go/bin:$PATH go test ./...`；M2 冒烟 `python3 tests/test_daxin_server_m2.py`（需 19000 服务已会话内运行）

## 九、源码仓初始化与安全边界

- 私有源码仓：`git@github.com-jiudian:yuy98005/jiudian.git`（本机使用专用 deploy key）。
- 仓库只提交源代码、测试、工具、webroot、deploy/nginx、初始 seed 数据与文档；**不提交** `capture-evidence/`、各端原始 `capture/`、`.devin/`、本机密钥、缓存和运行临时文件。`shared/state.json`/`shared/bets.json` 是本地运行态，不入仓；`*.seed.json` 是初始种子。
- 本地 sim RSA 密钥不进入仓库。首次初始化执行：
  `python3 tools/ensure_local_rsa_key.py`
- 数据库密码、JWT/桥接密钥、开奖代理凭据只放 `/opt/ops/secrets/` 或环境变量，不能提交。
