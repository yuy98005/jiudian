# A5 赔率波动 / 自动降赔逻辑审计

## 结论

- 真实证据中的同一游戏、同一 BetNo 多次赔率观测：**0 组发生变化 / 1270 组总数**；本地审计据此判定：没有证据支持“期内/跨期种子随机波动”。
- 已抓到的子分公司自动跳水配置全部 `IsEnabled=0`；总公司 `GetSettingOddsReduce/GetSettingOddsAutoReduce` 在本账号证据中均为 `参数错误(2)`，没有成功配置样本。
- `非营业时间(4-8)` 是账号级“允许自动降赔”配置相关约束/提示（服务端是否强制未取证），不是赔率计算输入；会员游戏规则页的游戏营业时间为 `09:00-04:00`，二者不能混用。
- 本地复刻范围：取消种子伪随机 ±1.5% 赔率波动，保持同一 BetNo 在无人工/自动调赔事件时跨期稳定；保留真实存在的人工调赔接口 /Monitor/UpdateOdds 覆盖语义；自动跳水接口保持 Main+Details 原始 schema，Details1/2 仅作前端渲染派生；自动降赔在默认证据配置下视为停用，不额外制造赔率变化
- 不实现范围：未实现累计占成阶梯降赔推测算法（真实后端公式无成功证据）；未实现两面/遗漏/连出降赔推测算法（仅有表单与默认值，无成功配置或赔率前后对照证据）；未把 4-8 点账号配置约束当作赔率计算条件

## 本地赔率行为探针（current_odds 兜底路径）

- game `2001` BetNo `200103`：期号1 `42.4782` / 期号2 `42.4782` / stable=`True`
- game `2001` BetNo `200104`：期号1 `21.2782` / 期号2 `21.2782` / stable=`True`
- game `2001` BetNo `200201`：期号1 `2.1982` / 期号2 `2.1982` / stable=`True`
- game `2001` BetNo `200301`：期号1 `1.7817` / 期号2 `1.7817` / stable=`True`
- 有效 type1 API 赔率（真实蓝图优先）：`200103`=42.113, `200104`=42.113, `200201`=2.1982, `200301`=1.7817

## 真实赔率稳定性扫描

- 扫描响应文件：GetBetData `189`，Monitor/GetPageInit `43`。
- 赔率行观测总数：`11478`。
- 未发现同一 endpoint/game/BetNo 的赔率值变化样例。

## 自动降赔配置证据

- `capture-evidence/agent-2202-oddsreduce2-b6/bodies/2c3dc3b7212b69d6e9417953880e538403b835b199959407128fc7b8285964f2`：Status `1`，IsEnabled `0`，Main `2` 条，Details `26` 条；首条 Main `{'MarketCategoryId': 4011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-2300-oddsreduce2-route-b1/bodies/e662b10b8464d53407b6527ba0c5c9dc5fddc65cffb885c5b4f9a81ba4b55dfb`：Status `1`，IsEnabled `0`，Main `2` 条，Details `20` 条；首条 Main `{'MarketCategoryId': 13001, 'HoldMoney': 5000, 'OddsReduce': 0.05}`。
- `capture-evidence/agent-pc-complete2/bodies/8449218eb01d290587fc2c4a24bd617386d3c47c1764201b6a4cde57f40bae6e`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 2011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-pc-full/bodies/8449218eb01d290587fc2c4a24bd617386d3c47c1764201b6a4cde57f40bae6e`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 2011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/8449218eb01d290587fc2c4a24bd617386d3c47c1764201b6a4cde57f40bae6e`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 2011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/ce8e35b46d0a2bda27ba1192809afc6b5bf9e689585e4280f9a57e93bd362263`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 2011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/de8fc06627cca73decf4d3baa0d2a445794350ffb01288c971380dd4717d24b2`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 2011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/bde1fb6811200da9b8ed3632868831e186a62fb908a75c4f049f8a7c71d3adf9`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 1011, 'HoldMoney': 25555, 'OddsReduce': 0.3}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/a16ce97442e7f48eb4396575ce197be0225c19e2f438f3353d057f79f149a7b6`：Status `1`，IsEnabled `0`，Main `2` 条，Details `16` 条；首条 Main `{'MarketCategoryId': 1011, 'HoldMoney': 25555, 'OddsReduce': 0.3}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/2c3dc3b7212b69d6e9417953880e538403b835b199959407128fc7b8285964f2`：Status `1`，IsEnabled `0`，Main `2` 条，Details `26` 条；首条 Main `{'MarketCategoryId': 4011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/7a480e634efe3a7b4e6fc7ff4878edd1fa7777795f07427ae52820c789aa5441`：Status `1`，IsEnabled `0`，Main `2` 条，Details `26` 条；首条 Main `{'MarketCategoryId': 4011, 'HoldMoney': 25555, 'OddsReduce': 0.03}`。
- `capture-evidence/agent-setting-oddsreduce2-9games-b9/bodies/e662b10b8464d53407b6527ba0c5c9dc5fddc65cffb885c5b4f9a81ba4b55dfb`：Status `1`，IsEnabled `0`，Main `2` 条，Details `20` 条；首条 Main `{'MarketCategoryId': 13001, 'HoldMoney': 5000, 'OddsReduce': 0.05}`。

