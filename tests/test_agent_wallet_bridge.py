"""代理端账户树金额 Go 桥接：Go 管辖账户在 GetMemberList/GetMemberSetting 里的
信用额度与余额必须来自 Go 账房（accounts.credit/balance），而非 sim state 死值。

背景：会员下注/结算全部在 Go 入账后，sim agent_accounts 行的 Amount/Balance
对活跃账户永久失真（hyqa01 实测 Go 100002.431 vs sim 100000）。
"""

import io
import json
import os
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import urlparse

import daxin_test_isolation
import sim


class GoStub(BaseHTTPRequestHandler):
    wallets_payload = {}
    credit_setting = None
    credit_requests = []
    read_source = 'go'
    requests = []
    fail = False

    def do_GET(self):
        GoStub.requests.append(self.path)
        path = urlparse(self.path).path
        if GoStub.fail and 'agent/wallets' in path:
            self.send_response(500)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'{}')
            return
        if 'read-source' in path:
            self.send_json({'Status': 1, 'Data': {'Source': GoStub.read_source}})
        else:
            self.send_json(GoStub.wallets_payload)

    def do_POST(self):
        if self.path != '/api/manage/account/credit-setting':
            self.send_error(404)
            return
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        GoStub.credit_requests.append(request)
        if GoStub.credit_setting is None:
            self.send_json({'Status': 2}, status=503)
        else:
            self.send_json({'Status': 1, 'Data': GoStub.credit_setting})

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def wallets_payload(rows, missing=None):
    return dict(Status=1, Data=dict(Wallets=rows, Missing=missing or []))


def wallet_row(account, balance, credit, money_type=1, member_id=0):
    return dict(Account=account, MemberId=member_id, Balance=balance, Credit=credit, MoneyType=money_type)


class AgentWalletBridgeTest(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        GoStub.wallets_payload = {}
        GoStub.credit_setting = None
        GoStub.credit_requests = []
        GoStub.read_source = 'go'
        GoStub.requests = []
        GoStub.fail = False
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), GoStub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        base = 'http://127.0.0.1:%d' % self.server.server_port
        env = patch.dict(os.environ, {
            'DAXIN_GO_LEDGER_BASE': base,
            'DAXIN_GO_LEDGER_STRICT': '',
            'DAXIN_GO_LEDGER_ACCOUNTS': '',
            'DAXIN_GO_READ_SOURCE': '1',
            'DAXIN_GO_READ_STRICT': '',
            'DAXIN_GO_BASE_URL': base,
            'DAXIN_GO_CONFIG_SYNC': '1',
            'DAXIN_ADMIN_TOKEN': 'qa-token',
        })
        env.start()
        self.addCleanup(env.stop)
        sim._GO_LEDGER_CACHE.clear()
        sim._GO_READ_SOURCE_CACHE.clear()
        self.addCleanup(sim._GO_LEDGER_CACHE.clear)
        self.addCleanup(sim._GO_READ_SOURCE_CACHE.clear)

    def list_rows(self, level='11'):
        data = sim.api_agent_account_list({'_local_memberid': '4327465', 'MemberLevel': level})['Data']
        return data

    def member_row(self, data, account):
        return next((r for r in data['MemberList'] if r.get('Account') == account), None)

    # ---- GetMemberList ----

    def test_go_managed_row_money_overridden(self):
        GoStub.wallets_payload = wallets_payload([wallet_row('huiyuan111', 666.5, 777)])
        data = self.list_rows()
        row = self.member_row(data, 'huiyuan111')
        self.assertIsNotNone(row, '列表应含 huiyuan111')
        bg = row['BalanceGroupInfo'][0]
        self.assertEqual(bg['Balance'], 666.5, '余额必须来自 Go 而非 sim 的 98500')
        self.assertEqual(bg['Amount'], 777, '信用额度必须来自 Go 而非 sim 的 100000')

    def test_balance_group_summary_uses_bridged_values(self):
        GoStub.wallets_payload = wallets_payload([wallet_row('huiyuan111', 666.5, 777)])
        data = self.list_rows()
        total = data['BalanceGroupSummary'][0]['TotalBalance']
        self.assertNotEqual(total, 98500, '合计不得使用 sim 死值')
        self.assertAlmostEqual(total, 666.5, places=2)

    def test_sim_decided_row_keeps_sim_values(self):
        GoStub.read_source = 'sim'
        GoStub.wallets_payload = wallets_payload([wallet_row('huiyuan111', 666.5, 777)])
        data = self.list_rows()
        row = self.member_row(data, 'huiyuan111')
        bg = row['BalanceGroupInfo'][0]
        self.assertEqual(bg['Balance'], 98500, '裁决为 sim 的行必须保持 sim 值')
        self.assertEqual(bg['Amount'], 100000)

    def test_go_failure_fails_soft_to_sim_values(self):
        GoStub.fail = True
        data = self.list_rows()
        row = self.member_row(data, 'huiyuan111')
        bg = row['BalanceGroupInfo'][0]
        self.assertEqual(bg['Balance'], 98500, 'Go 故障时 fail-soft 保持 sim 值')

    def test_strict_failure_raises(self):
        os.environ['DAXIN_GO_LEDGER_STRICT'] = '1'
        GoStub.fail = True
        with self.assertRaises(sim.MemberLedgerUnavailable):
            self.list_rows()

    def test_decision_disabled_bridges_per_ledger_convention(self):
        # 裁决开关未启用（None）且无白名单时，口径与 _go_ledger 一致：全部桥接。
        os.environ.pop('DAXIN_GO_READ_SOURCE', None)
        GoStub.wallets_payload = wallets_payload([wallet_row('huiyuan111', 666.5, 777)])
        data = self.list_rows()
        row = self.member_row(data, 'huiyuan111')
        bg = row['BalanceGroupInfo'][0]
        self.assertEqual(bg['Balance'], 666.5)

    def test_batch_endpoint_called_once_per_request(self):
        GoStub.wallets_payload = wallets_payload([wallet_row('huiyuan111', 666.5, 777)])
        GoStub.requests = []
        self.list_rows()
        wallet_calls = [r for r in GoStub.requests if 'agent/wallets' in r]
        self.assertEqual(len(wallet_calls), 1, '每次列表请求只批量调用一次，不得逐行 N 次')
        self.assertIn('huiyuan111', wallet_calls[0])

    # ---- GetMemberSetting ----

    def test_member_setting_edit_values_overridden(self):
        GoStub.credit_setting = dict(credit=777, balance=666.5, nextDayEnabled=True, nextDayAmount=650)
        # The member's edit values come from credit-setting, not the batch wallet response.
        GoStub.wallets_payload = wallets_payload([
            wallet_row('huiyuan111', 20, 30),
            wallet_row('zzk688', 111.25, 5000),
        ])
        response = sim.api_agent_member_setting({'_local_memberid': '4327465', 'memberid': '4327489'})
        self.assertEqual(response['Status'], 1, response)
        bgs = response['Data']['BalanceGroupSetting'][0]
        self.assertEqual(bgs['Balance'], 666.5, '编辑态余额来自 Go')
        self.assertEqual(bgs['Amount'], 777, '编辑态信用额度来自 Go')
        self.assertEqual(bgs['ParentBalance'], 111.25, '上级余额来自 Go')
        self.assertEqual(bgs['ParentAmount'], 5000, '上级额度来自 Go')
        self.assertIs(bgs['IsNextDayAmountEnabled'], True)
        self.assertEqual(bgs['NextDayAmount'], 650)
        self.assertEqual(GoStub.credit_requests, [{'memberId': 0, 'account': 'huiyuan111'}])

    def test_member_setting_edit_rejects_unavailable_credit_setting(self):
        GoStub.wallets_payload = wallets_payload([wallet_row('huiyuan111', 666.5, 777)])
        response = sim.api_agent_member_setting({'_local_memberid': '4327465', 'memberid': '4327489'})
        self.assertEqual(response, {'Status': 2, 'Data': '无法读取 Go 次日信用额度设置'})
        self.assertEqual(GoStub.credit_requests, [{'memberId': 0, 'account': 'huiyuan111'}])

    def test_member_setting_create_parent_values_overridden(self):
        GoStub.wallets_payload = wallets_payload([wallet_row('zzk688', 111.25, 5000)])
        data = sim.api_agent_member_setting({'_local_memberid': '4327465', 'ParentId': '4327465'})['Data']
        bgs = data['BalanceGroupSetting'][0]
        self.assertEqual(bgs['Balance'], 111.25, '新增表单上级可用余额来自 Go')
        self.assertEqual(bgs['ParentBalance'], 111.25)
        self.assertEqual(bgs['ParentAmount'], 5000)


