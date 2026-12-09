#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口安全码 + CSRF 生命周期回归。"""
import os,re,subprocess,time,unittest,urllib.parse,urllib.request,urllib.error
ROOT='/opt/workspaces/other-project'

def free_port():
    import socket
    s=socket.socket(); s.bind(('127.0.0.1',0)); p=s.getsockname()[1]; s.close(); return p

class EntrySecurityFlowTest(unittest.TestCase):
    def check_end(self,end):
        port=free_port(); proc=subprocess.Popen(['python3',os.path.join(ROOT,'daxin-'+end,'server.py')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=dict(os.environ,PORT=str(port)))
        try:
            base='http://127.0.0.1:%d'%port
            for _ in range(50):
                try: html=urllib.request.urlopen(base+'/',timeout=.5).read().decode(); break
                except Exception: time.sleep(.1)
            else: self.fail('server not ready')
            token=re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"',html).group(1)
            def post(fields):
                data=urllib.parse.urlencode(fields).encode()
                try: return urllib.request.urlopen(urllib.request.Request(base+'/App/TestSpeed',data=data),timeout=2).read().decode('utf-8','ignore'),200
                except urllib.error.HTTPError as e: return e.read().decode('utf-8','ignore'),e.code
            bad,code=post({'__RequestVerificationToken':token,'SafeCode':'wrong00'})
            self.assertEqual(code,200); self.assertNotIn('var token = ',bad); self.assertIn('name="SafeCode"',bad)
            missing,code=post({'SafeCode':'zkzk88'})
            self.assertEqual(code,403)
            forged,code=post({'__RequestVerificationToken':'forged','SafeCode':'zkzk88'})
            self.assertEqual(code,403)
            ok,code=post({'__RequestVerificationToken':token,'SafeCode':'zkzk88'})
            self.assertEqual(code,200); self.assertIn('var token = ',ok)
            again,code=post({'__RequestVerificationToken':token,'SafeCode':'zkzk88'})
            self.assertEqual(code,200,'有效期内 token 应可重复使用，不能误做一次性')
        finally:
            proc.terminate()
            try: proc.wait(timeout=2)
            except subprocess.TimeoutExpired: proc.kill()
    def test_member(self): self.check_end('member')
    def test_agent(self): self.check_end('agent')

if __name__=='__main__': unittest.main()
