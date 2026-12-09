#!/usr/bin/env python3
import os
import posixpath
import urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = '/opt/workspaces/other-project/daxin-static/site'
PORT = 18081

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-File-Path')

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if self.client_address[0] != '127.0.0.1' or not self.path.startswith('/__save'):
            self.send_response(403); self.end_headers(); return
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        raw = qs.get('path', [''])[0]
        raw = urllib.parse.unquote(raw).replace('\\', '/')
        raw = posixpath.normpath('/' + raw).lstrip('/')
        if not raw or raw.startswith('../') or raw == '.':
            self.send_response(400); self._cors(); self.end_headers(); return
        target = os.path.join(ROOT, raw)
        if not os.path.abspath(target).startswith(os.path.abspath(ROOT) + os.sep):
            self.send_response(400); self._cors(); self.end_headers(); return
        os.makedirs(os.path.dirname(target), exist_ok=True)
        n = int(self.headers.get('Content-Length', '0'))
        data = self.rfile.read(n)
        with open(target, 'wb') as f:
            f.write(data)
        self.send_response(200)
        self._cors()
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(('{"saved":%d,"path":"%s"}' % (len(data), raw.replace('"','\\"'))).encode())

    def end_headers(self):
        if self.command == 'GET':
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

if __name__ == '__main__':
    os.makedirs(ROOT, exist_ok=True)
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
