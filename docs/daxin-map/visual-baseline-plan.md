# 视觉基线与差异补拍计划

本计划由 `tools/visual_diff.py` 生成；只使用现有证据文件，不访问真实站、不重启本地服务。

## 1. 现有截图盘点

- 真实证据截图：91 张（唯一内容 79 张）；本地验证截图：527 张（唯一内容 524 张）。
- 真实截图类型：real_game_open 43、real_login_probe 2、real_named_route_unconfirmed 1、real_shell_nav 2、real_shell_open 43。
- 本地截图类型：local_context_probe 48、local_curated_route 5、local_entry 23、local_game_switch 18、local_page_audit_route 433。
- 注意：`alignment-inventory` 里的 `game_shot` 只是“打开某游戏后的整屏证据”，不能自动当成任意子路由的页面级视觉基线；必须语义确认 hash/标签相同后才可配对。
- 有 1 张真实截图文件名带路由但内容未经语义确认，标记为 `real_named_route_unconfirmed`，不参与自动配对。
- 发现 2 组真实截图文件名覆盖冲突；例如 `agent-pc-full/shots/pc-nav-_.png` 被 14 个不同导航名重复写入，现存图不能当作逐路由证据。

### 库存级可配对候选与结构性缺口

- 会员 PC 游戏“默认打开页”候选真实/本地配对覆盖 9/9；其中 2001/2102/2202/2300 已纳入代表页人工确认，其余仍需人工复核默认 hash。
  - 会员 2001 默认两面盘页：真实 `capture-evidence/member-pc/shots/pc-open.png` vs 本地 `capture-evidence/local-verification/member/2001/liangm.png`（representative_manual_confirmed）。
  - 会员 2002 默认两面盘页：真实 `capture-evidence/member-pc/shots/pc-game2002-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2002/liangm/page.png`（inferred_needs_manual_review）。
  - 会员 2003 默认两面盘页：真实 `capture-evidence/member-pc/shots/pc-game2003-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2003/liangm/page.png`（inferred_needs_manual_review）。
  - 会员 2102 默认整合页：真实 `capture-evidence/member-pc/shots/pc-game2102-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2102/zhengh/page.png`（representative_manual_confirmed）。
  - 会员 2103 默认整合页：真实 `capture-evidence/member-pc/shots/pc-game2103-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2103/zhengh/page.png`（inferred_needs_manual_review）。
  - 会员 2202 默认两面盘页：真实 `capture-evidence/member-pc/shots/pc-game2202-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2202/liangm/page.png`（representative_manual_confirmed）。
  - 会员 2203 默认两面盘页：真实 `capture-evidence/member-pc/shots/pc-game2203-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2203/liangm/page.png`（inferred_needs_manual_review）。
  - 会员 2300 默认整合页：真实 `capture-evidence/member-pc/shots/pc-game2300-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2300/zhengh/page.png`（representative_manual_confirmed）。
  - 会员 2301 默认整合页：真实 `capture-evidence/member-pc/shots/pc-game2301-open.png` vs 本地 `capture-evidence/local-verification/page-audit/member/2301/zhengh/page.png`（inferred_needs_manual_review）。
- 入口流程：本地有入口/测速/登录流程截图，但现有真实证据主要是 HTML/网络响应，缺同步骤真实整屏截图。另有 2 张 login probe 属于风控排查截图，不等同正常入口流程基线。
- H5：真实 H5 打开/游戏截图存在，但本地验证集没有 H5 截图，全部不能配对。
- 代理 PC：代理真实截图主要是游戏打开后的默认画面；本地大多是明确 hash 的子路由截图，二者不能自动按游戏号配对。
- 会员 PC 子路由：会员 page-audit 覆盖大量子路由，但真实侧目前只有游戏默认打开画面和少量被覆盖的导航截图，非默认子路由普遍缺真实基线。

## 2. 代表页配对总览

