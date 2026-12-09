# B9 代理端 setting.* 权限边界账

生成：`tools/build_agent_setting_permission_boundary_b9.py`

当前 persona：一级代理/中間商 `Level=2`、`IsAllowAutoReduceOdds=1`、`IsAllowSell=0`。

| 模块 | 菜单可见 | 边界/结论 | B9 取证结果 |
|---|---:|---|---|
| `setting.basic` | 否 | `permission_boundary_level1_or_hidden` | 未重复扫描；既有可读证据为业务错误，无真实成功 schema |
| `setting.betlimit` | 否 | `permission_boundary_level0_or_level1` | 未扫描；当前 Level=2 菜单不渲染该入口 |
| `setting.odds` | 否 | `permission_boundary_level0_or_level1` | 未扫描；当前 Level=2 菜单不渲染该入口 |
| `setting.oddsdrop` | 否 | `permission_boundary_level1` | 未扫描；当前 Level=2 菜单不渲染该入口 |
| `setting.oddsreduce` | 否 | `permission_boundary_level1` | 未扫描；当前 Level=2 菜单不渲染该入口 |
| `setting.oddsreduce2` | 是 | `authorized_for_current_persona` | 真实成功 9/9 |
| `setting.other` | 否 | `permission_boundary_level1_or_level0_extra_menu` | 未重复扫描；既有 type4 可读证据为业务错误，无真实成功 schema |
| `setting.sell` | 否 | `menu_hidden_but_read_api_success` | 真实成功 9/9 |

## 关键裁决

- `oddsreduce2` 是当前 Level=2 persona 唯一菜单可见且已九游戏真实成功的设置页。
- `sell` 菜单因 `IsAllowSell=0` 隐藏，但真实页面流程 GET 九游戏均成功；菜单隐藏不能冒充服务端权限拒绝。
- 其余六项无当前 persona 真实成功 schema；旧的“账号已退出/锁定”响应只是风控噪音，不作为权限结论。basic 已回写真实业务错误；betlimit/odds/oddsdrop/oddsreduce/other 的 type1/type2 通用 mock 仍是历史占位，不能当作真实成功证据。

机器可读明细见 `agent-setting-permission-boundary-b9.json`。
