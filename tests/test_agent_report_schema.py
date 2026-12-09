#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理报表模板契约字段回归。"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(rel):
    with open(os.path.join(ROOT, 'daxin-agent/mock/data', rel), encoding='utf-8') as f:
        return json.load(f)


class AgentReportSchemaTest(unittest.TestCase):
    def test_report_detail_has_level_and_water_fields(self):
        for rel in ('Report/GetReportBetDetail.json', 'ProfitReport/GetReportBetDetail.json',
                    'TradingBackendReport/GetReportBetDetail.json', 'Report/GetSellReportDetail.json'):
            data = load(rel)['Data']
            self.assertIn('LevelLow', data, rel)
            self.assertIn('LevelHigh', data, rel)
            for row in data.get('DataList') or []:
                self.assertIn('MemberWaterRate', row, rel)

    def test_discount_and_contribution_fields(self):
        data = load('Report/GetReportDiscountSummary.json')['Data']
        for row in data.get('DataList') or []:
            for key in ('ChildRateTurnOver', 'ChildRateTurnOverRate', 'CompanyDiscountRateTurnOver'):
                self.assertIn(key, row)
        data = load('Report/GetContributionSummery.json')['Data']
        for row in data.get('DataList') or []:
            self.assertIn('ContributionProfitPercent', row)
        data = load('TradingBackendReport/GetContributionSummery.json')['Data']
        for row in data.get('DataList') or []:
            self.assertIn('ContributionProfitPercent', row)


if __name__ == '__main__':
    unittest.main()
