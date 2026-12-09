# INFRA1：测试/仿真共享 state 并发污染根治

## 结论口径

- 生产态三端 server（18082/18083/18084）仍使用 `shared/state.json`、`shared/bets.json`。
- 测试与本地验证器默认使用隔离副本；写入不会落到全局共享文件。
- 隔离种子固定为 `shared/state.seed.json`、`shared/bets.seed.json`；其中 bets 种子覆盖 9 个游戏的 2026-12-07 已结算历史演示数据，避免测试依赖“当前全局文件碰巧是什么”。
- `tools/verify_state_isolation_concurrency.py` 已验证：8 个写 state/bets 测试并行、5 个测试入口探针并行、5 个独立 harness server 写探针并行，全局 `state.json/bets.json` 哈希不变。

## 路径与开关

`shared/sim_isolation.py` 是统一入口：

| 场景 | 使用路径 |
|---|---|
| 显式设置 `DAXIN_STATE_FILE` / `DAXIN_BETS_FILE` | 使用显式路径；只给 state 时 bets 派生为 `<state-stem>.bets.json` |
| 直接执行 `tests/test_*.py` 或 `tools/verify_*.py` | 自动在 `/opt/ops/tmp/daxin-state-isolation/` 下创建独立目录并复制 seed |
| 设置 `DAXIN_ISOLATE_STATE=1` | 强制隔离 |
| 设置 `DAXIN_USE_SHARED_STATE=1` | 强制共享（生产/人工调试） |
| server.py 生产态直接启动 | 不是 test/verify 入口，默认共享 |

`sim` import 时会把最终 `DAXIN_STATE_FILE/DAXIN_BETS_FILE` 写回 `os.environ`，因此测试/验证器再启动的 server 子进程会继承同一套隔离文件。

## 测试侧接入

- 公共骨架：`tests/daxin_test_isolation.py`。
- 需要 `import sim` 的测试先导入该骨架；新测试可继承 `IsolatedSimTestCase`。
- 34 个原本 `import sim` 的测试已接入；9 个会启动 server 子进程的测试也接入，并把固定测试端口改为动态空闲端口，消除端口碰撞。
- 新增 `tests/test_state_isolation.py`：断言默认隔离、写入不污染共享文件、state-only 注入自动派生 bets、seed 覆盖 9 游戏。

## 验证器侧接入

- 公共骨架：`tools/local_sim_harness.py`。
- 用法：

```python
import local_sim_harness
BASE = local_sim_harness.base_url('agent')      # member/admin/frontend 同理
```

- 导入 harness 即准备隔离 state/bets；第一次 `base_url()` 在动态空闲端口启动对应 server，进程退出时自动停止 server 并清理隔离目录。
- `local_sim_harness.STATE_PATH/BETS_PATH` 供需要备份/播种的验证器使用，不再直接写 `shared/state.json` 或 `shared/bets.json`。
- 42 个 `tools/verify_*.py` 中：39 个本地仿真验证器已在顶层接入 harness；`verify_period_parameters.py` 只直接 import sim（verify 入口自动隔离）；`verify_test_agent_custom_login.py` 是真实站登录验证，不属于本地共享 state 写入面。
- 已无 `http://127.0.0.1:18082/18083/18084` 硬编码 URL 字面量，也无验证器直接读写 shared state/bets 的代码路径（并发验证脚本读取哈希除外）。

## 运行命令

```bash
cd /opt/workspaces/other-project
python3 tools/verify_state_isolation_concurrency.py
python3 tools/run_full_regression.py --jobs 1
python3 tools/run_full_regression.py --jobs 8
```

`run_full_regression.py` 默认清除外部 `DAXIN_STATE_FILE/DAXIN_BETS_FILE`，强制每个测试使用自己的隔离副本；结果 JSON 写到 `capture-evidence/local-verification/full-regression/`。

## 审计到的原污染面

1. `shared/sim.py`：原仅 `DAXIN_STATE_FILE` 可注入，`bets.json` 永远全局共享。
2. `tests/test_*.py`：大量测试直接备份/覆盖 `sim.STATE_FILE/sim.BETS_FILE`；少数测试硬编码 `shared/state.json/bets.json`；9 个测试启动 server 子进程但子进程回退到全局文件，且固定端口互相碰撞。
3. `tools/verify_*.py`：多数浏览器验证器硬编码 18083/18084 并备份/恢复全局文件；只有 `verify_agent_operator_pages_c4.py` 使用过 state 隔离，且未隔离 bets。
4. 当前 `shared/bets.json` 已被历史并行验证污染成只剩 2 条；因此隔离机制不能只复制“当前共享文件”，必须有固定 seed。

## 本轮证据

- 并发压力：`capture-evidence/local-verification/state-isolation-concurrency/result.json`
- 全量回归：`capture-evidence/local-verification/full-regression/`
- 代表性验证器：
  - `tools/verify_member_write_flows.py` 21/21 通过，且 shared 哈希不变；
  - `tools/verify_agent_report_c2.py` 8/8 通过，且 shared 哈希不变；
  - `tools/verify_testspeed_browser.py` 通过，动态端口证据正确；
  - `verify_testspeed_browser.py` 与 `verify_agent_operator_pages_c4.py` 可并行执行且 shared 哈希不变；operator C4 修正入口后 7 页全绿。
