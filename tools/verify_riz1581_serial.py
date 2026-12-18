"""Private PC → member sim round trip. Print only synthetic accounting fields."""
import datetime
import itertools
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import riz1329_history_fixture as fixture

PLAYS = {
    431000: ('任选二', 2), 432000: ('任选二连组', 2), 433000: ('任选三', 3),
    434000: ('选三前组', 3), 435000: ('任选四', 4), 436000: ('任选五', 5),
}
DRAW = [3, 1, 2, 4, 5, 6, 7, 8]


def api(frame, url, form=None, status=1):
    response = frame.evaluate("""async ([url, form]) => {
        const r = await fetch(window.SESSIONID + url, form ?
            {method:'POST', body:new URLSearchParams(form)} : {});
        return r.json();
    }""", [url, form])
    assert response['Status'] == status, (url, response['Status'])
    return response['Data']


def private_member(tmp):
    if any(k.startswith('DAXIN_') for k in os.environ):
        raise RuntimeError('Use a clean environment')
    os.environ.update(DX_OWNER_WORKSPACE=str(ROOT), DAXIN_STATE_ISOLATION_DIR=str(tmp),
                      DAXIN_STATE_FILE=str(tmp/'state.json'), DAXIN_BETS_FILE=str(tmp/'bets.json'),
                      DAXIN_SIM_EPHEMERAL_FIXTURE='1', TZ='Asia/Shanghai')
    time.tzset()
    import local_sim_harness as harness
    import sim
    state = fixture.state()
    state.pop('time_freeze_ts')
    first = state['agent_accounts'][0]
    first.update(ReturnWaterDone=True, OtpDone=True, CustomDone=True, AgreementDone=True,
                 Balance=50000, Credit=50000)
    first['LimitWaterSettings'] = {str(gid): dict(LimitWaterSetting=[
        dict(MarketTypeId=no//100, WaterSetting=[dict(HandicapId=1, WaterRate=8.6)])
        for no in PLAYS] + [dict(MarketTypeId=4002, WaterSetting=[dict(HandicapId=1, WaterRate=0.865)])])
        for gid in (2202, 2203)}
    state['agent_accounts'].append(dict(first, MemberId=4330045, Account='hyqa04', CustomAccount='hyqa04'))
    now = datetime.datetime.now()
    ts = int((now + datetime.timedelta(days=2)).replace(hour=12, minute=0, second=1).timestamp())
    while any(sim.period_info(ts + (g-2202)*1200, g)['is_closed'] for g in (2202, 2203)):
        ts += 1
    state['draw_overrides'] = {f"{g}:{sim.period_info(ts + (g-2202)*1200, g)['period_no']}": DRAW for g in (2202, 2203)}
    harness.STATE_PATH.write_text(json.dumps(state))
    packages = []
    for gid in (2202, 2203):
        packages.append(dict(fixture.rows()[2], GameId=gid, PeriodNo=sim.period_info(ts + (gid-2202)*1200, gid)['period_no'],
                             BetId=gid, BetTime=time.strftime('%Y-%m-%d %H:%M:%S'), PackageCount=2,
                             SettleStatus=0, IsPackage=True, ResultMoney=0, ResultStatus='-'))
    harness.BETS_PATH.write_text(json.dumps(packages))
    prepare = harness._copy_server_fixture

    def loopback(end):
        directory = prepare(end)
        source = directory/'server.py'
        body = source.read_text().replace('0.0.0.0', '127.0.0.1')
        assert "ThreadingHTTPServer(('127.0.0.1', PORT)" in body
        source.write_text(body)
        return directory

    harness._copy_server_fixture = loopback
    return harness, ts


def submit(frame, gid, ts):
    data = api(frame, f'/Bet/GetBetData?GameId={gid}&_sim_ts={ts}')
    odds = {int(r['BetNo']): r['Odds'] for r in data['OddsDatas']}
    items = []
    for no, pool in zip([*PLAYS, 431000], ['1239', '1239', '12349', '1234', '123459', '1234569', '78']):
        numbers = [n.zfill(2) for n in pool]
        groups = [','.join(group) for group in itertools.combinations(numbers, PLAYS[no][1])]
        items.append(dict(BetNo=no, BetMoney=10, Odds=odds[no], ChildItem=','.join(numbers), ChildItems=groups))
    items.append(dict(BetNo=400201, BetMoney=10, Odds=odds[400201]))
    receipt = api(frame, f'/Bet/DoBet?GameId={gid}', dict(betParams=json.dumps(
        dict(BetItems=items, PeriodNo=data['PeriodNo'], _sim_ts=ts))))
    assert receipt['PeriodNo'] == data['PeriodNo']
    tickets = {}
    for item, result in zip(items, receipt['BetItems'], strict=True):
        assert result['Status'] == 1, result['FailReason']
        assert all(result[k] == v for k, v in item.items())
        tickets[result['BetId']] = item
    return receipt['PeriodNo'], tickets


def inspect(page, frame, gid, period, tickets, day, stage):
    endpoint = 'GetBetDetails' if stage == 'open' else 'GetBetDateDetail'
    if stage != 'open':
        page.locator('#nav a[href="#!history"]').click()
        frame.locator(f'#history #game_list .item[id="{gid}"]').click()
        frame.locator(f'#history a[href*="date={day}&"][href$="gameid={gid}"]').first.click()
        frame.locator(f'#history_date .settle-status[name="{stage}"]').click()
        period_link = frame.locator(f'#history_date a[href*="history.period"][href*="SettleStatus={stage}&gameid={gid}"]')
        assert float(period_link.locator('xpath=ancestor::tr/td').nth(3).inner_text()) == 670
        period_link.click()
        detail = frame.locator(f'#history_period a[href*="history.detail"][href*="period={period}&"]').first
        assert float(detail.locator('xpath=ancestor::tr/td').nth(3).inner_text()) == 670
    with page.expect_response(lambda r: urlsplit(r.url).path.rstrip('/').endswith('/'+endpoint)) as event:
        if stage == 'open':
            page.locator('#nav a[href="#!betdetail"]').click()
        else:
            detail.click()
    data = event.value.json()['Data']
    rows = data['BetDetails'] if stage == 'open' else data['DataList'][:-2]
    print('stage', gid, stage, len(rows), file=sys.stderr)
    links = frame.locator('.fn-lianma-detail')
    expect(links).to_have_count(7)
    expect(frame.locator('.openPackageDetail')).to_have_count(1)
    total = 30 + sum(x['BetMoney'] * len(x.get('ChildItems', [None])) for x in tickets.values())
    expected = set(tickets) | {gid}
    assert {r['BetId'] for r in rows} == expected
    parents = {row['BetId']: row for row in rows}
    assert parents[gid]['PackageCount'] == 2
    assert not parents[next(reversed(tickets))].get('IsSerial')
    if stage == 'open':
        assert data['TotalBetMoney'] == total
        expect(frame.locator('#result tfoot td').nth(6)).to_have_text(str(total))
    else:
        assert [r['BetMoney'] for r in data['DataList'][-2:]] == [total, total]
        expect(frame.locator('#dataListTbody tr.name')).to_have_count(2)
        for tr in frame.locator('#dataListTbody tr.name').all():
            assert float(tr.locator('td').nth(1).inner_text()) == total
    for bid, item in list(tickets.items())[:-1]:
        row = parents[bid]
        name = PLAYS[item['BetNo']][0]
        money = item['BetMoney'] * len(item['ChildItems'])
        assert (row['BetNoName'], row['MarketTypeName'], row['IsSerial'], row['PackageCount']) == (name, name, 1, 0)
        assert row['BetMoney'] == money and row['Odds'] == item['Odds']
        water = row['MemberReturnWaterRate'] if stage == 'open' else row['MemberWaterRate']
        assert water == 0.086, water
        link = frame.locator(f'.fn-lianma-detail[data-betid="{bid}"]')
        expect(link).to_have_text(PLAYS[item['BetNo']][0])
        cells = link.locator('xpath=ancestor::tr/td')
        index = 6 if stage == 'open' else 5
        assert float(cells.nth(index).inner_text()) == money
        assert cells.nth(index+1).inner_text() == '8.6%'
        if stage == 1:
            assert cells.nth(9).inner_text() == '已结算'
            assert float(cells.nth(8).inner_text().replace(',', '')) == row['MemberProfitMoney']
        elif stage == 0:
            assert cells.nth(9).inner_text() == '未结算'
        with page.expect_response(lambda r: '/App/GetBetChildList' in r.url) as child:
            link.click()
        payload = child.value.json()['Data']
        assert (payload['BetId'], int(payload['PeriodNo']), payload['GameId']) == (bid, period, gid)
        assert payload['TotalMoney'] == money and payload['BetCount'] == len(item['ChildItems'])
        assert payload['ChildItem'] == item['ChildItem']
        assert payload['ChildDatas'] == [dict(BetNoName=name, ChildItem=g, Odds=item['Odds'],
                                              BetMoney=item['BetMoney']) for g in item['ChildItems']]
        box = frame.locator('.serial_list:visible')
        expect(box).to_be_visible()
        expect(box.locator('table.tc td')).to_have_count(len(item['ChildItems']))
        summary = box.locator('.mt5.bold .red').all_inner_texts()
        assert list(map(float, summary)) == [len(item['ChildItems']), money]
        groups = box.locator('table.tc td').all_inner_texts()
        for actual, group in zip(groups, item['ChildItems'], strict=True):
            parts = actual.split()
            assert parts[:2] == [name, group] and float(parts[2].strip('()')) == item['Odds']
            assert float(parts[3]) == item['BetMoney']
        frame.locator('.layui-layer-close:visible').last.click()
        expect(box).to_have_count(0)
    return parents


def run(tmp):
    harness, ts = private_member(tmp)
    try:
        from verify_member_common_modules_d8_browser import BASE, login
        from verify_member_pc_shell_games import game_ready
        import sim
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            context = browser.new_context(viewport={'width': 1450, 'height': 930})
            context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(BASE+'/') else route.abort())
            page = context.new_page()
            page.set_default_timeout(5500)
            errors = []
            page.on('pageerror', lambda e: errors.append(type(e).__name__))
            child_calls = []
            page.on('response', lambda r: child_calls.append(r.status)
                    if '/App/GetBetChildList' in r.url else None)
            report = []
            checks = []
            login(page, fixture.ACCOUNT)
            other = browser.new_context(viewport={'width': 1450, 'height': 930})
            other.route('**/*', lambda route: route.continue_() if route.request.url.startswith(BASE+'/') else route.abort())
            second = other.new_page()
            second.set_default_timeout(5500)
            login(second, 'hyqa04')
            game_ready(second, 2001)
            foreign = second.locator('#ifr_main').element_handle().content_frame()
            for gid in (2202, 2203):
                page.locator(f'#lottery_list .item[domain][id="{gid}"]').click()
                game_ready(page, gid)
                frame = page.locator('#ifr_main').element_handle().content_frame()
                frame.wait_for_function('!!window.G && !!window.SESSIONID')
                ts += (gid - 2202)*1200
                balance = api(frame, f'/Member/MemberInfo?GameId={gid}')['Balance']
                period, tickets = submit(frame, gid, ts)
                bid = next(iter(tickets))
                key = f'/App/GetBetChildList?betId={bid}&gameId={gid}&periodNo={period}'
                api(foreign, key, status=2)
                api(frame, key.replace(str(period), str(period+1)), status=2)
                api(frame, key.replace(f'gameId={gid}', 'gameId=2001'), status=2)
                assert api(foreign, f'/App/GetBetDetails?gameid={gid}')['RecordCount'] == 0
                package = api(frame, f'/App/GetPackageBets?GameId={gid}')
                assert package['PackageCount'] == 1 and package['Bets'][0]['BetId'] == gid
                live = api(frame, f'/Member/MemberInfo?GameId={gid}')
                # Existing sim placement rounds the entire wallet to cents.
                assert live['Balance'] == round(balance-640, 2), (balance, live['Balance'])
                assert live['BetMoney'] == 670, live['BetMoney']
                day = sim._bet_date(json.loads(harness.BETS_PATH.read_text())[0])
                child_calls.clear()
                for stage in ('open', 0):
                    inspect(page, frame, gid, period, tickets, day, stage)
                api(frame, f'/Bet/GetBetData?GameId={gid}&_sim_ts={ts+600}')
                settled = inspect(page, frame, gid, period, tickets, day, 1)
                assert child_calls == [200] * 21
                api(foreign, key, status=2)
                assert api(frame, f'/App/GetBetDetails?gameid={gid}')['RecordCount'] == 0
                after = api(frame, f'/Member/MemberInfo?GameId={gid}')
                credit = sum(r['ResultMoney'] + r['MemberWaterMoney'] for r in settled.values())
                assert round(after['Balance']-live['Balance'], 6) == round(credit, 6)
                checks.append(dict(game=gid, before=balance, posted=640, openWithSeedPackage=live['BetMoney'],
                                   afterPost=live['Balance'], debitRounding=round(live['Balance']-balance+640, 6),
                                   settlementCredit=round(credit, 6), afterSettlement=after['Balance'],
                                   openLinks=7, pendingHistoryLinks=7, settledHistoryLinks=7))
                for bid, hits in zip(list(tickets)[:-1], (3, 2, 4, 1, 5, 6, 1), strict=True):
                    ticket = tickets[bid]
                    row = settled[bid]
                    payout = round(hits * ticket['BetMoney'] * ticket['Odds'], 6)
                    gross = round(payout - row['BetMoney'], 6)
                    water = round(row['BetMoney'] * row['MemberWaterRate'], 6)
                    assert sum(c['ResultStatus'] == '赢' for c in row['ChildDatas']) == hits
                    assert (row['ResultMoney'], row['MemberResultMoney'], row['MemberWaterMoney'],
                            row['MemberProfitMoney']) == (payout, gross, water, round(gross+water, 6))
                    report.append({key: row[key] for key in ('GameId','PeriodNo','BetId','BetNo','BetNoName',
                        'BetMoney','BetUnitCount','Odds','MemberWaterRate','ResultMoney','MemberResultMoney',
                        'MemberWaterMoney','MemberProfitMoney')} | dict(hits=hits))
            context.close()
            other.close()
            with browser.new_context() as fresh:
                fresh.route('**/*', lambda route: route.continue_() if route.request.url.startswith(BASE+'/') else route.abort())
                new_page = fresh.new_page()
                new_page.set_default_timeout(6000)
                login(new_page, fixture.ACCOUNT)
                game_ready(new_page, 2001)
                again = new_page.locator('#ifr_main').element_handle().content_frame()
                for row in report:
                    url = '/App/GetBetChildList?betId={BetId}&gameId={GameId}&periodNo={PeriodNo}'.format(**row)
                    data = api(again, url)
                    assert data['TotalMoney'] == row['BetMoney'] and data['BetCount'] == row['BetUnitCount']
            assert not errors, errors
            print(json.dumps(dict(draw=DRAW, tickets=report, checks=checks, relogin=len(report), pageErrors=errors), indent=2, ensure_ascii=False))
    finally:
        harness.cleanup()


if __name__ == '__main__':
    (ROOT/'.devin').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'.devin') as directory:
        run(Path(directory))
