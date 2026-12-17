# RIZ-1307 四端只读视觉配对取证器

离线 PASS。基线 `ba08b2821e5c1a2d6d1d85616b3072a8b0a9d6eb`，实现提交 `98d9239997c5ea8c769478d0da55dd0a38a780fb`，本报告独立提交。分支 `local/frontend-2/RIZ-1307/real-visual-pair-capture`。

## 变更与校验

- `tools/real_visual_pair_capture.py` 提供十个场景、离线计划、单次登录、按账号或端加锁、脱敏写盘和清理流程。默认只输出计划。执行时保存视口截图、metadata.json 和 index.jsonl，不存 HTML 或响应正文。
- `tools/real_site_lock.py` 来自 `6effe93908f2ff7e4175d3644d75bb7661f220df`，git show 输出与工作树文件 cmp 一致，SHA-256 均为 `b31ec348b24ef735c520cc8c4dc6f954c6a02669287ba45cba99baebad625a81`。
- `tests/test_real_visual_pair_capture.py` 使用临时 env、临时锁目录、假页面和假会话。
- 本报告与同目录 [first-run.log](first-run.log) 留存验证结果。

运行 `python3 -B -m unittest discover -s tests -p 'test_real_visual_pair_capture.py' -v`。首轮 10 通过，1 错误，假会话缺少重复读取的 dpr 属性。一次修正后从场景元数据读取 DPR，保留全部断言，复测 11 通过，0 失败，0 错误。同步按本地模板核对了日期弹层和监控容器。

## 四端调用

以下均为离线计划。在仓库根目录将 ENV_FILE 指向调用者提供的临时 env，按实际键名替换示例前缀。每个前缀需要 _CUSTOM_ACCOUNT、_ORIGINAL_ACCOUNT、_ACCOUNT 之一，以及 _CUSTOM_PASSWORD、_PASSWORD 之一，按列出顺序优先。管理端另需设置 ADMIN_HOST 为显式主机名。示例没有写入账号或密码。

```bash
pwd
pair() { python3 -B tools/real_visual_pair_capture.py --secret-file "${ENV_FILE:?}" "$@"; }

# 会员 PC 开奖查询
pair --end member --platform pc --secret-prefix DAXIN_TEST_MEMBER1 --line f3 --game 2001 --scene draw

# 会员 H5 开奖，要求 Layout_1
pair --end member --platform h5 --secret-prefix DAXIN_TEST_MEMBER1 --line f3 --game 2001 --scene draw

# 代理 PC 开奖与即时注单
pair --end agent --platform pc --secret-prefix DAXIN_TEST_AGENT1 --line b1 --game 2001 --scene draw
pair --end agent --platform pc --secret-prefix DAXIN_TEST_AGENT1 --line b1 --game 2001 --scene monitor
pair --end agent --platform pc --secret-prefix DAXIN_TEST_AGENT1 --line b1 --game 2300 --scene monitor

# 管理端只准备计划，本轮不执行
pair --end admin --platform pc --secret-prefix DAXIN_ADMIN --hostname "${ADMIN_HOST:?}" --game 2001 --scene draw
pair --end admin --platform pc --secret-prefix DAXIN_ADMIN --hostname "${ADMIN_HOST:?}" --game 2001 --scene date
pair --end admin --platform pc --secret-prefix DAXIN_ADMIN --hostname "${ADMIN_HOST:?}" --game 2300 --scene monitor
pair --end admin --platform pc --secret-prefix DAXIN_ADMIN --hostname "${ADMIN_HOST:?}" --game 2300 --scene detail
pair --end admin --platform pc --secret-prefix DAXIN_ADMIN --hostname "${ADMIN_HOST:?}" --game 2300 --scene return
```

PC 默认 1650×950，H5 默认 430×900，DPR 均为 1。可传 `--viewport 1650x950 --dpr 1`。会员 f3 对应 index 2，代理 b1 对应 index 0。可选 `--sensitive-module` 追加模块锁。

后续授权实采时单独选择一个场景，提供对应 env 并追加 `--execute --out <尚不存在的输出目录>`。会员和代理需要 DAXIN_ENTRY_CODE，管理端需要与 hostname 匹配的 DAXIN_ADMIN_LOGIN_URL。遇协议或未确认登录时停止。只有已确认的 shell 才发登出请求，其余记录跳过并关闭上下文。

## 验证边界

本次未打开真实秘密文件，未启动浏览器，未访问真实站。会员 PC、会员 H5、代理 PC、管理端十个实机场景均未运行。真实线路、登录跳转、菜单及弹层选择器、布局、截图内容、登出响应和视觉一致性均待实机核验。无法确认的状态保留 unknown。
