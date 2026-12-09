#!/usr/bin/env python3
"""按模板字段逆向生成缺失接口的仿真 mock 数据。
只生成还不存在的文件，不覆盖已录制的真实数据。"""
import json, os, random
from pathlib import Path

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
random.seed(42)

def write_if_missing(rel, obj):
    fp = OUT / (rel + '.json')
    if fp.exists():
        print('  exists, skip:', rel)
        return False
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    print('  written:', rel)
    return True

def ok(data):
    return {'Status': 1, 'Data': data}

# ---------- 报表系列（Report/ProfitReport/TradingBackendReport 结构同构） ----------
def report_row(i, level=2):
    acct = 'zzk%d' % (100 + i)
    bet = random.randint(1000, 90000)
    cnt = random.randint(5, 200)
    hold_rate = random.choice([0, 5, 10, 20, 95])
    hold = round(bet * hold_rate / 100, 2)
    profit = round(random.uniform(-0.08, 0.05) * bet, 2)
    water = round(bet * 0.005, 2)
    return {
        'NodeId': 1000 + i, 'NodeLevel': level, 'NodeName': acct,
        'ChildId': 1000 + i, 'ChildType': 1, 'ChildAccount': acct, 'ChildNickname': 'demo' + str(i),
        'IsLink': True, 'MemberCount': random.randint(0, 30),
        'BetCount': cnt, 'BetMoney': bet,
        'ChildHoldMoney': hold, 'ChildHoldMoneyTurnOver': hold, 'ChildHoldMoneyTurnOverRate': hold_rate,
        'ChildProfitMoney': profit, 'ChildProfitMoneyTurnOver': profit,
        'ParentHoldMoney': hold, 'ParentHoldMoneyRate': hold_rate, 'ParentHoldMoneyTurnOver': hold,
        'ParentProfitMoney': profit, 'ParentProfitMoneyRate': round(profit / max(bet,1) * 100, 2),
        'ParentProfitMoneyFix': profit, 'ParentProfitMoneyTurnOver': profit,
        'ParentTotalProfitMoney': profit, 'ParentCrossHoldMoney': 0, 'ParentCrossHoldProfit': 0, 'ParentCrossHoldRate': 0,
        'ParentDiffWaterMoney': water, 'ParentOddsDiffMoney': 0,
        'MemberProfitMoney': -profit, 'MemberResultMoney': -profit, 'MemberWaterMoney': water,
        'ActualHoldRateHoldMoney': hold, 'ActualHoldRateHoldRate': hold_rate, 'ActualHoldRateProfitMoney': profit,
        'EarnOddsDiffMoney': 0, 'TradingBackendOddsDiffMoney': 0,
        'SelfSellAward': 0, 'SelfSellEarnWater': 0,
    }

def report_data(rows=12):
    return {
        'DataList': [report_row(i) for i in range(rows)],
        'PathInfo': {'NodeList': [], 'ReportName': '总账'},
        'ChildLevel': 2, 'NodeLevel': 1, 'ParentLevel': 0,
        'PageIndex': 1, 'PageSize': 20, 'RecordCount': rows, 'PageCount': 1,
    }

for ctrl in ('Report', 'ProfitReport', 'TradingBackendReport'):
    write_if_missing(ctrl + '/GetReportSummary', ok(report_data()))
    write_if_missing(ctrl + '/GetContributionSummery', ok(report_data(6)))
    write_if_missing(ctrl + '/GetLedgerSummary', ok(report_data(8)))
    if ctrl == 'TradingBackendReport':
        write_if_missing(ctrl + '/GetLedgerReport', ok(report_data(8)))

# GetPeriodData：期数维度
def period_rows(n=15):
    out = []
    for i in range(n):
        bet = random.randint(5000, 90000)
        profit = round(random.uniform(-0.1, 0.06) * bet, 2)
        out.append({
            'PeriodNo': 20261206001 + i, 'LogicDate': '2026-12-06',
            'BetCount': random.randint(50, 400), 'BetMoney': bet,
            'HoldMoney': round(bet * 0.1, 2), 'ProfitMoney': profit,
            'MemberResultMoney': -profit, 'WaterMoney': round(bet * 0.005, 2),
        })
    return out
