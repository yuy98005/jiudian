#!/usr/bin/env python3
"""RIZ-1281：group3/hyqa02 会员 H5 2001 两套布局交互配对取证。

覆盖：Picker 取消/确认/回切、投注底栏/确认层、取消/重开、删除投注项、
空提交、滚动底栏、Layout_1/Layout_2、两周报表下钻与返回。全程不提交 DoBet。

只打本地 group3（默认 18384）。开始前按字节备份 group3 state/bets，finally 恢复；
密码只从 secrets 文件读，不写入证据。
"""
import json
import os
import re
import time
import traceback
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
GROUP = Path('/opt/ops/qa-env/group3')
STATE = GROUP / 'state.json'
BETS = GROUP / 'bets.json'
OUTDIR = ROOT / 'capture-evidence/local-verification/member-2001-h5-pair'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get('DAXIN_MEMBER_GROUP3', 'http://127.0.0.1:18384').rstrip('/')
ACCOUNT = 'hyqa02'
FREEZE_TS = time.mktime(time.strptime('2026-12-10 15:00:00', '%Y-%m-%d %H:%M:%S'))
HISTORY_DATE = '2026-12-09'
HISTORY_BET_ID = 910201
GAME2002 = '英国极速赛车'
GAME2001 = '英国赛车'


def load_password():
    fp = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
    for line in fp.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            if k.strip() == 'DAXIN_TEST_HYQA02_PASSWORD':
                return v.strip()
    raise RuntimeError('missing DAXIN_TEST_HYQA02_PASSWORD')


