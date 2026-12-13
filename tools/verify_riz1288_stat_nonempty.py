#!/usr/bin/env python3
"""RIZ-1288: click through admin 2001 nonempty statistics in private loopback QA."""

import argparse
from collections import Counter
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import socket
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PERIOD = '20261213072'
FREEZE = 1797104140
STAT = '/stat/getbetdata'
DETAIL = '/monitor/getbetlist'
READS = {
    '/app/index', '/app/status', '/company/redirecttogame', '/app/getstatus',
    '/app/getlatestdrawresult', '/stat/periodinfo', STAT, DETAIL,
    '/notice/getlatestnotices', '/notice/getupdatedata',
    '/games/getoddschanged', '/games/getholdmoney',
}
STATIC = re.compile(r'^/(?:scripts|styles|images|htmls)/[\w./@-]+\.(?:js|css|png|jpe?g|gif|svg|ico|woff2?|ttf|eot|html)$')
FIELDS = ('BetCount', 'BetMoney', 'RiskMoney', 'AvgOdds', 'MaxLoss', 'ProfitMoney', 'PreProfitMoney')
DEFAULT = {201101: [2, 100, 5, 9.125, 45.63, -40.63, -40.63]}
COMBINED = {
    200201: [3, 60, 3, 1.983333333, 5.95, -2.95, -0.95],
    200202: [1, 40, 2, 1.8, 3.6, -1.6, 1.4],
    200103: [2, 100, 5, 41, 205, -200, -200],
}


def fixture():
    stakes = [(200201, 10, 2), (200201, 20, 2.1), (200201, 30, 1.9),
              (200202, 40, 1.8), (200103, 50, 42), (200103, 50, 40),
              (201101, 25, 9.5), (201101, 75, 9)]
    bets = [
        dict(GameId=2001, PeriodNo=PERIOD, BetId=951001 + i, BetNo=bet_no,
             BetMoney=money, TotalBetMoney=money, Odds=odds, BetStatus=0, SettleStatus=0,
             Account='synthetic-qa', BetNoFullName='QA fixture', BetTime='2026-12-13 03:14:00')
        for i, (bet_no, money, odds) in enumerate(stakes)
    ]
    for i, control in enumerate(({'PeriodNo': '20261213071'}, {'GameId': 2002},
                                 {'IsCancel': True}, {'IsSell': True}), 1):
        bets.append(dict(bets[0], BetId=960000 + i, BetMoney=888, TotalBetMoney=888, **control))
    return bets


def sanitized_failure(text):
    if not isinstance(text, str) or not text:
        return {'code': None, 'kind': 'unclassified'}
    match = re.fullmatch(r'net::ERR_[A-Z0-9_]+', text)
    code = match.group(0) if match else None
    return {'code': code, 'kind': ('browser_abort' if code == 'net::ERR_ABORTED'
                                   else 'network_error' if code else 'unclassified')}


class RequestObservatory:
    def __init__(self, origin, result):
        self.origin = origin
        self.result = result
        self.frames = {}
        self.requests = {}
        self.started = time.monotonic_ns()
        result['diagnostic_timeline'] = []

    def frame_state(self, frame):
        if frame not in self.frames:
            self.frames[frame] = {'frame_index': len(self.frames) + 1, 'commits_seen': 0,
                                  'latest_document_request_id': None}
        return self.frames[frame]

    def event(self, name, frame, **fields):
        self.result['diagnostic_timeline'].append({'event': name,
            'elapsed_us': (time.monotonic_ns() - self.started) // 1000,
            **(self.frame_state(frame) if frame is not None else {}), **fields})

    def attach(self, page):
        page.on('request', self.request)
        page.on('response', self.response)
        page.on('requestfinished', self.finished)
        page.on('requestfailed', self.failed)
        page.on('framenavigated', self.navigated)
        page.on('framedetached', self.detached)

    def resource(self, request):
        if not request.url.startswith(self.origin + '/'):
            return None
        return {'path': endpoint(request.url), 'kind': request.resource_type}

    def request(self, request):
        try:
            frame = request.frame
        except Exception:
            frame = None
        resource = self.resource(request)
        if frame is None or resource is None:
            return
        request_id = len(self.requests) + 1
        self.requests[request] = (request_id, frame)
        state = self.frame_state(frame)
        if request.resource_type == 'document':
            state['latest_document_request_id'] = request_id
        previous = self.requests.get(request.redirected_from)
        self.event('request', frame, request_id=request_id, frame_name=frame.name,
                   redirected_from_id=previous[0] if previous else None, **resource)

    def response(self, response):
        request = response.request
        if request not in self.requests:
            return
        request_id, frame = self.requests[request]
        self.event('response', frame, request_id=request_id, http=response.status,
                   mime=response.headers.get('content-type', '').split(';', 1)[0])

    def finished(self, request):
        if request in self.requests:
            request_id, frame = self.requests[request]
            self.event('request_finished', frame, request_id=request_id)

    def failed(self, request):
        if request not in self.requests:
            return
        request_id, frame = self.requests[request]
        self.event('request_failed', frame, request_id=request_id,
                   **sanitized_failure(request.failure))

    def navigated(self, frame):
        state = self.frame_state(frame)
        state['commits_seen'] += 1
        self.event('frame_navigated', frame, frame_name=frame.name, path=endpoint(frame.url))

    def detached(self, frame):
        if frame in self.frames:
            self.event('frame_detached', frame)


