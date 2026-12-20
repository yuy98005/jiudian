# 隔离预检资源

## 正式下发与锁外复验

正式七线使用已审独立检出的 tools/run_test_gate.py 或 tools/precheck/next.sh。下发五个值依次为独立试合提交、远端父、单候选提交、已核组合 tree 和父到候选的 git diff --binary --full-index 输出 SHA-256。不得用候选自报摘要替代审核记录。入口校验驱动文件与可信检出 HEAD 一致。产品冻结对象必须在该仓可读。

```bash
chain=("$TRIAL" "$BASE" "$CANDIDATE" "$TREE" "$PATCH_SHA256")
# 仅获正式槽和当次授权后使用
/usr/bin/python3 -IB tools/run_test_gate.py --lanes seven --precheck-chain "${chain[@]}"
```

旧轮次的 adapt.py、next.sh、quote.sh 和 isolate.sh 不再参与下发。正式模式拒绝选线，沿用 owner → integration-work 两把非阻塞排他锁，核远端、单父候选、双父试合、净差、18084 和正式台账。固定 official、go、full、build、rebuild、basequote、quote 顺序。失败不进入后续线。独立 PG、Go、浏览器和回环测试都从 guard 启动，私有 Git 只导入本轮对象。报价依赖已钉摘要的 RIZ-1502 样本。机器结果仍需原验收责任人核对候选专属断言和跳过项。

锁外模式不访问远端、不开正式锁，不产生正式完成状态。允许用候选本身作 TRIAL，也支持双父试合。下例分开列出拒绝旧入口、幂等、重建和全量回归。sim 和 go 不再从门禁读取共享数据库配置，浏览器 QA 的共享槽位须按独立授权单独调用，原混合裸命令会被拒绝。

```bash
tools/precheck/next.sh rehearse "${chain[@]}" reject-legacy build-idempotent rebuild
/usr/bin/python3 -IB tools/run_test_gate.py --lanes sim --precheck-chain "${chain[@]}"
```

首行输出 /tmp/dx-seven-*。检查 ledger.json 的 mode、completed、formal_complete，核对 chain、net.patch、driver.json、stages、shared-port.log、各线 driver.exit 和 receipt.json。各线 log 首行指向该线的 guard 目录。full 核对冻结树全部文件及逐例台账，build 复核特殊用例和子进程记录，两次报价核对覆盖数。锁外选线不代替整套串行验证。

## 单步诊断

在可信的独立检出中使用 Linux、bubblewrap 和 /usr/bin/python3。将获准的完整 commit 与独立记录的 tree 分别传给 DX_BASE 和 expected_tree。每条命令都新建一个 0700 私有目录。不要把宿主重定向、管道或 shell 展开放在 guard 外执行写操作。

```bash
set -euo pipefail
guard=(/usr/bin/python3 -IB tools/precheck_guard.py "$DX_BASE" "$expected_tree")
"${guard[@]}" probe
"${guard[@]}" build
"${guard[@]}" idempotent
"${guard[@]}" rebuild
"${guard[@]}" h5
"${guard[@]}" test env PYTHONPATH=tests python3 -m unittest test_precheck_resources test_member_entry_pages
"${guard[@]}" full --jobs 1
```

- 正式脚本的可写负载从宿主经上述入口启动。quote.sh 的幂等、Go 服务构建和三端生成对应 build，其他单测或脚本经 test 传原始 argv，完整 Python 回归走 full。isolate.sh 的 rebuild 对应两轮实际执行、每轮 34 个不同输出、全 webroot 字节比对及两项测试。特定候选的补丁、业务断言、双锁和验收仍由外层调度保留。不要将 guard 嵌到已遮蔽真实输入的旧挂载内。旧脚本未接入时直接调用生成器、幂等生成或 full 会阻断。
- guard 从 Git 对象逐个导出普通 blob，拒绝链接和子模块。前后调用 precheck_resources.verify_export。构建输入使用宿主三端 capture 并核对 RIZ-1505 清单，h5 单独挂载 member-h5-deep 并比较前后指纹。生产输入、状态、Git 和工具缓存不对负载开放写入。共享主仓、Git 元数据及宿主套接字目录不挂入。需要额外输入的测试须先审查并添加精确只读映射。
- 负载只能修改 /work 私有导出和隔离的临时文件系统。capture-evidence 整体只读，full 的结果保存在 src/.precheck-logs/full-regression。环境重新建立，仅有私有回环。probe 只向临时伪主仓及冻结归档副本探写。不得用真实主仓或真实 capture 做负例。
- 首行打印 /tmp/dx-precheck-* 路径。保留 plan.json、run.log、resources.json、before.json、after.json 和 src 供核查。退出码为零且存在 passed.json 才表示该命令及前后检查完成。失败时保留现有证据，禁止绕过检查、自动回滚或把单步通过当成验收。核收后按任务清理私有目录，勿公开原始抓包路径或测试日志中的敏感值。

- tools/sim_ephemeral_fixture.py 定义 sim 复制目录和必需文件。tools/precheck_resources.py 另列测试直接消费的蓝图、规则、种子和参考路径。Git 按冻结树逐文件核对并输出 blob 清单。独立归档运行时 tools/fixture-sha256.json 固定目录 JSON、测速页和参考件摘要。新增数据依赖时同步登记路径与经过审核的摘要，禁止从工作区自动补写摘要。
- tests/references 为归档取证的脱敏投影。保留游戏映射、赔率三字段及原顺序、动态页 Global 游戏标识、静态响应状态和路径。静态体只留 SHA-256，沿用原 HTML 去单层 BOM 和脚本公钥占位归一化。net-test.sha256 是独立抓取页原始摘要。报表摘要沿用 Git 内 capture-evidence 路径。原始输入指纹及投影脚本在 RIZ-1505/harness-resources 证据目录。运行测试不读取主仓或原始抓包。
- 既有 state/bets 种子、mock、临时密钥和浏览器矩阵下注数据属于仿真夹具。不得用它们重制参考答案。
