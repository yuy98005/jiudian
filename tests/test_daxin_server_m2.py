# -*- coding: utf-8 -*-
"""Go 后端 M2 端到端冒烟：/api/draw/current、/api/draw/result、/ws/draw。

前置：daxin-server 已在 127.0.0.1:19000 会话内运行，PostgreSQL/Redis 可用。
"""
import base64
import json
import os
import socket
import struct
import unittest
import urllib.error
import urllib.request

import daxin_test_isolation  # noqa: F401
import sim

BASE = 'http://127.0.0.1:19000'


def _get_json(path):
    with urllib.request.urlopen(BASE + path, timeout=3) as resp:
        return json.loads(resp.read().decode('utf-8'))


class _WSConn:
    def __init__(self, path, timeout=3):
        self.sock = socket.create_connection(('127.0.0.1', 19000), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode('ascii')
        request = (
            'GET %s HTTP/1.1\r\n'
            'Host: 127.0.0.1:19000\r\n'
            'Upgrade: websocket\r\n'
            'Connection: Upgrade\r\n'
            'Sec-WebSocket-Key: %s\r\n'
            'Sec-WebSocket-Version: 13\r\n\r\n'
        ) % (path, key)
        self.sock.sendall(request.encode('ascii'))
        raw = b''
        while b'\r\n\r\n' not in raw:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise AssertionError('websocket handshake closed')
            raw += chunk
        head, self.buf = raw.split(b'\r\n\r\n', 1)
        status_line = head.split(b'\r\n', 1)[0]
        self.assert_status = status_line
        if b' 101 ' not in status_line:
            raise AssertionError('websocket handshake failed: %r' % status_line)

    def _read_exact(self, size):
        while len(self.buf) < size:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise AssertionError('websocket EOF')
            self.buf += chunk
        out, self.buf = self.buf[:size], self.buf[size:]
        return out

    def _send_masked(self, opcode, payload=b''):
        mask = os.urandom(4)
        length = len(payload)
        if length < 126:
            header = struct.pack('!BB', 0x80 | opcode, 0x80 | length)
        elif length < 65536:
            header = struct.pack('!BBH', 0x80 | opcode, 0x80 | 126, length)
        else:
            header = struct.pack('!BBQ', 0x80 | opcode, 0x80 | 127, length)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(header + mask + masked)

    def read_json(self):
        while True:
            first, second = struct.unpack('!BB', self._read_exact(2))
            opcode = first & 0x0f
            length = second & 0x7f
            if length == 126:
                length = struct.unpack('!H', self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack('!Q', self._read_exact(8))[0]
            payload = self._read_exact(length)
            if opcode == 0x1:
                return json.loads(payload.decode('utf-8'))
            if opcode == 0x8:
                raise AssertionError('websocket closed by server')
            if opcode == 0x9:
                self._send_masked(0xA, payload)

    def close(self):
        try:
            self._send_masked(0x8)
        finally:
            self.sock.close()


class TestDaxinServerM2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            health = _get_json('/healthz')
        except (urllib.error.URLError, socket.timeout, json.JSONDecodeError) as exc:
            raise unittest.SkipTest('daxin-server 19000 未运行: %s' % exc)
        if health.get('status') != 'ok':
            raise unittest.SkipTest('daxin-server healthz 异常: %r' % health)

    def test_readyz_postgres_redis(self):
        ready = _get_json('/readyz')
        self.assertTrue(ready.get('postgres'), ready)
        self.assertTrue(ready.get('redis'), ready)

    def test_current_contract_shape(self):
        body = _get_json('/api/draw/current?game_id=2001')
        self.assertEqual(body.get('Status'), 1, body)
        data = body['Data']
        for key in ('GameId', 'PeriodNo', 'PrevNo', 'IsClosed', 'CloseCd', 'DrawCd', 'PeriodStart', 'CloseTime', 'DrawTime'):
            self.assertIn(key, data)
        self.assertEqual(data['GameId'], 2001)
        self.assertGreaterEqual(data['DrawCd'], data['CloseCd'])

    def test_result_matches_python_blueprint_and_persists_shape(self):
        body = _get_json('/api/draw/result?game_id=2202&period_no=20261209001')
        self.assertEqual(body.get('Status'), 1, body)
        data = body['Data']
        self.assertEqual(data['Codes'], sim.draw_info('20261209001', 2202)['Number'])
        self.assertEqual(data['Numbers'], sim.draw_numbers('20261209001', 2202))
        self.assertEqual(data['Source'], 'local')
        self.assertIn('DrawTime', data)

    def test_current_period_is_never_drawn_early(self):
        for _ in range(3):
            current = _get_json('/api/draw/current?game_id=2001')['Data']
            body = _get_json('/api/draw/result?game_id=2001&period_no=' + current['PeriodNo'])
            if body.get('Status') == 0 and '未开奖' in body.get('Message', ''):
                return
        self.fail('连续 3 次当前期边界验证都未得到期号未开奖')

    def test_websocket_period_tick(self):
        ws = _WSConn('/ws/draw?game_id=2001', timeout=3)
        try:
            event = ws.read_json()
        finally:
            ws.close()
        self.assertEqual(event.get('type'), 'period_tick', event)
        self.assertEqual(event.get('gameId'), 2001, event)
        self.assertIn('PeriodNo', event.get('data', {}), event)
        self.assertIn('DrawCd', event.get('data', {}), event)


if __name__ == '__main__':
    unittest.main()