def endpoint(url):
    path = unquote(urlsplit(url).path)
    path = re.sub(r'^/\(S\([^/]*\)\)', '', path)
    path = posixpath.normpath('/' + path.lstrip('/')).lower()
    return path[2:] if path.startswith('/g/') else path


def allowed(url):
    return endpoint(url) in READS or STATIC.fullmatch(endpoint(url))


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def runtime_version():
    scope = ('daxin-frontend', 'shared')
    if git('status', '--porcelain', '--untracked-files=all', '--', *scope):
        raise RuntimeError('Run with an unmodified admin/sim worktree')
    names = git('ls-files', '-z', '--', *scope).split(b'\0')
    manifest = sha256()
    for name in filter(None, names):
        path = ROOT / os.fsdecode(name)
        if not path.resolve().is_relative_to(ROOT):
            raise RuntimeError('Runtime file resolves outside the worktree')
        manifest.update(name + b'\0' + sha256(path.read_bytes()).digest())
    return {'head': git('rev-parse', 'HEAD').decode().strip(),
            'product_manifest_sha256': manifest.hexdigest(),
            'driver_sha256': sha256(Path(__file__).read_bytes()).hexdigest()}


def local_handler(tmp, rejected):
    os.environ.update(DAXIN_STATE_FILE=str(tmp / 'state.json'),
                      DAXIN_BETS_FILE=str(tmp / 'bets.json'),
                      DAXIN_STATE_ISOLATION_DIR=str(tmp))
    source = ROOT / 'daxin-frontend/server.py'
    spec = importlib.util.spec_from_file_location('riz1288_local_admin', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sim = module.sim
    if sim is None or Path(sim.__file__).resolve() != ROOT / 'shared/sim.py' or not sim.STATE_ISOLATED:
        raise RuntimeError('Expected the worktree simulator with private fixture files')
    if Path(sim.STATE_FILE) != tmp / 'state.json' or Path(sim.BETS_FILE) != tmp / 'bets.json':
        raise RuntimeError('Unexpected simulator fixture paths')

    class ReadOnlyHandler(module.Handler):
        def send_error(self, *args, **kwargs):
            SimpleHTTPRequestHandler.send_error(self, *args, **kwargs)

        def do_GET(self):
            if allowed(self.path):
                return super().do_GET()
            rejected.append('unlisted_get')
            self.send_error(405)

        def do_POST(self):
            rejected.append('post')
            self.send_error(405)

    return ReadOnlyHandler


def verify(page, origin, out, result):
    def capture(name, path, action, params=None):
        with page.expect_response(lambda r: endpoint(r.url) == path and all(
            parse_qs(urlsplit(r.url).query).get(k) == [v] for k, v in (params or {}).items()
        )) as pending:
            action()
        response = pending.value
        payload = response.json()
        query = parse_qs(urlsplit(response.url).query)
        result['reads'].append({'step': name, 'endpoint': path, 'http': response.status,
                                'status': payload.get('Status'), 'filters': {
                                    k: query[k] for k in ('marketTypeIds', 'refresh', 'action', 'betNo')
                                    if k in query}})
        assert response.ok and payload['Status'] == 1
        return payload['Data']

    def stat(name, expected, action, params):
        data = capture(name, STAT, action, params)
        rows = {row['BetNo']: [row[key] for key in FIELDS] for row in data['Datas']}
        result['steps'][name] = {'period': data['CurrentPeriodNo'], 'rows': rows,
                                 'tab_totals': data['SumMoney'], 'level': data['Level']}
        assert data['Level'] == 1
        assert str(data['CurrentPeriodNo']) == PERIOD
        assert rows == expected
        assert data['SumMoney'] == [100, 0, 200]
        expect(frame.locator('#PeriodId')).to_have_text(PERIOD)
        expect(frame.locator('#liability .summoney')).to_have_text(['100', '0', '200'])
        expect(frame.locator('#bd_stat_body tr[id]')).to_have_count(len(expected))
        for bet_no, (count, stake, *_) in expected.items():
            row = frame.locator(f'#bd_stat_body tr[id="{bet_no}"]')
            expect(row).to_be_visible()
            expect(row.locator('td').nth(2)).to_have_text(str(count))
            expect(row.locator('td').nth(3)).to_have_text(str(stake))

    result['outcome'] = 'incomplete'
    page.goto(origin + '/App/Index', wait_until='domcontentloaded')
    frame = page.frame_locator('#ifr_main')
    stat('default', DEFAULT, lambda: page.locator('#nav a[name="stat"]').click(), {})
    result['outcome'] = 'steps_reached_after_default_dom'
    result['completed_after_default_dom'] = True
    stat('combined', COMBINED, lambda: frame.locator('#liability .subnav .item').nth(2).click(),
         {'marketTypeIds': '2001,2002,2003'})
    page.screenshot(path=out / 'stat-combined.png')
    data = capture('detail', DETAIL, lambda: frame.locator('tr[id="200201"] .fn-view').click(),
                   {'action': 'stat.detail', 'betNo': '200201'})
    ids = [row['BetId'] for row in data['BetList']]
    result['steps']['detail'] = {'ids': ids, 'record_count': data['RecordCount'],
                                 'level': data['CurrentMemberLevel']}
    assert data['CurrentMemberLevel'] == 1
    # Keep control rows visible in diagnostics without requiring a known mismatch.
    controls = {960003: 'cancelled', 960004: 'sell'}
    effective = [row for row in data['BetList'] if row['BetId'] not in controls]
    result['steps']['detail'].update(
        extra_controls=[controls[i] for i in ids if i in controls],
        raw_total=sum(row['BetMoney'] for row in data['BetList']),
        effective_total=sum(row['BetMoney'] for row in effective),
        raw_matches_summary=(len(ids) == COMBINED[200201][0] and
                             data['TotalBetMoney'] == COMBINED[200201][1]))
    assert data['RecordCount'] == len(ids) == len(set(ids))
    assert [row['BetId'] for row in effective] == [951001, 951002, 951003]
    assert result['steps']['detail']['effective_total'] == COMBINED[200201][1]
    close = frame.locator('.layui-layer:visible .layui-layer-close')
    expect(close).to_be_visible()
    page.screenshot(path=out / 'stat-detail.png')
    close.click()
    expect(close).to_have_count(0)
    expect(frame.locator('#liability')).to_be_visible()
    result['steps']['detail_closed'] = True
    stat('refresh', COMBINED, lambda: frame.locator('#liability .fn-refresh:visible').first.click(),
         {'refresh': '1'})
    result['outcome'] = 'steps_complete'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='existing empty evidence directory')
    args = parser.parse_args()
    if ({n for _, n in socket.if_nameindex()} != {'lo'} or
            os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net')):
        parser.error('Requires a private loopback-only network namespace')
    if any(key.startswith('DAXIN_') for key in os.environ):
        parser.error('Run without inherited DAXIN environment variables')
    out = args.output.resolve()
    if not out.is_dir() or any(out.iterdir()):
        parser.error('--output must be an existing empty directory')

    os.environ['TZ'] = 'Asia/Shanghai'
    time.tzset()
    version = runtime_version()
    result = {'runtime': version, 'reads': [], 'steps': {}, 'blocked': {},
              'server_rejections': [], 'page_errors': 0, 'passed': False}
    blocked = Counter()
    with tempfile.TemporaryDirectory(prefix='riz1288-stat-') as work:
        tmp = Path(work)
        (tmp / 'state.json').write_text(json.dumps({'time_freeze_ts': FREEZE, 'open': True}))
        bets = tmp / 'bets.json'
        seed = json.dumps(fixture()).encode()
        bets.write_bytes(seed)
        result['fixture_sha256'] = sha256(seed).hexdigest()
        handler = local_handler(tmp, result['server_rejections'])
        with ThreadingHTTPServer(('127.0.0.1', 0), handler) as httpd:
            with sync_playwright() as pw, pw.chromium.launch() as browser:
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                origin = f'http://127.0.0.1:{httpd.server_port}'
                try:
                    with browser.new_context(service_workers='block', viewport={'width': 1920, 'height': 960}) as ctx:
                        def guard(route):
                            request = route.request
                            if not request.url.startswith(origin + '/'):
                                blocked['off_origin'] += 1
                            elif request.method != 'GET' or not allowed(request.url):
                                path = endpoint(request.url)
                                blocked[path if re.fullmatch(r'/[a-z]+/[a-z]+', path) else 'unlisted'] += 1
                            else:
                                return route.continue_()
                            route.abort()

                        def deny_socket(ws):
                            blocked['websocket'] += 1
                            ws.close()

                        ctx.route('**/*', guard)
                        ctx.route_web_socket('**/*', deny_socket)
                        page = ctx.new_page()
                        RequestObservatory(origin, result).attach(page)
                        page.set_default_timeout(8000)
                        page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
                        result['chromium'] = browser.version
                        verify(page, origin, out, result)
                except Exception as exc:
                    result['error_type'] = type(exc).__name__
                    result['error'] = re.sub(r'https?://\S+', '<redacted>', str(exc).split('\n', 1)[0])
                finally:
                    httpd.shutdown()
                    thread.join()
        result['bets_unchanged'] = bets.read_bytes() == seed
    result['blocked'] = dict(blocked)
    result['source_stable'] = runtime_version() == version
    result['passed'] = (not any((result.get('error_type'), blocked, result['server_rejections'],
                                result['page_errors'])) and result['bets_unchanged'] and result['source_stable'])
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'steps': list(result['steps']), 'blocked': result['blocked']}))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
