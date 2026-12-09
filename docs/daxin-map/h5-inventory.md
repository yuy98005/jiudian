# 会员 H5 资产与路由清单

来源：`capture-evidence/member-h5-deep`。

## 总览

- `index_entries`：815
- `responses`：445
- `page_snapshots`：133
- `screenshots`：10
- `games`：9
- `unique_route_paths`：14
- `api_paths`：6
- `asset_files`：161

## 本地状态

- **未实现**：本地 `18084` 没有 `/Areas/H5/*`、`/H5/*` 路由，当前全部 404。

## 路由（9 游戏共用结构）

- `*`
- `/WeekStatDate`
- `/WeekStatDetail`
- `/bet`
- `/doubledragons`
- `/info`
- `/quickselect`
- `/result`
- `/rule`
- `/settle`
- `/unsettle`
- `/waybet`
- `/waybetmodel/:SettingId/:WayBetId?/:Index?`
- `/weekstat`

## 真实 H5 API

| API | 命中 |
|---|---:|
| `//(S(v1axt5qdwvsn0ygtgdoerw3a))/H5/App/Index` | 1 |
| `/H5/App/Index` | 19 |
| `/H5/Member/DoLogin` | 1 |
| `/H5/Member/GetAgreement` | 1 |
| `/H5/Member/GetLoginNonce` | 1 |
| `/H5/Member/Login` | 2 |

## 实现顺序

1. 静态资产层：`/Areas/H5/Scripts`、`/Areas/H5/Styles`、`/Areas/H5/Images`，直接服务真实抓包资产。
2. 壳层：`/H5/Member/Login`、`GetAgreement`、`App/Index`，保持 cookieless session 路径。
3. API 兼容层：优先 `GetLoginNonce/DoLogin/GetAgreement`、下注、账户、结果、方式投。
4. 9 游戏路由：先 2001 全链路，再按 GameType 复制。
5. 截图基线：真实 H5 已有截图，本地必须补同路由、同设备尺寸截图。

## 风险

- H5 是 Vue2.6.11 + Vant2.9.4 + webpack bundle，不能当 PC jQuery 页面处理。
- 真实 H5 使用 `/Areas/H5` MVC Area 与 `/H5/...` 接口，本地必须同时模拟路由和 session。
- 本地没有 H5 截图基线，不能声称视觉已对齐。
