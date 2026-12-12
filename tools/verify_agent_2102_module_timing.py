#!/usr/bin/env python3
"""RIZ-1328: observe the 2102 stat transition in a loopback-only disposable sim."""
import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

from verify_agent_u05_control_profit_settings_2001 import ROOT, login, response_after

OUT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1328'
TIMEOUT_MS = 5000
HANDICAP = '#liability select[name=handicapId]'
ACCOUNT_FILTER = '#account input[name=account]'
WATCH = {'/g/App/Index': 'frame', '/Stat/GetBetData': 'stat', '/Member/GetMemberList': 'account'}
PRIMER = """
if (window === window.top) {
  const now = () => performance.timeOrigin + performance.now();
  const timeline = window.__timingProbe = {views: [], clicks: [], loadedFrames: []};
  let previous = '';
  const visible = (node) => !!node && !!node.getClientRects().length
    && node.ownerDocument.defaultView.getComputedStyle(node).visibility !== 'hidden';
  timeline.sample = () => {
    const frame = document.querySelector('#ifr_main');
    const w = frame?.contentWindow;
    let next;
    try {
      const d = w?.document;
      const account = d?.querySelector('#account');
      const stat = d?.querySelector('#liability');
      const select = stat?.querySelector('select[name=handicapId]');
      next = {
        game: Number(w?.Global?.GameId) || null,
        frame_generation: w?.performance.timeOrigin ?? null,
        level: Number(w?.Global?.Level) || null,
        iframe_load_callback: typeof frame?.onload === 'function',
        route: decodeURIComponent(w?.location.hash || '').split('?')[0] || null,
        account_mounted: !!account, account_visible: visible(account?.querySelector('input[name=account]')),
        stat_mounted: !!stat, stat_visible: visible(stat),
        selector_present: !!select, selector_visible: visible(select) && visible(frame),
      };
    } catch (_) {
      next = {frame_inaccessible: true};
    }
    const key = JSON.stringify(next);
    if (key !== previous) timeline.views.push({t: now(), ...next});
    previous = key;
    return next;
  };
  document.addEventListener('click', (event) => {
    const item = event.target.closest('#lottery_list a[gameid], #nav a[name="stat"], #nav a[name="account.list"]');
    if (item) timeline.clicks.push({t: now(), target: item.getAttribute('gameid') || item.name});
    timeline.sample();
  }, true);
  document.addEventListener('load', (event) => {
    if (event.target.id === 'ifr_main') {
      const view = timeline.sample();
      timeline.loadedFrames.push(view.frame_generation);
    }
  }, true);
  const sample = () => { timeline.sample(); requestAnimationFrame(sample); };
  requestAnimationFrame(sample);
}
"""


def now():
    return time.time_ns() / 1_000_000


@contextmanager
def sim_server(work, password):
    state, bets = work / 'state.json', work / 'bets.json'
    account = {'MemberId': 880002, 'MemberLevel': 3, 'ParentId': 880001, 'ParentLevel': 2,
               'Account': 'qa_timing_agent', 'CustomAccount': 'qa_timing_agent', 'MoneyType': 1,
               'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
               'PasswordHash': hashlib.sha256(('daxin-local:' + password).encode()).hexdigest()}
    state.write_text(json.dumps({'agent_accounts': [
        {'MemberId': 880001, 'MemberLevel': 2, 'ParentId': 0, 'Account': 'qa_timing_parent'},
        account, {'MemberId': 880003, 'MemberLevel': 11, 'ParentId': 880002, 'ParentLevel': 3,
                  'Account': 'qa_timing_member', 'MoneyType': 1},
    ]}))
    bets.write_text('[]')
    env = {'PATH': os.environ['PATH'], 'HOME': str(work), 'NO_PROXY': '*',
           'DAXIN_STATE_FILE': str(state), 'DAXIN_BETS_FILE': str(bets),
           'DAXIN_STATE_ISOLATION_DIR': str(work), 'DAXIN_ISOLATE_STATE': '1',
           'DAXIN_GO_CONTROL_SYNC': '0', 'DAXIN_GO_ODDS_SYNC': '0'}
    base = 'http://127.0.0.1:19602'
    launcher = """
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from server import Handler
# Suppress the production harness's shared 404 log, without changing HTTP status.
Handler.send_error = SimpleHTTPRequestHandler.send_error
with ThreadingHTTPServer(('127.0.0.1', 19602), Handler) as server:
    server.serve_forever()
"""
    with (work / 'server.log').open('wb') as log:
        process = subprocess.Popen([sys.executable, '-c', launcher], cwd=ROOT / 'daxin-agent',
                                   env=env, stdout=log, stderr=log)
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError('disposable sim exited during startup')
                try:
                    with urlopen(base + '/', timeout=1) as response:
                        assert response.status == 200
                    break
                except URLError:
                    time.sleep(.1)
            else:
                raise RuntimeError('disposable sim did not become ready')
            yield base
        finally:
            process.terminate()
            process.wait(timeout=5)


