# RIZ-1498 英国快三显式点数名

分支 riz-1498-k3-explicit-labels 从干净基线 1a9d39bd20c7d8827dd4301c908a732ff53c3892 切出。产品及单测 006a9ec6c82b57cabd870478a56346b1490e45a3。

## 根因与证据

shared/systemlog_playtypes.json 的类型 4 只给点数类别 13001 命名。显式会员限额按 MarketTypeId 查名称，13101 等细项未命中，_member_limit_water_row 退回数字串。mapping.py 逐项检查 docs/data/game-catalog.json 中 2300 仅属 k3，bet_markets 的 13001 下 1300104–1300117 各唯一引用一个 setting_group，setting_groups 内 13101–13114 与 4点–17点双向唯一，详见 mapping.txt。仅在 2300 显式路径从 _handicap_catalog 补这些名称。新单测含 2301 显式同 ID、非点数、未知 99999 和原类别 13001 对照。

原 k3-limit-fallback-regression 的 seed.json、probe.py、run.sh 逐字节复用。两版均退出 0，原三例只对显式 C 要求结构和数值。新增测试套在未改产品的基线上退出 1，red.txt 首败为 13101 应为 4点。before.json、after.json 的三组 raw 全字段仅显式 14 个 MarketTypeName 改动。

|2300 夹具|基线中文点数|产品中文点数|产品 PC、H5 Layout_1、Layout_2|
|---|---|---|---|
|A 缺省|14/14|14/14|3/3|
|C 仅目录|14/14|14/14|3/3|
|C_override|0/14|14/14|3/3|

复用 verify-k3-569a690 的 page.py、page.sh、page-seed.json，扩到每版 9 个 Chromium 页面。原页面 A、C 只配 2001，显式另加 2300。每页 GET 200、Status 1，28 个 ID 各一行，赛车 0。API 取 ID，DOM 按顺序比名称、副名、三限和当前盘水。显式每页 28/28，三限 7、ID、ID+30000，C 水 1.75，A 0.25 未串入，其余 14 个数字名保留。缺省 A 0.85，目录 C 3.85。machine 内 original 和 override 各有 8 个其他游戏 × A/C 的 16 组函数对照，账号、游戏类型、盘号盘名、限制表和快选均相同。P10/P11 为 PC A/C，H10/H11 为布局一 A/C，H20/H21 为布局二 A/C。screens 含首屏和 H5 末屏。

私有网络仅 lo，临时归档、随机本机端口、合成账号与会话，禁 Go 同步和读取。网络记录均为允许的 GET，配置和 bets 哈希未变，仅会话变化。两版均观察到服务端 BrokenPipeError，个人资讯响应和 DOM 均完整。进程和临时目录已清理。首次回归缺归档外 net-test.html 参考件，见 missing-reference.txt。只读复制本机参考件到临时归档后 green.txt 为 38/38。未访问真实站、共享服务或数据库。原站限额口径未验，三军及围骰、全骰上限未定。未验 Go、真实登录、下注和写回。

## 复核

证据目录执行 python3 check.py 对照 check.txt。仓库根执行以下命令，O 为本目录绝对路径，重采时使用只复制脚本和两个 seed 的新目录。

```bash
python3 "$O/mapping.py"
for rev in 1a9d39bd20c7d8827dd4301c908a732ff53c3892 006a9ec6c82b57cabd870478a56346b1490e45a3; do
  label=before
  if [[ $rev == 006a9ec* ]]; then label=after; fi
  bash "$O/run.sh" "$rev" > "$O/$label.json"
  bash "$O/pages.sh" "$rev" "$label"
done
bash "$O/tests.sh" test_member_settings_write_flow test_member_quickselect_templates test_member_data_unity test_member_2001_playtypes test_member_game_rules test_member_entry_pages
(cd "$O" && python3 check.py)
```