- 代表目标 9 个；语义可配对 4 个；已计算像素差异 4 个；缺真实基线 5 个；缺本地截图 0 个；无法比较 0 个。
- 结论只表示截图差异，不等于验收失败：期号、倒计时、开奖号码、余额、注单、公告和弹窗都属于动态噪声。

| 优先级 | 代表页 | 状态 | 指标 | 真实图 | 本地图 | 差异图 |
|---|---|---|---|---|---|---|
| P0 | 会员 2001 两面盘 | 视觉差异 | 差异像素 3.31%，平均色差 5.33 | `capture-evidence/member-pc/shots/pc-open.png` | `capture-evidence/local-verification/member/2001/liangm.png` | `capture-evidence/local-verification/visual-diff/member-2001-liangm.diff.png` |
| P0 | 会员 2001 冠亚军组合 | 缺真实基线 | — | `缺` | `capture-evidence/local-verification/member/2001/guany.png` | `—` |
| P0 | 会员 2001 方式投 | 缺真实基线 | — | `缺` | `capture-evidence/local-verification/member/2001/waybet.waybet.png` | `—` |
| P0 | 代理 2001 即时注单-冠亚和 | 缺真实基线 | — | `缺` | `capture-evidence/local-verification/agent/2001/monitor.monitor.png` | `—` |
| P0 | 代理 2001 账户列表 | 缺真实基线 | — | `缺` | `capture-evidence/local-verification/agent/2001/account.list.png` | `—` |
| P1 | 会员 2102 时时彩整合 | 视觉差异 | 差异像素 18.43%，平均色差 14.65 | `capture-evidence/member-pc/shots/pc-game2102-open.png` | `capture-evidence/local-verification/page-audit/member/2102/zhengh/page.png` | `capture-evidence/local-verification/visual-diff/member-2102-zhengh.diff.png` |
| P1 | 会员 2202 快乐彩两面盘 | 视觉差异 | 差异像素 79.57%，平均色差 60.58 | `capture-evidence/member-pc/shots/pc-game2202-open.png` | `capture-evidence/local-verification/page-audit/member/2202/liangm/page.png` | `capture-evidence/local-verification/visual-diff/member-2202-liangm.diff.png` |
| P1 | 会员 2300 快三整合 | 视觉差异 | 差异像素 14.69%，平均色差 12.37 | `capture-evidence/member-pc/shots/pc-game2300-open.png` | `capture-evidence/local-verification/page-audit/member/2300/zhengh/page.png` | `capture-evidence/local-verification/visual-diff/member-2300-zhengh.diff.png` |
| P1 | 会员 2300 鱼虾蟹骰宝 | 缺真实基线 | — | `缺` | `capture-evidence/local-verification/page-audit/member/2300/yuxx/page.png` | `—` |

## 3. 当前可配对页面

- **会员 2001 两面盘**：视觉差异；尺寸真实 1650x950 / 本地 1650x950；对齐方式 `same_size`；差异图 `capture-evidence/local-verification/visual-diff/member-2001-liangm.diff.png`。
  - 复核提示：初判布局骨架接近；差异集中在期号、开奖号码、账户余额、最新注单和两面长龙等动态数据。
- **会员 2102 时时彩整合**：视觉差异；尺寸真实 1650x950 / 本地 1650x950；对齐方式 `same_size`；差异图 `capture-evidence/local-verification/visual-diff/member-2102-zhengh.diff.png`。
  - 复核提示：真实图含测速弹窗而本地没有；两边均有参数错误弹窗。底层整合布局可粗略对比，精细验收需补拍无测速弹窗版本。
- **会员 2202 快乐彩两面盘**：视觉差异；尺寸真实 1650x950 / 本地 1650x950；对齐方式 `same_size`；差异图 `capture-evidence/local-verification/visual-diff/member-2202-liangm.diff.png`。
  - 复核提示：真实图处于封盘灰态，本地为开盘彩态；当前高差异主要由状态差异主导，不能直接解释为布局错误。
