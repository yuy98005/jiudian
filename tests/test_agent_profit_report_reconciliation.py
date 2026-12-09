#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C1 profit_report 数值对账：种入已知注单，逐接口核对共享计算链。"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

STATE = sim.STATE_FILE
BETS = sim.BETS_FILE
Q = {'startDate': '2026-12-05', 'endDate': '2026-12-05', 'gameIds': '2102', 'settleStatus': '1'}
ACCOUNT = 'c1profitmember'


def read(fp):
    with open(fp, 'rb') as f:
        return f.read()


def write(fp, data):
    with open(fp, 'wb') as f:
        f.write(data)


def seed():
    state = json.loads(read(STATE).decode('utf-8'))
    bets = json.loads(read(BETS).decode('utf-8'))
    state.setdefault('finance', {})['report_hold_rate'] = 0.2
    state['finance']['report_member_water_rate'] = 0.5
    base = {
        'GameId': 2102, 'GameName': '英国时时彩', 'EventName': '英国时时彩', 'PeriodNo': '20261205001',
        'BetNo': '1011', 'BetNoFullName': '第一球 大', 'BetNoName': '第一球 大', 'Odds': 2.0,
        'Account': ACCOUNT, 'BetStatus': 1, 'IsCancel': False, 'IsPrint': False, 'FailReason': '',
        'ChildItem': [], 'SettleStatus': 1, 'SettleTime': '2026-12-05 10:10:00',
    }
    win = dict(base, BetId=991201, BetMoney=20.0, BetTime='2026-12-05 10:00:00', ResultMoney=40.0, ResultStatus='赢', MemberProfitMoney=20.0)
    lose = dict(base, BetId=991202, BetMoney=10.0, BetTime='2026-12-05 10:01:00', ResultMoney=0.0, ResultStatus='输', MemberProfitMoney=-10.0)
    cancel = dict(base, BetId=991203, BetMoney=999.0, BetTime='2026-12-05 10:02:00', ResultMoney=0.0, ResultStatus='注销', MemberProfitMoney=0.0, IsCancel=True)
    # 已注销不参与盈亏报表主口径。
    bets = [x for x in bets if x.get('BetId') not in (991201, 991202, 991203)] + [win, lose]
    write(STATE, json.dumps(state, ensure_ascii=False).encode('utf-8'))
    write(BETS, json.dumps(bets, ensure_ascii=False).encode('utf-8'))
    return win, lose


def row_for(rows, account=ACCOUNT):
    for row in rows:
        if row.get('ChildAccount') == account or row.get('ParentAccount') == account:
            return row
    raise AssertionError('missing account row: %r' % rows)


def main():
    old_state, old_bets = read(STATE), read(BETS)
    try:
        seed()
        init = sim.api_profit_report_init({})['Data']
        assert init['LimitDays'] == 30
        assert len(init['Games']) == 9 and init['EnabledProfitReportStatus'] == 0
        assert init['IsTradingBackendFieldsVisible'] is False

        summary = sim.api_profit_report_summary(Q)['Data']
        row = row_for(summary['DataList'])
        assert row['BetCount'] == 2 and row['BetMoney'] == 30.0
        assert row['MemberProfitMoney'] == 10.0
        assert row['SelfHoldMoney'] == 6.0
        assert row['SelfHoldProfitMoney'] == -2.0
        assert row['SelfPayProfitMoney'] == -8.0
        total = summary['DataList'][-1]
        assert total['BetMoney'] == 30.0 and total['MemberProfitMoney'] == 10.0

        member = sim.api_profit_member_summary(dict(Q, parentid=row['ChildId']))['Data']
        day = member['DataList'][0]
        assert day['ReportDay'] == '2026-12-05' and day['BetCount'] == 2
        assert day['BetMoney'] == 30.0 and day['MemberProfitMoney'] == 10.0

        detail = sim.api_profit_bet_detail(dict(Q, parentid=row['ChildId']))['Data']
        assert detail['RecordCount'] == 2 and len(detail['DataList']) == 4
        assert sorted(x['BetId'] for x in detail['DataList'][:2]) == [991201, 991202]
        assert detail['DataList'][-1]['BetMoney'] == 30.0
        assert detail['DataList'][-1]['MemberProfitMoney'] == 10.0
        assert detail['LevelLow'] == 11 and detail['LevelHigh'] == 2

        ledger = sim.api_profit_ledger_summary(dict(Q, reportType='1'))['Data']
        lrow = ledger['DataList'][0]
        assert lrow['CategoryName'] == '第一球' and lrow['BetMoney'] == 30.0
        assert lrow['MemberProfitMoney'] == 10.0 and lrow['SelfHoldProfitMoney'] == -2.0

        larger = sim.api_profit_ledger_summary(dict(Q, reportType='2', ledgerlargerid='1'))['Data']
        larger_row = row_for(larger['DataList'])
        assert larger_row['BetMoney'] == 30.0 and larger_row['MemberResultMoney'] == 40.0
        assert larger_row['MemberWaterMoney'] == 0.15 and larger_row['ParentProfitMoney'] == -2.0

        myhold = sim.api_profit_report_summary(dict(Q, reportType='3'))['Data']
        # myhold 与总账共用 GetReportSummary；模板读取 Parent* 口径，接口补出同值字段。
        mrow = row_for(myhold['DataList'])
        assert mrow['BetMoney'] == 30.0 and mrow['SelfHoldProfitMoney'] == -2.0

        contribution = sim.api_profit_contribution(dict(Q, reportType='7'))['Data']
        crow = row_for(contribution['DataList'])
        assert crow['HoldMoney'] == 6.0 and crow['ContributionProfitMoney'] == -2.0
        assert crow['ContributionPercent'] == 100.0
        print('PASS profit_report reconciliation')
    finally:
        write(STATE, old_state)
        write(BETS, old_bets)


if __name__ == '__main__':
    main()
