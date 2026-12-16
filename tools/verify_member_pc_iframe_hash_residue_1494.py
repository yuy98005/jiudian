#!/usr/bin/env python3
"""RIZ-1494: member PC cross-game iframe hash residue against the archived real contract.

Real-site contract (capture-evidence/real-site-survey-20261216/notes.md:120):
after opening a shell module such as 游戏规则 (#!rule) and then switching games,
ifr_main is loaded with `Company/RedirectToGame/?GameId=<id>&p=2&SessionId=#!rule`.
This driver records the local equivalent (iframe src attribute, resulting frame URL and
landing view) for a home-first switch (control) and a module-first switch, in a
disposable loopback sim. It also walks all nine games after opening the rule module.
Read-only: bet submissions are aborted.
"""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'capture-evidence/local-verification/member-pc-1494-hash-residue.json'
GAMES = (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301)
CASES = ((2002, 'same-family'), (2102, 'cross-family'))


def frame_of(page):
    return next((frame for frame in page.frames if frame.name == 'ifr_main'), None)


def frame_url_state(url):
    parts = urlsplit(url)
    return {'path': parts.path, 'query': parts.query, 'fragment': parts.fragment}


def wait_frame(page, gid, timeout=10000):
    page.wait_for_function("""gid => {
        const frame = document.querySelector('#ifr_main');
        const game = frame?.contentWindow?.Global;
        return Number(game?.GameId) === gid &&
               new URL(frame.contentWindow.location.href).searchParams.get('GameId') === String(gid);
    }""", arg=gid, timeout=timeout)


def game_landing(page):
    frame = frame_of(page)
    rule = frame.locator('#main .rule')
    bet = frame.locator('#bet .item:visible')
    rule_text = rule.inner_text().strip() if rule.count() else ''
    return {
        'frame_url': frame_url_state(frame.url),
        'rule_visible': rule.count() > 0 and rule.first.is_visible(),
        'rule_headline': next((line for line in rule_text.splitlines() if line.strip()), '')[:80],
        'bet_panel_visible': bet.count() > 0,
        'bet_items': bet.count(),
        'game_nav_active': [t.strip() for t in frame.locator('#nav a.active').all_inner_texts()],
    }


def shell_state(page):
    return {
        'shell_url': page.url,
        'shell_hash': urlsplit(page.url).fragment,
        'active_game': int(page.locator('#lottery_list .item.active[domain]').get_attribute('id')),
        'active_shell_nav': [t.strip() for t in page.locator('#nav a.active').all_inner_texts()],
        'ifr_src_attr': page.locator('#ifr_main').get_attribute('src'),
        'shell_main_visible': page.locator('#main').is_visible(),
        'iframe_visible': page.locator('#ifr_main').is_visible(),
    }


def open_rule(page):
    page.locator('#nav a[href="#!rule"]').click()
    frame = frame_of(page)
    expect(frame.locator('#main .rule')).to_be_visible(timeout=8000)


def switch_game(page, gid):
    tab = page.locator(f'#lottery_list .item[domain][id="{gid}"]')
    if tab.locator('xpath=ancestor::div[contains(@class,"link-more")]').count():
        page.locator('.link-more').hover()
    tab.click()
    wait_frame(page, gid)
    frame_of(page).wait_for_function("() => (document.querySelector('#main')?.children.length || 0) > 0",
                                     timeout=10000)


def run_nine_games(page, login, markers):
    login(page)
    wait_frame(page, 2001)
    open_rule(page)
    rows = {}
    for gid in (2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301, 2001):
        switch_game(page, gid)
        frame = frame_of(page)
        body = frame.locator('body').inner_text()
        landing = game_landing(page)
        rows[str(gid)] = {
            'ifr_src_attr': page.locator('#ifr_main').get_attribute('src'),
            'frame_url': landing['frame_url'],
            'landing_game_id': frame.evaluate('Number(Global.GameId)'),
            'rule_visible': landing['rule_visible'],
            'rule_marker_present': markers[gid] in body,
            'bet_items': landing['bet_items'],
            'shell_nav_active': [t.strip() for t in page.locator('#nav a.active').all_inner_texts()],
        }
    return rows


