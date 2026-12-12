#!/usr/bin/env python3
"""RIZ-1330: isolated WebKit nine-game switch matrix in both H5 layouts."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import socket
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from h5_e5_visual_lib import GAME_NAMES

ROOT = Path(__file__).resolve().parents[1]
STATIC = re.compile(r'^/(?:Scripts|Styles|Images|Areas|_h5_assets)/'
                    r'[\w./@-]+\.(?:js|css|png|jpe?g|gif|svg|ico|woff2?|ttf|eot)$', re.I)
READS = {
    '/H5/App/Index', '/Company/RedirectToGame', '/Bet/GetBetData',
    '/Member/MemberInfo', '/Member/GetQuickSelectBetOddsData',
    '/Notice/GetLatestNotices', '/Notice/GetUpdateData',
    '/App/GetDrawResults', '/App/GetHistory', '/App/GetPersonalInfo',
}
ORDER = (2002, 2001, 2003, 2102, 2103, 2202, 2203, 2300, 2301)
SOURCE_FILES = [
    'daxin-member/webroot/_pages/h5/index.html',
    'daxin-member/webroot/_h5_assets/common/Scripts/bundle.js',
    'daxin-member/webroot/_h5_assets/common/Scripts/game-entry.js',
    'daxin-member/webroot/_h5_assets/type1/Scripts/bundle.js',
    'daxin-member/webroot/_h5_assets/type2/Scripts/bundle.js',
    'daxin-member/webroot/_h5_assets/type3/Scripts/bundle.js',
    'daxin-member/webroot/_h5_assets/type4/Scripts/bundle.js',
    'shared/sim.py',
    'shared/state.seed.json',
    'shared/bets.seed.json',
]


def path_only(url):
    return re.sub(r'^/\(S\([^/]*\)\)', '', urlsplit(url).path).rstrip('/')


def source_hashes():
    return {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES}


def outer_state(page):
    return page.evaluate('''() => {
      const footers=[...document.querySelectorAll('.footer')].filter(e=>{
        const s=getComputedStyle(e); const r=e.getBoundingClientRect();
        return s.display!='none'&&s.visibility!='hidden'&&r.width>0&&r.height>0;
      }).map(e=>({text:e.innerText,rect:e.getBoundingClientRect().toJSON()}));
      return {
        footers,
        overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth+2,
        viewport:{w:innerWidth,h:innerHeight}
      };
    }''')


def game_query(url):
    return parse_qs(urlsplit(url).query).get('GameId', [None])[0]


def target_odds(response, gid):
    if path_only(response.url) != '/Bet/GetBetData' or not response.ok:
        return False
    frame = response.request.frame
    if frame is None or frame.name != 'ifr_main':
        return False
    referer = response.request.header_value('referer') or ''
    return game_query(response.url) == str(gid) or game_query(referer) == str(gid)


def read_game_snapshot(page, response, payload, gid):
    frame = page.frame(name='ifr_main')
    assert frame is not None
    page.wait_for_function(
        """gid => {
             const f = document.querySelector('#ifr_main');
             return !!f && Number(f.contentWindow.Global?.GameId) === gid
                 && Number(new URL(location.href).searchParams.get('GameId')) === gid;
           }""",
        arg=gid)
    title = frame.locator('.header:visible .game_dropdown:visible, '
                          '.header:visible .van-nav-bar__left > div').first
    items = frame.locator('.bet_group .item:visible')
    expect(title).to_be_visible()
    expect(items.first).to_be_visible()
    data = payload.get('Data') or {}
    state = outer_state(page)
    footer_visible = any(0 <= footer['rect']['top'] < footer['rect']['bottom']
                         <= state['viewport']['h'] + 2 for footer in state['footers'])
    return {
        'enabled_first': page.evaluate('Global.ENABLE_GAMES[0].GameId'),
        'outer_game': page.evaluate('Vue.instance.game_id'),
        'frame_game': frame.evaluate('Global.GameId'),
        'frame_path': frame.evaluate('location.hash'),
        'shell_game_query': game_query(page.url),
        'title': title.inner_text().strip(),
        'item_count': items.count(),
        'first_item': items.first.inner_text().strip(),
        'api_host': urlsplit(response.url).hostname,
        'api_game_query': game_query(response.url),
        'api_referer_game': game_query(response.request.header_value('referer') or ''),
        'api_status': payload.get('Status'),
        'api_period': data.get('PeriodNo'),
        'api_odds_count': len(data.get('OddsDatas') or []),
        'footer_in_view': footer_visible,
        'horizontal_overflow': state['overflow'],
    }


def observed_matches(observed, gid):
    return (
        observed['outer_game'] == observed['frame_game'] == gid
        and observed['frame_path'] == '#/bet'
        and observed['title'] == GAME_NAMES[gid]
        and bool(observed['first_item'])
        and observed['api_host'] == '127.0.0.1'
        and (observed['api_game_query'] or observed['api_referer_game']) == str(gid)
        and observed['api_status'] == 1
        and observed['api_odds_count'] > 0
        and observed['footer_in_view']
        and not observed['horizontal_overflow']
    )


def choose_picker(page, frame, gid):
    frame.locator('.game_dropdown:visible').tap()
    label = re.compile(r'^\s*' + re.escape(GAME_NAMES[gid]) + r'\s*$')
    page.locator('.van-picker-column__item:visible').filter(has_text=label).tap()
    page.locator('.van-picker__confirm:visible').tap()


def choose_drawer(page, frame, gid):
    frame.locator('.header:visible .van-nav-bar__left > div').first.tap()
    label = re.compile(r'^\s*' + re.escape(GAME_NAMES[gid]) + r'\s*$')
    page.locator('.game_items:visible .item').filter(has_text=label).tap()


def wait_odds_action(page, gid, action):
    with page.expect_response(lambda response: target_odds(response, gid), timeout=12000) as pending:
        action()
    response = pending.value
    return response, response.json()


def check_layout(browser, origin, cookie, out, layout):
    row = {
        'layout': layout,
        'viewport': [390, 844],
        'selector': 'picker' if layout == 'Layout_1' else 'drawer',
        'passed': False,
        'blocked': [],
        'page_errors': 0,
        'games': {},
    }
    statuses = Counter()
    stage = 'shell_entry'
    with browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True,
                             has_touch=True, service_workers='block') as context:
        def only_reads(route):
            request = route.request
            url = urlsplit(request.url)
            path = path_only(request.url)
            if f'{url.scheme}://{url.netloc}' != origin:
                row['blocked'].append({'stage': stage, 'reason': 'off_origin',
                                       'host': url.hostname, 'resource': request.resource_type})
            elif request.method != 'GET' or not (path in READS or STATIC.fullmatch(path)):
                endpoint = path.rsplit('/', 1)[-1]
                row['blocked'].append({'stage': stage, 'reason': 'unlisted',
                                       'method': request.method,
                                       'endpoint': endpoint if re.fullmatch(r'[A-Za-z0-9]+', endpoint) else None,
                                       'resource': request.resource_type})
            else:
                return route.continue_()
            route.abort()

        def block_socket(ws):
            row['blocked'].append({'stage': stage, 'reason': 'websocket',
                                   'host': urlsplit(ws.url).hostname})
            ws.close()

        def observe_response(response):
            path = path_only(response.url)
            if path in READS:
                statuses[f'{path}:{response.status}'] += 1

        context.route('**/*', only_reads)
        context.route_web_socket('**/*', block_socket)
        context.on('response', observe_response)
        context.add_cookies([{'name': 'daxin_agent_memberid', 'value': cookie, 'url': origin,
                              'httpOnly': True, 'sameSite': 'Lax'}])
        page = context.new_page()
        page.on('pageerror', lambda _: row.update(page_errors=row['page_errors'] + 1))
        page.set_default_timeout(10000)
        shell = page.locator('#app')
        frame = page.frame_locator('#ifr_main')
        entries = frame.locator('.bet_group .item:visible')
        menu = page.locator('.van-popup.nav:visible')

        try:
            response, payload = wait_odds_action(
                page, 2001,
                lambda: page.goto(origin + '/H5/App/Index?GameId=2001', wait_until='domcontentloaded'))
            expect(entries.first).to_be_visible()
            assert shell.evaluate('el => el.className') == 'Layout_1'
            row['initial'] = read_game_snapshot(page, response, payload, 2001)
            row['initial_passed'] = observed_matches(row['initial'], 2001)
            assert row['initial_passed']

            stage = 'selector_close_without_switch'
            if layout == 'Layout_1':
                frame.locator('.game_dropdown:visible').tap()
                popup = page.locator('.van-picker:visible')
                expect(popup).to_be_visible()
                popup.locator('.van-picker__cancel').tap()
                expect(popup).to_have_count(0)
            else:
                frame.locator('.ico_menu:visible').tap()
                response, payload = wait_odds_action(
                    page, 2001,
                    lambda: menu.get_by_text('盘面切换', exact=True).tap())
                expect(shell).to_have_class('Layout_2')
                page.touchscreen.tap(386, 300)
                expect(menu).to_have_count(0)
                expect(entries.first).to_be_visible()
                frame.locator('.header:visible .van-nav-bar__left > div').first.tap()
                drawer = page.locator('.game_items:visible')
                expect(drawer).to_be_visible()
                page.touchscreen.tap(4, 300)
                expect(drawer).to_have_count(0)
            frame_now = page.frame(name='ifr_main')
            assert frame_now is not None and frame_now.evaluate('Number(Global.GameId)') == 2001
            row['selector_close_without_switch'] = True

            stage = 'game_switch_matrix'
            choose = choose_picker if layout == 'Layout_1' else choose_drawer
            for gid in ORDER:
                game_row = {'passed': False}
                row['games'][str(gid)] = game_row
                try:
                    response, payload = wait_odds_action(page, gid, lambda: choose(page, frame, gid))
                    observed = read_game_snapshot(page, response, payload, gid)
                    game_row['observed'] = observed
                    game_row['passed'] = observed_matches(observed, gid)
                    screenshot = f'{layout}-{gid}.png'
                    page.screenshot(path=out / screenshot)
                    game_row['screenshot'] = screenshot
                    if not game_row['passed']:
                        break
                except (AssertionError, Error, ValueError, KeyError) as exc:
                    game_row['error_type'] = type(exc).__name__
                    game_row['error_summary'] = re.sub(r'https?://\S+', '<redacted>',
                                                       str(exc).split('\n', 1)[0])
                    break
        except (AssertionError, Error, ValueError, KeyError) as exc:
            row['failed_stage'] = stage
            row['error_type'] = type(exc).__name__
            row['error_summary'] = re.sub(r'https?://\S+', '<redacted>',
                                          str(exc).split('\n', 1)[0])

    row['read_http_statuses'] = dict(statuses)
    row['switches_passed'] = sum(item['passed'] for item in row['games'].values())
    row['passed'] = (not row.get('failed_stage') and not row['blocked'] and not row['page_errors']
                     and row.get('initial_passed') is True
                     and row.get('selector_close_without_switch') is True
                     and row['switches_passed'] == len(ORDER))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {'lo'}
            or os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net')):
        parser.error('Run in a private loopback-only network namespace')
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(key) for key in overrides):
        parser.error('Run without endpoint or state overrides')
    if not all((ROOT / 'shared' / f'{name}.seed.json').is_file() for name in ('state', 'bets')):
        parser.error('Disposable seed files are required')

    before = source_hashes()

    import local_sim_harness as harness
    import entry_security
    import sim

    if (not harness.ISOLATION_DIR or not Path(sim.STATE_FILE).is_relative_to(harness.ISOLATION_DIR)
            or not harness.BETS_PATH.is_relative_to(harness.ISOLATION_DIR)):
        raise RuntimeError('Expected a disposable member fixture')
    os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = secrets.token_hex(32)
    fixture = next((row for row in sim._agent_account_rows()
                    if row.get('MemberId')
                    and sim.session_account_row(row['MemberId'], 'member')
                    and not sim.h5_initial_redirect(row['MemberId'])), None)
    if not fixture:
        raise RuntimeError('No initialized member in the disposable seed')
    mid = fixture['MemberId']
    cookie = entry_security.issue_member_session(mid, sim.session_create(mid, 'member'))
    origin = harness.base_url('member')
    assert urlsplit(origin).hostname == '127.0.0.1'

    args.output.mkdir()
    with sync_playwright() as pw, pw.webkit.launch() as browser:
        result = {
            'ticket': 'RIZ-1330',
            'engine': 'webkit',
            'browser_version': browser.version,
            'viewport': [390, 844],
            'probe_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
            'source_hashes_before': before,
            'layouts': [check_layout(browser, origin, cookie, args.output, layout)
                        for layout in ('Layout_1', 'Layout_2')],
        }
    after = source_hashes()
    result['source_hashes_after'] = after
    result['source_stable'] = before == after
    result['switches_passed'] = sum(row['switches_passed'] for row in result['layouts'])
    result['passed'] = (all(row['passed'] for row in result['layouts'])
                        and result['switches_passed'] == len(ORDER) * 2
                        and result['source_stable'])
    (args.output / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{result["switches_passed"]}/{len(ORDER) * 2}: {args.output}')
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
