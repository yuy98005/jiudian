#!/usr/bin/env python3
"""RIZ-1329: record PC game switches and shell reload behavior in disposable sim."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from verify_member_common_modules_d8_browser import BASE, GAMES, local_sim_harness, login


OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-pc-1329'


def game_ready(page, gid):
    active = page.locator('#lottery_list .item.active[domain]')
    expect(active).to_have_attribute('id', str(gid))
    page.wait_for_function("""gid => {
        const frame = document.querySelector('#ifr_main');
        const game = frame?.contentWindow?.Global;
        return Number(game?.GameId) === gid &&
               new URL(frame.contentWindow.location.href).searchParams.get('GameId') === String(gid);
    }""", arg=gid)
    return {'game_id': gid, 'active_title': active.inner_text().strip()}


def run(page, rows):
    login(page)
    game_ready(page, GAMES[0])
    for gid in GAMES:
        tab = page.locator(f'#lottery_list .item[domain][id="{gid}"]')
        overflow = tab.locator('xpath=ancestor::div[contains(@class,"link-more")]').count() > 0
        if overflow:
            page.locator('.link-more').hover()
        tab.click()
        row = rows[str(gid)] = {'switched': game_ready(page, gid), 'overflow_menu': overflow}
        page.reload(wait_until='domcontentloaded')
        active = page.locator('#lottery_list .item.active[domain]')
        expect(active).to_be_attached()
        refreshed = int(active.get_attribute('id'))
        assert refreshed in GAMES, f'Unexpected game after refresh: {refreshed}'
        row['refreshed'] = game_ready(page, refreshed)
        page.screenshot(path=str(OUT / f'{gid}-after-refresh.png'))


def main():
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    OUT.mkdir(parents=True, exist_ok=True)
    result = {'games': {}, 'passed': False}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={'width': 1450, 'height': 930})
        page.set_default_timeout(8000)
        page.route('**/*', lambda route: route.continue_()
                   if route.request.url.startswith(BASE + '/')
                   and '/Bet/DoBet' not in route.request.url else route.abort())
        try:
            run(page, result['games'])
            result['passed'] = True
        except Exception as exc:
            result['error'] = str(exc).split('\n', 1)[0] or type(exc).__name__
    (OUT / 'shell-games.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