def write_json_atomic(fp, obj):
    tmp = fp.with_suffix(fp.suffix + '.qa-tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, fp)


def write_bytes_atomic(fp, data):
    tmp = fp.with_suffix(fp.suffix + '.qa-restore-tmp')
    tmp.write_bytes(data)
    os.replace(tmp, fp)


def mutate_state(fn):
    st = json.loads(STATE.read_text())
    fn(st)
    write_json_atomic(STATE, st)


def seed_inputs():
    """冻结开盘时间，并给 hyqa02 准备一条两周报表可下钻的已结 2001 注单。"""
    def inner(st):
        st['time_freeze_ts'] = FREEZE_TS
        st.pop('time_offset_seconds', None)
        fc = dict(st.get('fast_closed') or {})
        fc['2001'] = False
        st['fast_closed'] = fc
    mutate_state(inner)

    rows = json.loads(BETS.read_text()) if BETS.exists() else []
    if not any(int(r.get('BetId') or 0) == HISTORY_BET_ID for r in rows):
        rows.append({
            'BetId': HISTORY_BET_ID,
            'SerialNo': 17968106089910201,
            'GameId': 2001,
            'GameName': '英国赛车',
            'EventName': '英国赛车',
            'HandicapName': '20261209300期',
            'PeriodNo': '20261209300',
            'BetNo': 200201,
            'BetNoFullName': '冠亚和 大',
            'BetNoName': '冠亚和 大',
            'Odds': 2.1982,
            'BetMoney': 2.0,
            'BetUnitCount': 1,
            'TotalBetMoney': 2.0,
            'BetTime': HISTORY_DATE + ' 15:00:00',
            'BetStatus': 1,
            'IsCancel': False,
            'IsPrint': False,
            'FailReason': '',
            'ChildItem': [],
            'SubBetItem': [],
            'ChildItems': [],
            'ResultMoney': 0.0,
            'MarketTypeId': 2002,
            'MemberReturnWaterRate': 0.865,
            'WayBetPkId': 0,
            'WayBetMoney': 0.0,
            'IsWayBet': False,
            'Account': ACCOUNT,
            'MemberId': 4330043,
            'Lv2Account': 'zzkk688888',
            'Lv3Account': 'dxqa02',
            'Lv4Account': '',
            'Lv5Account': '',
            'Lv6Account': '',
            'Lv7Account': '',
            'Lv8Account': '',
            'Lv9Account': '',
            'Lv10Account': '',
            'MemberWaterRate': 0.865,
            'Lv2Id': 4327465,
            'Lv2HoldRate': 90.0,
            'Lv2WaterRate': None,
            'SettleStatus': 1,
            'SettleTime': HISTORY_DATE + ' 15:03:00',
            'ResultStatus': '输',
            'MemberProfitMoney': -2.0,
            'MemberWaterMoney': 0.02,
            'MemberNetProfitMoney': -1.98,
        })
        write_json_atomic(BETS, rows)


def rel(fp):
    return str(fp.relative_to(ROOT))


def norm(s):
    return re.sub(r'\s+', '', str(s or ''))


def safe_count(loc):
    try:
        return loc.count()
    except Exception:
        return 0


def exact_locator(scope, selector, text):
    loc = scope.locator(selector)
    want = norm(text)
    try:
        for i in range(loc.count()):
            try:
                if norm(loc.nth(i).inner_text(timeout=1000)) == want:
                    return loc.nth(i)
            except Exception:
                pass
    except Exception:
        pass
    return None


def exact_count(scope, selector, text):
    return 1 if exact_locator(scope, selector, text) is not None else 0


def click_exact(scope, selector, text, timeout=5000):
    loc = exact_locator(scope, selector, text)
    if loc is None:
        raise RuntimeError('exact text not found: %s in %s' % (text, selector))
    loc.click(timeout=timeout)
    return True


def game_frame(page, timeout=12):
    end = time.time() + timeout
    while time.time() < end:
        fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
        if fr:
            try:
                if fr.evaluate('window.Global&&Global.GameId'):
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(180)
    raise RuntimeError('missing h5 iframe')


def wait_game(page, gid, timeout=12):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            fr = game_frame(page, timeout=1)
            cur = int(fr.evaluate('window.Global&&Global.GameId') or 0)
            items = fr.locator('.bet_group .item').count()
            last = {'game_id': cur, 'items': items}
            if cur == int(gid) and items > 0:
                return fr, last
        except Exception as e:
            last = {'error': repr(e)[:120]}
        page.wait_for_timeout(220)
    raise RuntimeError('wait game %s timeout: %s' % (gid, last))


def login_h5(page, password):
    page.goto(BASE + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded', timeout=12000)
    page.fill('input[name=account]', ACCOUNT)
    page.fill('input[name=password]', password)
    page.click('#btn_submit')
    page.wait_for_timeout(2400)
    if page.locator('.notice .btn_close').count():
        page.locator('.notice .btn_close').first.click(force=True)
        page.wait_for_timeout(250)
    if page.locator('button.agree_btn').count():
        page.locator('button.agree_btn').click(timeout=5000)
        page.wait_for_timeout(2200)


def outer_state(page):
    return page.evaluate('''() => {
      const app=document.querySelector('#app');
      const footers=[...document.querySelectorAll('.footer')].filter(e=>{
        const s=getComputedStyle(e); const r=e.getBoundingClientRect();
        return s.display!='none'&&s.visibility!='hidden'&&r.width>0&&r.height>0;
      }).map(e=>({text:e.innerText,rect:e.getBoundingClientRect().toJSON()}));
      return {
        app_class:app?app.className:'', layout:window.LAYOUT||'', show_menu:app&&app.__vue__?!!app.__vue__.show_menu:null,
        footers, overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth+2,
        viewport:{w:innerWidth,h:innerHeight}
      };
    }''')


def inner_state(fr):
    return fr.evaluate('''() => {
      const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length)&&getComputedStyle(e).display!='none';
      const pop=[...document.querySelectorAll('.popup-order')].find(vis);
      const dlg=[...document.querySelectorAll('.van-dialog')].find(vis);
      const order=[...document.querySelectorAll('.order')].find(vis);
      const c=document.querySelector('.container');
      return {
        hash:location.hash, game_id:window.Global&&Global.GameId, is_theme:window.is_theme,
        items:document.querySelectorAll('.bet_group .item').length,
        selected:document.querySelectorAll('.bet_group .item.selected').length,
        popup_visible:!!pop, popup_text:pop?pop.innerText:'',
        dialog_visible:!!dlg, dialog_text:dlg?dlg.innerText:'',
        order_visible:!!order, order_text:order?order.innerText:'',
        container:c?{scrollTop:c.scrollTop,scrollHeight:c.scrollHeight,clientHeight:c.clientHeight}:null,
        playtype_tabs:[...document.querySelectorAll('.playtype .item')].filter(vis).map(e=>e.innerText.trim())
      };
    }''')


def combined_state(page, fr):
    return {'outer': outer_state(page), 'inner': inner_state(fr)}


def menu_open(page):
    try:
        return bool(page.evaluate('()=>{const a=document.querySelector("#app");return !!(a&&a.__vue__&&a.__vue__.show_menu)}'))
    except Exception:
        return False


def close_nav_by_outside_tap(page):
    if menu_open(page):
        w = page.viewport_size['width'] if page.viewport_size else 390
        page.mouse.click(max(4, w - 4), 300)
        page.wait_for_timeout(500)


def open_menu(page, fr):
    if menu_open(page):
        return
    if safe_count(fr.locator('.ico_menu:visible')):
        fr.locator('.ico_menu:visible').first.click(timeout=5000)
    elif safe_count(page.locator('.ico_menu:visible')):
        page.locator('.ico_menu:visible').first.click(timeout=5000)
    else:
        raise RuntimeError('menu icon not visible')
    page.wait_for_timeout(420)


def click_menu(page, fr, label):
    open_menu(page, fr)
    click_exact(page, '.van-popup.nav li:visible', label)
    page.wait_for_timeout(950)


def click_footer(page, label):
    click_exact(page, '.footer:visible .item', label)
    page.wait_for_timeout(650)


def ensure_bet_route(page, fr):
    try:
        if fr.evaluate('location.hash') == '#/bet':
            return fr
    except Exception:
        pass
    st = outer_state(page)
    if st.get('layout') == 'Layout_2':
        click_footer(page, '游戏')
    else:
        loc = exact_locator(fr, '.header:visible .bet-now', '立即下注')
        if loc is not None:
            loc.click(timeout=4000)
            page.wait_for_timeout(800)
        else:
            click_menu(page, fr, '玩法投注')
    fr = game_frame(page)
    return fr


def picker_items(page):
    loc = page.locator('.van-picker-column__item:visible')
    try:
        return [x.strip() for x in loc.all_inner_texts()]
    except Exception:
        return []


def click_picker_item(page, text):
    loc = page.locator('.van-picker-column__item:visible')
    want = norm(text)
    texts = []
    for i in range(loc.count()):
        try:
            t = loc.nth(i).inner_text(timeout=1000).strip()
            texts.append(t)
            if norm(t) == want:
                loc.nth(i).click(timeout=4000)
                page.wait_for_timeout(180)
                return {'clicked': text, 'index': i, 'items': texts}
        except Exception:
            pass
    raise RuntimeError('picker item not found: %s; items=%s' % (text, texts))


def picker_confirm(page):
    page.locator('.van-picker__confirm:visible').first.click(timeout=4000)
    page.wait_for_timeout(900)


def picker_cancel(page):
    page.locator('.van-picker__cancel:visible').first.click(timeout=4000)
    page.wait_for_timeout(650)


def wait_open_first_item(fr, rounds=12):
    last = ''
    for _ in range(rounds):
        try:
            item = fr.locator('.bet_group .item').first
            last = item.inner_text(timeout=1200)
            cls = item.get_attribute('class') or ''
            if '封盘' not in last and 'status-stop' not in cls:
                return item, last
        except Exception:
            pass
        fr.page.wait_for_timeout(900)
    raise RuntimeError('first item not open: %s' % last[:100])


def select_first_item(fr, page):
    item, text = wait_open_first_item(fr)
    before = inner_state(fr)['selected']
    item.click(timeout=5000)
    page.wait_for_timeout(650)
    after = inner_state(fr)['selected']
    attempts = 1
    if before == 0 and after == 0:
        item, text = wait_open_first_item(fr, rounds=3)
        item.click(timeout=4000)
        page.wait_for_timeout(650)
        after = inner_state(fr)['selected']
        attempts += 1
    return {'text': text, 'before': before, 'after': after, 'attempts': attempts,
            'class': item.get_attribute('class')}


def drag_scroll_down(page, fr):
    """用 CDP 派发真实 touch 序列滚动内层 .container；mouse drag 不会驱动该页面滚动。"""
    before = inner_state(fr).get('container') or {}
    x = max(120, (page.viewport_size['width'] if page.viewport_size else 390) - 40)
    y1, y2 = 700, 260
    cdp = page.context.new_cdp_session(page)
    cdp.send('Input.dispatchTouchEvent', {
        'type': 'touchStart',
        'touchPoints': [{'x': x, 'y': y1, 'radiusX': 2, 'radiusY': 2, 'force': 1, 'id': 1}],
    })
    for i in range(1, 10):
        y = y1 + (y2 - y1) * i / 9
        cdp.send('Input.dispatchTouchEvent', {
            'type': 'touchMove',
            'touchPoints': [{'x': x, 'y': y, 'radiusX': 2, 'radiusY': 2, 'force': 1, 'id': 1}],
        })
    cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    page.wait_for_timeout(650)
    after = inner_state(fr).get('container') or {}
    return before, after


def restore_scroll_top(page, fr):
    fr.evaluate('()=>{const c=document.querySelector(".container");if(c)c.scrollTop=0}')
    page.wait_for_timeout(250)


def click_dialog(fr, kind):
    cls = '.van-dialog__cancel' if kind == 'cancel' else '.van-dialog__confirm'
    fr.locator('.van-dialog:visible ' + cls).first.click(timeout=4000)
    fr.page.wait_for_timeout(650)


def click_weekstat_nonzero_row(fr, page):
    rows = fr.locator('.weekstat .bdd .van-row')
    count = rows.count()
    chosen = None
    fallback = None
    for i in range(count):
        try:
            txt = rows.nth(i).inner_text(timeout=1200)
        except Exception:
            continue
        if not re.search(r'\d{4}-\d{2}-\d{2}', txt):
            continue
        lines = [x.strip() for x in txt.splitlines() if x.strip()]
        betcount = 0.0
        if len(lines) > 1:
            try:
                betcount = float(lines[1].replace(',', ''))
            except Exception:
                betcount = 0.0
        row = {'index': i, 'text': txt, 'betcount': betcount}
        if HISTORY_DATE in txt and betcount > 0:
            chosen = row
            break
        if fallback is None and betcount > 0:
            fallback = row
    chosen = chosen or fallback
    if chosen is None:
        raise RuntimeError('no nonzero weekstat date row')
    rows.nth(chosen['index']).click(timeout=5000)
    page.wait_for_timeout(1000)
    return chosen


def open_weekstat(page, fr):
    click_menu(page, fr, '两周报表')
    end = time.time() + 8
    while time.time() < end:
        try:
            if fr.evaluate('location.hash').startswith('#/weekstat'):
                return
        except Exception:
            pass
        page.wait_for_timeout(180)
    raise RuntimeError('weekstat hash not reached')


def drill_history(page, fr):
    open_weekstat(page, fr)
    week_hash = fr.evaluate('location.hash')
    row = click_weekstat_nonzero_row(fr, page)
    date_hash = fr.evaluate('location.hash')
    back_visible = exact_count(fr, '.header:visible .bet-now', '返回')
    game = fr.locator('[data-gameid="2001"]')
    if not game.count():
        game = fr.locator('[data-gameid]')
    game_count = game.count()
    if game_count:
        game.first.click(timeout=5000)
        page.wait_for_timeout(1100)
    detail_hash = fr.evaluate('location.hash')
    detail_text = fr.locator('body').inner_text()[:500] if detail_hash.startswith('#/WeekStatDetail') else ''
    return {
        'week_hash': week_hash, 'row': row, 'date_hash': date_hash,
        'back_visible_at_date': back_visible, 'game_rows': game_count,
        'detail_hash': detail_hash, 'detail_text': detail_text,
    }


def main():
    password = load_password()
    state0 = STATE.read_bytes()
    bets0 = BETS.read_bytes() if BETS.exists() else b'[]'
    result = {
        'ticket': 'RIZ-1281', 'phase': 'group3_member_h5_2001_two_layout_interactions',
        'base': BASE, 'account': ACCOUNT, 'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'boundary': '本地交互配对证据；全程不点击确定提交，不触发 /Bet/DoBet。',
        'steps': [], 'blocking_issues': [], 'api_events': [], 'passed': False,
    }
    pageerrors = []
    browser = None
    restored = False

    def step(name, ok, **detail):
        row = {'name': name, 'passed': bool(ok)}
        row.update(detail)
        result['steps'].append(row)
        print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:520], flush=True)
        return row

    def shot(page, name):
        fp = OUTDIR / name
        page.screenshot(path=str(fp), full_page=False, timeout=10000)
        return rel(fp)

    try:
        seed_inputs()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            page.set_default_timeout(5500)
            page.on('pageerror', lambda e: pageerrors.append(str(e)[:300]))

            def on_request(req):
                path = urlparse(req.url).path
                if '/Bet/DoBet' in path or any(x in path for x in ('/Bet/GetBetData', '/App/GetHistory', '/Member/GetBetDateSummary', '/Member/GetBetDateDetail')):
                    result['api_events'].append({'method': req.method, 'path': path, 'resource_type': req.resource_type})
            page.on('request', on_request)

            login_h5(page, password)
            fr = wait_game(page, 2001)[0]
            st = combined_state(page, fr)
            ok = st['outer']['layout'] == 'Layout_1' and st['inner']['is_theme'] is True and st['inner']['items'] == 54 and bool(st['outer']['footers'])
            step('login_layout1_bet_ready', ok,
                 state=st, screenshot=shot(page, '01-layout1-bet-ready.png'))
            if not ok:
                raise RuntimeError('Layout_1 initial state not ready')

            before, after = drag_scroll_down(page, fr)
            ost = outer_state(page)
            footer_in_view = bool(ost['footers']) and all((r['rect']['bottom'] <= ost['viewport']['h'] + 2 and r['rect']['height'] > 0) for r in ost['footers'])
            step('layout1_touch_scroll_bottom_bar_visible', after.get('scrollTop', 0) > before.get('scrollTop', 0) and footer_in_view,
                 before=before, after=after, footers=ost['footers'], screenshot=shot(page, '02-layout1-scrolled-bottombar.png'))
            restore_scroll_top(page, fr)

            # 游戏 Picker：取消不切换；确认切到 2002；再确认回 2001。
            fr.locator('.game_dropdown:visible').first.click(timeout=5000)
            page.wait_for_timeout(650)
            items = picker_items(page)
            shot1 = shot(page, '03-layout1-game-picker-open.png')
            click_picker_item(page, GAME2002)
            picker_cancel(page)
            cur = int(game_frame(page).evaluate('window.Global&&Global.GameId') or 0)
            picker_visible = safe_count(page.locator('.van-picker:visible'))
            step('layout1_game_picker_cancel_no_switch', cur == 2001 and picker_visible == 0,
                 columns=items, current_game=cur, picker_visible=picker_visible, screenshot=shot1)

            fr.locator('.game_dropdown:visible').first.click(timeout=5000)
            page.wait_for_timeout(600)
            click_picker_item(page, GAME2002)
            picker_confirm(page)
            fr, w2002 = wait_game(page, 2002)
            step('layout1_game_picker_confirm_switch_2002', w2002['game_id'] == 2002,
                 wait=w2002, screenshot=shot(page, '04-layout1-game-picker-2002.png'))
            fr.locator('.game_dropdown:visible').first.click(timeout=5000)
            page.wait_for_timeout(600)
            click_picker_item(page, GAME2001)
            picker_confirm(page)
            fr, w2001 = wait_game(page, 2001)
            step('layout1_game_picker_confirm_return_2001', w2001['game_id'] == 2001,
                 wait=w2001, screenshot=shot(page, '05-layout1-game-picker-back-2001.png'))

            # 玩法 Picker：取消不换；确认换 1~10；再回两面盘。
            fr.locator('.playtype_dropdown:visible').first.click(timeout=5000)
            page.wait_for_timeout(650)
            cols = picker_items(page)
            shotp = shot(page, '06-layout1-playtype-picker-open.png')
            click_picker_item(page, '1 ~ 10')
            picker_cancel(page)
            stc = inner_state(fr)
            step('layout1_playtype_picker_cancel_no_switch', stc['items'] == 54 and safe_count(page.locator('.van-picker:visible')) == 0,
                 columns=cols, rows=stc['items'], screenshot=shotp)
            fr.locator('.playtype_dropdown:visible').first.click(timeout=5000)
            page.wait_for_timeout(600)
            click_picker_item(page, '1 ~ 10')
            picker_confirm(page)
            page.wait_for_timeout(650)
            st10 = inner_state(fr)
            step('layout1_playtype_picker_confirm_1to10', st10['items'] == 150,
                 rows=st10['items'], screenshot=shot(page, '07-layout1-playtype-1to10.png'))
            fr.locator('.playtype_dropdown:visible').first.click(timeout=5000)
            page.wait_for_timeout(600)
            click_picker_item(page, '两面盘')
            picker_confirm(page)
            page.wait_for_timeout(650)
            stlm = inner_state(fr)
            step('layout1_playtype_picker_return_liangm', stlm['items'] == 54,
                 rows=stlm['items'], screenshot=shot(page, '08-layout1-playtype-liangm.png'))

            # Layout_1 投注底栏/确认层/取消重开；绝不点“确定”。
            sel = select_first_item(fr, page)
            step('layout1_select_200201_selected', sel['after'] == 1,
                 selection=sel, screenshot=shot(page, '09-layout1-item-selected.png'))
            click_footer(page, '投注')
            stpop = inner_state(fr)
            popup_ok = stpop['popup_visible'] and '投注明细' in stpop['popup_text'] and '冠亚和' in stpop['popup_text'] and '2.1982' in stpop['popup_text']
            step('layout1_bottom_bet_opens_order_popup', popup_ok,
                 popup_text=stpop['popup_text'], screenshot=shot(page, '10-layout1-order-popup.png'))
            fr.locator('.popup-order:visible tbody input.input-text').first.fill('2', timeout=5000)
            page.wait_for_timeout(250)
            filled = inner_state(fr)['popup_text']
            step('layout1_order_amount_filled_no_submit', '总金额：2' in filled and safe_count(fr.locator('.popup-order:visible input.btn_confirm')) == 1,
                 popup_text=filled, screenshot=shot(page, '11-layout1-order-amount-filled.png'))

            fr.locator('.popup-order:visible .van-popup__close-icon').first.click(timeout=4000)
            page.wait_for_timeout(650)
            stx = inner_state(fr)
            step('layout1_order_close_x_prompts_cancel_confirm', (not stx['popup_visible']) and stx['dialog_visible'] and '确定取消这些注单吗' in stx['dialog_text'],
                 state=stx, screenshot=shot(page, '12-layout1-close-x-cancel-dialog.png'))
            click_dialog(fr, 'cancel')
            stcancel = inner_state(fr)
            step('layout1_cancel_dialog_keeps_selection', stcancel['selected'] == 1 and not stcancel['popup_visible'] and not stcancel['dialog_visible'],
                 state=stcancel, screenshot=shot(page, '13-layout1-cancel-selection-kept.png'))
            click_footer(page, '投注')
            streopen = inner_state(fr)
            step('layout1_reopen_order_selection_amount_persist', streopen['popup_visible'] and streopen['selected'] == 1 and '总金额：2' in streopen['popup_text'],
                 popup_text=streopen['popup_text'], screenshot=shot(page, '14-layout1-order-reopened.png'))

            fr.locator('.popup-order:visible .btn_cancel').first.click(timeout=4000)
            page.wait_for_timeout(550)
            stgive = inner_state(fr)
            step('layout1_giveup_prompts_confirm', stgive['popup_visible'] and stgive['dialog_visible'] and '确定取消这些注单吗' in stgive['dialog_text'],
                 state=stgive, screenshot=shot(page, '15-layout1-giveup-confirm-dialog.png'))
            click_dialog(fr, 'confirm')
            stclear = inner_state(fr)
            step('layout1_confirm_giveup_clears_selection', stclear['selected'] == 0 and not stclear['popup_visible'],
                 state=stclear, screenshot=shot(page, '16-layout1-giveup-cleared.png'))

            sel2 = select_first_item(fr, page)
            click_footer(page, '投注')
            if safe_count(fr.locator('.popup-order:visible tbody .van-icon-cross')):
                fr.locator('.popup-order:visible tbody .van-icon-cross').first.click(timeout=4000)
                page.wait_for_timeout(650)
            stdel = inner_state(fr)
            step('layout1_delete_row_closes_popup_clears_selection', sel2['after'] == 1 and stdel['selected'] == 0 and not stdel['popup_visible'],
                 selection=sel2, state=stdel, screenshot=shot(page, '17-layout1-delete-row-cleared.png'))

            click_footer(page, '投注')
            stempty = inner_state(fr)
            empty_ok = stempty['dialog_visible'] and '未选择任何号码' in stempty['dialog_text']
            if stempty['dialog_visible']:
                click_dialog(fr, 'confirm')
            step('layout1_empty_bet_rejected_no_dobet', empty_ok,
                 state=stempty, screenshot=shot(page, '18-layout1-empty-bet-dialog.png'))

            # Layout_1 历史下钻与可见返回。
            h1 = drill_history(page, fr)
            detail_ok = h1['detail_hash'].startswith('#/WeekStatDetail') and '冠亚和 大 @ 2.1982' in h1['detail_text']
            step('layout1_history_weekstat_date_detail', detail_ok,
                 history=h1, screenshot=shot(page, '19-layout1-history-detail.png'))
            back1 = exact_locator(fr, '.header:visible .bet-now', '返回')
            back_count = exact_count(fr, '.header:visible .bet-now', '返回')
            if back1 is not None:
                back1.click(timeout=4000)
                page.wait_for_timeout(850)
            hash_back_date = fr.evaluate('location.hash')
            if back1 is not None:
                back2 = exact_locator(fr, '.header:visible .bet-now', '返回')
                if back2 is not None:
                    back2.click(timeout=4000)
                    page.wait_for_timeout(850)
            hash_back_week = fr.evaluate('location.hash')
            step('layout1_history_visible_back_chain', back_count == 1 and hash_back_date.startswith('#/WeekStatDate') and hash_back_week.startswith('#/weekstat'),
                 back_count=back_count, hash_back_date=hash_back_date, hash_back_week=hash_back_week,
                 screenshot=shot(page, '20-layout1-history-back-weekstat.png'))

            # 切到 Layout_2：真实用户需先在外面点一下关闭仍打开的抽屉。
            click_menu(page, fr, '盘面切换')
            page.wait_for_timeout(1600)
            fr = game_frame(page)
            menu_after = menu_open(page)
            shotmenu = shot(page, '21-layout2-switch-menu-still-open.png')
            close_nav_by_outside_tap(page)
            fr = game_frame(page)
            fr = ensure_bet_route(page, fr)
            st2 = combined_state(page, fr)
            step('layout2_after_switch_and_outside_tap', st2['outer']['layout'] == 'Layout_2' and st2['inner']['is_theme'] is False and not menu_open(page),
                 menu_open_after_switch=menu_after, state=st2, screenshot=shotmenu)

            before2, after2 = drag_scroll_down(page, fr)
            ost2 = outer_state(page)
            footer2_in_view = bool(ost2['footers']) and all((r['rect']['bottom'] <= ost2['viewport']['h'] + 2 and r['rect']['height'] > 0) for r in ost2['footers'])
            step('layout2_touch_scroll_bottom_bar_visible', after2.get('scrollTop', 0) > before2.get('scrollTop', 0) and footer2_in_view,
                 before=before2, after=after2, footers=ost2['footers'], screenshot=shot(page, '22-layout2-scrolled-bottombar.png'))
            restore_scroll_top(page, fr)

            # Layout_2 结构事实：无内层 game/playtype Picker；游戏用右侧列表，玩法用内层 tabs。
            struct2 = {
                'game_dropdown_visible': safe_count(fr.locator('.game_dropdown:visible')),
                'playtype_dropdown_visible': safe_count(fr.locator('.playtype_dropdown:visible')),
                'playtype_tabs': inner_state(fr)['playtype_tabs'],
                'footer_texts': [x['text'] for x in outer_state(page)['footers']],
            }
            step('layout2_uses_gamelist_and_playtype_tabs', struct2['game_dropdown_visible'] == 0 and struct2['playtype_dropdown_visible'] == 0 and '两面盘' in ''.join(struct2['playtype_tabs']),
                 structure=struct2, screenshot=shot(page, '23-layout2-structure.png'))

            # Layout_2 内联投注条：选注即出，取消清空；再选即重开。不点确定。
            sel3 = select_first_item(fr, page)
            storder = inner_state(fr)
            step('layout2_select_opens_inline_order_bar', sel3['after'] == 1 and storder['order_visible'] and '已选1注' in storder['order_text'],
                 selection=sel3, order_text=storder['order_text'], screenshot=shot(page, '24-layout2-inline-order.png'))
            fr.locator('.order:visible input.bet_money').first.fill('2', timeout=4000)
            page.wait_for_timeout(250)
            btnval = fr.locator('.order:visible input.btn_confirm').first.get_attribute('value') if safe_count(fr.locator('.order:visible input.btn_confirm')) else None
            step('layout2_inline_amount_filled_no_submit', btnval == '确定2',
                 confirm_value=btnval, screenshot=shot(page, '25-layout2-inline-amount.png'))
            fr.locator('.order:visible .btn_cancel').first.click(timeout=4000)
            page.wait_for_timeout(650)
            stcancel2 = inner_state(fr)
            step('layout2_inline_cancel_clears_selection', stcancel2['selected'] == 0 and not stcancel2['order_visible'],
                 state=stcancel2, screenshot=shot(page, '26-layout2-inline-cancelled.png'))
            sel4 = select_first_item(fr, page)
            streopen2 = inner_state(fr)
            step('layout2_reselect_reopens_inline_order', sel4['after'] == 1 and streopen2['order_visible'],
                 selection=sel4, order_text=streopen2['order_text'], screenshot=shot(page, '27-layout2-inline-reopened.png'))
            if streopen2['order_visible']:
                fr.locator('.order:visible .btn_cancel').first.click(timeout=4000)
                page.wait_for_timeout(450)

            # Layout_2 玩法 tab 回切（非 Picker）。
            click_exact(fr, '.playtype .item', '1 ~ 10')
            page.wait_for_timeout(850)
            rows10 = inner_state(fr)['items']
            click_exact(fr, '.playtype .item', '两面盘')
            page.wait_for_timeout(850)
            rowslm = inner_state(fr)['items']
            step('layout2_playtype_tabs_switch_return', rows10 == 150 and rowslm == 54,
                 rows_1to10=rows10, rows_liangm=rowslm, screenshot=shot(page, '28-layout2-playtype-tabs.png'))

            # Layout_2 历史下钻；记录是否有可见返回，浏览器返回只做对照探针。
            fr = ensure_bet_route(page, fr)
            h2 = drill_history(page, fr)
            detail2_ok = h2['detail_hash'].startswith('#/WeekStatDetail') and '冠亚和 大 @ 2.1982' in h2['detail_text']
            step('layout2_history_weekstat_date_detail', detail2_ok,
                 history=h2, screenshot=shot(page, '29-layout2-history-detail.png'))
            back_visible2 = exact_count(fr, '.header:visible .bet-now', '返回')
            before_back = fr.evaluate('location.hash')
            browser_back_error = None
            try:
                page.go_back(timeout=5000)
                page.wait_for_timeout(900)
            except Exception as e:
                browser_back_error = repr(e)[:160]
            after_back = fr.evaluate('location.hash')
            step('layout2_history_return_path_probe', back_visible2 == 1 or (after_back.startswith('#/WeekStatDate') and after_back != before_back),
                 back_visible=back_visible2, before_back=before_back, after_back=after_back,
                 browser_back_error=browser_back_error,
                 note='Layout_2 若无可见返回，浏览器/系统返回是否可用需与真实站同口径对照',
                 screenshot=shot(page, '30-layout2-history-after-back.png'))

            # 切回 Layout_1，验证往返路径可用。
            fr = ensure_bet_route(page, fr)
            click_menu(page, fr, '盘面切换')
            page.wait_for_timeout(1600)
            close_nav_by_outside_tap(page)
            fr = game_frame(page)
            stback = combined_state(page, fr)
            step('layout1_after_switch_back', stback['outer']['layout'] == 'Layout_1' and stback['inner']['is_theme'] is True,
                 state=stback, screenshot=shot(page, '31-layout1-after-switch-back.png'))

            dobet_events = [x for x in result['api_events'] if '/Bet/DoBet' in x['path']]
            step('no_dobet_request_during_non_submit_pair', len(dobet_events) == 0,
                 dobet_events=dobet_events, api_event_count=len(result['api_events']))

            ctx.close()
    except Exception as e:
        result['exception'] = repr(e)
        result['traceback'] = traceback.format_exc()[-2500:]
        print('EXCEPTION', repr(e), flush=True)
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        try:
            write_bytes_atomic(STATE, state0)
            write_bytes_atomic(BETS, bets0)
            restored = True
        except Exception as e:
            result['restore_error'] = repr(e)
    result['state_bets_restored'] = restored
    result['pageerrors'] = pageerrors
    result['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    result['passed'] = bool(result['steps']) and all(x['passed'] for x in result['steps']) and restored and not result.get('exception') and not result.get('restore_error')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'passed': result['passed'], 'restored': restored,
        'failed': [(x['name'], x.get('error') or '') for x in result['steps'] if not x['passed']],
        'exception': result.get('exception'), 'out': rel(OUTDIR / 'result.json'),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
