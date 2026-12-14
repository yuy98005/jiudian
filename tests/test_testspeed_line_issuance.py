#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测速线路表必须由服务端按环境发行：本地渲染结果不得含真实站域名（原版 JS 会直接导航过去）。"""
import json,os,re,subprocess,sys,time,unittest,urllib.request
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'shared'))
import entry_security

def free_port():
    import socket
    s=socket.socket(); s.bind(('127.0.0.1',0)); p=s.getsockname()[1]; s.close(); return p

class TestSpeedLineIssuanceTest(unittest.TestCase):
    def test_default_local_derivation(self):
        os.environ.pop('DAXIN_MEMBER_LINES',None); os.environ.pop('DAXIN_AGENT_LINES',None)
        self.assertEqual(entry_security.line_urls('127.0.0.1:18084'),{'1':['127.0.0.1:18083'],'0':['127.0.0.1:18084']})
        self.assertEqual(entry_security.line_urls('member.hq888888.cc'),{'1':['member.hq888888.cc'],'0':['member.hq888888.cc']})
    def test_env_config(self):
        os.environ['DAXIN_MEMBER_LINES']='m1.example.test, m2.example.test'
        os.environ['DAXIN_AGENT_LINES']='a1.example.test'
        try:
            self.assertEqual(entry_security.line_urls('x'),{'1':['a1.example.test'],'0':['m1.example.test','m2.example.test']})
        finally:
            os.environ.pop('DAXIN_MEMBER_LINES',None); os.environ.pop('DAXIN_AGENT_LINES',None)
    def test_rendered_page_has_no_real_domains(self):
        for end in ('member','agent'):
            port=free_port(); env=dict(os.environ,PORT=str(port)); env.pop('DAXIN_MEMBER_LINES',None); env.pop('DAXIN_AGENT_LINES',None)
            proc=subprocess.Popen(['python3',os.path.join(ROOT,'daxin-'+end,'server.py')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
            try:
                for _ in range(50):
                    try: html=urllib.request.urlopen('http://127.0.0.1:%d/App/TestSpeed'%port,timeout=.5).read().decode(); break
                    except Exception: time.sleep(.1)
                m=re.search(r'var urls = (\{.*?\});',html,re.S)
                self.assertIsNotNone(m,end)
                urls=json.loads(m.group(1))
                self.assertEqual(urls['0'],['127.0.0.1:%d'%port],end)
                self.assertEqual(urls['1'],['127.0.0.1:%d'%port],end)
                self.assertNotIn('andapple.com',m.group(1),end)
            finally:
                proc.terminate(); proc.wait(timeout=3)
if __name__=='__main__': unittest.main()
