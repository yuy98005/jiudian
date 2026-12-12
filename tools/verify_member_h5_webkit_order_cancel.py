#!/usr/bin/env python3
"""RIZ-1330: isolated WebKit unsubmitted-order close and reopen matrix."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import socket
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from verify_member_h5_webkit_game_switch import (
    READS, STATIC, choose_drawer, choose_picker, observed_matches, path_only,
    read_game_snapshot, source_hashes, wait_odds_action,
)

ROOT = Path(__file__).resolve().parents[1]
FAMILIES = (2001, 2102, 2202, 2300)
VIEWPORTS = ((360, 640), (375, 667), (390, 844), (430, 932))
OPEN_TIMES = {
    2001: '2026-12-11 12:01:10',
    2102: '2026-12-11 12:00:10',
    2202: '2026-12-11 12:00:10',
    2300: '2026-12-11 12:00:10',
}


def freeze_open_periods(state_path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    state['time_freeze_by_game'] = {
        str(gid): time.mktime(time.strptime(text, '%Y-%m-%d %H:%M:%S'))
        for gid, text in OPEN_TIMES.items()
    }
    state['time_freeze_ts'] = state['time_freeze_by_game']['2001']
    state.pop('time_offset_seconds', None)
    state['fast_closed'] = {str(gid): False for gid in FAMILIES}
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')


def check_draft(page, layout, gid, row, out, stem):
    frame = page.frame_locator('#ifr_main')
    open_items = frame.locator('.bet_group .item:visible:has(.odds:visible)')
    selected = frame.locator('.bet_group .item.selected')
    row['stage'] = 'select_open_item'
    expect(open_items.first).to_be_visible()
    pick = open_items.first
    row['item'] = pick.inner_text().strip()
    pick.tap()
    expect(selected).to_have_count(1)
    row['selected_once'] = True

    if layout == 'Layout_1':
        footer = page.locator('.footer:visible').get_by_text('投注', exact=True)
        row['stage'] = 'open_order_popup'
        footer.tap()
        order = frame.locator('.popup-order:visible')
        expect(order).to_contain_text('投注明细')
        row['stage'] = 'close_order_popup'
        order.locator('.van-popup__close-icon').tap()
        dialog = frame.locator('.van-dialog:visible')
        expect(dialog).to_contain_text('确定取消这些注单吗')
        row['stage'] = 'dismiss_cancel_prompt'
        dialog.locator('.van-dialog__cancel').tap()
        expect(dialog).to_have_count(0)
        expect(order).to_have_count(0)
        expect(selected).to_have_count(1)
        row['draft_retained_after_dismiss'] = True
        row['stage'] = 'reopen_order_popup'
        footer.tap()
        expect(order).to_be_visible()
        page.screenshot(path=out / f'{stem}-order-reopened.png')
        row['stage'] = 'discard_draft'
        order.locator('.btn_cancel').tap()
        expect(dialog).to_be_visible()
        dialog.locator('.van-dialog__confirm').tap()
    else:
        row['stage'] = 'inline_order_bar'
        order = frame.locator('.order:visible')
        expect(order).to_contain_text('已选1注')
        row['stage'] = 'dismiss_order_bar'
        order.locator('.btn_cancel').tap()
        expect(order).to_have_count(0)
        expect(selected).to_have_count(0)
        row['draft_cleared_by_inline_cancel'] = True
        row['stage'] = 'reselect_reopen_order_bar'
        pick.tap()
        expect(selected).to_have_count(1)
        expect(order).to_contain_text('已选1注')
        page.screenshot(path=out / f'{stem}-order-reopened.png')
        row['stage'] = 'discard_draft'
        order.locator('.btn_cancel').tap()

    expect(order).to_have_count(0)
    expect(selected).to_have_count(0)
    frame_now = page.frame(name='ifr_main')
    assert frame_now is not None and frame_now.evaluate('Number(Global.GameId)') == gid
    row['draft_discarded'] = True
    row['returned_same_game'] = True
    row['stage'] = 'complete'
    page.screenshot(path=out / f'{stem}-order-cleared.png')


def check_case(browser, origin, cookie, out, width, height, layout):
    case = {
        'viewport': [width, height],
        'layout': layout,
        'passed': False,
        'blocked': [],
        'submit_attempts': [],
        'page_errors': 0,
        'games': {},
    }
    statuses = Counter()
    stage = 'shell_entry'
    with browser.new_context(viewport={'width': width, 'height': height}, is_mobile=True,
                             has_touch=True, service_workers='block') as context:
        def only_reads(route):
            request = route.request
            url = urlsplit(request.url)
            path = path_only(request.url)
            if path.lower().endswith('/bet/dobet'):
                case['submit_attempts'].append({'stage': stage, 'method': request.method})
                reason = 'forbidden_write'
            elif f'{url.scheme}://{url.netloc}' != origin:
                reason = 'off_origin'
            elif request.method != 'GET' or not (path in READS or STATIC.fullmatch(path)):
                reason = 'unlisted'
            else:
                return route.continue_()
            endpoint = path.rsplit('/', 1)[-1]
            case['blocked'].append({'stage': stage, 'reason': reason,
                                    'method': request.method,
                                    'endpoint': endpoint if re.fullmatch(r'[A-Za-z0-9]+', endpoint) else None,
                                    'resource': request.resource_type})
            route.abort()

        def block_socket(ws):
            case['blocked'].append({'stage': stage, 'reason': 'websocket',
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
        page.on('pageerror', lambda _: case.update(page_errors=case['page_errors'] + 1))
        page.set_default_timeout(10000)
        shell = page.locator('#app')
        frame = page.frame_locator('#ifr_main')

        try:
            response, payload = wait_odds_action(
                page, 2001,
                lambda: page.goto(origin + '/H5/App/Index?GameId=2001', wait_until='domcontentloaded'))
            initial = read_game_snapshot(page, response, payload, 2001)
            case['initial_passed'] = observed_matches(initial, 2001)
            assert case['initial_passed']
            if layout == 'Layout_2':
                stage = 'layout_setup'
                frame.locator('.ico_menu:visible').tap()
                menu = page.locator('.van-popup.nav:visible')
                response, payload = wait_odds_action(
                    page, 2001,
                    lambda: menu.get_by_text('盘面切换', exact=True).tap())
                expect(shell).to_have_class('Layout_2')
                page.touchscreen.tap(width - 4, 300)
                expect(menu).to_have_count(0)
                frame.locator('.bet_group .item:visible').first.wait_for()
            choose = choose_picker if layout == 'Layout_1' else choose_drawer
            for gid in FAMILIES:
                stem = f'{width}x{height}-{layout}-{gid}'
                row = {'game': gid, 'passed': False, 'stage': 'entry'}
                case['games'][str(gid)] = row
                stage = f'game_{gid}'
                try:
                    if gid != 2001:
                        response, payload = wait_odds_action(page, gid, lambda: choose(page, frame, gid))
                        observed = read_game_snapshot(page, response, payload, gid)
                        row['switch_observed'] = observed
                        row['switch_passed'] = observed_matches(observed, gid)
                        assert row['switch_passed']
                    check_draft(page, layout, gid, row, out, stem)
                    row['passed'] = True
                except (AssertionError, Error, ValueError, KeyError) as exc:
                    row['error_type'] = type(exc).__name__
                    row['error_summary'] = re.sub(r'https?://\S+', '<redacted>',
                                                  str(exc).split('\n', 1)[0])
        except (AssertionError, Error, ValueError, KeyError) as exc:
            case['failed_stage'] = stage
            case['error_type'] = type(exc).__name__
            case['error_summary'] = re.sub(r'https?://\S+', '<redacted>',
                                           str(exc).split('\n', 1)[0])

    case['read_http_statuses'] = dict(statuses)
    case['games_passed'] = sum(row['passed'] for row in case['games'].values())
    case['passed'] = (not case.get('failed_stage') and not case['blocked']
                      and not case['submit_attempts'] and not case['page_errors']
                      and case['games_passed'] == len(FAMILIES))
    return case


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
    freeze_open_periods(harness.STATE_PATH)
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
    cases = []
    with sync_playwright() as pw, pw.webkit.launch() as browser:
        for width, height in VIEWPORTS:
            for layout in ('Layout_1', 'Layout_2'):
                cases.append(check_case(browser, origin, cookie, args.output,
                                        width, height, layout))
        result = {
            'ticket': 'RIZ-1330',
            'engine': 'webkit',
            'browser_version': browser.version,
            'probe_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
            'game_switch_probe_sha256': sha256(
                (ROOT / 'tools/verify_member_h5_webkit_game_switch.py').read_bytes()).hexdigest(),
            'source_hashes_before': before,
            'fixed_open_times': {str(k): v for k, v in OPEN_TIMES.items()},
            'cases': cases,
        }
    after = source_hashes()
    result['source_hashes_after'] = after
    result['source_stable'] = before == after
    result['games_passed'] = sum(case['games_passed'] for case in cases)
    result['expected_games'] = len(VIEWPORTS) * 2 * len(FAMILIES)
    result['submit_attempts'] = sum(len(case['submit_attempts']) for case in cases)
    result['passed'] = (all(case['passed'] for case in cases)
                        and result['games_passed'] == result['expected_games']
                        and result['submit_attempts'] == 0
                        and result['source_stable'])
    (args.output / 'result.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{result["games_passed"]}/{result["expected_games"]}: {args.output}')
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
