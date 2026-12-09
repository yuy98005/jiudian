# 代表页面视觉复核（2026-12-08）

## 结论

当前不是“视觉已 100% 验收”，但已确认会员端 4 个代表页面**布局高度接近真实站**。原始像素差异主要来自：

- 账号额度、余额、最新注单；
- 开奖号码、倒计时、赔率波动；
- 公告文案；
- 真实站封盘、本地开盘；
- 真实站测速浮层；
- 旧审计截图被上一路由的 `参数错误(C1)` layer 污染。

这些不能直接判为布局 bug。

## 已人工复核

| 页面 | 真实基线 | 本地截图 | 平均通道差 | 差异像素(>24) | 结论 |
|---|---|---|---:|---:|---|
| 会员 2001 两面盘 | `capture-evidence/member-pc/shots/pc-open.png` | `capture-evidence/local-verification/member/2001/liangm.png` | 2.052 | 3.31% | 布局接近，动态数据差异 |
| 会员 2102 正码 | `capture-evidence/member-pc/shots/pc-game2102-open.png` | `capture-evidence/local-verification/page-audit/member/2102/zhengh/page.png` | 18.105 | 71.67% | 真实站有测速浮层+两边同有 C1，浮层导致高差异 |
| 会员 2202 两面盘 | `capture-evidence/member-pc/shots/pc-game2202-open.png` | `/opt/ops/tmp/fresh-member-2202-liangm.png` | 1.229 | 3.85% | 旧审计图被污染；新图无弹窗，布局接近，真实站封盘 |
| 会员 2300 正码 | `capture-evidence/member-pc/shots/pc-game2300-open.png` | `capture-evidence/local-verification/page-audit/member/2300/zhengh/page.png` | 4.357 | 14.69% | 布局接近，两边同有 C1，差异为公告/额度/开奖数据 |

机器指标见 `docs/daxin-map/visual-review.json`。

## 关键修正

- 真实 2102/2300 页面本身也会弹 `参数错误(C1)`，本地同样弹，属于忠实行为，不是本地 bug。
- 2202 旧页面审计截图中的 C1 是上一路由 layer 残留；全新浏览器验证无弹窗。
- 审计器已改为每路由前关闭残留 `.layui-layer`，并在 runtime JSON 记录 `visible_layers`。

## 仍缺基线

- 代理 2001 即时注单、账户列表：缺逐页真实整屏基线。
- 会员冠亚军、方式投：缺真实逐页截图。
- 2300 鱼虾蟹：缺真实基线。
- 入口/测速/登录：真实侧缺同步骤整屏截图。
- H5：真实有 11 张截图，本地 0 张。
- 现有 `pc-nav-*.png` 存在同名覆盖，不能作为逐路由基线。

## 下一步

1. 在低风险前提下补拍会员/代理逐路由真实截图，必须保留路由名、账号状态、封盘状态。
2. 本地截图统一用全新 context 逐路由生成，禁止复用审计序列中可能带 layer 的截图。
3. 视觉对比先遮罩动态区域（余额、最新注单、开奖、公告、倒计时、测速浮层），再比较布局。
4. 代理端与 H5 单独建立基线，不和会员 PC 混算。

## 2026-12-09 代理 followbet 空态配对

| 页面 | 真实基线 | 本地截图 | 平均通道差 | 差异像素(>8) | 结论 |
|---|---|---|---:|---:|---|
| followbet.list 空列表 | `capture-evidence/agent-followbet-visual-20261209/followbet-list.png` | `capture-evidence/local-visual/agent-followbet-20261209/followbet-list.png` | 1.419 | 1.71% | 布局/空表一致，差异为账号名与在线计数 |
| followbet.add/edit id=0 空白共用表单 | `capture-evidence/agent-followbet-visual-20261209/followbet-add-edit-form.png` | `capture-evidence/local-visual/agent-followbet-20261209/followbet-add-edit-form.png` | 7.158 | 10.99% | 表单结构/文案一致，差异集中在 shell 动态计数与账号显示 |
| 选择账号弹窗 | `capture-evidence/agent-followbet-visual-20261209/followbet-target-dialog.png` | `capture-evidence/local-visual/agent-followbet-20261209/followbet-target-dialog.png` | 3.204 | 6.37% | 弹窗结构/默认账号一致 |
| followbet.log 空日志 | `capture-evidence/agent-followbet-visual-20261209/followbet-log.png` | `capture-evidence/local-visual/agent-followbet-20261209/followbet-log.png` | 1.618 | 1.81% | 查询区/空表/分页一致 |

机器结果：`capture-evidence/local-visual/agent-followbet-20261209/visual-compare.json`。真实列表为空，因此没有真实非空编辑表单、非空列表行或非空日志行；这些不冒称已配对。
