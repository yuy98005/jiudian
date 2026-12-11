# RIZ-1286 管理端个人中心静态模板交付复核

复核前端提交 `e8b069e` 的 `--suite personal`。使用既有本机归档，不重新抓取真实站。运行中的隔离 group1 管理端仅接收四个固定模板路径的 GET，不登录、不跟随重定向、不访问业务接口。证据记录 checkout 和响应哈希，未核验服务进程的构建哈希。

| 模板 | 归档与本地文件 | group1 响应 |
| --- | --- | --- |
| 修改密码 `/Htmls/password.html` | 仅 UTF-8 BOM 差异 | HTTP 200 `text/html`，与本地逐字节一致 |
| 安全设置 `/g/Htmls/SecurityInfo/securityinfo.html` | 仅 UTF-8 BOM 差异 | 同上 |
| OTP 绑定 `/Htmls/BindOTP/bindOTP.html` | 仅 UTF-8 BOM 差异 | 同上 |
| 安全码设定 `/Htmls/SetUserSafePassword/SetUserSafePassword.html` | 仅 UTF-8 BOM 差异 | 同上 |

复核 **4/4**；前端对照工具和测试员校验工具计算的源文件 SHA-256 一致。证据在 `capture-evidence/local-verification/riz-1286-personal-tester1-20261211T170926Z/`，包括 `archive-parity.json` 和 `group1-delivery.json`。JSON 仅保留路径、状态、MIME、校验值与结论，不保存响应正文。

复跑（输出路径须是尚不存在的文件）：

```sh
python3 daxin-frontend/verify_settings_templates.py --suite personal --output /tmp/riz-1286-archive.json
python3 tools/verify_admin_personal_template_delivery.py /tmp/riz-1286-group1.json
```

这次完成的是静态模板交付复核，不算菜单点击、事件绑定、权限分支或写入验收。RIZ-1286 已记录的自降赔率、杂项和公司身份等接口差异不受本次结论影响。

## 修改密码菜单后续复核

`python3 tools/verify_admin_password_menu.py <新证据目录>`：在 group1 用原页面登录（无测试垫片），点击「个人中心 → 修改密码」，确认浏览器实际加载的模板为 HTTP 200 且响应字节与上面的本地模板一致。给三个密码字段填纯测试占位值，点击「重置」后均清空，再用菜单回到「个人资讯」，确认基本信息重新显示且密码表单退出。只保存清空后遮罩的表单截图，不截图个人资料，不记录字段值。

结果通过，未点击提交、未触发业务写请求或页面异常。证据：`capture-evidence/local-verification/riz-1286-password-menu-20261211T172144Z/` 下的 `result.json` 与 `password-after-reset.png`。该次点击证据只验修改密码模板、重置和回跳；安全码设定、OTP 和安全设置仍只纳入上一节静态结果，未在该次复测实际修改配置。