for ctrl in ('Report', 'ProfitReport'):
    write_if_missing(ctrl + '/GetPeriodData', ok({'DataList': period_rows(), 'Details': period_rows(3)}))

# GetReportBetDetail：注单明细
def bet_detail_rows(n=20):
    out = []
    for i in range(n):
        money = random.choice([10, 20, 50, 100, 200, 500])
        odds = random.choice([1.98, 2.19, 9.9, 1.78])
        out.append({
            'BetId': 900000 + i, 'BetNoFullName': '冠军 大', 'BetNo': '2011',
            'BetTime': '2026-12-06 12:%02d:%02d' % (random.randint(0,59), random.randint(0,59)),
            'BetMoney': money, 'Odds': odds, 'ReturnWaterRate': 0.5,
            'Account': 'zzk%d' % random.randint(100, 600), 'GameName': '英国赛车',
            'PeriodNo': 20261206001 + random.randint(0, 10),
            'ResultMoney': round(random.choice([-1, 1]) * money * odds, 2),
            'CategoryName': '冠亚和', 'HandicapName': 'A盘', 'IsCancel': False, 'SettleStatus': 1,
        })
    return out
for ctrl in ('Report', 'ProfitReport', 'TradingBackendReport'):
    write_if_missing(ctrl + '/GetReportBetDetail', ok({'DataList': bet_detail_rows(), 'Details': bet_detail_rows(5), 'RecordCount': 20, 'PageCount': 1, 'PageIndex': 1}))
write_if_missing('Report/GetReportBetDetailSerial', ok({'DataList': bet_detail_rows(10)}))
write_if_missing('Report/GetReportDiscountBetDetail', ok({'DataList': bet_detail_rows(8)}))
write_if_missing('Report/GetReportDiscountSummary', ok(report_data(5)))
write_if_missing('Report/GetSellLedgerSummary', ok(report_data(6)))
write_if_missing('Report/GetSellReportDetail', ok({'DataList': bet_detail_rows(8)}))
write_if_missing('Report/GetSellReportSummary', ok(report_data(6)))

# ---------- 日志系列 ----------
login_logs = []
for i in range(20):
    login_logs.append({
        'ClientIp': '0.0.0.0', 'LoginTime': '2026-12-0%d %02d:%02d:%02d' % (random.randint(1,6), random.randint(0,23), random.randint(0,59), random.randint(0,59)),
        'LogoutTime': '2026-12-0%d %02d:%02d:%02d' % (random.randint(1,6), random.randint(0,23), random.randint(0,59), random.randint(0,59)),
        'LogoutReason': random.choice(['正常登出', '超时', '']),
    })
log_data = {'Data': login_logs, 'Details': login_logs, 'RecordCount': 20, 'PageCount': 1, 'PageIndex': 1}
write_if_missing('Member/GetLoginLog', ok(log_data))
write_if_missing('Operator/GetLoginLog', ok(log_data))

manage_logs = []
for i in range(15):
    manage_logs.append({
        'Description': random.choice(['修改会员额度', '新增下级代理', '调整赔率', '修改密码', '停用会员']),
        'BeforeDescription': '额度 100000', 'AfterDescription': '额度 200000',
        'OperatorAccount': 'demo001', 'OperatorLevel': 1,
        'CreatedIp': '0.0.0.0', 'CreatedTime': '2026-12-0%d 10:%02d:00' % (random.randint(1,6), random.randint(0,59)),
    })
write_if_missing('Member/GetManageLog', ok({'Data': manage_logs, 'Details': manage_logs, 'RecordCount': 15, 'PageCount': 1, 'PageIndex': 1}))

# ---------- Monitor 注单明细 ----------
def monitor_bets(n=18):
    out = []
    for i in range(n):
        money = random.choice([10, 20, 50, 100, 200])
        out.append({
            'BetId': 800000 + i, 'Account': 'zzk%d' % random.randint(100, 600),
            'GameId': 2001, 'GameName': '英国赛车',
            'BetNoFullName': random.choice(['冠军 大', '冠军 小', '亚军 单', '第三名 1', '冠亚和 大']),
            'BetMoney': money, 'Odds': random.choice([1.98, 2.19, 9.9]),
            'BetTime': '2026-12-06 12:%02d:%02d' % (random.randint(0,59), random.randint(0,59)),
            'HoldMoney': money, 'HoldRate': 95, 'ReturnWaterRate': 0.5,
            'OddsExtension': '', 'Proxies': 'demo001', 'IsChecked': False,
        })
    return out