## 前端静态规则证据

- `daxin-static/analysis/module_2001.js:171`：$.alert("<p>1. 可以在非营业时间(4-8)强制关闭自动降赔功能</p><p>2. 如果要在营业时间关闭此功能，需要一级代理所有游戏自动跳水设置都停用</p>", {
- `daxin-static/analysis/module_2001.js:417`：if (!i.IsAllowAutoReduceOdds) return ValdiateError("是否允许自动降赔尚未设置"), !1;
- `daxin-static/analysis/module_2001.js:418`：if ("1" === i.IsAllowAutoReduceOdds && "1" !== i.IsAllowAdjustOdds) return ValdiateError("若要允许公司自动降赔，也需允许公司调控赔率"), !1
- `daxin-static/analysis/app_2001.js:2079`：oddsreduce: function(e) {
- `daxin-static/analysis/app_2001.js:2091`：}), e.Data.Details1 = n, e.Data.Details2 = a, delete e.Data.Details, e
- 会员规则 `game2001.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每3分钟开奖一次，每天共开奖380期。
- 会员规则 `game2002.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每75秒开奖一次，每天共开奖912期。
- 会员规则 `game2003.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每5分钟开奖一次，每天共开奖229期。
- 会员规则 `game2102.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每3分钟开奖一次，每天共开奖380期。
- 会员规则 `game2103.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每75秒开奖一次，每天共开奖912期。
- 会员规则 `game2202.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每3分钟开奖一次，每天共开奖380期。
- 会员规则 `game2203.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每75秒开奖一次，每天共开奖912期。
- 会员规则 `game2300.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每3分钟开奖一次，每天共开奖380期。
- 会员规则 `game2301.html`：营业时间为北京时间(GMT+8)每天上午09:00:00到凌晨04:00:00，每75秒开奖一次，每天共开奖912期。
- 会员规则 `game2001.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2002.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2003.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2102.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2103.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2202.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2203.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2300.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。
- 会员规则 `game2301.html` 赔率声明：所有号码赔率将不时浮动，派彩时的赔率将以确认投注时之赔率为准。

## 遗留风险

- A3 已补齐 type1 真实 GetBetData 蓝图；current_odds/base_odds 仍仅作旧蓝图缺失时兜底，不应再作为 type1 冠亚和有效赔率来源
- 若后续取得 IsEnabled=1 的真实配置与赔率前后对照，应补充真实算法后再启用自动降赔引擎
- 营业时间 4-8 的准确语义是一级代理账号授权管理约束，当前本地三端没有完整上级公司权限链，不宜硬编码拦截
