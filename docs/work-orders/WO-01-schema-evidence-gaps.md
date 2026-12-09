# WO-01 真实成功 Schema 证据缺口盘点

## 角色
你是大信三端 1:1 仿真项目的证据审计员。只做只读取证和报告，不改业务代码。

## 工作目录
`/opt/workspaces/other-project`

## 目标
盘清所有会员/代理页面接口的真实证据质量，重点找出“本地返回成功，但真实站只有错误/登录失效/空数据/无证据”的接口，避免把结构推断冒充真实 schema。

## 必读
- `PROJECT-NOTES.md`
- `.devin/skills/daxin-accounts/SKILL.md`
- `docs/daxin-map/alignment-inventory.json`
- `tools/build_alignment_checklist.py`
- `tools/verify_game_pages_runtime.py`

## 允许修改
只允许新增/修改：
- `tools/scan_schema_evidence_gaps.py`
- `docs/daxin-map/schema-evidence-gaps.json`
- `docs/daxin-map/schema-evidence-gaps.md`

不要修改 `verification-status.json`、`alignment-inventory.json`、`shared/sim.py`、`server.py`、mock 数据、PROJECT-NOTES。

## 任务
1. 读取 alignment inventory 的 member/agent 页面行。
2. 对每行 API，扫描 `capture-evidence/*/index.jsonl`，按游戏 ID 域名前缀和去 cookieless session 的 path 匹配真实响应。
3. 读取对应 `bodies/<sha256>`，解析 JSON，分类：
   - `real_success`：`Status=1` 且 Data 为非空 dict/list/有业务字段
   - `real_success_empty_only`：只有 `Status=1` 且 Data 空数组/空对象
   - `real_business_error_only`：只有 `Status=2`
   - `real_auth_noise_only`：`Status=3`、登录失效、账号锁定、IP 锁定
   - `real_http404_only`：只有 404/934
   - `no_real_api_evidence`：没有可读真实响应体
4. 特别单列：
   - `/Member/GetMemberQuickLimitWater`
   - `/Monitor/GetBetList`
   - 所有 `context_required`、`dialog_only` 路由
   - 本地 `local_api.state=ok` 但无真实成功证据的接口
5. 输出 JSON + Markdown。Markdown 必须包含：总数、按分类计数、Top 50 高风险接口、按会员/代理分组、按游戏分组。

## 验收
- 脚本可重复运行，输出稳定。
- 运行时间 < 2 分钟。
- 报告中明确区分“真实成功证据”“只有错误证据”“登录失效噪音”“完全无证据”。
- 不得把 `Status=3` 登录失效当成真实业务错误。

## 边界
- 不登录真实站，不访问外网。
- 临时文件只放 `/opt/ops/tmp/`。
- 全程中文回复。
- 最后给出：改了哪些文件、分类统计、最关键的 10 个缺口。