- **会员 2300 快三整合**：视觉差异；尺寸真实 1650x950 / 本地 1650x950；对齐方式 `same_size`；差异图 `capture-evidence/local-verification/visual-diff/member-2300-zhengh.diff.png`。
  - 复核提示：两边均有参数错误弹窗；快三整合骨架、右侧开奖结果和赔率区可比，差异主要来自期号、注单和开奖历史动态数据。

## 4. 缺基线清单

### 缺真实基线
- **P0 会员 2001 冠亚军组合**（member-2001-guany）：本地图 `capture-evidence/local-verification/member/2001/guany.png`；原因：现有真实截图只有游戏打开/导航级画面，没有确认停留在 guany hash 的页面级截图。
- **P0 会员 2001 方式投**（member-2001-waybet）：本地图 `capture-evidence/local-verification/member/2001/waybet.waybet.png`；原因：现有真实截图没有确认停留在 waybet.waybet hash 的页面级画面。
- **P0 代理 2001 即时注单-冠亚和**（agent-2001-monitor）：本地图 `capture-evidence/local-verification/agent/2001/monitor.monitor.png`；原因：真实 agent-game2001-open 是游戏打开后的默认跟投/公告类画面，不是 monitor.monitor。
- **P0 代理 2001 账户列表**（agent-2001-account-list）：本地图 `capture-evidence/local-verification/agent/2001/account.list.png`；原因：现有真实代理截图没有确认停留在 account.list hash 的页面级画面。
- **P1 会员 2300 鱼虾蟹骰宝**（member-2300-yuxx）：本地图 `capture-evidence/local-verification/page-audit/member/2300/yuxx/page.png`；原因：现有真实 2300 截图停留在整合页，没有鱼虾蟹骰宝子标签画面。

### 缺本地截图
- 代表页范围内无；但本地 page-audit 里若有新增路由，仍需按同一规则补页面级截图。

## 5. 补拍优先级

1. **P0 会员 2001 冠亚军组合、方式投**：真实站进入对应 hash 后整屏截图；本地已有对照图，不需要重拍本地。
2. **P0 代理 2001 即时注单-冠亚和、账户列表**：真实站必须从顶部菜单进入对应业务 hash 后截图；不能用游戏打开后的默认跟投/公告画面冒充。
3. **P1 会员 2300 鱼虾蟹骰宝**：真实站需点到 `yuxx` 子标签；现有 2300 真实图只是整合页。
4. **P1/P2 清理弹窗口径**：对含测速或参数错误弹窗的页面，未来补拍应同时记录“打开即拍”和“关闭弹窗后裸页面”两张，避免把弹窗差异误判成布局差异。
5. **P2 扩展到代理 2102/2202/2300 特色即时注单/账户页**：现有真实代理截图大多是游戏打开画面，不足以证明具体子路由。
6. **P2 全量扩展**：本地已有 page-audit 路由截图 433 张，可按本工具的 target 清单逐步扩展；但每次真实取证仍需遵守低频、单会话少敏感模块、抓完登出的风控纪律。

## 6. 复跑方法与结果口径

```bash
cd /opt/workspaces/other-project
python3 tools/visual_diff.py
```

- 输出 JSON：`docs/daxin-map/visual-diff-results.json`。
- 差异图：`capture-evidence/local-verification/visual-diff/*.diff.png`，红色像素为超过亮度阈值的差异点。
- 尺寸不一致时按左上角对齐并裁剪重叠区，JSON 的 `alignment` 会记录，不直接判失败。
- Pillow 不可用时工具不会安装依赖，只保留尺寸/哈希盘点并把像素比较标为“无法比较”。
- 动态业务数据会造成文字级差异；人工复核时优先看布局骨架、颜色块、图片缺失、字号和错位，不要把期号/余额/倒计时差异直接当缺陷。
