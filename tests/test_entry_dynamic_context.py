# -*- coding: utf-8 -*-
"""入口三页动态上下文回归：禁止把 mock CSRF/SID/IP/测速 token 当真实输出。"""
import os
import re
import subprocess
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def free_port():
    import socket
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class EntryDynamicContextTest(unittest.TestCase):
    def check_end(self, end):
        port = free_port()
        env = dict(os.environ, PORT=str(port))
        proc = subprocess.Popen(
            ['python3', os.path.join(ROOT, 'daxin-' + end, 'server.py')],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
        )
        try:
            base = 'http://127.0.0.1:%d' % port
            deadline = time.time() + 5
            while True:
                try:
                    urllib.request.urlopen(base + '/', timeout=0.5).read()
                    break
                except Exception:
                    if time.time() > deadline:
                        raise
                    time.sleep(0.1)

            entry = urllib.request.urlopen(base + '/', timeout=3).read().decode('utf-8')
            login = urllib.request.urlopen(base + '/Member/Login', timeout=3).read().decode('utf-8')
            speed = urllib.request.urlopen(base + '/App/TestSpeed', timeout=3).read().decode('utf-8')

            self.assertNotIn('mocktoken', entry + login)
            self.assertNotIn('(S(mock))', login)
            self.assertRegex(login, r'\(S\([0-9a-f]{24}\)\)')
            self.assertNotIn('MOCKTESTSPEEDTOKEN', speed)
            self.assertRegex(speed, r'var token = "[0-9A-F]{96}";')
            self.assertNotIn('var clientIP = "0.0.0.0";', speed)
            self.assertRegex(speed, r'var SERVER_TIME = "\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}";')
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()

    def test_member_entry_context_is_dynamic(self):
        self.check_end('member')

    def test_agent_entry_context_is_dynamic(self):
        self.check_end('agent')


if __name__ == '__main__':
    unittest.main()
