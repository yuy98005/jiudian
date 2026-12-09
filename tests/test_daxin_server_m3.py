# -*- coding: utf-8 -*-
"""Go 后端 M3 端到端冒烟：原站 betParams 表单下注、扣款、开奖结算、资金流水对账。

前置：daxin-server 已在 127.0.0.1:19000 会话内运行，PostgreSQL/Redis 可用。
该测试会用专用会员 m3e2e 下 2 元小注；余额变化由派彩/退水结果按账面对账。
"""
import json
import os
import subprocess
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal

import daxin_test_isolation  # noqa: F401

BASE = 'http://127.0.0.1:19000'
ACCOUNT = 'm3e2e'


def _json_request(path, data=None, token=None, form=False):
    headers = {}
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode('utf-8')
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:
            body = json.dumps(data).encode('utf-8')
            headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request(BASE + path, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode('utf-8'))


def _get(path):
    return _json_request(path)


def _ensure_account():
    password = os.environ.get('DAXIN_DB_PASSWORD', '')
    env = dict(os.environ, PGPASSWORD=password)
    sql = (
        "INSERT INTO accounts (account,nickname,member_level,balance) "
        "SELECT 'm3e2e','M3联调',11,1000 WHERE NOT EXISTS "
        "(SELECT 1 FROM accounts WHERE account='m3e2e');"
    )
    subprocess.run(
        ['psql', '-h', '127.0.0.1', '-U', 'daxin', '-d', 'daxin', '-c', sql],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
    )


class TestDaxinServerM3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            health = _get('/healthz')
        except (urllib.error.URLError, json.JSONDecodeError) as exc:
            raise unittest.SkipTest('daxin-server 19000 未运行: %s' % exc)
        if health.get('status') != 'ok':
            raise unittest.SkipTest('daxin-server healthz 异常: %r' % health)
        try:
            _ensure_account()
        except (subprocess.CalledProcessError, FileNotFoundError) as exc:
            raise unittest.SkipTest('无法准备 m3e2e 测试账户: %s' % exc)
        hour = time.localtime().tm_hour
        if not (hour >= 9 or hour < 4):
            raise unittest.SkipTest('当前处于 04:00-09:00 休市窗口，无法做下注端到端')

    def _login(self):
        body = _json_request('/api/auth/login', {'account': ACCOUNT, 'password': 'x'})
        self.assertEqual(body.get('Status'), 1, body)
        return body['Data']['Token']

    def _balance(self, token):
        body = _json_request('/api/auth/balance', token=token)
        self.assertEqual(body.get('Status'), 1, body)
        return Decimal(str(body['Data']['Balance']))

    def test_original_betparams_form_place_settle_and_reconcile(self):
        token = self._login()
        # 选极速时时彩；若临近封盘就等下一期，保证服务端窗口校验不是碰运气。
        deadline = time.time() + 100
        current = None
        while time.time() < deadline:
            current = _get('/api/draw/current?game_id=2103')['Data']
            if not current['IsClosed'] and current['CloseCd'] >= 8:
                break
            time.sleep(min(max(current['CloseCd'] + 2, 3), 10))
        self.assertIsNotNone(current)
        self.assertGreaterEqual(current['CloseCd'], 8, '长时间未等到可下注窗口')

        before = self._balance(token)
        payload = {
            'BetItems': [{
                'BetNo': 100201,
                'BetNoFullName': '总和-大',
                'Odds': '1.9827',
                'BetMoney': '2',
            }],
            'PeriodNo': current['PeriodNo'],
        }
        form = {'betParams': json.dumps(payload, separators=(',', ':'))}
        placed = _json_request('/Bet/DoBet/?game_id=2103', form, token=token, form=True)
        self.assertEqual(placed.get('Status'), 1, placed)
        data = placed['Data']
        self.assertEqual(str(data['PeriodNo']), str(int(current['PeriodNo'])))
        self.assertIsInstance(data['PeriodNo'], int, 'PeriodNo 应按原站契约输出 JSON number')
        self.assertEqual(len(data['BetItems']), 1)
        item = data['BetItems'][0]
        self.assertEqual(item['Status'], 1, item)
        self.assertEqual(item['FailReason'], '已确定', item)
        self.assertIsInstance(item['Odds'], (int, float), 'Odds 应按原站契约输出 JSON number')
        self.assertIsInstance(item['BetMoney'], (int, float), 'BetMoney 应按原站契约输出 JSON number')
        self.assertEqual(Decimal(str(item['SupposeWinMoney'])), Decimal('1.9654'))
        bet_id = item['BetId']

        after_bet = self._balance(token)
        self.assertEqual(after_bet, before - Decimal('2'), '下注未按总额扣款')

        # 等到开奖+worker 扫单；极速时时彩最长 75 秒，留 worker/网络余量。
        settle_deadline = time.time() + int(current['DrawCd']) + 20
        bet_row = None
        while time.time() < settle_deadline:
            history = _json_request('/api/bet/history?limit=20', token=token)
            self.assertEqual(history.get('Status'), 1, history)
            for row in history['Data']:
                if int(row['BetId']) == int(bet_id):
                    bet_row = row
                    break
            if bet_row and int(bet_row['SettleStatus']) == 1:
                break
            time.sleep(2)
        self.assertIsNotNone(bet_row, '下注历史未找到本笔注单')
        self.assertEqual(int(bet_row['SettleStatus']), 1, '超时未结算: %r' % bet_row)
        self.assertIn(bet_row['ResultStatus'], ('赢', '输', '和'))

        final = self._balance(token)
        payout = Decimal(str(bet_row['ResultMoney']))
        water = Decimal(str(bet_row['WaterMoney']))
        self.assertEqual(final, after_bet + payout + water, '余额与注单派彩/退水不一致')
        profit = Decimal(str(bet_row['ProfitMoney']))
        net_profit = Decimal(str(bet_row['NetProfitMoney']))
        self.assertEqual(net_profit, profit + water, 'NetProfitMoney 不是 Profit+Water')

    def test_unsupported_special_market_is_rejected_without_deduction(self):
        token = self._login()
        current = _get('/api/draw/current?game_id=2300')['Data']
        if current['IsClosed'] or current['CloseCd'] < 3:
            self.skipTest('快三当前临近封盘，跳过免误伤')
        before = self._balance(token)
        payload = {
            'BetItems': [{'BetNo': 1300104, 'Odds': '49.38', 'BetMoney': '2'}],
            'PeriodNo': current['PeriodNo'],
        }
        form = {'betParams': json.dumps(payload, separators=(',', ':'))}
        body = _json_request('/Bet/DoBet/?game_id=2300', form, token=token, form=True)
        self.assertEqual(body.get('Status'), 1, body)
        item = body['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 3, item)
        self.assertEqual(item['FailReason'], '该玩法暂未接入后端结算', item)
        self.assertEqual(self._balance(token), before, '拒绝注单不得扣款')


if __name__ == '__main__':
    unittest.main()
