#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1492 代理端「跟投」彩种组维度：按真实厂商契约在隔离环境复跑。

真实契约来源（只读，均为仓库内已脱敏归档）：
  * `daxin-static/site/assets/c2.gs2566762andapple.com/Htmls/followbet/list.html`
    宾果彩组 = ENABLE_GAMES 含 GameId ∈ {2402,2007,2008,2106,2107,2108,2109}；
    两组列分别是「跟投对象」与「投注会员」的信用额度/现金余额，字段后缀 MarkSixTw；
    「跟投比例(%)」与「盈亏」各只有一列。
  * `daxin-static/site/assets/c2.gs2566762andapple.com/Htmls/followbet/add.html`
    一个跟投组只有单个 FollowBetRate；游戏选择来自 IsEnableFollowBet 的 ENABLE_GAMES。
  * `daxin-agent/capture/frame0-dom.html`（真实 zzk688 Global 快照）
    九个游戏 IsTwMarkSix 全 false、无宾果彩 GameId → 真实站当前隐藏宾果彩列。

断言分四组：
  A 无宾果彩（与真实站现状一致）：表头结构、隐藏、单比例列、数值来自接口字段。
  B 组间隔离：两个组各自比例/游戏范围，停一个不影响另一个；游戏范围外的组不跟投。
  C 宾果彩合成夹具：注入真实模板里的宾果彩 GameId 后列可见、colspan=2、
    宾果彩单元格取 MarkSixTw 字段，高频彩数值不变，且该步骤零业务写。
  D 写边界：代理页只对 /FollowBet/* 发 POST，会员页只登录与 /Bet/DoBet；其他会员注单不变。

隔离：local_sim_harness 私有 state/bets + 回环临时端口，不碰共享 1808x/19000。
"""
import hashlib
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness

ROOT = Path(__file__).resolve().parents[1]
AGENT = local_sim_harness.base_url('agent')
MEMBER = local_sim_harness.base_url('member')
STATE = local_sim_harness.STATE_PATH
BETS = local_sim_harness.BETS_PATH
OUT_DIR = ROOT / 'capture-evidence' / 'local-verification' / 'frontend-2' / 'RIZ-1492' / 'implement-followbet-game-grouping-per-real-contract'
REAL_LIST = ROOT / 'daxin-static' / 'site' / 'assets' / 'c2.gs2566762andapple.com' / 'Htmls' / 'followbet' / 'list.html'
REAL_ADD = ROOT / 'daxin-static' / 'site' / 'assets' / 'c2.gs2566762andapple.com' / 'Htmls' / 'followbet' / 'add.html'
BINGO_GAME_ID = 2007  # 真实模板宾果彩清单成员；本地不启用，仅作合成夹具

STEPS = []
REQUEST_LOG = []


def step(name, ok, detail=None):
    STEPS.append({'name': name, 'passed': bool(ok), 'detail': detail})
    print(name, 'OK' if ok else 'FAIL', json.dumps(detail, ensure_ascii=False)[:400] if detail is not None else '', flush=True)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def login_agent(page):
    page.goto(AGENT + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(200)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2500)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1800)
    for _ in range(3):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)


def close_layers(page):
    for _ in range(3):
        if not page.locator('.layui-layer:visible .layui-layer-btn0').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
        page.wait_for_timeout(400)


def open_list(page):
    page.locator('#nav a').filter(has_text='跟投').first.click(force=True)
    page.wait_for_timeout(1800)
    if not page.locator('#followlist').count():
        page.evaluate("G.util.setHash('#!followbet.list')")
        page.wait_for_timeout(1500)


def header_state(page):
    return page.evaluate("""() => {
        const t = document.querySelector('#followlist table');
        if (!t) return null;
        return [...t.querySelectorAll('thead tr')].map(tr => [...tr.children].map(td => ({
            txt: td.textContent.trim(),
            hidden: getComputedStyle(td).display === 'none',
            span: td.colSpan,
        })));
    }""")


def row_state(page):
    return page.evaluate("""() => {
        const t = document.querySelector('#followlist table');
        if (!t) return [];
        return [...t.querySelectorAll('tbody tr')].map(tr => [...tr.children].map(td => ({
            txt: td.textContent.replace(/\\s+/g, ' ').trim(),
            hidden: getComputedStyle(td).display === 'none',
        })));
    }""")


def create_setting(page, name, game_ids, rate, member_account):
    page.locator('.fn-add').click(force=True)
    page.wait_for_timeout(1600)
    page.fill('#FollowBetName', name)
    page.evaluate("document.querySelector('#FollowBetTargetIds').value='4327489'")
    page.fill('#FollowBetRate', str(rate))
    # 真实 add.html 默认全选（Data.GameIds 为空时每个复选框 checked）；本驱动要验范围隔离，先按 UI 行为取消全选。
    page.evaluate("document.querySelectorAll('input[name=GameIds]').forEach(x=>{x.checked=false})")
    for gid in game_ids:
        page.locator('input[name=GameIds][value="%s"]' % gid).check(force=True)
    page.fill('input[name=SafeCode0]', 'safe1492')
    page.fill('input[name=Account0]', member_account)
    page.fill('input[name=Password0]', 'pw1492pass')
    page.fill('input[name=DispatchRate0]', '100')
    page.locator('#add_followbet input[type=submit]').click(force=True)
    page.wait_for_timeout(2400)
    close_layers(page)
    page.wait_for_timeout(800)
    if not page.locator('#followlist').count():
        page.evaluate("G.util.setHash('#!followbet.list')")
        page.wait_for_timeout(1500)


def enable_setting(page, name):
    row = page.locator('#tbody tr').filter(has_text=name).first
    row.locator('.fn-switch').click(force=True)
    page.wait_for_timeout(600)
    close_layers(page)
    page.wait_for_timeout(1800)


def stop_setting(page, name):
    row = page.locator('#tbody tr').filter(has_text=name).first
    row.locator('.fn-switch').click(force=True)
    page.wait_for_timeout(600)
    close_layers(page)
    page.wait_for_timeout(1800)


def row_status(page, name):
    row = page.locator('#tbody tr').filter(has_text=name).first
    return row.inner_text().replace('\n', ' ')


def login_member(page):
    page.goto(MEMBER + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(400)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(150)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(150)
    page.locator('a.url').first.click()
    page.wait_for_timeout(600)
    page.fill('input[name=account]', 'huiyuan111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2200)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2400)
    close_layers(page)
    page.wait_for_timeout(500)


def member_api(page, path, body=None):
    """在已登录会员页内调用真实接口（带会话 cookie 与 SESSIONID 前缀）。"""
    return page.evaluate("""async ([path, body]) => {
        const sid = (typeof SESSIONID !== 'undefined') ? SESSIONID : '';
        const opt = {headers: {'X-Requested-With': 'XMLHttpRequest'}, credentials: 'include'};
        if (body) {
            opt.method = 'POST';
            opt.headers['Content-Type'] = 'application/x-www-form-urlencoded';
            opt.body = new URLSearchParams(body).toString();
        }
        const r = await fetch(sid + path, opt);
        const text = await r.text();
        try { return JSON.parse(text); } catch (_) { return {http_status: r.status, text: text.slice(0, 200)}; }
    }""", [path, body])


def place_member_bet(member_page):
    """会员端 2001 源注单：真实接口 + 已登录会话；封盘窗口内重试。"""
    last = None
    for _ in range(30):
        bet_data = member_api(member_page, '/Bet/GetBetData?GameId=2001')
        rows = ((bet_data.get('Data') or {}).get('OddsDatas') or [])
        odds_row = next((x for x in rows if not int(x.get('IsPaused') or 0)), None)
        if odds_row:
            period = bet_data['Data']['PeriodNo']
            item = {'BetNo': odds_row['BetNo'], 'Odds': odds_row['Odds'], 'BetMoney': 100}
            resp = member_api(member_page, '/Bet/DoBet', {'betParams': json.dumps({'BetItems': [item], 'PeriodNo': period}, ensure_ascii=False)})
            bet_item = ((resp.get('Data') or {}).get('BetItems') or [{}])[0]
            last = {'resp': resp, 'item': bet_item, 'odds': odds_row}
            if resp.get('Status') == 1 and bet_item.get('Status') == 1:
                return resp, bet_item, odds_row
        member_page.wait_for_timeout(2000)
    return (last or {}).get('resp') or {}, (last or {}).get('item') or {}, (last or {}).get('odds') or {}


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {'issue': 'RIZ-1492', 'step': 'implement-followbet-game-grouping-per-real-contract',
              'isolation': local_sim_harness.isolation_info()}
    bets_before = {x.get('BetId'): x.get('Account') for x in json.loads(BETS.read_text())}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1600, 'height': 950}).new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('request', lambda r: REQUEST_LOG.append({'end': 'agent', 'method': r.method, 'url': r.url}))
            login_agent(page)
            open_list(page)

            # ---- A 无宾果彩（真实站现状）----
            head = header_state(page)
            step('A1_list_rendered', bool(head), {'hash': page.evaluate('location.hash')})
            step('A2_group_headers_highfreq_only',
                 bool(head) and head[0][1]['txt'] == '跟投对象' and head[0][1]['span'] == 1
                 and head[0][3]['txt'] == '投注会员' and head[0][3]['span'] == 1,
                 head[0] if head else None)
            step('A3_bingo_columns_hidden_without_bingo_game',
                 bool(head) and head[1][3]['txt'] == '宾果彩' and head[1][3]['hidden'] and head[1][6]['txt'] == '宾果彩' and head[1][6]['hidden'],
                 head[1] if head else None)
            step('A4_single_rate_and_profit_columns',
                 bool(head) and [c['txt'] for c in head[1]] == ['序号', '组名', '高频彩', '宾果彩', '跟投比例(%)', '高频彩', '宾果彩', '盈亏', '状态', '操作'],
                 [c['txt'] for c in head[1]] if head else None)

            # ---- 建三组：A/B 同为 2001 不同比例，C 只选 2202（范围外）----
            create_setting(page, '彩种组A', [2001], 20, 'linkbotA1492')
            create_setting(page, '彩种组B', [2001], 10, 'linkbotB1492')
            create_setting(page, '彩种组C', [2202], 50, 'linkbotC1492')
            rows = row_state(page)
            names = [r[1]['txt'] for r in rows]
            step('B1_three_groups_listed', all(n in names for n in ('彩种组A', '彩种组B', '彩种组C')), names)

            api = page.evaluate("async () => (await (await fetch('/FollowBet/GetFollowBetList', {credentials:'include'})).json())")
            details = {x['FollowBetName']: x for x in api['Data']['Details']}
            step('A5_api_fields_present',
                 all(k in details.get('彩种组A', {}) for k in ('TargetCredit', 'TargetBalance', 'TargetCreditMarkSixTw', 'TargetBalanceMarkSixTw', 'MemberCredit', 'MemberBalance', 'MemberCreditMarkSixTw', 'MemberBalanceMarkSixTw', 'MemberProfit', 'FollowBetRate')),
                 {k: details.get('彩种组A', {}).get(k) for k in ('TargetCredit', 'TargetCreditMarkSixTw', 'FollowBetRate', 'MemberProfit')})
            step('B2_per_group_rate_and_scope',
                 details.get('彩种组A', {}).get('FollowBetRate') == 20 and details.get('彩种组B', {}).get('FollowBetRate') == 10
                 and details.get('彩种组A', {}).get('GameIds') == [2001] and details.get('彩种组C', {}).get('GameIds') == [2202],
                 {n: {'rate': d.get('FollowBetRate'), 'games': d.get('GameIds')} for n, d in details.items()})

            page.screenshot(path=str(OUT_DIR / 'list-no-bingo.png'), full_page=True)

            for name in ('彩种组A', '彩种组B', '彩种组C'):
                enable_setting(page, name)
            statuses = {n: row_status(page, n) for n in ('彩种组A', '彩种组B', '彩种组C')}
            step('B3_all_groups_following', all('跟投中' in v for v in statuses.values()), statuses)

            # ---- B 组间隔离：2001 源注单只触发 A/B，不触发范围外的 C ----
            member_page = browser.new_context(viewport={'width': 1280, 'height': 900}).new_page()
            member_page.on('request', lambda r: REQUEST_LOG.append({'end': 'member', 'method': r.method, 'url': r.url}))
            login_member(member_page)
            before_ids = set(x.get('BetId') for x in json.loads(BETS.read_text()))
            resp, bet_item, odds_row = place_member_bet(member_page)
            step('B4_member_source_bet_accepted', resp.get('Status') == 1 and bet_item.get('Status') == 1, bet_item)
            new_rows = [x for x in json.loads(BETS.read_text()) if x.get('BetId') not in before_ids]
            source = next((x for x in new_rows if not x.get('IsFollowBet')), None)
            copies = [x for x in new_rows if x.get('IsFollowBet')]
            copy_accounts = sorted(x.get('Account') for x in copies)
            step('B5_scope_and_status_filter',
                 bool(source) and copy_accounts == ['linkbotA1492', 'linkbotB1492'],
                 {'source': source and source.get('BetMoney'), 'copies': [(x.get('Account'), x.get('FollowBetSettingId'), x.get('BetMoney')) for x in copies]})
            step('B6_per_group_rate_applied',
                 len(copies) == 2 and sorted(x.get('BetMoney') for x in copies) == [round(100 * 0.10, 2), round(100 * 0.20, 2)],
                 [x.get('BetMoney') for x in copies])

            # 停 A：A 不再跟投，B 不受影响
            stop_setting(page, '彩种组A')
            statuses = {n: row_status(page, n) for n in ('彩种组A', '彩种组B', '彩种组C')}
            step('B7_stop_one_group_only', '未启动' in statuses['彩种组A'] and '跟投中' in statuses['彩种组B'] and '跟投中' in statuses['彩种组C'], statuses)

            before_ids = set(x.get('BetId') for x in json.loads(BETS.read_text()))
            resp2, _, _ = place_member_bet(member_page)
            new_rows2 = [x for x in json.loads(BETS.read_text()) if x.get('BetId') not in before_ids]
            copies2 = [x for x in new_rows2 if x.get('IsFollowBet')]
            step('B8_stopped_group_not_following_other_still_is',
                 resp2.get('Status') == 1 and sorted(x.get('Account') for x in copies2) == ['linkbotB1492'],
                 {'copies': [(x.get('Account'), x.get('BetMoney')) for x in copies2]})

            # ---- C 宾果彩合成夹具（仅隔离环境；注入真实模板清单里的 GameId）----
            state_hash_before = sha(STATE)
            api_before = page.evaluate("async () => (await (await fetch('/FollowBet/GetFollowBetList', {credentials:'include'})).json())")
            page.evaluate("""(gid) => {
                const g = {GameId: gid, GameName: '合成宾果彩', GameType: 5, BalanceGroup: 5,
                           IsUkMarkSix: false, IsHkMarkSix: false, IsTwMarkSix: true, Sort: 90,
                           IsDisplay: true, HoldMoney: 0, IsEnableFollowBet: true, IsShowSevenStarPackage: false};
                Global.ENABLE_GAMES.push(g);
                if (window.top && window.top.Global && window.top.Global !== Global) window.top.Global.ENABLE_GAMES.push(g);
            }""", BINGO_GAME_ID)
            page.evaluate("G.util.setHash('#!lastnews')")
            page.wait_for_timeout(900)
            page.evaluate("G.util.setHash('#!followbet.list')")
            page.wait_for_timeout(1800)
            head2 = header_state(page)
            rows2 = row_state(page)
            step('C1_bingo_group_headers_span_two',
                 bool(head2) and head2[0][1]['span'] == 2 and head2[0][3]['span'] == 2
                 and not head2[1][3]['hidden'] and not head2[1][6]['hidden'],
                 head2[0] if head2 else None)
            row_a = next((r for r in rows2 if r[1]['txt'] == '彩种组A'), None)
            step('C2_bingo_cells_from_marksixtw_fields',
                 bool(row_a) and '信用(基本)额度：0 信用(现金)余额：0' in row_a[3]['txt']
                 and '信用(基本)额度：0 信用(现金)余额：0' in row_a[6]['txt'],
                 {'target_bingo': row_a[3]['txt'] if row_a else None, 'member_bingo': row_a[6]['txt'] if row_a else None})
            step('C3_highfreq_values_unchanged',
                 bool(row_a) and '信用(基本)额度：100,000' in row_a[2]['txt'] and row_a[4]['txt'] == '20'
                 and '信用(基本)额度：100,000' in row_a[5]['txt'],
                 {'target_hf': row_a[2]['txt'] if row_a else None, 'rate': row_a[4]['txt'] if row_a else None})
            api_after = page.evaluate("async () => (await (await fetch('/FollowBet/GetFollowBetList', {credentials:'include'})).json())")
            step('C4_fixture_zero_business_write', api_before == api_after and sha(STATE) == state_hash_before,
                 {'api_equal': api_before == api_after, 'state_equal': sha(STATE) == state_hash_before})
            page.screenshot(path=str(OUT_DIR / 'list-bingo-fixture.png'), full_page=True)

            # ---- D 写边界 ----
            agent_writes = [r for r in REQUEST_LOG if r['method'] != 'GET' and r['end'] == 'agent']
            member_writes = [r for r in REQUEST_LOG if r['method'] != 'GET' and r['end'] == 'member']
            step('D1_agent_writes_limited_to_followbet',
                 all(any(k in r['url'] for k in ('/FollowBet/', '/App/TestSpeed')) for r in agent_writes),
                 sorted({r['url'].split('?')[0] for r in agent_writes}))
            step('D2_member_writes_limited_to_login_and_dobet',
                 all(any(k in r['url'] for k in ('/Member/DoLogin', '/Bet/DoBet', '/App/TestSpeed')) for r in member_writes),
                 sorted({r['url'].split('?')[0] for r in member_writes}))
            after_bets = {x.get('BetId'): x.get('Account') for x in json.loads(BETS.read_text())}
            untouched = all(after_bets.get(bid) == acct for bid, acct in bets_before.items())
            step('D3_existing_bets_untouched', untouched,
                 {'before': len(bets_before), 'after': len(after_bets)})
            step('D4_no_page_errors', not errors, errors[:3])
            browser.close()

        result['steps'] = STEPS
        result['passed'] = all(s['passed'] for s in STEPS)
        result['evidence'] = {
            'real_template_sha256': sha(REAL_LIST),
            'real_add_template_sha256': sha(REAL_ADD),
            'local_agent_list_sha256': sha(ROOT / 'daxin-agent' / 'webroot' / 'Htmls' / 'followbet' / 'list.html'),
            'local_agent_add_sha256': sha(ROOT / 'daxin-agent' / 'webroot' / 'Htmls' / 'followbet' / 'add.html'),
            'bingo_game_ids_in_real_template': [2402, 2007, 2008, 2106, 2107, 2108, 2109],
            'synthetic_fixture_game_id': BINGO_GAME_ID,
            'screenshots': ['list-no-bingo.png', 'list-bingo-fixture.png'],
        }
        result['limits'] = [
            '宾果彩列只在注入合成 GameId 后可见；真实站与本地 Global 的九个游戏均无宾果彩 GameId，真实开启态未观测。',
            'TargetCreditMarkSixTw / MemberCreditMarkSixTw 等字段本地恒 0：按真实模板落字段，分组钱包口径无证据，未接业务。',
            '跟投比例为单个 FollowBetRate（真实 add.html 只有一处），不存在按彩种组分别设比例；验收原文的两列描述系表头文本抓取含隐藏单元格所致。',
            '真实站非空跟投列表未观测（2026-12-09 抓取为空 Details），行形状以真实模板字段为准。',
        ]
    except Exception as exc:
        result['steps'] = STEPS
        result['passed'] = False
        result['exception'] = '%s: %s' % (type(exc).__name__, exc)
    finally:
        (OUT_DIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': result.get('passed'), 'exception': result.get('exception')}, ensure_ascii=False))
        print('evidence:', OUT_DIR / 'result.json')


if __name__ == '__main__':
    main()
