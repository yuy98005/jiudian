#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1489 报表可查天数按角色：公司 45 / 中间商 30，超范围服务端拒绝。

真实站 2026-12-16 实测（capture-evidence/real-site-survey-20261216/notes.md）：
管理端报表页「查询最近报表天数为 45 天」，一级代理报表页「30 天」，接口 /Report/GetReportLimitDays。
本测试只覆盖隔离 state 下的天数取值、可配性与四类报表分支的超范围拒绝，不访问任何服务。
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim, reporting

ROOT_ACCOUNT = 'zzk688888'          # 公司根账号（无上级）
AGENT_ACCOUNT = 'dx78132730'        # 一级代理（上级为公司根）
AGENT_ID = 4329962
MEMBER_ACCOUNT = 'huiyuan111'
DAY = '2026-12-08'


class ReportLimitDaysTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='report-limit-1489-', dir='/opt/ops/tmp')
        self.old_state = sim.STATE_FILE
        self.old_bets = sim.BETS_FILE
        sim.STATE_FILE = os.path.join(self.tmp, 'state.json')
        sim.BETS_FILE = os.path.join(self.tmp, 'bets.json')
        sim._save_json(sim.STATE_FILE, {'open': True, 'paused': False, 'balance': 1000, 'credit': 1000,
                                        'adjust': {}, 'finance': {'report_share_rate': 0.5}})
        base = {'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': '20261208001', 'BetNo': 203401,
                'BetNoFullName': '第三名 龙', 'BetNoName': '第三名 龙', 'Odds': 2.0, 'BetMoney': 100.0,
                'TotalBetMoney': 100.0, 'BetStatus': 1, 'IsCancel': False, 'Account': MEMBER_ACCOUNT,
                'MemberReturnWaterRate': 0.865, 'HandicapId': 1}
        sim._save_json(sim.BETS_FILE, [
            dict(base, BetId=910001, BetTime=DAY + ' 10:00:00', SettleStatus=1, ResultStatus='赢',
                 MemberProfitMoney=100.0, ResultMoney=200.0),
            # 未结算样本用未来期号，避免 settle_due_bets 按到点开奖把它结算掉。
            dict(base, BetId=910002, BetTime=DAY + ' 11:00:00', PeriodNo='29991231001',
                 SettleStatus=0, ResultStatus='-', BetMoney=40.0, TotalBetMoney=40.0),
        ])
        self.env = patch.dict(os.environ, {}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        for key in reporting.REPORT_LIMIT_DAYS_ENV.values():
            os.environ.pop(key, None)
        sim.STATE_FILE = self.old_state
        sim.BETS_FILE = self.old_bets
        shutil.rmtree(self.tmp, ignore_errors=True)

    def query(self, days, **extra):
        """构造跨度 days 天（含首尾）的查询；end 固定 DAY，start 往前推。"""
        import datetime
        end = datetime.date(*map(int, DAY.split('-')))
        start = end - datetime.timedelta(days=days - 1)
        q = {'startDate': [start.isoformat()], 'endDate': [end.isoformat()],
             'start': [start.isoformat()], 'end': [end.isoformat()],
             'gameIds': ['2001'], 'settleStatus': ['1']}
        q.update(extra)
        return q

    def set_config(self, company=None, middle=None):
        state = sim._load_json(sim.STATE_FILE, {})
        state['report_limit_days'] = {k: v for k, v in (('company', company), ('middle', middle)) if v is not None}
        sim._save_json(sim.STATE_FILE, state)

    # ---- 天数取值 ----

    def test_company_gets_45_and_agent_gets_30(self):
        company = sim.handle('/Report/GetReportLimitDays', {}, {}, game_id=2001, end='admin')
        agent = sim.handle('/Report/GetReportLimitDays', {'_local_memberid': [str(AGENT_ID)]}, {},
                           game_id=2001, end='agent')
        self.assertEqual((company['Status'], company['Data']['LimitDays']), (1, 45))
        self.assertEqual((agent['Status'], agent['Data']['LimitDays']), (1, 30))
        # 其它字段保持真实抓包契约
        for payload in (company, agent):
            data = payload['Data']
            self.assertEqual(len(data['Games']), 9)
            self.assertEqual(len(data['Last3Months']), 3)
            self.assertFalse(data['IsTradingBackendCompany'])
            self.assertFalse(data['IsAllowHoldMoneyDiscountReport'])

    def test_config_from_state_applies_without_restart(self):
        self.assertEqual(reporting.limit_days()['Data']['LimitDays'], 45)
        self.set_config(company=40, middle=20)
        self.assertEqual(reporting.limit_days()['Data']['LimitDays'], 40)
        self.assertEqual(reporting.limit_days({'_local_memberid': [str(AGENT_ID)]})['Data']['LimitDays'], 20)
        self.assertEqual(reporting.summary(self.query(41))['Status'], 2)
        self.assertEqual(reporting.summary(self.query(40))['Status'], 1)

    def test_env_override_and_invalid_values(self):
        os.environ[reporting.REPORT_LIMIT_DAYS_ENV['company']] = '30'
        self.assertEqual(reporting.limit_days()['Data']['LimitDays'], 30)
        os.environ.pop(reporting.REPORT_LIMIT_DAYS_ENV['company'])
        # 0 / 负数 / 非数字回落默认；超过真实站设置上限（45）按 45 截断。
        for bad in (0, -5, 'abc', None, 999):
            with self.subTest(bad=bad):
                self.set_config(company=bad, middle=bad)
                self.assertEqual(reporting.limit_days()['Data']['LimitDays'], 45)

    # ---- 超范围拒绝 ----

    def test_company_boundary_45_days(self):
        self.assertEqual(reporting.summary(self.query(45))['Status'], 1)
        rejected = reporting.summary(self.query(46))
        self.assertEqual(rejected, {'Status': 2, 'Data': '查询天数超过上限（45 天）'})

    def test_agent_boundary_30_days(self):
        q = self.query(30, _local_memberid=[str(AGENT_ID)])
        self.assertEqual(reporting.summary(q)['Status'], 1)
        rejected = reporting.summary(self.query(31, _local_memberid=[str(AGENT_ID)]))
        self.assertEqual(rejected, {'Status': 2, 'Data': '查询天数超过上限（30 天）'})

    def test_company_viewer_drilldown_into_agent_uses_agent_limit(self):
        # 与 Go checkRange 一致：按被查看目标层级判定，公司点进代理仍受 30 天限制。
        self.assertEqual(reporting.summary(self.query(31))['Status'], 1)
        rejected = reporting.summary(self.query(31, parentid=[str(AGENT_ID)]))
        self.assertEqual(rejected, {'Status': 2, 'Data': '查询天数超过上限（30 天）'})
        self.assertEqual(reporting.summary(self.query(30, parentid=[str(AGENT_ID)]))['Status'], 1)

    def test_legacy_start_end_aliases_are_checked(self):
        # 真实客户端同时带 startDate/endDate 与 start/end；只带别名也必须校验。
        q = self.query(46)
        for key in ('startDate', 'endDate'):
            q.pop(key)
        self.assertEqual(reporting.summary(q)['Status'], 2)
        self.assertEqual(reporting.summary(q)['Data'], '查询天数超过上限（45 天）')

    # ---- 报表分支：总账/分类账/退水报表 × 已结算/未结算 ----

    def test_report_branches_in_range_and_over_limit(self):
        cases = (('总账', reporting.summary, {}), ('分类账', reporting.ledger, {}),
                 ('退水报表', reporting.summary, {'discount': True}),
                 ('会员汇总', reporting.member_summary, {}), ('退水会员汇总', reporting.member_summary, {'discount': True}),
                 ('明细', reporting.detail, {}), ('退水明细', reporting.detail, {'discount': True}))
        for name, fn, kw in cases:
            for settle in ('1', '0'):
                with self.subTest(branch=name, settleStatus=settle):
                    ok = fn(self.query(45, settleStatus=[settle]), **kw)
                    self.assertEqual(ok['Status'], 1)
                    self.assertEqual(ok['Data']['RecordCount'], 1)
                    bad = fn(self.query(46, settleStatus=[settle]), **kw)
                    self.assertEqual(bad, {'Status': 2, 'Data': '查询天数超过上限（45 天）'})

    def test_discount_and_settle_rows_are_distinct(self):
        settled = reporting.summary(self.query(45, settleStatus=['1']))['Data']['DataList'][0]
        unsettled = reporting.summary(self.query(45, settleStatus=['0']))['Data']['DataList'][0]
        self.assertEqual((settled['BetCount'], unsettled['BetCount']), (1, 1))
        self.assertNotEqual(settled['BetMoney'], unsettled['BetMoney'])
        self.assertEqual(reporting.summary(self.query(45, settleStatus=['0']))['Data']['DataList'][0]['BetMoney'], 40.0)

    # ---- 分类账：动态数据与结算状态隔离（RIZ-1489 复验缺口） ----

    def test_ledger_rows_follow_selected_settle_status(self):
        settled = reporting.ledger(self.query(45, reportType=['1'], settleStatus=['1']))['Data']
        unsettled = reporting.ledger(self.query(45, reportType=['1'], settleStatus=['0']))['Data']
        self.assertEqual((settled['RecordCount'], unsettled['RecordCount']), (1, 1))
        self.assertEqual(settled['DataList'][0]['CategoryName'], '第三名')
        self.assertEqual((settled['DataList'][0]['BetCount'], settled['DataList'][0]['BetMoney']), (1, 100.0))
        self.assertEqual((unsettled['DataList'][0]['BetCount'], unsettled['DataList'][0]['BetMoney']), (1, 40.0))
        # 分类账不再是固定演示行：金额随筛选变化，且尾部两行为小计/总计。
        self.assertEqual([row.get('_total_kind') for row in settled['DataList'][-2:]], ['subtotal', 'total'])
        self.assertEqual(settled['DataList'][-1]['BetMoney'], 100.0)

    def test_ledger_groups_by_play_category(self):
        state = sim._load_json(sim.STATE_FILE, {})
        base = {'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': '20261208002', 'Odds': 2.0,
                'TotalBetMoney': 50.0, 'BetStatus': 1, 'IsCancel': False, 'Account': MEMBER_ACCOUNT,
                'MemberReturnWaterRate': 0.865, 'HandicapId': 1, 'BetTime': DAY + ' 12:00:00',
                'SettleStatus': 1, 'ResultStatus': '赢', 'MemberProfitMoney': 50.0, 'ResultMoney': 100.0}
        bets = sim._load_json(sim.BETS_FILE, [])
        bets.append(dict(base, BetId=910003, BetNo=203401, BetNoFullName='冠军 大', BetNoName='冠军 大',
                         BetMoney=50.0))
        sim._save_json(sim.BETS_FILE, bets)
        sim._save_json(sim.STATE_FILE, state)
        data = reporting.ledger(self.query(45, reportType=['1']))['Data']
        self.assertEqual(data['RecordCount'], 2)
        self.assertEqual([row['CategoryName'] for row in data['DataList'][:2]], ['冠军', '第三名'])
        self.assertEqual(data['DataList'][-1]['BetMoney'], 150.0)

    def test_ledger_unmodeled_branches_return_empty_instead_of_demo_rows(self):
        for extra in ({'reportType': ['2']}, {'reportType': ['1'], 'ledgerlargerid': ['5']}):
            with self.subTest(extra=extra):
                data = reporting.ledger(self.query(45, **extra))['Data']
                self.assertEqual((data['RecordCount'], data['DataList']), (0, []))

    def test_ledger_over_limit_is_rejected_with_vendor_business_shape(self):
        rejected = reporting.ledger(self.query(46, reportType=['1']))
        self.assertEqual(rejected, {'Status': 2, 'Data': '查询天数超过上限（45 天）'})
        rejected = reporting.ledger(self.query(31, reportType=['1'], _local_memberid=[str(AGENT_ID)]))
        self.assertEqual(rejected, {'Status': 2, 'Data': '查询天数超过上限（30 天）'})

    def test_ledger_route_is_served_by_sim(self):
        payload = sim.handle('/Report/GetLedgerSummary', self.query(45, reportType=['1']), {},
                             game_id=2001, end='admin')
        self.assertEqual(payload['Status'], 1)
        self.assertEqual(payload['Data']['RecordCount'], 1)
        rejected = sim.handle('/Report/GetLedgerSummary', self.query(46, reportType=['1']), {},
                              game_id=2001, end='admin')
        self.assertEqual(rejected, {'Status': 2, 'Data': '查询天数超过上限（45 天）'})

    def test_missing_dates_do_not_reject(self):
        q = {'gameIds': ['2001'], 'settleStatus': ['1']}
        self.assertEqual(reporting.summary(q)['Status'], 1)

    def test_non_date_values_do_not_reject(self):
        q = self.query(1, startDate=['not-a-date'], endDate=['also-bad'], start=[''], end=[''])
        self.assertEqual(reporting.summary(q)['Status'], 1)


if __name__ == '__main__':
    unittest.main()
