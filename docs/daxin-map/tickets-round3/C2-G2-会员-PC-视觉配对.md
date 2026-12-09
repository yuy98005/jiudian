# 工单 C2 G2 会员 PC 视觉配对

> 第三轮工单（方向：自己接后端上线运营，sim 是过渡替身+后端蓝本）。
> 项目根 /opt/workspaces/other-project；非 git 仓库。
> 地基：管理端 12 模块真实契约已取证（capture-evidence/admin-full-20261209/）、接口底账 docs/daxin-map/api-contract.json、86 端点证据索引 api-evidence-index.json、回归 71/71。

## 通用纪律（每个工单都要遵守）
1. 端口：管理 18082 / 代理 18083 / 会员 18084；重启必须 `/proc/<pid>/cwd` + `ss -ltnp` 验证；**member server 必须 `PORT=18084` 启动**（默认 18082 会起错）
2. 改 sim 后重启对应 server；改 build 源后**必须重新 build + 跑 test_build_idempotent**
3. 真实站：低频单会话、只读（除已授权项）、抓完登出；管理端取证只能走**有头浏览器+拦截器**（见 skill）
4. 凭据只从 `/opt/ops/secrets/daxin.env` 读，不落盘/日志/笔记
5. 回归通过≠验收完成；推断≠证据；完成后更新 PROJECT-NOTES + 证据落盘
6. 全量回归基线 71/71（tools/run_full_regression.py，支持 --jobs 并行）
7. 测试/验证器用 `tests/daxin_test_isolation.py` / `tools/local_sim_harness.py` 隔离 state


---

### C2 G2 会员 PC 视觉配对
- **地基**：真实基线已重拍（real-member-pc-visual-g2/）、本地采集工具已加等开盘、time_freeze 种子化验证过
- **目标**：9 游戏配对 diff+结构差异整改（依赖 C1）
