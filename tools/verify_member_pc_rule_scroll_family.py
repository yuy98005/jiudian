#!/usr/bin/env python3
"""RIZ-1293: click PC rule scroll, game switch and shell Home on disposable sim."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
GAMES = {
    2001: ('英国赛车', '投注为“冠亚双”则中奖', '#!liangm?link=liangm'),
    2102: ('英国时时彩', '投注龙、虎不计算输赢', '#!zhengh?m=1&statno=0'),
    2202: ('英国快乐彩', '投注号码与开奖号码中任意1个位置的号码相符', '#!liangm?m=1&statno=0'),
    2300: ('英国快三', '十、短牌', '#!zhengh?m=1&statno=0'),
    2301: ('英国极速快三', '十、短牌', '#!zhengh?m=1&statno=0'),
}
READS = {
    '/App/Index', '/Company/RedirectToGame', '/g/App/Index', '/g/App/Status',
    '/App/GetLatestDrawResult', '/g/App/GetLatestDrawResult', '/App/GetRules',
    '/Bet/GetBetData', '/Member/MemberInfo', '/Member/GetQuickSelectBetOddsData',
    '/Notice/GetLatestNotices', '/Notice/GetUpdateData',
}
ASSET = re.compile(r'^/(?:g/)?(?:Scripts|Styles|Images|Htmls|Fonts|Content)/'
                   r'[\w./@-]+\.(?:js|css|html|png|jpe?g|gif|svg|ico|woff2?|ttf|eot)$', re.I)
VIEWPORT = {'width': 1280, 'height': 640}


def clean_path(url):
    return re.sub(r'^/\(S\([^/]*\)\)', '', urlsplit(url).path).rstrip('/')


def scroll_state(frame):
    return frame.evaluate("""() => {
        const node = document.querySelector('#main');
        return {top: node.scrollTop, height: node.clientHeight, total: node.scrollHeight,
                window_y: window.scrollY};
    }""")


def wait_game(frame, gid, hash_value):
    frame.wait_for_function("""([gid, hash]) => Number(window.Global?.GameId) === gid
                               && decodeURIComponent(location.hash) === hash""",
                            arg=[gid, hash_value])


def wait_rule(frame, gid):
    wait_game(frame, gid, '#!rule')
    rule = frame.locator('#main .rule')
    rule.get_by_text(GAMES[gid][0], exact=False).first.wait_for()
    return rule


def click_rule(page, frame, gid):
    with page.expect_response(lambda r: r.ok and clean_path(r.url) == '/App/GetRules'
                              and r.frame == frame):
        page.locator('#nav a[href="#!rule"]').click()
    return wait_rule(frame, gid)


def state(page, frame):
    return dict(game=frame.evaluate('Number(Global.GameId)'),
                route=frame.evaluate('decodeURIComponent(location.hash)'),
                frame_path=clean_path(frame.url),
                frame_query_game=parse_qs(urlsplit(frame.url).query).get('GameId', [None])[0],
                outer_window_y=page.evaluate('window.scrollY'),
                outer_main_top=page.locator('#main').evaluate('el => el.scrollTop'),
                scroll=scroll_state(frame))


def wheel_to_tail(page, frame, gid):
    rule = wait_rule(frame, gid)
    before = state(page, frame)
    assert before['scroll']['total'] > before['scroll']['height'], 'rule_overflow'
    area = frame.locator('#main').bounding_box()
    page.mouse.move(area['x'] + area['width'] / 2, area['y'] + area['height'] / 2)
    page.mouse.wheel(0, before['scroll']['total'] * 2)
    frame.wait_for_function("""() => {
        const el = document.querySelector('#main');
        return el.scrollTop > 0 && el.scrollHeight - el.clientHeight - el.scrollTop <= 2;
    }""")
    token = GAMES[gid][1]
    visible = rule.get_by_text(token, exact=False).last.evaluate("""el => {
        const item = el.getBoundingClientRect();
        const pane = document.querySelector('#main').getBoundingClientRect();
        return Math.min(item.bottom, pane.bottom, innerHeight) > Math.max(item.top, pane.top, 0)
            && Math.min(item.right, pane.right, innerWidth) > Math.max(item.left, pane.left, 0);
    }""")
    after = state(page, frame)
    stationary = all(after[k] == before[k] for k in ('outer_window_y', 'outer_main_top'))
    stationary &= after['scroll']['window_y'] == before['scroll']['window_y']
    return dict(before=before, after=after, tail_marker=token, tail_visible=visible,
                only_inner_scrolled=stationary, passed=visible and stationary)


def run(page, base, result):
    start = monotonic()

    def startup(phase):
        result['startup_phase'] = phase
        result['startup_ms'][phase] = round((monotonic() - start) * 1000)

    def local_read(route):
        request = route.request
        url = urlsplit(request.url)
        path = clean_path(request.url)
        if (url.scheme, url.netloc) != ('http', base.netloc):
            reason = 'off_origin'
        elif request.method != 'GET' or re.search(
            r'/(?:DoBet|AcceptAgreement|Logout|DoLogin|ChangePassword|Set\w+|Update\w+|Delete\w+)(?:/|$)',
            path, re.I,
        ):
            reason = 'write'
        elif path.removeprefix('/g') not in READS and path not in READS and not ASSET.fullmatch(path):
            reason = 'unlisted_get'
        else:
            return route.continue_()
        result['blocked'][reason] += 1
        route.abort()

    def observe(response):
        path = clean_path(response.url)
        if path in READS:
            result['read_http_statuses'][f'{path}:{response.status}'] += 1
        if response.status >= 400:
            result['local_http_errors'][f'{response.request.resource_type}_{response.status}'] += 1
        if path == '/App/GetRules':
            result['rule_http_statuses'][str(response.status)] += 1

    page.route('**/*', local_read)
    page.on('response', observe)
    page.on('pageerror', lambda _error: result.update(page_errors=result['page_errors'] + 1))
    page.set_default_timeout(8000)
    startup('open_shell')
    response = page.goto(base.geturl() + '/App/Index', wait_until='domcontentloaded')
    result['shell_http_200'] = (response is not None and response.status == 200
                                and clean_path(response.url) == '/App/Index')
    assert result['shell_http_200'], 'shell_not_loaded'
    startup('attach_game_iframe')
    frame_elem = page.locator('#ifr_main').element_handle()
    frame = frame_elem.content_frame()
    assert frame is not None, 'iframe'
    startup('wait_initial_market')
    wait_game(frame, 2001, GAMES[2001][2])
    startup('click_nondefault_market')
    alternate = '#!guany?link=guany'
    frame.locator('a[name=guany]').click()
    startup('wait_nondefault_market')
    wait_game(frame, 2001, alternate)
    result['initial_nondefault'] = state(page, frame)
    startup('open_first_rule')
    click_rule(page, frame, 2001)
    startup('first_rule_ready')
    result.pop('startup_phase')
    previous = None
    for gid, (_, _, home) in GAMES.items():
        row = {'game': gid}
        result['cases'].append(row)
        try:
            if previous is not None:
                row['phase'] = 'switch_from_scrolled_rule'
                row['source_before_switch'] = state(page, frame)
                old_origin = frame.evaluate('performance.timeOrigin')
                if gid == 2301:
                    more = page.locator('#lottery_list .link-more')
                    row['located_in_more'] = more.locator('a[id="2301"]').count() == 1
                    more.hover()
                nav = page.locator(f'#lottery_list a[id="{gid}"]')
                with page.expect_response(lambda r: r.ok and clean_path(r.url) == '/App/GetRules'
                                          and r.frame == frame):
                    nav.click()
                wait_rule(frame, gid)
                after = state(page, frame)
                row['after_switch'] = after
                row['new_document'] = frame.evaluate('performance.timeOrigin') != old_origin
                row['same_iframe_element'] = frame_elem.evaluate(
                    'el => el === document.querySelector("#ifr_main")')
                row['game_link_active'] = nav.evaluate('el => el.classList.contains("active")')
                row['switch_passed'] = (
                    row['source_before_switch']['game'] == previous
                    and row['source_before_switch']['route'] == '#!rule'
                    and row['source_before_switch']['scroll']['top'] > 0
                    and row['new_document'] and row['same_iframe_element'] and row['game_link_active']
                    and after['frame_query_game'] == str(gid) and after['scroll']['top'] == 0
                )
                if gid == 2301:
                    row['more_active'] = more.evaluate('el => el.classList.contains("active")')
                    row['switch_passed'] &= row['located_in_more'] and row['more_active']
            row['phase'] = 'wheel_to_rule_tail'
            row['tail'] = wheel_to_tail(page, frame, gid)
            row['phase'] = 'shell_home'
            origin = frame.evaluate('performance.timeOrigin')
            home_link = page.locator('#nav a[name=index]')
            home_link.click()
            wait_game(frame, gid, home)
            frame.locator('#main .rule').wait_for(state='detached')
            row['home'] = state(page, frame)
            row['home_passed'] = (row['home']['scroll']['top'] == 0
                                  and frame.evaluate('performance.timeOrigin') == origin
                                  and home_link.evaluate('el => el.classList.contains("active")'))
            if gid != 2301:
                row['phase'] = 'reenter_rule_in_same_doc'
                requests_before = result['rule_http_statuses'].total()
                # The in-document loader can render cached rule HTML without another HTTP request.
                page.locator('#nav a[href="#!rule"]').click()
                wait_rule(frame, gid)
                row['reentered_rule'] = state(page, frame)
                row['reenter_rule_http_responses'] = result['rule_http_statuses'].total() - requests_before
                row['reenter_passed'] = (row['reentered_rule']['scroll']['top'] == 0
                                         and frame.evaluate('performance.timeOrigin') == origin)
                row['phase'] = 'prepare_next_switch'
                row['next_switch_primed'] = wheel_to_tail(page, frame, gid)['passed']
            row['passed'] = (row['tail']['passed'] and row['home_passed']
                             and row.get('switch_passed', True)
                             and row.get('reenter_passed', True)
                             and row.get('next_switch_primed', True))
            row.pop('phase')
        except (AssertionError, Error) as exc:
            row.update(passed=False, error_type=type(exc).__name__)
        previous = gid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {'lo'}
            or os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net')):
        parser.error('requires a private loopback-only network namespace')
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(key) for key in overrides):
        parser.error('do not supply member endpoint or state overrides')
    if not all((ROOT / 'shared' / f'{seed}.seed.json').is_file() for seed in ('state', 'bets')):
        parser.error('repository seeds required')
    args.output.mkdir()
    import local_sim_harness
    import entry_security
    import sim

    if (not local_sim_harness.ISOLATION_DIR
            or Path(sim.STATE_FILE) != local_sim_harness.STATE_PATH):
        raise RuntimeError('expected disposable fixture state')
    # Do not use the host's signing secret or call browser login/agreement APIs.
    os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = secrets.token_hex(32)
    member = sim._agent_account_by_login('huiyuan1111')
    mid = member['MemberId']
    if not sim.session_account_row(mid, 'member') or sim.member_initial_redirect(mid):
        raise RuntimeError('expected initialized member fixture')
    sid = sim.session_create(mid, 'member')
    session_cookie = entry_security.issue_member_session(mid, sid)
    base = urlsplit(local_sim_harness.base_url('member'))
    if base.scheme != 'http' or base.hostname != '127.0.0.1' or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('expected a disposable loopback member sim')
    result = dict(ticket='RIZ-1293', viewport=VIEWPORT, cases=[], blocked=Counter(),
                  read_http_statuses=Counter(), rule_http_statuses=Counter(),
                  local_http_errors=Counter(), page_errors=0, startup_ms={},
                  scope='private loopback, disposable seed and session fixture, GET-only allowlist',
                  probe_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip())
    try:
        with sync_playwright() as pw, pw.chromium.launch(
            args=['--disable-background-networking', '--no-proxy-server']
        ) as browser:
            result['chromium'] = browser.version
            page = browser.new_page(viewport=VIEWPORT, service_workers='block')
            page.context.add_cookies([dict(name='daxin_agent_memberid', value=session_cookie,
                                           url=base.geturl(), httpOnly=True, sameSite='Lax')])
            run(page, base, result)
    except (AssertionError, Error) as exc:
        result['startup_error'] = type(exc).__name__
    result['passed'] = (len(result['cases']) == len(GAMES) and all(r['passed'] for r in result['cases'])
                        and not result['blocked'] and not result['local_http_errors']
                        and not result['page_errors'])
    with (args.output / 'result.json').open('x', encoding='utf-8') as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
        out.write('\n')
    print(f'{sum(r["passed"] for r in result["cases"])}/{len(GAMES)}: {args.output}')
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
