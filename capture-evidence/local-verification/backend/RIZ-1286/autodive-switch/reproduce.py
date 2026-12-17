#!/usr/bin/env python3
"""Isolated reproduction of admin GET /SettingOddsReduce/GetSettingOddsReduce.

Starts this worktree's admin server on 127.0.0.1 with a temporary state file.
Does not touch shared ports, nginx, or /opt/workspaces/other-project.
"""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[5]
FRONTEND = ROOT / 'daxin-frontend'
SHARED = ROOT / 'shared'


def load_server(state_file, bets_file):
    os.environ['DAXIN_STATE_FILE'] = str(state_file)
    os.environ['DAXIN_BETS_FILE'] = str(bets_file)
    os.environ['DAXIN_STATE_ISOLATED'] = '1'
    os.environ['DAXIN_DRAW_SOURCE'] = 'sim'
    sys.path.insert(0, str(SHARED))
    spec = importlib.util.spec_from_file_location('admin_server_repro', FRONTEND / 'server.py')
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    return server


def summarize(payload):
    data = payload.get('Data') if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return {'status': None if not isinstance(payload, dict) else payload.get('Status'),
                'SubCompanyId': None, 'main_ids': None, 'main_count': None, 'detail_count': None}
    main = data.get('Main') or []
    return {
        'status': payload.get('Status'),
        'SubCompanyId': data.get('SubCompanyId'),
        'main_ids': [row.get('SubCompanyId') for row in main if isinstance(row, dict)],
        'main_count': len(main),
        'detail_count': len(data.get('Details') or []),
        'subcompany_count': len(data.get('SubCompanys') or []),
    }


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    with tempfile.TemporaryDirectory(prefix='riz1286-odds-reduce-') as tmp:
        state = Path(tmp) / 'state.json'
        bets = Path(tmp) / 'bets.json'
        state.write_text('{}', encoding='utf-8')
        bets.write_text('[]', encoding='utf-8')
        server = load_server(state, bets)
        sim = server.sim
        cases = [
            ('probe-008', '/g/SettingOddsReduce/GetSettingOddsReduce',
             {'SubCompanyId': ['2810526'], 'GameId': ['2001']}, None),
            ('page-008', '/SettingOddsReduce/GetSettingOddsReduce',
             {'SubCompanyId': ['2810526']}, None),
            ('company-2141', '/SettingOddsReduce/GetSettingOddsReduce',
             {'SubCompanyId': ['2141'], 'GameId': ['2001']}, None),
            ('default', '/SettingOddsReduce/GetSettingOddsReduce', {}, None),
            ('other-4324837', '/SettingOddsReduce/GetSettingOddsReduce',
             {'SubCompanyId': ['4324837'], 'GameId': ['2001']}, None),
            ('sibling-agent', '/SettingOddsReduce/GetSettingOddsAutoReduce',
             {'SubCompanyId': ['2'], 'GameId': ['2001']}, None),
            ('sibling-company', '/SettingOddsReduce/GetSettingOddsAutoReduce',
             {'SubCompanyId': ['1'], 'GameId': ['2001']}, None),
        ]
        direct = []
        for name, path, query, game_id in cases:
            result = sim.handle(path, query, {}, game_id=game_id, end='admin')
            direct.append({
                'name': name,
                'path': path,
                'query': query,
                'sim_handled': result is not None,
                'summary': None if result is None else summarize(result),
            })
        httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        httpd.daemon_threads = True
        port = httpd.server_address[1]
        import threading
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        http_rows = []
        try:
            for name, path, query, _game in cases:
                if path.startswith('/g/'):
                    url_path = path
                else:
                    url_path = path
                qs = '&'.join('%s=%s' % (key, values[0]) for key, values in query.items() if values)
                url = 'http://127.0.0.1:%d%s%s' % (port, url_path, ('?' + qs) if qs else '')
                with urlopen(url) as response:
                    payload = json.load(response)
                    http_status = response.status
                http_rows.append({
                    'name': name,
                    'url': url,
                    'http': http_status,
                    'sim_handled_same_request': next(row['sim_handled'] for row in direct if row['name'] == name),
                    'summary': summarize(payload),
                })
        finally:
            httpd.shutdown()
        report = {
            'worktree': str(ROOT),
            'server_file': str(Path(server.__file__).resolve()),
            'sim_file': str(Path(sim.__file__).resolve()),
            'state_isolated': bool(sim.STATE_ISOLATED),
            'listen': '127.0.0.1:%d' % port,
            'direct': direct,
            'http': http_rows,
        }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if out:
        out.write_text(text + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
