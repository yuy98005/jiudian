# 会员四族资源增量（RIZ-1335）

本附录补充[四族复用清单](member-family-assets.md)，只审计 `cc5949e`（H5 测速）与 `a66a331`（PC 排序回读及入口测速）。以 `cc5949e^` 为变更前基线，比较两次交付和当前本地文件，不重跑已通过的九游戏点击矩阵。

| 范围 | 本次差异 | 已有证据及复用边界 |
|---|---|---|
| PC/H5 四族游戏资源 | 九款的 77 个不同路径（含游戏壳）SHA-256 全部不变；游戏目录参数也未变。两次交付均未改四族玩法、历史模板、PC `module.js` 或 H5 各族 `bundle.js` | 可继续引用已有 PC 114/114、H5 18/18 的 HTTP 字节核对，以及浏览器实际加载核心脚本 PC 9/9、H5 9/9；本轮没有新增 HTTP 或点击观察。脚本可按原四族边界复用，仍不能用静态字节替代各族交互。 |
| H5 公共外壳与测速 | `_pages/h5/index.html` 改为点击后才绑定测速 iframe；`Htmls/net-test.html` 使用同源 jQuery，不探测外部参考站。公共脚本及各族资源不变。 | 复用 `cc5949e` 两布局、两档视口的测速独立复验 4/4：点击前不加载、打开后探测、关闭后停止并回原游戏。不得据此推断 430×932 首进偶发超时已修复。 |
| PC 公共入口与登录后外壳 | `e/Scripts/TestSpeedAI.js` 不再探测第三方；静态 `_pages/index.html` 字节不变，但 `a66a331` 在服务端按会员偏好渲染导航、排序弹层及首个可见游戏。 | 复用排序、重置、双账号隔离和冷登录 10/10，8 次本地测速、0 次站外请求。只认可该专项的动态行为，不声称登录后外壳响应逐字节不变，也不以此关闭 RIZ-1337 的刷新原站对照缺口。 |

核验记录：

- [Git 变更与 SHA-256 审计](../../capture-evidence/local-verification/member-family-asset-deltas-cc5949e-a66a331.json)
- [既有 HTTP 资源清单](../../capture-evidence/local-verification/member-family-assets-qa.json) · [既有浏览器核心脚本取证](../../capture-evidence/local-verification/member-family-browser-assets-qa.json)
- [H5 测速专项复验](../../capture-evidence/local-verification/member-h5-1330-frontend/cc5949e-speed-frontend3-retest/result.json) · [PC 排序与入口测速专项复验](../../capture-evidence/local-verification/member-pc-1293/riz1321-a66a331-frontend3-retest/result.json)

PC 四族快选模板同字节仍只是模板结论。H5 快选保存应另引用 [RIZ-1322 的双布局独立复验](../../capture-evidence/local-verification/member-h5-1295/riz1322-4bdf051-frontend3-retest.json)，不从本次测速或 PC 排序改动推断。

## 测试员3独立复验

针对交付 `2629064`，独立比对 `cc5949e^`、`cc5949e`、`a66a331` 和当前工作区：九款共 77 个不同游戏资源路径（含游戏壳）字节不变，随代码交付的静态文件仅改动表中三处公共资产。静态 PC 外壳及游戏目录未变，不代表 `/App/Index` 动态响应相同。

在仅回环的一次性仿真中重新执行资源探针：PC **114/114**、H5 **18/18**、公共脚本和样式 **9/9**，响应字节均与本地文件匹配。历史和 PC 快选模板可复用断言；四族 `module.js` 和四族 H5 `bundle.js` 分别互异，订单模板仍仅 type1/type2 同字节。已有核心脚本浏览器证据 PC/H5 各 **9/9**、H5 测速 **4/4**、PC 排序与隔离 **10/10** 的文件指纹均匹配，沿用原覆盖，不新增点击结果。

证据：[独立增量审计](../../capture-evidence/local-verification/riz1335-delta-tester3-Zv6rqNL7/result.json)、[本轮 HTTP 探针明细](../../capture-evidence/local-verification/riz1335-delta-tester3-Zv6rqNL7/http-assets.json)。本轮未验证登录后外壳响应字节、完整浏览器请求图或 H5 历史交互，不关闭原站对照与 430×932 偶发超时缺口。

前端 3 接回后在另一套一次性回环仿真复跑 [HTTP 探针](../../capture-evidence/local-verification/riz1335-delta-frontend3-handoff-retest/http-assets.json)，141 项全部通过，路径、路由和哈希清单与测试员 3 的输出一致。[交接复核记录](../../capture-evidence/local-verification/riz1335-delta-frontend3-handoff-retest/result.json)同时核对了 77 个未变游戏文件及三个变更公共资产的 Git 指纹；没有新增点击结果。
