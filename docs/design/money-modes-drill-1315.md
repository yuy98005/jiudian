# RIZ-1315：信用与现金账务隔离演练

## 已验证

| 环境 / 场景 | 回读结果 |
|---|---|
| sim 信用开户与调整 | 开户额度 `100`，调至 `150` 后会员余额为 `150`；管理日志可读到「修改会员额度」 |
| sim 现金开户与调整 | 上级向现金会员记账 `100`，上级 `500 → 400`，存款流水记录会员、金额和余额。F5/F6 四项回归另覆盖提款、编辑额度不动现金余额和跨级权限 |
| sim 注单和查账 | 固定 2001 一期，两种账户各扣 `10`，确定输注后各退水 `0.09`。管理/代理报表明细的注额、未含水结果和退水与结算行一致，会员日历史与余额也能对上。报表的 `MemberResultMoney` 是未含水结果，本例 `-10`；`MemberProfitMoney` 含退水，本例 `-9.91` |
| sim 固定时钟跨日 | RIZ-1325 修复后，信用余额从 `140.09` 重置到配置额度 `150`，管理日志显示一条系统日重置；现金余额保持 `90.09`、无重置日志。旧账号优先用显式 `Credit`，无值才用 `Amount`；`0` 是有效额度。缺少日期标记的首次访问只初始化日期 |
| Go / 临时 PostgreSQL | 首次扫描只建日期标记。`23:59 → 00:01` 后信用余额 `10 → 100`，只有一条 `+90` 重置流水和日期引用；同日重跑 `0` 笔，现金保持 `10` 且无重置流水 |

## 验收边界

- sim 本轮调用业务 handler，不经过三端浏览器会话；管理与代理报表使用同一 sim 实现。共享环境的资金写入、会员余额/历史及管理/代理报表未统一到同一个后端，本轮未对共享路由做资金写入，不能作为三端发布对拍。
- 未核对次日额度 06:00 生效、现金负余额/授信边界、真实跨层级存取款及真实现金规则。无支付接入、无真实资金操作，不外推到原站。
- Go 仅验证日重置及流水，不当作 Go 开户、资金调整或发布路由已通过。母单仍需三端核对。sim 日重置写入现有会员管理日志，与余额及日期一起保存，不是 Go 的资金流水。

## 复跑

```bash
python3 -m unittest discover -s tests -p 'test_money_modes_1315.py' -v
python3 -m unittest discover -s tests -p 'test_f5_f6_moneytype_savedraw.py' -v
bash tools/verify_draw_recovery_1312.sh credit
```

原始输出：`capture-evidence/local-verification/riz1315-sim.log`、`capture-evidence/local-verification/riz1315-go.log`。Go 使用一次性私有 socket 数据库；sim 使用测试隔离文件。

修复后输出：`capture-evidence/local-verification/riz1325-sim-credit-reset.log`。显式修改旧账号额度会同步 `Credit` 和 `Amount`；未修改的旧账号保持原有优先级，与迁移工具对数值字段（包括 `0`）的优先级一致，不改迁移脚本。

测试员2独立复跑 `80d91b9`：跨日业务链 2/2、重置边界 5/5。首次接管只记日期、同日不重置、旧账户显式 `Credit` 优先、零额度有效，现金不受影响。复验日志：`capture-evidence/local-verification/riz1325-tester2-sim.log`、`capture-evidence/local-verification/riz1325-tester2-boundaries.log`。