def run_case(page, target, relation, login):
    row = {'target_game': target, 'relation': relation, 'scenarios': {}}

    def capture(name):
        row['scenarios'][name] = {'shell': shell_state(page), 'landing': game_landing(page)}

    login(page)
    wait_frame(page, 2001)
    row['initial'] = {'shell': shell_state(page), 'landing': game_landing(page)}

    switch_game(page, target)
    capture('home-first-switch')
    row['scenarios']['home-first-switch']['landing_game_id'] = frame_of(page).evaluate('Number(Global.GameId)')

    page.reload(wait_until='domcontentloaded')
    wait_frame(page, 2001)
    open_rule(page)
    row['rule-open'] = {'shell': shell_state(page), 'landing': game_landing(page)}

    switch_game(page, target)
    capture('module-first-switch')
    row['scenarios']['module-first-switch']['landing_game_id'] = frame_of(page).evaluate('Number(Global.GameId)')

    page.reload(wait_until='domcontentloaded')
    wait_frame(page, 2001)
    row['after-reload'] = {'shell': shell_state(page), 'landing': game_landing(page)}
    return row


def main():
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(key) for key in overrides):
        raise RuntimeError('Run without state or member endpoint overrides')
    if not all((ROOT / 'shared' / name).is_file() for name in ('state.seed.json', 'bets.seed.json')):
        raise RuntimeError('Local seed files are required')

    from verify_member_common_modules_d8_browser import BASE, MARKERS, local_sim_harness, login

    origin = urlsplit(BASE)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1' or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable loopback member sim')

    blocked_bets = 0

    def allow_local(route):
        nonlocal blocked_bets
        url = urlsplit(route.request.url)
        if url.path.rstrip('/').endswith('/Bet/DoBet'):
            blocked_bets += 1
            route.abort()
        elif (url.scheme, url.netloc) == (origin.scheme, origin.netloc):
            route.continue_()
        else:
            route.abort()

    checks = []
    nine_games = {}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        for target, relation in CASES:
            row = {'target_game': target, 'relation': relation, 'captured': False}
            checks.append(row)
            with browser.new_context(viewport={'width': 1450, 'height': 930},
                                     service_workers='block') as context:
                context.route('**/*', allow_local)
                page = context.new_page()
                page.set_default_timeout(8000)
                try:
                    row.update(run_case(page, target, relation, login))
                    row['captured'] = True
                except (Error, AssertionError, RuntimeError, ValueError) as exc:
                    row['error_type'] = type(exc).__name__
                    row['error'] = str(exc).split('\n', 1)[0][:200]
        with browser.new_context(viewport={'width': 1450, 'height': 930},
                                 service_workers='block') as context:
            context.route('**/*', allow_local)
            page = context.new_page()
            page.set_default_timeout(8000)
            try:
                nine_games = run_nine_games(page, login, MARKERS)
            except (Error, AssertionError, RuntimeError, ValueError) as exc:
                nine_games = {'error_type': type(exc).__name__,
                              'error': str(exc).split('\n', 1)[0][:200]}

    result = {
        'scope': 'disposable loopback sim; local observation only, no real-site access',
        'real_contract': 'capture-evidence/real-site-survey-20261216/notes.md:120 '
                         '(Company/RedirectToGame/?GameId=<id>&p=2&SessionId=#!rule)',
        'blocked_bet_attempts': blocked_bets,
        'checks': checks,
        'nine_games_module_first': nine_games,
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    complete = all(row['captured'] for row in checks) and len(nine_games) == len(GAMES)
    return int(bool(blocked_bets) or not complete)


if __name__ == '__main__':
    raise SystemExit(main())
