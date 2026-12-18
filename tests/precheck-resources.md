# 隔离预检资源

从干净仓库指定完整 commit 和独立记录的 tree。用空私有目录接收 git archive，先校验再运行测试。在只有 lo 的隔离网络和私有挂载中执行，例如

```bash
set -euo pipefail
git archive "$DX_BASE" | tar -xC "$export_dir"
python3 "$export_dir/tools/precheck_resources.py" "$DX_BASE" "$expected_tree" "$export_dir" > "$receipt"
cd "$export_dir"
DAXIN_SIM_EPHEMERAL_FIXTURE=1 PYTHONPATH=tests python3 -m unittest test_precheck_resources test_member_entry_pages
```

- tools/sim_ephemeral_fixture.py 定义 sim 复制目录和必需文件。tools/precheck_resources.py 另列测试直接消费的蓝图、规则、种子和参考路径。Git 按冻结树逐文件核对并输出 blob 清单。独立归档运行时 tools/fixture-sha256.json 固定目录 JSON、测速页和参考件摘要。新增数据依赖时同步登记路径与经过审核的摘要，禁止从工作区自动补写摘要。
- tests/references 为归档取证的脱敏投影。保留游戏映射、赔率三字段及原顺序、动态页 Global 游戏标识、静态响应状态和路径。静态体只留 SHA-256，沿用原 HTML 去单层 BOM 和脚本公钥占位归一化。net-test.sha256 是独立抓取页原始摘要。报表摘要沿用 Git 内 capture-evidence 路径。原始输入指纹及投影脚本在 RIZ-1505/harness-resources 证据目录。运行测试不读取主仓或原始抓包。
- 既有 state/bets 种子、mock、临时密钥和浏览器矩阵下注数据属于仿真夹具。不得用它们重制参考答案。
