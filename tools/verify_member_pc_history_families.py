#!/usr/bin/env python3
"""RIZ-1329: drill into four PC history families with synthetic settled rows."""

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_member_common_modules_d8_browser import BASE, local_sim_harness, login
from verify_member_history_d3_browser import seed_fixture
from verify_member_pc_shell_games import game_ready


OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-pc-1329'
GAMES = {2001: ('英国赛车', 200201), 2102: ('英国时时彩', 100201),
         2202: ('英国快乐彩', 400201), 2300: ('英国快三', 1300104)}


def fixtures():
    seed = seed_fixture()
    date, period = seed['date1'], seed['p1']
    rows = [dict(seed['rows'][0], GameId=gid, GameName=name, EventName=name,
                 BetId=920000 + gid, BetNo=number,
                 BetNoName='QA fixture', BetNoFullName='QA fixture')
            for gid, (name, number) in GAMES.items()]
    local_sim_harness.BETS_PATH.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    return date, period, {row['GameId']: row['BetId'] for row in rows}


def drill(page, gid, date, period, bet_id, result):
    page.locator(f'#lottery_list .item[domain][id="{gid}"]').click()
    game_ready(page, gid)
    frame = page.frame_locator('#ifr_main')
    page.locator('#nav a[href="#!history"]').click()
    home = frame.locator('#history:visible')
    selected = home.locator(f'#game_list .item[id="{gid}"]')
    selected.click()
    expect(selected).to_have_class(re.compile(r'\bactive\b'), timeout=5000)
    date_link = home.locator(f'a[href*="date={date}&"][href$="gameid={gid}"]').first
    expect(date_link.locator('xpath=ancestor::tr/td').nth(1)).to_have_text('1')
    date_link.click()

    date_view = frame.locator('#history_date:visible')
    date_view.locator(f'a[href*="history.period"][href$="gameid={gid}"]').click()
    period_view = frame.locator('#history_period:visible')
    period_link = period_view.locator(f'a[href*="history.detail"][href*="period={period}"]').first

    def detail(action):
        with page.expect_response(lambda r: urlsplit(r.url).path.rstrip('/')
                                  .endswith('/Member/GetBetDateDetail')) as pending:
            action()
        response = pending.value
        payload = response.json()
        assert response.ok and payload['Status'] == 1
        return parse_qs(urlsplit(response.url).query), payload['Data']

    params, data = detail(period_link.click)
    result['detail_context'] = {key: params.get(key) for key in ('date', 'gameid', 'period')}
    assert params['gameid'] == [str(gid)] and params['period'] == [period]
    actual = [row['BetId'] for row in data['DataList'] if row.get('BetId')]
    assert actual == [bet_id], f'Unexpected detail IDs: {actual}'
    result['detail_ids'] = actual
    detail_view = frame.locator('#history_detail:visible')
    expect(detail_view.get_by_text(str(bet_id), exact=True)).to_be_visible()
    page.screenshot(path=str(OUT / f'{gid}-history-detail.png'))

    _, empty = detail(lambda: detail_view.locator('#WinLoseStatus').select_option('-1'))
    assert empty['RecordCount'] == 0
    expect(detail_view.get_by_text('暂无数据!', exact=True)).to_be_visible()
    result['empty_filter'] = True
    page.screenshot(path=str(OUT / f'{gid}-history-empty.png'))
    for current, previous, label in ((detail_view, period_view, 'period'),
                                     (period_view, date_view, 'date'),
                                     (date_view, home, 'history')):
        current.get_by_role('button', name='返回', exact=True).click()
        expect(previous).to_be_visible()
        result.setdefault('returned_to', []).append(label)


def main():
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    OUT.mkdir(parents=True, exist_ok=True)
    date, period, bets = fixtures()
    rows = {}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        for gid, bet_id in bets.items():
            row = rows[gid] = {'passed': False}
            with browser.new_context(viewport={'width': 1450, 'height': 930}) as context:
                context.route('**/*', lambda route: route.continue_()
                              if route.request.url.startswith(BASE + '/')
                              and '/Bet/DoBet' not in route.request.url else route.abort())
                page = context.new_page()
                page.set_default_timeout(7000)
                try:
                    login(page)
                    drill(page, gid, date, period, bet_id, row)
                    row['passed'] = True
                except Exception as exc:
                    row['error'] = str(exc).split('\n', 1)[0] or type(exc).__name__
                    page.screenshot(path=str(OUT / f'{gid}-history-failed.png'))
    (OUT / 'history-families.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(rows, ensure_ascii=False))
    return 0 if all(row['passed'] for row in rows.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