def observe_network(page):
    requests = {}

    def on_request(request):
        url = urlsplit(request.url)
        path = re.sub(r'^/(?:g/)?\(S\([^)]+\)\)', '', url.path)
        if path != '/g/App/Index':
            path = path.removeprefix('/g')
        if path not in WATCH:
            return
        query = parse_qs(url.query)
        frame_query = parse_qs(urlsplit(request.frame.url).query)
        requests[request] = {
            'kind': WATCH[path], 'sent': now(),
            'game': next(iter(query.get('GameId') or query.get('gameId') or frame_query.get('GameId', [])), None),
            'handicap': next(iter(query.get('handicapId', [])), None),
        }

    def on_response(response):
        if response.request in requests:
            requests[response.request].update(headers=now(), http=response.status)

    def on_finished(request):
        if request in requests:
            requests[request]['finished'] = now()

    def on_failed(request):
        if request in requests:
            requests[request]['failed'] = now()

    page.on('request', on_request)
    page.on('response', on_response)
    page.on('requestfinished', on_finished)
    page.on('requestfailed', on_failed)
    return requests


def verify(page, base, password, trial):
    page.add_init_script(PRIMER)
    page.route('**/*', lambda route: route.continue_()
               if route.request.url.startswith(base + '/') else route.abort())
    requests = observe_network(page)
    trial['stage'] = 'login'
    login(page, base, 'qa_timing_agent', password)
    frame = page.frame_locator('#ifr_main')
    account_menu = page.locator('#nav a[name="account.list"]')
    stat_menu = page.locator('#nav a[name="stat"]')
    handicap = frame.locator(HANDICAP)

    def switch(gid):
        page.locator(f'#lottery_list .item[gameid="{gid}"]').click()
        return page.wait_for_function("""gid => {
          const w = document.querySelector('#ifr_main').contentWindow;
          if (Number(w.Global?.GameId) !== gid || !w.G?.hashFn?.account) return false;
          return window.__timingProbe.sample();
        }""", arg=gid, timeout=TIMEOUT_MS).json_value()

    def account_to_stat():
        trial['stage'] = '2001-account'
        account_response = response_after(page, '/Member/GetMemberList', account_menu.click)
        assert account_response.json()['Status'] == 1
        expect(frame.locator(ACCOUNT_FILTER)).to_be_visible(timeout=TIMEOUT_MS)
        trial['stage'] = '2001-stat'
        assert response_after(page, '/Stat/GetBetData', stat_menu.click).json()['Status'] == 1
        expect(handicap).to_be_visible(timeout=TIMEOUT_MS)

    account_to_stat()
    trial['stage'] = '2001-handicap'
    original = handicap.input_value()
    other = '2' if original == '1' else '1'
    for target in (other, original):
        assert response_after(page, '/Stat/GetBetData', lambda: handicap.select_option(target),
                              query={'handicapId': target}).json()['Status'] == 1
        expect(handicap).to_have_value(target, timeout=TIMEOUT_MS)
    trial['stage'] = 'switch-via-2002-2003'
    switch(2002)
    switch(2003)

    def observe(name, target, click):
        start = now()
        row = {'mode': name}
        trial['transitions'].append(row)
        try:
            row['route_ready_snapshot'] = click()
            expect(handicap).to_be_visible(timeout=TIMEOUT_MS)
            row['locator_passed'] = True
        except (AssertionError, PlaywrightTimeout):
            row['locator_passed'] = False
        if target == '2102':
            # A transient stat render is not enough if the iframe load event later changes its route.
            try:
                page.wait_for_function("""() => {
                  const probe = window.__timingProbe;
                  const view = probe.sample();
                  return view.game === 2102 && probe.loadedFrames.includes(view.frame_generation);
                }""", timeout=TIMEOUT_MS)
                row['frame_load_observed'] = True
            except PlaywrightTimeout:
                row['frame_load_observed'] = False
        row['final_view'] = page.evaluate('window.__timingProbe.sample()')
        timeline = page.evaluate('({views: __timingProbe.views, clicks: __timingProbe.clicks})')
        previous = [v for v in timeline['views'] if v['t'] < start]
        row['before'] = previous[-1] if previous else None
        clicks = [c for c in timeline['clicks'] if c['t'] >= start and c['target'] == target]
        origin = clicks[0]['t'] if clicks else start
        row['click_seen'] = bool(clicks)
        row['view_changes'] = [v for v in timeline['views'] if v['t'] >= origin]
        row['network'] = []
        for request, details in list(requests.items()):
            if details['sent'] < origin:
                continue
            if details['kind'] == 'stat' and details.get('finished') and details.get('http') == 200:
                try:
                    details['app_status'] = request.response().json().get('Status')
                except (ValueError, AttributeError):
                    details['app_status'] = None
            row['network'].append({k + '_ms' if k in ('sent', 'headers', 'finished', 'failed') else k:
                                   round(v - origin, 1) if k in ('sent', 'headers', 'finished', 'failed') else v
                                   for k, v in details.items()})
        for v in [*row['view_changes'], *([row['before']] if row['before'] else [])]:
            v['ms'] = round(v.pop('t') - origin, 1)
        current = row['final_view']
        row['target_stat_finished'] = any(r['kind'] == 'stat' and r['game'] == '2102'
                                          and r.get('app_status') == 1 for r in row['network'])
        row['target_stat_mounted'] = any(v.get('game') == 2102 and v.get('stat_mounted')
                                         for v in row['view_changes'])
        row['passed'] = (row['click_seen'] and row['locator_passed'] and current.get('game') == 2102
                         and current.get('level') == 3
                         and current.get('route') == '#!stat' and current.get('selector_visible')
                         and row['target_stat_finished'] and row.get('frame_load_observed', True))

    trial['stage'] = 'carry-stat'
    observe('carry-stat-2003-to-2102', '2102', lambda: switch(2102))
    trial['stage'] = '2102-open-account'
    assert response_after(page, '/Member/GetMemberList', account_menu.click).json()['Status'] == 1
    expect(frame.locator(ACCOUNT_FILTER)).to_be_visible(timeout=TIMEOUT_MS)
    trial['stage'] = '2102-click-stat'
    observe('account-menu-to-stat-on-2102', 'stat', stat_menu.click)
    trial['stage'] = 'complete'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trials', type=int, default=8)
    args = parser.parse_args()
    if args.trials < 1 or {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('positive trial count and loopback-only network namespace required')
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='agent-2102-timing-', dir=OUT))
    password = secrets.token_hex(8)
    result = {'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'shell_sha256': hashlib.sha256((ROOT / 'daxin-agent/webroot/_pages/index.html').read_bytes()).hexdigest(),
              'source': 'local sim, synthetic level-3 agent, no shared QA files', 'timeout_ms': TIMEOUT_MS,
              'trials': []}
    with tempfile.TemporaryDirectory(prefix='daxin-agent-timing-') as tmp, sim_server(Path(tmp), password) as base:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            for i in range(args.trials):
                trial = {'trial': i + 1, 'transitions': []}
                result['trials'].append(trial)
                page = browser.new_page(viewport={'width': 1560, 'height': 950}, service_workers='block')
                page.set_default_timeout(TIMEOUT_MS)
                try:
                    verify(page, base, password, trial)
                except (AssertionError, PlaywrightTimeout) as exc:
                    trial['setup_error'] = type(exc).__name__
                    trial['setup_view'] = page.evaluate('window.__timingProbe?.sample()')
                finally:
                    page.context.close()
            browser.close()
    rows = [transition for trial in result['trials'] for transition in trial['transitions']]
    result['passed'] = (len(rows) == args.trials * 2 and all(r['passed'] for r in rows)
                        and not any('setup_error' in t for t in result['trials']))
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
