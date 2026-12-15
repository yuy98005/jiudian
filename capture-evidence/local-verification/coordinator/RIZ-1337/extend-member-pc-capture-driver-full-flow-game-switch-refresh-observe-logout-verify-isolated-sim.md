# RIZ-1337：会员 PC 全流只读取证驱动与隔离验证

**PASS（本地驱动步骤）。未访问原站；整单的两条原站轨迹仍缺。**

前置已核收：`91e7cf9` 登录护栏和 [tester-3 独立复验](verify-member-pc-capture-guard-isolated.md)；[round2 停点](capture-real-member-pc-readonly-game-switch-refresh-trajectories-hardened-driver-round2.md) 确认当时缺全流编排、未尝试实际取证。Linear 只读为 Backlog，无 `blockedBy` 或评论。本轮保留其他角色的工作区改动，用固定提交 `b7d18b38181f999001e987efce3f406bf3a8e0d1` 导出的会员 sim 和种子验证。

## 交付

- `tools/member_pc_capture_flow_1337.py` 提供 `Capture(browser, entry, member_origin, game_origins).run(safe_code, account, password)` 和排他落盘 `save(result, path)`。只接受调用方显式给定的会员与游戏来源，不选备用线路。一次入口提交、一次 PC 登录；同一个临时浏览器上下文内完成两次菜单切换与各一次顶层刷新。若第一次刷新未回 2001，第二条开始前经菜单回 2001，不把刷新结果强行改成 2001。
- 从入口起默认拒绝，只放行当前阶段、来源、路径、框架与方法匹配的请求。登录复用既有 nonce／登录响应校验；入口、已审游戏中转的重定向逐跳校验，用临时文档重新发起受拦截的导航，不让浏览器自动跟随未检查的 3xx。遇验证码、协议确认页、未准入的游戏重定向或会话不可用就停，不重登、不确认协议。已确认登录时在 `finally` 中只向会员外壳发一次正常登出；不向游戏子域登出。未确认登出不能报告 `captured`。
- 只记录活动游戏、iframe 运行时游戏 ID、脱敏路由／已知 `GameId`／片段分类、顶层导航类型及固定分类计数；不保存 URL 原文、凭据、头、响应体或截图。原站 iframe URL 若没有 `GameId` 参数，保留 `null`，不拿运行时 ID 冒充 URL 证据。

## 隔离结果

| Chromium 130.0.6723.31 场景 | 结果 |
| --- | --- |
| 完整流程 | `2001 → 2002 → 2001`；`2001 → 2102 → 2001`（2102 经过第二个回环来源及两跳游戏入口）。两次均由顶层 Navigation Timing 确认是 `reload`。六节点的外壳、iframe ID 及两层 URL 投影与 `302aacb` 本地证据逐值一致。一次入口、一次 nonce、一次登录、一次外壳登出，服务端确认会话撤销。 |
| 切 2102 时中转指向协议写接口 | 第一条完整；第二条停在切换，危险下一跳未到服务端；一次外壳登出，服务端确认会话撤销。 |
| 登录落在协议确认页 | 不确认协议、无游戏轨迹；一次外壳登出，服务端确认会话撤销。 |
| 登录页出现验证码 | 不取 nonce、不提交登录、不登出；无游戏轨迹。 |

四个场景的禁止业务请求入站均为 0；完整场景的夹具主动发起协议写入、下注、排序修改和游戏登出探针，均被拦截。复跑后登录阶段专测 6/6，完整驱动 4/4。测试使用固定 sim 的真实入口、渲染、登录与会话撤销逻辑；夹具只补齐 PC nonce、已初始化用户直达外壳、固定 SID 和第二个回环游戏来源（只对夹具 CSP 增加两个回环来源）。正向截图、真实凭据和实际业务数据均未采集。

```sh
export_dir=$(mktemp -d)
git archive b7d18b38181f999001e987efce3f406bf3a8e0d1 daxin-member shared | tar -x -C "$export_dir"
python3 tools/run_loopback.py python3 -B tests/test_member_pc_capture_guard_1337.py
python3 tools/run_loopback.py python3 -B tests/test_member_pc_capture_flow_1337.py "$export_dir"
```

隔离结果：[脱敏 JSON](member-pc-capture-full-flow-isolated-result.json)，SHA-256 `6b7bdf5dff2cd8325e6dd6ff54a6ba696805fe89bf4d74f2b8339bd3977034e2`。本轮不执行原站续采或替代依赖图下游；原站线路、协议状态及两条同输入刷新轨迹仍须由单独派发步骤验证。未读取原站凭据、未访问或更改共享服务、未写 Linear、未推送或发布。

DX_RESULT: PASS
DX_BASE: b7d18b38181f999001e987efce3f406bf3a8e0d1
DX_PARENT: 0d172a2697fb9e60dfbf6bfddafff513eaead2ac846b88cf69747de50f2cf414
DX_EVIDENCE: 登录护栏 6/6；全流隔离验证 4/4；两条轨迹六节点对照 6/6；禁止业务请求 0 入站。仅本地驱动步骤通过。
