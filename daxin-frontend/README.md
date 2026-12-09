# 大信后台前端（独立运行版）

从 kkf2258.net 镜像的后台前端，**完全本地运行**，后端接口全部 mock。
与真实站点零交互——里面点任何按钮（包括保存/新增/删除）都不会请求真实服务器。

## 启动

```bash
cd /opt/workspaces/other-project/daxin-frontend
python3 server.py          # 默认端口 18082，PORT 环境变量可改
```

访问 `http://<ip>:18082/`：

1. 入口页输任意安全码 → 测速页
2. 测速页点任意线路 → 登录页
3. 登录页输**任意账号密码** → 后台首页

## 目录结构

```
server.py            mock 服务器（静态 + 页面路由 + API 分发，纯 stdlib）
build_pages.py       页面构建（从镜像快照生成 _pages）
webroot/
  _pages/            页面模板（入口/测速/登录/后台shell/游戏iframe）
  Scripts|Htmls|Styles|Images/    公司端静态资源（原始路径）
  g/Scripts|Htmls|.../            游戏端(2001)静态资源
mock/data/           接口 mock 数据（按 /控制器/方法.json 存放）
```

## 架构要点

- **两个 SPA**：公司端 shell（`/Scripts`）+ 游戏端 iframe（`/g/Scripts`），
  shell 菜单点击通过 `emit("change_hash")` 跨 frame 驱动 iframe 路由。
- **模板引擎**：artTemplate 风格，`/Htmls/**/*.html` 按需加载；
  模块 JS 按需 require（`use="Xxx/yyy"` → `/Scripts/Xxx/yyy.js`）。
- **API 约定**：`{Status, Data}` JSON。Status: 1 成功 / 2 业务提示 / 3 跳登录 / 5 验证码 / 8 安全密码。
- **静态路由**：游戏 iframe 内请求的 `/Htmls`、`/Scripts` 按 Referer 分流到 `g/` 目录。
- **mock 查找顺序**：`mock/data/<路径>.json` → 去 `/g/` 前缀再查 → 大小写兜底 → 通用空成功结构。

## 对接真实后端

把 `server.py` 的 `mock_api` 换成反向代理/真实实现即可，前端零改动。
接口清单见 `docs/api-contract.md`；数据结构参考 `mock/data/*.json`
（大部分为真实站点录制的脱敏数据）。

## mock 数据现状

- 已录制真实结构（脱敏）：公告、管理员、会员列表、即时注单、盈亏统计、
  操盘记录、开奖结果、跟投、系统设置等 40+ 接口
- 手写结构：GetMemberSetting（新增/编辑会员）等少数接口
- 写操作（保存/新增/删除）：返回通用成功，不落库
