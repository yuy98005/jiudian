#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D10：会员 PC 改密/绑定 IP/OTP/游戏排序写操作本地闭环。"""
import json, os, sys, unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

def enc(text):
    key=serialization.load_pem_private_key(open(daxin_test_isolation.RSA_PRIVATE_PEM,'rb').read(),password=None)
    return key.public_key().encrypt(text.encode(),padding.PKCS1v15()).hex().upper()

class MemberSecurityWriteFlowD10Test(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        with open(sim.STATE_FILE,'rb') as f: self._state=f.read()
        st=sim._state(); st.pop('member_pc_password_hash',None); st.pop('member_otp_bound',None); st.pop('member_otp_key',None); st['binding_ips']=[]; st.pop('member_game_sort_by_member',None); sim._save_json(sim.STATE_FILE,st)
    def tearDown(self):
        tmp=sim.STATE_FILE+'.restoretmp'
        with open(tmp,'wb') as f: f.write(self._state)
        os.replace(tmp,sim.STATE_FILE)
    def test_change_password_success_and_failure_branches(self):
        import secrets
        from unittest.mock import patch

        old, new, wrong = (secrets.token_hex(6) for _ in range(3))
        account = dict(MemberId=980001, MemberLevel=11, PasswordHash=sim._hash_local_password(old))
        control = dict(MemberId=980002, MemberLevel=11, PasswordHash=sim._hash_local_password(wrong))
        state = sim._state()
        state['agent_accounts'] = [account, control]
        sim._save_json(sim.STATE_FILE, state)
        query = {'_local_memberid': [str(account['MemberId'])]}

        def change(previous, desired, context=query):
            body = {'Info': [enc(previous + ',' + desired)]}
            return sim.api_member_change_password(body, context)

        bad = sim.api_member_change_password({'Info': ['nothex']}, query)
        self.assertEqual(bad['Status'], 2)
        self.assertEqual(change(old, new, {})['Status'], 2)
        self.assertEqual(change(old, new, {'_local_memberid': ['980003']})['Status'], 2)
        self.assertEqual(change(wrong, new), {'Status': 2, 'Data': '旧密码错误'})
        self.assertEqual(change(old, old)['Status'], 2)
        with patch.object(sim, '_save_json', side_effect=OSError):
            self.assertEqual(change(old, new)['Status'], 2)
        with patch.object(sim, '_save_json', return_value=None):
            self.assertEqual(change(old, new)['Status'], 2)
        self.assertTrue(sim.state_snapshot() == state)
        self.assertEqual(change(old, new), {'Status': 1, 'Data': None})
        saved = sim.state_snapshot()
        self.assertNotIn('member_pc_password_hash', saved)
        self.assertTrue(saved['agent_accounts'][0]['PasswordHash'] == sim._hash_local_password(new))
        self.assertTrue(saved['agent_accounts'][1] == control)
        self.assertEqual(change(old, wrong)['Status'], 2)

    def test_bind_ga_otp_success_and_failure_without_mutation(self):
        base={'Google2faKey':['MOCK2FAKEY234567'],'GaOtpCode':['123456']}
        for payload in ({'Google2faKey':['BAD'],'GaOtpCode':['123456']},{'Google2faKey':['MOCK2FAKEY234567'],'GaOtpCode':['12a456']},{'Google2faKey':['MOCK2FAKEY234567'],'GaOtpCode':['']}):
            r=sim.api_member_bind_ga_otp(payload)
            self.assertEqual(r['Status'],2,payload)
            self.assertNotIn('member_otp_bound',sim._state())
        r=sim.api_member_bind_ga_otp(base)
        self.assertEqual(r,{'Status':1,'Data':None})
        self.assertTrue(sim._state()['member_otp_bound'])
        self.assertEqual(sim._state()['member_otp_key'],'MOCK2FAKEY234567')
    def test_binding_ip_boundaries_still_closed(self):
        self.assertEqual(sim.api_add_member_binding_ips({'BindingIps':['bad-ip']}),{'Status':2,'Data':'IP格式错误'})
        self.assertEqual(sim.api_add_member_binding_ips({'BindingIps':['1.1.1.1,2.2.2.2']}),{'Status':1,'Data':'保存成功'})
        self.assertEqual(sim.api_delete_member_binding_ip({'BindingIp':['9.9.9.9']}),{'Status':2,'Data':'绑定IP不存在'})
        self.assertEqual(sim.api_delete_member_binding_ip({'BindingIp':['1.1.1.1']}),{'Status':1,'Data':'保存成功'})
        self.assertEqual(sim.api_member_binding_ip()['Data']['BindIp'],['2.2.2.2'])
    def test_game_sort_success_reset_and_invalid_branches(self):
        st = sim.state_snapshot()
        st['member_game_sort'] = [{'GameId': 2002, 'Sort': 1, 'IsDisplay': True}]
        sim._save_json(sim.STATE_FILE, st)
        self.assertEqual(sim.member_game_sort(10001), [])
        valid=json.dumps([{'GameId':2300,'Sort':1,'IsDisplay':1},{'GameId':2001,'Sort':2,'IsDisplay':'0'}])
        self.assertEqual(sim.api_set_member_game_sort({'GameSort':[valid]}, 10001),{'Status':1,'Data':'保存成功'})
        self.assertEqual([(row['GameId'], row['IsDisplay']) for row in sim.member_game_sort(10001)],
                         [(2300, True), (2001, False)])
        self.assertEqual(sim.member_game_sort(10002), [])
        for raw in ('not-json',json.dumps([]),json.dumps([{'GameId':9999,'Sort':1,'IsDisplay':1}]),json.dumps([{'GameId':2001,'Sort':1,'IsDisplay':0}])):
            before=sim.state_snapshot()
            r=sim.api_set_member_game_sort({'GameSort':[raw]}, 10001)
            self.assertEqual(r['Status'],2,raw)
            self.assertEqual(sim.state_snapshot(),before)
        other = json.dumps([{'GameId':2003,'Sort':1,'IsDisplay':True}])
        self.assertEqual(sim.api_set_member_game_sort({'GameSort': other}, 10002)['Status'], 1)
        self.assertEqual(sim.api_unset_member_game_sort(10001),{'Status':1,'Data':'重置成功'})
        self.assertEqual(sim.member_game_sort(10001), [])
        self.assertEqual(sim.member_game_sort(10002), json.loads(other))

if __name__=='__main__': unittest.main(verbosity=2)
