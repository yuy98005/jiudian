# WO-06 会员 H5 壳层与静态资产启动

## 工作目录
`/opt/workspaces/other-project`

## 目标
把真实 H5 抓包资产变成本地可运行的 H5 会员端，先打通登录/协议/主壳/静态资产，再做 9 游戏路由。

## 必读
- `PROJECT-NOTES.md`
- `.devin/skills/daxin-accounts/SKILL.md`
- `docs/daxin-map/h5-inventory.json/md`
- `capture-evidence/member-h5-deep/`
- `capture-evidence/member-h5/`

## 允许修改
- 新增 `daxin-member/webroot/Areas/H5/...` 或独立 `daxin-member-h5/` 工程；
- 新增 `tools/build_h5_assets.py`；
- 新增 `tools/verify_h5_runtime.py`；
- 新增 `capture-evidence/local-verification/h5-*` 证据；
- 必要时修改 `daxin-member/server.py`，但必须先说明路由/静态服务改动。

不要改 PC `game-assets`、`shared/sim.py` 的 PC 行为、`verification-status.json`、`alignment-inventory.json`、`PROJECT-NOTES.md`。

## 实施顺序
1. 静态资产层：从 `member-h5-deep` 的 bodies 还原 `/Areas/H5/Scripts`、`Styles`、`Images`。
2. 壳层：`/H5/Member/Login`、`GetAgreement`、`App/Index`，保留 cookieless session 路径。
3. 登录 API：`GetLoginNonce`、`DoLogin`、`GetAgreement`，使用本地 mock，不登真实站。
4. 主壳 Vue2.6.11 + Vant2.9.4 加载成功，截图。
5. 先做 2001 `/bet`、`/result`、`/unsettle`、`/settle`，再扩 9 游戏。

## 验收
- 本地 H5 登录/协议/主壳可打开；
- 浏览器无 pageerror、无本地 4xx/5xx；
- 静态资产版本与真实 H5 证据一致；
- 至少 2001 下注页真实渲染；
- 截图证据写入 `capture-evidence/local-verification/h5-*`。

## 边界
- 不安装 Node/Vue/webpack；直接服务真实 H5 构建产物。
- 不访问真实站。
- 临时文件只放 `/opt/ops/tmp/`。
- 全程中文回复。
