#!/usr/bin/env python3
"""Verify the nine-game agent account context on a disposable group2 snapshot."""
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, login, response_after

GAMES = (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301)
REPRESENTATIVES = (2001, 2102, 2202, 2300)
OUT = ROOT / 'capture-evidence/local-verification/agent-account-context-1328'


def verify(page, base, out, result):
    login(page, base)
    account_menu = page.locator('#nav a[name="account.list"]')
    game_frame = page.frame_locator('#ifr_main')
    account = game_frame.locator('#account')
    for gid in GAMES:
        game = page.locator(f'#lottery_list .item[gameid="{gid}"]')
        try:
            if not game.is_visible():
                page.locator('.link-more').hover()
            if not game.evaluate("el => el.classList.contains('active')"):
                game.click()
            observed = page.wait_for_function("""gid => {
              const w = document.querySelector('#ifr_main')?.contentWindow;
              if (Number(w?.Global?.GameId) !== gid || !w?.G?.hashFn?.account) return false;
              return {game: gid, level: Number(w.Global.Level), hash: w.location.hash};
            }""", arg=gid).json_value()
            result['games'][gid] = observed
            if gid not in REPRESENTATIVES:
                continue
            if observed['hash'].startswith('#!stat'):
                expect(game_frame.locator('#liability select[name=handicapId]')).to_be_visible()
            response = response_after(page, '/Member/GetMemberList', account_menu.click)
            data = response.json()
            observed['account_status'] = data['Status']
            observed['response_level'] = data.get('Data', {}).get('SearchModel', {}).get('MemberLevel')
            observed['selectedLevel'] = int(account.locator('input[name=MemberLevel]').input_value())
            member_level = account.locator('#member_level').get_by_text('会员', exact=True)
            expect(member_level).to_be_visible()
            response = response_after(page, '/Member/GetMemberList', member_level.click)
            observed['member_level'] = response.json()['Data']['SearchModel']['MemberLevel']
            field = account.locator('input[name=account]')
            submit = account.locator('input[type=submit][value="查询"]')
            filters = []
            observed['filters'] = filters
            for token in ('hyqa02', 'qax1328notfound'):
                field.fill(token)
                response = response_after(page, '/Member/GetMemberList', submit.click)
                rows = response.json()['Data']['MemberList']
                matches = [row['Account'] for row in rows]
                rendered = account.locator('#tbody')
                if token == 'hyqa02':
                    expect(rendered).to_contain_text(token)
                else:
                    expect(rendered).to_contain_text('暂无数据')
                query = parse_qs(urlsplit(response.url).query)
                filters.append({'token': token, 'accounts': matches,
                                'query_game': query.get('GameId') or query.get('gameid'),
                                'passed': matches == (['hyqa02'] if token == 'hyqa02' else [])})
                page.screenshot(path=str(out / f'{gid}-{token}.png'), animations='disabled')
            field.fill('')
            response_after(page, '/Member/GetMemberList', submit.click)

            stat_menu = page.locator('#nav a[name=stat]')
            response_after(page, '/Stat/GetBetData', stat_menu.click)
            handicap = game_frame.locator('#liability select[name=handicapId]')
            expect(handicap).to_be_visible()
            original = handicap.input_value()
            other = next((v for v in handicap.locator('option').evaluate_all('els => els.map(e => e.value)')
                          if v != original), None)
            if other is None:
                observed['handicap'] = {'original': original, 'sample': 'only one option'}
                continue
            switched = []
            observed['handicap'] = switched
            for target in (other, original):
                response = response_after(page, '/Stat/GetBetData',
                                          lambda: handicap.select_option(target),
                                          query={'handicapId': target})
                expect(handicap).to_have_value(target)
                switched.append({'value': target, 'status': response.json()['Status']})
            page.screenshot(path=str(out / f'{gid}-handicap-return.png'), animations='disabled')
        except Exception as exc:
            result['games'].setdefault(gid, {})['error'] = str(exc)
            page.screenshot(path=str(out / f'{gid}-failure.png'), animations='disabled')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
    source = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
    result = {'games': {}, 'mode': 'disposable-group2-copy'}
    with tempfile.TemporaryDirectory(prefix='daxin-riz1328-') as tmp:
        for name, blob in source.items():
            (Path(tmp) / name).write_bytes(blob)
        os.environ.update(DAXIN_STATE_FILE=str(Path(tmp) / 'state.json'),
                          DAXIN_BETS_FILE=str(Path(tmp) / 'bets.json'),
                          DAXIN_STATE_ISOLATION_DIR=tmp, DAXIN_ISOLATE_STATE='1',
                          DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
        os.environ.pop('DAXIN_AGENT_LOCAL', None)
        import local_sim_harness as harness

        try:
            base = harness.base_url('agent')
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1560, 'height': 950})
                page.set_default_timeout(5000)
                page.route('**/*', lambda route: route.continue_()
                           if route.request.url.startswith(base + '/') else route.abort())
                verify(page, base, out, result)
                browser.close()
        except Exception as exc:
            result['error'] = str(exc)
        finally:
            harness.cleanup()
    result['group2_source_unchanged'] = all((GROUP2 / name).read_bytes() == blob
                                            for name, blob in source.items())
    result['passed'] = result['group2_source_unchanged'] and 'error' not in result and all(
        (row := result['games'].get(gid, {})).get('game') == gid
        and row.get('level') == 3 and 'error' not in row
        and (gid not in REPRESENTATIVES or
             (row.get('account_status') == 1 and row.get('member_level') == 11
              and len(row.get('filters', [])) == 2 and all(f['passed'] for f in row['filters'])
              and isinstance(row.get('handicap'), list) and len(row['handicap']) == 2
              and all(h['status'] == 1 for h in row['handicap'])))
        for gid in GAMES)
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(path)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