write_if_missing('Monitor/GetBetList', ok({'BetList': monitor_bets(), 'GameList': [], 'Details': monitor_bets(5), 'RecordCount': 18, 'PageCount': 1}))
write_if_missing('Monitor/GetRealBetList', ok({'BetList': monitor_bets(10), 'RealBetList': monitor_bets(10), 'Details': monitor_bets(5)}))
write_if_missing('Monitor/GetLatestOddsChanged', ok({'Details': [], 'OddsChangedList': []}))
write_if_missing('Monitor/GetQuickOdds', ok({'RowItems': [201,202,203,204,205,206,207,208,209,210], 'BetItems': [201,202,301,302], 'OpenSelectedBetNo': [], 'DrawSelectedBetNo': [], 'QuickOdds': 1.98}))
write_if_missing('Monitor/GetSellOddsAndWater', ok({'SellOdds': 1.98, 'Water': 0.5, 'Details': []}))

# ---------- Operator 编辑弹窗 ----------
write_if_missing('Operator/GetOperatorData', ok({
    'Account': 'operator01', 'FirstName': 'demo', 'LastName': 'op', 'MemberId': 101,
    'Telephone': '', 'Remark': '', 'HideDigits': 0,
    'Games': [{'GameId': 2001, 'GameName': '英国赛车', 'IsChecked': True}],
    'Groups': [{'GroupId': 1, 'GroupName': '默认组', 'IsChecked': True}],
}))
write_if_missing('Operator/GetOperatorGroupData', ok({'GroupName': '默认组', 'Privileges': [], 'Details': []}))
write_if_missing('Operator/GetPrivilegeList', ok({'Privileges': [], 'Details': [], 'Data': []}))

# ---------- Setting 其他 ----------
write_if_missing('SettingExtra/GetExtraSetting', ok({
    'CompanyReportQueryLimitDays': 45, 'MiddleReportQueryLimitDays': 45,
    'IsUseSafePassword': False, 'MemberLockForNonLoginDays': 0,
}))
write_if_missing('SettingOddsReduce/GetSettingOddsAutoReduce', ok({'Details': [], 'Main': [], 'SettingOddsAutoReduce': []}))
write_if_missing('SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce', ok({'Details': [], 'Details1': [], 'Details2': [], 'Main': []}))

# ---------- 会员其他弹窗 ----------
write_if_missing('Member/GetActualHoldRate', ok({'Details': [], 'ActualHoldRate': 0, 'HoldRateList': []}))
write_if_missing('Member/GetHoldMoneyDiscount', ok({'Details': [], 'DiscountList': []}))
write_if_missing('Member/GetLimitWaterSetting', ok({'Details': [], 'LimitWaterList': []}))
write_if_missing('Member/GetOddsGapSetting', ok({'Details': [], 'OddsGapList': []}))
write_if_missing('Member/GetSaveDraw', ok({'Details': [], 'SaveDrawList': []}))
write_if_missing('Member/GetSaveDrawLog', ok({'Details': [], 'RecordCount': 0, 'PageCount': 1}))
write_if_missing('Member/GetGaQrCode', ok({'QrCodeUrl': '', 'Secret': 'DEMOSECRET', 'Data': ''}))
write_if_missing('Member/GetSafeCodeNonce', ok({'Nonce': 'demo nonce', 'Data': 'demo'}))

# ---------- SubCompany / App ----------
write_if_missing('SubCompany/GetNoSettingSubCompanies', ok({'Details': [], 'Data': []}))
write_if_missing('App/GetPackageBets', ok({'Details': [], 'PackageBets': [], 'Data': []}))
write_if_missing('App/Rule', ok({'Rule': '', 'Content': '', 'Data': ''}))
write_if_missing('Stat/SellDetailInitial', ok({'Details': [], 'Datas': [], 'SellDetails': []}))

print('done')
