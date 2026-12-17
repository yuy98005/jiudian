#!/usr/bin/env python3
"""RIZ-1562 native member-PC A/B selection, persistence, submit and readback."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import traceback
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEMBER = ROOT / 'daxin-member'
OUT = ROOT / 'capture-evidence/local-verification/tester-3/RIZ-1562/independent-multi-handicap-retest/browser'
ODDS_SELECTOR = '[id="201201"] .odds .status1'
SIM_OPEN_EPOCH = int(time.mktime((2026, 12, 17, 12, 0, 0, 0, 0, -1)))
SIM_OPEN_TS = str(SIM_OPEN_EPOCH)

PROBE_JS = r"""() => {
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const selects = [...document.querySelectorAll('select')].map((sel) => ({
    name: sel.name || '',
    id: sel.id || '',
    options: [...sel.options].slice(0, 12).map((o) => ({
      value: o.value,
      text: norm(o.text),
      selected: !!o.selected,
    })),
  }));
  const radios = [...document.querySelectorAll('input[type=radio],input[type=checkbox]')]
    .filter((el) => /handicap|盘口/i.test((el.name || '') + ' ' + (el.id || '') + ' ' + (el.className || '')))
    .slice(0, 12)
    .map((el) => ({name: el.name || '', id: el.id || '', value: el.value, checked: !!el.checked, type: el.type}));
  const cell = document.getElementById('201201');
  const oddsNode = cell ? cell.querySelector('.odds .status1') : null;
  const oddsWrap = cell ? cell.querySelector('.odds') : null;
  let oddsVisible = false;
  let visibleQuote = '';
  if (oddsNode) {
    const style = window.getComputedStyle(oddsNode);
    oddsVisible = style.display !== 'none' && style.visibility !== 'hidden' && oddsNode.getClientRects().length > 0;
  }
  if (oddsWrap) {
    const shown = [...oddsWrap.querySelectorAll('span')].find((el) => {
      const style = window.getComputedStyle(el);
      return style.display !== 'none' && style.visibility !== 'hidden' && el.getClientRects().length > 0;
    });
    visibleQuote = shown ? norm(shown.textContent) : '';
  }
  const period = document.getElementById('PeriodId');
  const selected = selects.flatMap((sel) => sel.options.filter((o) => o.selected).map((o) => ({
    name: sel.name, id: sel.id, value: o.value, text: o.text,
  })));
  const nav = [...document.querySelectorAll('a[name]')].slice(0, 12).map((a) => a.getAttribute('name') || '');
  const labels = [...document.querySelectorAll('a,button,label,option,span')]
    .map((el) => norm(el.textContent))
    .filter((text) => text === 'A盘' || text === 'B盘' || text === 'A' || text === 'B')
    .slice(0, 8);
  return {
    url_path: location.pathname,
    game_id: (window.Global && window.Global.GameId != null) ? String(window.Global.GameId) : '',
    hash: location.hash || '',
    period_text: period ? norm(period.textContent) : '',
    odds_201201: oddsNode ? norm(oddsNode.textContent) : '',
    odds_201201_visible: oddsVisible,
    visible_quote: visibleQuote,
    odds_cell_present: !!cell,
    css_attribute_count: document.querySelectorAll('[id="201201"] .odds .status1').length,
    selects: selects,
    handicap_radios: radios,
    selected_options: selected,
    nav_names: nav,
    handicap_labels: labels,
    has_b_label: norm(document.body && document.body.innerText).includes('B盘'),
    has_a_label: norm(document.body && document.body.innerText).includes('A盘'),
    is_draw_result: location.pathname.indexOf('GetLatestDrawResult') !== -1,
  };
}"""


def free_port():
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def prepare_isolation():
    for key in (
        'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE', 'DAXIN_STATE_ISOLATION_DIR',
        'DAXIN_STATE_ISOLATED', 'DAXIN_USE_SHARED_STATE', 'DAXIN_MEMBER_LOCAL',
        'DAXIN_SHARED_STATE_EXPLICIT', 'DAXIN_GO_QUOTE_BASE', 'DAXIN_GO_API_BASE',
    ):
        os.environ.pop(key, None)
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim_isolation
    isolation = sim_isolation.prepare_isolated_state(prefix='riz1562-tester3-independent')
    state_path = Path(isolation['state_file'])
    state = json.loads(state_path.read_text(encoding='utf-8'))
    accounts = state.setdefault('agent_accounts', [])
    member = next((row for row in accounts if int(row.get('MemberId') or 0) == 4327489), None)
    if member is None:
        member = {
            'MemberId': 4327489, 'ParentId': 4327465, 'MemberLevel': 11,
            'Account': 'huiyuan111', 'CustomAccount': 'huiyuan1111', 'MoneyType': 1,
            'Amount': 100000, 'Balance': 98500,
        }
        accounts.append(member)
    member['LimitWaterSettings'] = {
        '2002': {
            'LimitWaterSetting': [{
                'MarketTypeId': 21002, 'OneBetMin': 2, 'OneBetMax': 100000, 'OneItemMax': 1000000,
                'WaterSetting': [
                    {'HandicapId': 1, 'MarketTypeId': 21002, 'WaterRate': 0.865},
                    {'HandicapId': 2, 'MarketTypeId': 21002, 'WaterRate': 3.005},
                ],
            }],
            'EarnWaterHandicap': [{
                'BalanceGroup': 1, 'HandicapIds': [1, 2], 'ParentHandicapIds': [1, 2],
            }],
        },
    }
    selected = state.get('member_handicap_selected') or {}
    for key in list(selected):
        if '4327489' in key or 'huiyuan111' in key:
            selected.pop(key, None)
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    Path(isolation['bets_file']).write_text('[]', encoding='utf-8')
    return isolation


def install_rsa_fixture():
    dest = ROOT / 'shared' / 'local_rsa_private.pem'
    if dest.exists():
        return {'installed': False, 'reason': 'worktree already had the gitignored local development key'}
    source = Path('/opt/workspaces/other-project/shared/local_rsa_private.pem')
    if not source.is_file():
        raise RuntimeError('local development RSA key is missing')
    dest.write_bytes(source.read_bytes())
    dest.chmod(0o600)
    return {'installed': True, 'reason': 'temporary gitignored local development key; removed after capture'}


def remove_rsa_fixture(info):
    if info.get('installed'):
        try:
            (ROOT / 'shared' / 'local_rsa_private.pem').unlink()
        except FileNotFoundError:
            pass


def start_member(isolation):
    port = free_port()
    env = os.environ.copy()
    env['PORT'] = str(port)
    env['PYTHONUNBUFFERED'] = '1'
    env['DAXIN_STATE_FILE'] = isolation['state_file']
    env['DAXIN_BETS_FILE'] = isolation['bets_file']
    env['DAXIN_STATE_ISOLATION_DIR'] = isolation.get('isolation_dir') or ''
    env['DAXIN_STATE_ISOLATED'] = '1'
    for key in ('DAXIN_MEMBER_LOCAL', 'DAXIN_USE_SHARED_STATE', 'DAXIN_GO_QUOTE_BASE', 'DAXIN_GO_API_BASE'):
        env.pop(key, None)
    log_path = OUT / 'member-server.log'
    log_fp = open(log_path, 'w', encoding='utf-8')
    proc = subprocess.Popen(
        [sys.executable, str(MEMBER / 'server.py')], cwd=str(MEMBER), env=env,
        stdout=log_fp, stderr=subprocess.STDOUT,
    )
    url = 'http://127.0.0.1:%d/' % port
    deadline = time.time() + 20
    ready = False
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        try:
            import urllib.request
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    ready = True
                    break
        except Exception:
            time.sleep(0.15)
    if not ready:
        try:
            proc.kill()
        except Exception:
            pass
        log_fp.close()
        tail = log_path.read_text(encoding='utf-8', errors='replace')[-2000:]
        raise RuntimeError('member server did not become ready: %s' % tail)
    return {
        'proc': proc, 'log_fp': log_fp, 'port': port, 'url': url.rstrip('/'),
        'log': str(log_path), 'sim_path': str(ROOT / 'shared' / 'sim.py'),
    }


def stop_member(server):
    proc = server.get('proc')
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    fp = server.get('log_fp')
    if fp:
        fp.close()


def install_sim_time_route(page, result):
    def continue_with_open_market_time(route):
        url = route.request.url
        if not any(name in url for name in ('GetBetData', 'DoBet', 'GetBetDetails')):
            route.continue_()
            return
        if '_sim_ts=' not in url:
            url += ('&' if '?' in url else '?') + '_sim_ts=' + SIM_OPEN_TS
            result['sim_time_route']['injected_requests'] += 1
        kwargs = {'url': url}
        if '/Bet/DoBet' in url:
            post_data = route.request.post_data or ''
            if '_sim_ts=' not in post_data:
                kwargs['post_data'] = post_data + ('&' if post_data else '') + '_sim_ts=' + SIM_OPEN_TS
                result['sim_time_route']['dobet_form_injections'] += 1
            result['sim_time_route']['continued_dobet_urls'].append(url)
        route.continue_(**kwargs)

    page.context.route('**/*', continue_with_open_market_time)


def login(page, base):
    page.goto(base + '/', wait_until='domcontentloaded', timeout=15000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(500)
    page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(250)
    if page.locator('.fn-device-type').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(350)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    deadline = time.time() + 20
    while time.time() < deadline:
        if page.locator('#lottery_list .item[domain]').count():
            return
        dismiss(page)
        if page.locator('.fn-agree').count():
            page.locator('.fn-agree').first.click(force=True)
            page.wait_for_timeout(400)
        page.wait_for_timeout(300)
    raise TimeoutError('login did not reach the game shell')


def dismiss(page):
    for _ in range(4):
        for fr in page.frames:
            try:
                if not fr.locator('.layui-layer:visible').count():
                    continue
                fr.locator(
                    '.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close'
                ).first.click(force=True, timeout=1200)
                page.wait_for_timeout(250)
            except Exception:
                pass
        if not any(fr.locator('.layui-layer:visible').count() for fr in page.frames):
            return


def frame_rows(page):
    rows = []
    for fr in page.frames:
        try:
            data = fr.evaluate(PROBE_JS)
        except Exception as exc:
            data = {'url_path': '', 'error': str(exc).split('\n')[0]}
        data['frame_name'] = fr.name
        rows.append(data)
    return rows


def betting_frame(page):
    for fr in page.frames:
        if fr.name == 'ifr_main':
            return fr
    return None


def probe_frame(fr):
    data = fr.evaluate(PROBE_JS)
    data['frame_name'] = fr.name
    return data


def wait_betting_game(page, gid, timeout=20):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        fr = betting_frame(page)
        if fr is not None:
            try:
                last = probe_frame(fr)
            except Exception as exc:
                last = {'frame_name': 'ifr_main', 'error': str(exc).split('\n')[0]}
            if (
                str(last.get('game_id')) == str(gid)
                and not last.get('is_draw_result')
                and last.get('frame_name') == 'ifr_main'
            ):
                return fr, last
        time.sleep(0.2)
    raise TimeoutError('ifr_main did not reach game %s last=%s' % (gid, json.dumps(last, ensure_ascii=False)[:800]))


def wait_odds(page, gid, timeout=90):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        fr = betting_frame(page)
        if fr is not None:
            try:
                last = probe_frame(fr)
            except Exception as exc:
                last = {'frame_name': 'ifr_main', 'error': str(exc).split('\n')[0]}
            if (
                str(last.get('game_id')) == str(gid)
                and last.get('odds_201201')
                and last.get('odds_201201_visible')
                and last.get('visible_quote') not in ('', '封盘')
                and not last.get('is_draw_result')
            ):
                count = fr.locator(ODDS_SELECTOR).count()
                last['playwright_attribute_count'] = count
                if count:
                    return fr, last
        time.sleep(0.2)
    raise TimeoutError('ifr_main odds cell 201201 not visible last=%s' % json.dumps(last, ensure_ascii=False)[:800])


def click_lottery(page, gid):
    item = page.locator('#lottery_list .item[id="%s"]' % gid).first
    item.wait_for(state='attached', timeout=5000)
    try:
        if not item.is_visible():
            page.locator('.link-more').first.hover(timeout=2000)
            page.wait_for_timeout(250)
    except Exception:
        pass
    item.evaluate('(el)=>el.click()')


def open_liangm(page, gid):
    click_lottery(page, gid)
    fr, _ready = wait_betting_game(page, gid)
    link = fr.locator('a[name="liangm"]').first
    link.wait_for(state='attached', timeout=8000)
    link.click(timeout=5000, force=True)
    return wait_odds(page, gid)[0]


def summarize(page):
    fr = betting_frame(page)
    if fr is None:
        return {'frame_name': None, 'error': 'ifr_main missing'}
    try:
        bet = probe_frame(fr)
    except Exception as exc:
        return {'frame_name': 'ifr_main', 'error': str(exc).split('\n')[0]}
    try:
        bet['playwright_attribute_count'] = fr.locator(ODDS_SELECTOR).count()
    except Exception:
        bet['playwright_attribute_count'] = 0
    selects = bet.get('selects') or []
    return {
        'frame_name': 'ifr_main',
        'game_id': bet.get('game_id'),
        'hash': bet.get('hash'),
        'url_path': bet.get('url_path'),
        'is_draw_result': bet.get('is_draw_result'),
        'period_text': bet.get('period_text'),
        'odds_201201': bet.get('odds_201201'),
        'odds_201201_visible': bet.get('odds_201201_visible'),
        'visible_quote': bet.get('visible_quote'),
        'css_attribute_count': bet.get('css_attribute_count'),
        'playwright_attribute_count': bet.get('playwright_attribute_count'),
        'selected_options': bet.get('selected_options') or [],
        'handicap_selects': [
            sel for sel in selects
            if 'handicap' in ((sel.get('name') or '') + (sel.get('id') or '')).lower()
            or any((opt.get('text') or '') in ('A', 'B', 'A盘', 'B盘') for opt in sel.get('options') or [])
        ],
        'handicap_radios': bet.get('handicap_radios') or [],
        'handicap_labels': bet.get('handicap_labels') or [],
        'nav_names': bet.get('nav_names') or [],
        'has_b_label': bet.get('has_b_label'),
        'has_a_label': bet.get('has_a_label'),
    }


def handicap_choice(summary):
    for sel in summary.get('handicap_selects') or []:
        for opt in sel.get('options') or []:
            text = opt.get('text') or ''
            if str(opt.get('value')) == '2' or text in ('B', 'B盘'):
                return {
                    'kind': 'select', 'name': sel.get('name'), 'id': sel.get('id'),
                    'value': opt.get('value'), 'text': text,
                }
    for radio in summary.get('handicap_radios') or []:
        if str(radio.get('value')) == '2':
            return {'kind': 'radio', 'name': radio.get('name'), 'id': radio.get('id'), 'value': radio.get('value')}
    return None


def select_b(page, choice):
    fr = betting_frame(page)
    if fr is None:
        raise RuntimeError('ifr_main missing while selecting B')
    if choice['kind'] == 'select':
        target = 'select[name="%s"]' % choice['name'] if choice.get('name') else 'select[id="%s"]' % choice['id']
        fr.locator(target).first.select_option(value=str(choice['value']), timeout=5000)
    else:
        name = choice.get('name') or ''
        fr.locator('input[name="%s"][value="2"]' % name).first.check(force=True, timeout=5000)
    page.wait_for_timeout(800)


def selected_is_b(summary):
    for opt in summary.get('selected_options') or []:
        if str(opt.get('value')) == '2' or (opt.get('text') or '') in ('B', 'B盘'):
            return True
    for radio in summary.get('handicap_radios') or []:
        if radio.get('checked') and str(radio.get('value')) == '2':
            return True
    return False


def phase_ready(summary):
    return bool(
        summary
        and summary.get('frame_name') == 'ifr_main'
        and not summary.get('is_draw_result')
        and str(summary.get('game_id')) == '2002'
        and summary.get('period_text')
        and summary.get('odds_201201')
        and summary.get('odds_201201_visible')
        and summary.get('visible_quote') not in (None, '', '封盘')
        and summary.get('playwright_attribute_count')
    )


def read_info_handicap(page):
    page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
    deadline = time.time() + 8
    while time.time() < deadline:
        fr = betting_frame(page)
        if fr is not None:
            try:
                found = fr.evaluate(
                    """() => {
                      const th = [...document.querySelectorAll('th')].find(el => (el.textContent || '').trim() === '盘口');
                      if (!th) return null;
                      const td = th.nextElementSibling;
                      return td ? td.textContent.trim() : null;
                    }"""
                )
            except Exception:
                found = None
            if found:
                return found
        time.sleep(0.2)
    return None


def place_bet_native(page):
    fr = betting_frame(page)
    if fr is None:
        raise RuntimeError('ifr_main missing before native submit')
    fr.locator('[id="201201"] .odds').first.click(timeout=5000, force=True)
    fr.locator('#betmoney').fill('2')
    fr.locator('#btn_orderconfirm').click(timeout=5000, force=True)
    fr.locator('#order #btn_submit').wait_for(state='visible', timeout=8000)
    page.screenshot(path=str(OUT / 'native-order-b.png'), full_page=True)
    with page.expect_response(lambda response: '/Bet/DoBet' in response.url, timeout=15000) as pending:
        fr.locator('#order #btn_submit').click(timeout=5000, force=True)
    response = pending.value
    payload = response.json()
    post = urllib.parse.parse_qs(response.request.post_data or '')
    bet_params = [json.loads(value) for value in post.get('betParams') or []]
    return {
        'status': response.status,
        'response_url': response.url,
        'request_had_sim_ts': '_sim_ts=' in (response.request.post_data or ''),
        'request': {'betParams': bet_params},
        'response': payload,
    }


def read_bet_detail_native(page, bet_id):
    with page.expect_response(lambda response: '/App/GetBetDetails' in response.url, timeout=15000) as pending:
        page.locator('a[href="#!betdetail"]').first.click(timeout=5000, force=True)
    payload = pending.value.json()
    rows = ((payload.get('Data') or {}).get('BetDetails') or [])
    row = next((item for item in rows if int(item.get('BetId') or 0) == int(bet_id)), None)
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT / 'native-bet-detail-b.png'), full_page=True)
    return {'response_status': pending.value.status, 'row': row, 'rows_returned': len(rows)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    isolation = prepare_isolation()
    rsa_fixture = install_rsa_fixture()
    server = None
    result = {
        'ticket': 'RIZ-1562',
        'step': 'independent-multi-handicap-retest',
        'base_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'worktree': str(ROOT),
        'product_files_modified_by_driver': False,
        'rsa_fixture': rsa_fixture,
        'frame_fix': {
            'rejected': 'any frame whose URL contains GameId=2002, including GetLatestDrawResult',
            'accepted': 'frame name ifr_main and Global.GameId, then attribute selector [id="201201"]',
        },
        'server': {},
        'isolation': {
            'state_file': isolation['state_file'],
            'bets_file': isolation['bets_file'],
            'isolation_dir': isolation.get('isolation_dir'),
            'member_id': 4327489,
            'game_id': 2002,
            'handicap_ids': [1, 2],
            'authorization_source': 'EarnWaterHandicap plus matching ParentHandicapIds and A/B WaterSetting',
        },
        'dobet_count': 0,
        'native_submit': None,
        'native_readback': None,
        'sim_time_route': {
            'patterns': ['context.route(**/*) filtered to GetBetData, DoBet and GetBetDetails'],
            'mode': 'route.continue_ adds the same local _sim_ts to request URLs and the DoBet form; no route.fulfill, DOM injection or response injection',
            'parameter': '_sim_ts',
            'epoch': SIM_OPEN_EPOCH,
            'local_time': time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(SIM_OPEN_EPOCH)),
            'injected_requests': 0,
            'dobet_form_injections': 0,
            'continued_dobet_urls': [],
        },
        'personal_info': [],
        'bet_data_samples': [],
        'bet_data_requests': [],
        'js_errors': [],
        'phases': {},
        'b_choice': None,
        'b_selectable': False,
        'b_selected': False,
        'capture_complete': False,
        'b_reinit_passed': False,
        'passed': False,
    }
    try:
        server = start_member(isolation)
        result['server'] = {
            'url': server['url'],
            'log': server['log'],
            'sim_path': server['sim_path'],
        }

        def on_response(response):
            url = response.url
            if '/Bet/DoBet' in url:
                result['dobet_count'] += 1
            if 'GetPersonalInfo' not in url and 'GetBetData' not in url:
                return
            item = {'path': url.split('?', 1)[0].split('/(S')[-1], 'status': response.status}
            if item['path'].startswith('('):
                item['path'] = '/' + item['path'].split('/', 1)[-1]
            try:
                payload = response.json()
            except Exception:
                payload = None
            data = (payload or {}).get('Data') if isinstance(payload, dict) else None
            if isinstance(data, dict) and 'GetPersonalInfo' in url:
                item['handicap_ids'] = data.get('HandicapIds')
                item['handicap_names'] = data.get('HandicapNames')
                result['personal_info'].append(item)
            elif isinstance(data, dict) and 'GetBetData' in url and 'PeriodNo' in data:
                item['sim_ts'] = (urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get('_sim_ts') or [None])[0]
                odds = None
                for row in data.get('OddsDatas') or []:
                    if str(row.get('BetNo')) == '201201':
                        odds = row.get('Odds')
                        break
                item['period_no'] = data.get('PeriodNo')
                item['odds_201201'] = odds
                item['handicap_id'] = data.get('HandicapId')
                if len(result['bet_data_samples']) < 16:
                    result['bet_data_samples'].append(item)

        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
            ctx = browser.new_context(viewport={'width': 1450, 'height': 930}, service_workers='block')
            page = ctx.new_page()
            page.set_default_timeout(10000)
            page.on('response', on_response)
            page.on('pageerror', lambda error: result['js_errors'].append(str(error)))
            def on_request(request):
                if '/Bet/GetBetData' in request.url and len(result['bet_data_requests']) < 20:
                    result['bet_data_requests'].append({
                        'query': urllib.parse.parse_qs(urllib.parse.urlsplit(request.url).query),
                        'post': urllib.parse.parse_qs(request.post_data or ''),
                    })
            page.on('request', on_request)
            install_sim_time_route(page, result)
            login(page, server['url'])
            open_liangm(page, 2002)
            page.wait_for_timeout(400)
            result['phases']['initial'] = summarize(page)
            result['frames_initial'] = [
                {'name': row.get('frame_name'), 'path': row.get('url_path'), 'game_id': row.get('game_id')}
                for row in frame_rows(page)
            ]
            page.screenshot(path=str(OUT / 'initial-2002-liangm.png'), full_page=True)
            choice = handicap_choice(result['phases']['initial'])
            result['b_choice'] = choice
            result['b_selectable'] = bool(choice)
            if choice:
                select_b(page, choice)
                result['phases']['selected'] = summarize(page)
                result['b_selected'] = selected_is_b(result['phases']['selected'])
                page.screenshot(path=str(OUT / 'after-select-b.png'), full_page=True)

            fr = betting_frame(page)
            fr.locator('.fn-refresh-bet').first.click(timeout=5000, force=True)
            page.wait_for_timeout(800)
            wait_odds(page, 2002)
            result['phases']['refresh'] = summarize(page)
            page.screenshot(path=str(OUT / 'after-refresh.png'), full_page=True)

            open_liangm(page, 2001)
            page.wait_for_timeout(300)
            open_liangm(page, 2002)
            page.wait_for_timeout(400)
            result['phases']['reopen'] = summarize(page)
            page.screenshot(path=str(OUT / 'after-reopen-2002.png'), full_page=True)

            page.reload(wait_until='domcontentloaded', timeout=15000)
            page.wait_for_timeout(800)
            dismiss(page)
            if page.locator('.fn-agree').count():
                page.locator('.fn-agree').first.click(force=True)
                page.wait_for_timeout(800)
            if not page.locator('#lottery_list .item[domain]').count():
                if page.locator('input[name=account]').count() or page.locator('input[name=SafeCode]').count():
                    login(page, server['url'])
            open_liangm(page, 2002)
            page.wait_for_timeout(400)
            result['phases']['reload'] = summarize(page)
            page.screenshot(path=str(OUT / 'after-reload.png'), full_page=True)
            result['native_submit'] = place_bet_native(page)
            page.wait_for_timeout(700)
            dismiss(page)
            submit_data = result['native_submit']['response'].get('Data')
            submit_items = submit_data.get('BetItems') if isinstance(submit_data, dict) else None
            if not submit_items:
                raise RuntimeError('native DoBet did not return a successful BetItems payload: %s'
                                   % json.dumps(result['native_submit']['response'], ensure_ascii=False))
            item = submit_items[0]
            result['info_handicap_names'] = read_info_handicap(page)
            page.screenshot(path=str(OUT / 'personal-info-handicap.png'), full_page=True)
            result['native_readback'] = read_bet_detail_native(page, item.get('BetId'))
            stored_bets = json.loads(Path(isolation['bets_file']).read_text(encoding='utf-8'))
            result['stored_bet'] = next(
                (row for row in stored_bets if int(row.get('BetId') or 0) == int(item.get('BetId') or 0)), None)
            ctx.close()
            browser.close()

        result['capture_complete'] = all(
            phase_ready(result['phases'].get(name) or {})
            for name in ('initial', 'selected', 'refresh', 'reopen', 'reload'))
        result['all_phases_on_ifr_main'] = all(
            (result['phases'].get(name) or {}).get('frame_name') == 'ifr_main'
            and not (result['phases'].get(name) or {}).get('is_draw_result')
            for name in ('initial', 'selected', 'refresh', 'reopen', 'reload')
        )
        names = ('selected', 'refresh', 'reopen', 'reload')
        persisted = result['b_selected'] and all(selected_is_b(result['phases'].get(name) or {}) for name in names)
        initial_odds = str((result['phases'].get('initial') or {}).get('odds_201201') or '')
        later_odds = [str((result['phases'].get(name) or {}).get('odds_201201') or '') for name in names]
        periods = [str((result['phases'].get(name) or {}).get('period_text') or '') for name in names]
        result['selection_persisted'] = persisted
        result['initial_a_quote_exact'] = initial_odds == '1.9827'
        result['later_b_quotes_exact'] = all(odds == '1.9399' for odds in later_odds)
        result['period_stable_after_select'] = bool(periods) and len(set(periods)) == 1
        result['b_reinit_passed'] = bool(
            persisted and result['initial_a_quote_exact'] and result['later_b_quotes_exact']
            and result['period_stable_after_select'] and result['capture_complete'])

        submit = result.get('native_submit') or {}
        submit_data = ((submit.get('response') or {}).get('Data') or {})
        submit_items = submit_data.get('BetItems') or []
        requests = ((submit.get('request') or {}).get('betParams') or [])
        result['native_submit_passed'] = bool(
            result['dobet_count'] == 1
            and (submit.get('response') or {}).get('Status') == 1
            and submit_data.get('HandicapId') == 2
            and len(submit_items) == 1
            and submit_items[0].get('Status') == 1
            and float(submit_items[0].get('Odds') or 0) == 1.9399
            and submit_items[0].get('BetMoney') == 2
            and len(requests) == 1
            and requests[0].get('HandicapId') == 2
            and all(item.get('HandicapId') == 2 for item in requests[0].get('BetItems') or [])
        )
        stored = result.get('stored_bet') or {}
        readback = (result.get('native_readback') or {}).get('row') or {}
        result['native_readback_passed'] = bool(
            stored.get('HandicapId') == 2
            and stored.get('Account') == 'huiyuan111'
            and float(stored.get('Odds') or 0) == 1.9399
            and readback.get('HandicapName') == 'B盘'
            and float(readback.get('Odds') or 0) == 1.9399
        )
        result['personal_info_passed'] = any(
            row.get('handicap_ids') == [1, 2] and row.get('handicap_names') == 'A,B'
            for row in result['personal_info'])
        result['passed'] = bool(
            result['b_reinit_passed'] and result['native_submit_passed']
            and result['native_readback_passed'] and result['personal_info_passed'])
        result['reason'] = (
            '原生会员 PC 已完成 A/B 报价、四阶段 B 保持、B 盘原生提交及 B盘 注单回读。'
            if result['passed'] else
            '验收未全过：B保持=%s，提交=%s，回读=%s，个人资讯=%s。'
            % (result['b_reinit_passed'], result['native_submit_passed'],
               result['native_readback_passed'], result['personal_info_passed']))
    except Exception:
        result['error'] = traceback.format_exc(limit=12)
        result['passed'] = False
        result['capture_complete'] = False
    finally:
        if server:
            stop_member(server)
        remove_rsa_fixture(rsa_fixture)
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'out': str(OUT),
        'capture_complete': result.get('capture_complete'),
        'all_phases_on_ifr_main': result.get('all_phases_on_ifr_main'),
        'b_selectable': result.get('b_selectable'),
        'b_selected': result.get('b_selected'),
        'b_reinit_passed': result.get('b_reinit_passed'),
        'dobet_count': result.get('dobet_count'),
        'info_handicap_names': result.get('info_handicap_names'),
        'sim_path': (result.get('server') or {}).get('sim_path'),
        'error': bool(result.get('error')),
        'reason': result.get('reason'),
    }, ensure_ascii=False))
    return 0 if result.get('passed') and not result.get('error') else 1


if __name__ == '__main__':
    raise SystemExit(main())
