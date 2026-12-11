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