class SyntheticAgentWalletOrderTest(unittest.TestCase):
    def member_money(self, payload, strict):
        accounts = [
            dict(Account='ba4_agent', MemberId=1, MemberLevel=10),
            dict(Account='ba4_alpha', MemberId=2, ParentId=1, MemberLevel=11, Balance=11, Amount=21),
            dict(Account='ba4_beta', MemberId=3, ParentId=1, MemberLevel=11, Balance=12, Amount=22),
        ]
        env = {'DAXIN_GO_LEDGER_BASE': 'http://wallet.invalid',
               'DAXIN_GO_LEDGER_STRICT': '1' if strict else ''}
        body = io.BytesIO(json.dumps(payload).encode())
        with patch.dict(os.environ, env, clear=True), \
                patch.object(sim, '_agent_account_rows', return_value=accounts), \
                patch('urllib.request.urlopen', return_value=body) as request:
            try:
                data = sim.api_agent_account_list({'_local_memberid': '1', 'MemberLevel': '11'})['Data']
            finally:
                request.assert_called_once()
                url = urlparse(request.call_args.args[0].full_url)
                self.assertEqual(url.path, '/api/internal/agent/wallets')
                self.assertEqual(urllib.parse.parse_qs(url.query), {'accounts': ['ba4_alpha,ba4_beta']})

        return {
            row['Account']: (row['BalanceGroupInfo'][0]['Balance'], row['BalanceGroupInfo'][0]['Amount'])
            for row in data['MemberList']
        }

    def test_reversed_wallet_rows_match_accounts(self):
        payload = wallets_payload([
            wallet_row('ba4_beta', 42, 64),
            wallet_row('ba4_alpha', 31, 53),
        ])
        for strict in (False, True):
            with self.subTest(strict=strict):
                self.assertEqual(self.member_money(payload, strict), {
                    'ba4_alpha': (31, 53),
                    'ba4_beta': (42, 64),
                })


if __name__ == '__main__':
    unittest.main()
