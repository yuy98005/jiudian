#!/usr/bin/env python3
"""RIZ-1280：group3/hyqa03 会员 PC 2001 交互配对取证。

只打本地 group3（默认 18384）。短时注入 time_freeze/fast_closed 构造开盘与封盘，
finally 按字节恢复 group3 state/bets；密码只从 secrets 文件读，不写入证据。
"""
import json
import os
import time
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
GROUP = Path('/opt/ops/qa-env/group3')
STATE = GROUP / 'state.json'
BETS = GROUP / 'bets.json'
OUTDIR = ROOT / 'capture-evidence/local-verification/member-2001-pc-pair'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get('DAXIN_MEMBER_GROUP3', 'http://127.0.0.1:18384').rstrip('/')
ACCOUNT = 'hyqa03'
FREEZE_TS = time.mktime(time.strptime('2026-12-10 15:00:00', '%Y-%m-%d %H:%M:%S'))
HISTORY_DATE = '2026-12-09'
HISTORY_PERIOD = '20261209361'
HISTORY_BET_IDS = ['900001', '900002']


def load_password():
    fp = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
    for line in fp.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            if k.strip() == 'DAXIN_TEST_HYQA03_PASSWORD':
                return v.strip()
    raise RuntimeError('missing DAXIN_TEST_HYQA03_PASSWORD')


def write_json_atomic(fp, obj):
    tmp = fp.with_suffix(fp.suffix + '.qa-tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, fp)


def mutate_state(fn):
    st = json.loads(STATE.read_text())
    fn(st)
    write_json_atomic(STATE, st)


def freeze_open_state():
    def inner(st):
        st['time_freeze_ts'] = FREEZE_TS
        st.pop('time_offset_seconds', None)
        fc = dict(st.get('fast_closed') or {})
        fc['2001'] = False
        st['fast_closed'] = fc
    mutate_state(inner)


def set_fast_closed(value):
    def inner(st):
        fc = dict(st.get('fast_closed') or {})
        fc['2001'] = bool(value)
        st['fast_closed'] = fc
    mutate_state(inner)


def account_row_snapshot():
    st = json.loads(STATE.read_text())
    for row in st.get('agent_accounts') or []:
        if row.get('Account') == ACCOUNT or row.get('CustomAccount') == ACCOUNT:
            return {
                'MemberId': row.get('MemberId'),
                'Account': row.get('Account'),
                'CustomAccount': row.get('CustomAccount'),
                'Balance': row.get('Balance'),
                'Credit': row.get('Credit'),
            }
    return None


def rel(fp):
    return str(fp.relative_to(ROOT))


def shot(page, name):
    fp = OUTDIR / name
    page.screenshot(path=str(fp), full_page=False, timeout=10000)
    return rel(fp)


def save_html(fr, name):
    fp = OUTDIR / name
    fp.write_text(fr.content(), encoding='utf-8')
    return rel(fp)


def close_layers(page_or_frame, rounds=4):
    page = page_or_frame.page if hasattr(page_or_frame, 'page') else page_or_frame
    for _ in range(rounds):
        try:
            if not page_or_frame.locator('.layui-layer:visible').count():
                break
            page_or_frame.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True, timeout=1200)
        except Exception:
            break
        page.wait_for_timeout(280)


def login(page, password):
    page.goto(BASE + '/', wait_until='domcontentloaded', timeout=12000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(700)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(450)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(450)
    page.wait_for_selector('a.url', timeout=12000)
    page.locator('a.url').first.click()
    page.wait_for_timeout(900)
    page.wait_for_selector('input[name=account]', timeout=10000)
    page.fill('input[name=account]', ACCOUNT)
    page.fill('input[name=password]', password)
    page.click('#btn_submit')
    page.wait_for_timeout(3000)
    for _ in range(3):
        try:
            if page.locator('.fn-agree').count() and page.locator('.fn-agree').first.is_visible():
                page.locator('.fn-agree').first.click(force=True)
                page.wait_for_timeout(1800)
        except Exception:
            pass
        close_layers(page, 2)
    close_layers(page, 4)


def game_frame(page, timeout=12):
    end = time.time() + timeout
    while time.time() < end:
        fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
        if fr:
            try:
                if 'GameId=2001' in fr.url or 'game-assets/type1' in fr.url:
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(220)
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def ensure_game_2001(page):
    fr = game_frame(page, timeout=3)
    if fr and 'GameId=2001' in fr.url:
        return fr
    sel = '#lottery_list .item[domain*="GameId=2001"]'
    try:
        if page.locator(sel).count():
            page.locator(sel).first.click(timeout=2500)
    except Exception:
        pass
    return game_frame(page, timeout=10)


def wait_module(page, module_id, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        fr = game_frame(page, timeout=1)
        if fr:
            try:
                if fr.evaluate('(mid)=>!!document.getElementById(mid)', module_id):
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(220)
    raise TimeoutError('wait module timeout: ' + module_id)


def js_bet_state(fr):
    return fr.evaluate('''() => {
      const items=[...document.querySelectorAll('.item[id]')];
      const isOpen=(e)=>{
        const cls=e.className||''; const txt=e.innerText||''; const inp=e.querySelector('input');
        return !cls.includes('status-stop') && !cls.includes('close') && !txt.includes('封盘') && !(inp && inp.disabled);
      };
      let gstatus=null;
      try{gstatus=window.G&&G.instance&&G.instance.bet&&G.instance.bet.status}catch(e){}
      const target=document.getElementById('200201');
      return {
        gstatus,
        items:items.length,
        openItems:items.filter(isOpen).length,
        target:target?{id:target.id,cls:target.className,text:target.innerText.trim().replace(/\s+/g,'|')}:null,
        hash:location.hash,
        url:location.href
      };
    }''')


def member_info(fr):
    return fr.evaluate('''async () => {
      const sid=(typeof SESSIONID!=='undefined')?SESSIONID:'';
      const r=await fetch(sid+'/Member/MemberInfo',{headers:{'X-Requested-With':'XMLHttpRequest'}});
      const j=await r.json(); return j.Data||{};
    }''')


def close_visible_layer(fr, page):
    for sel in ('.layui-layer:visible .layui-layer-close', '#order .fn-cancel', '.layui-layer:visible .layui-layer-btn0'):
        try:
            if fr.locator(sel).count():
                fr.locator(sel).first.click(force=True, timeout=1500)
                page.wait_for_timeout(450)
                return True
        except Exception:
            pass
    try:
        fr.evaluate('()=>{try{window.layer&&layer.closeAll()}catch(e){}}')
        page.wait_for_timeout(350)
        return True
    except Exception:
        return False


def close_all_frame_layers(fr, page, rounds=5):
    for _ in range(rounds):
        if not fr.locator('.layui-layer:visible').count():
            return
        close_visible_layer(fr, page)


def refresh_bet_now(fr, page):
    try:
        fr.evaluate('''() => {
          const el=document.querySelector('.fn-refresh-bet');
          if(el){el.click(); return 'click'}
          try{window.doc&&doc.triggerHandler('refresh'); return 'doc'}catch(e){}
          try{window.G&&G.instance&&G.instance.bet&&G.instance.bet.refresh(); return 'direct'}catch(e){}
          return 'missing'
        }''')
    except Exception:
        pass
    page.wait_for_timeout(900)


def install_sim_time_routes(page, events=None):
    """只给本地 sim API 注入显式测试时间，避免 04:00-09:00 真实营业休息窗口阻塞取证。"""
    ts = str(int(FREEZE_TS))
    events = events if events is not None else []

    def continue_with_time(route):
        req = route.request
        if '/Bet/GetBetData' in req.url:
            url = req.url if '_sim_ts=' in req.url else req.url + ('&' if '?' in req.url else '?') + '_sim_ts=' + ts
            events.append({'kind': 'getbetdata', 'method': req.method, 'injected': '_sim_ts=' in url})
            route.continue_(url=url)
            return
        if '/Bet/DoBet' in req.url:
            post = req.post_data or ''
            if '_sim_ts=' not in post:
                post += ('&' if post else '') + '_sim_ts=' + ts
            events.append({'kind': 'dobet', 'method': req.method, 'post_has_ts': '_sim_ts=' in post, 'post_len': len(post)})
            route.continue_(post_data=post)
            return
        route.continue_()

    page.route('**/Bet/GetBetData*', continue_with_time)
    # Playwright glob 的 * 不跨路径分隔符；真实前端提交带尾斜杠 /Bet/DoBet/。
    page.route('**/Bet/DoBet', continue_with_time)
    page.route('**/Bet/DoBet/**', continue_with_time)


class NetRecorder:
    def __init__(self, page):
        self.rows = []
        page.on('request', self.request)
        page.on('response', self.response)

    def request(self, req):
        if '/Bet/DoBet' in req.url:
            self.rows.append({'kind': 'request', 'url': req.url, 'method': req.method, 'post_data': req.post_data, 'ts': time.time()})

    def response(self, resp):
        url = resp.url
        markers = ('/Bet/DoBet', '/Bet/GetBetData', '/Member/MemberInfo', '/App/GetHistory', '/Member/GetBetDateSummary', '/Member/GetBetPeriodSummary', '/Member/GetBetDateDetail')
        if not any(x in url for x in markers):
            return
        row = {'kind': 'response', 'url': url, 'status': resp.status, 'ts': time.time()}
        try:
            body = resp.json()
            row['json_summary'] = summarize_api(url, body)
            if '/Bet/DoBet' in url or '/Member/GetBetDateDetail' in url:
                row['json'] = body
        except Exception as exc:
            row['body_error'] = str(exc).splitlines()[0]
        self.rows.append(row)

    def latest(self, marker, kind='response'):
        rows = [x for x in self.rows if x.get('kind') == kind and marker in x.get('url', '')]
        return rows[-1] if rows else None


def summarize_api(url, body):
    if not isinstance(body, dict):
        return {'type': type(body).__name__}
    out = {'Status': body.get('Status')}
    data = body.get('Data')
    if isinstance(data, dict):
        for key in ('PeriodNo', 'ActualCloseTime', 'CloseTime', 'IsPaused', 'EnabledStatus', 'RecordCount', 'TotalBetMoney', 'TimeName', 'BetMoney', 'Balance', 'Credit'):
            if key in data:
                out[key] = data.get(key)
        if isinstance(data.get('OddsDatas'), list):
            rows = data['OddsDatas']
            hit = next((x for x in rows if str(x.get('BetNo')) == '200201'), None)
            out['OddsCount'] = len(rows)
            out['PausedOddsCount'] = sum(1 for x in rows if int(x.get('IsPaused') or 0) == 1)
            out['BetNo200201'] = hit
        if isinstance(data.get('BetHistory'), list):
            nz = [x for x in data['BetHistory'] if isinstance(x, dict) and (x.get('BetCount') or x.get('BetMoney'))]
            out['BetHistoryNonzero'] = nz[:4]
        if isinstance(data.get('Data'), list):
            out['Rows'] = data['Data'][:4]
        if isinstance(data.get('DataList'), list):
            out['DataListIds'] = [x.get('BetId') for x in data['DataList'] if isinstance(x, dict) and x.get('BetId')]
    return out


def main():
    password = load_password()
    state0 = STATE.read_bytes()
    bets0 = BETS.read_bytes() if BETS.exists() else b'[]'
    result = {
        'ticket': 'RIZ-1280', 'phase': 'group3_member_pc_2001_interactive_pair',
        'base': BASE, 'account': ACCOUNT, 'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'time_injection': {'_sim_ts': int(FREEZE_TS), 'reason': '本地 04:00-09:00 营业休息窗口下用 sim 显式测试时间构造开盘'},
        'steps': [], 'blocking_issues': [], 'evidence_dir': rel(OUTDIR), 'passed': False,
    }
    pageerrors = []
    route_events = []
    browser = None
    restored = False

    def step(name, ok, **detail):
        row = {'name': name, 'passed': bool(ok)}
        row.update(detail)
        result['steps'].append(row)
        print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:420], flush=True)
        return row

    try:
        freeze_open_state()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1500, 'height': 950}, device_scale_factor=1).new_page()
            page.set_default_timeout(6000)
            page.on('pageerror', lambda e: pageerrors.append(str(e)[:300]))
            install_sim_time_routes(page, route_events)
            rec = NetRecorder(page)

            login(page, password)
            fr = ensure_game_2001(page)
            page.wait_for_timeout(1800)
            close_layers(page)
            shot_login = shot(page, '01-login-open-page.png')
            step('login_member_pc_interactive', bool(fr), screenshot=shot_login, frame_url=fr.url if fr else None)
            if not fr:
                raise RuntimeError('game iframe missing')

            for _ in range(8):
                st0 = js_bet_state(fr)
                if st0.get('openItems'):
                    break
                try:
                    if fr.locator('.fn-refresh-bet').count():
                        fr.locator('.fn-refresh-bet').first.click(force=True)
                except Exception:
                    pass
                page.wait_for_timeout(800)
            open_api = rec.latest('/Bet/GetBetData')
            open_state = js_bet_state(fr)
            shot_open = shot(page, '02-open-period.png')
            step('open_period_ready', bool(open_state.get('openItems')) and open_state.get('gstatus') is True,
                 state=open_state, api=(open_api or {}).get('json_summary'), screenshot=shot_open)

            before = member_info(fr)
            row_before = account_row_snapshot()
            target = open_state.get('target') or {}
            if not target:
                raise RuntimeError('target 200201 missing')
            fr.locator('[id="200201"]').first.click(force=True)
            page.wait_for_timeout(350)
            selected_state = js_bet_state(fr).get('target') or {}
            shot_selected = shot(page, '03-item-200201-selected.png')
            step('select_item_200201_selected_state', 'selected' in str(selected_state.get('cls')),
                 before=target, after=selected_state, screenshot=shot_selected)

            fr.fill('#betmoney', '2')
            fr.locator('#btn_orderconfirm').click(force=True)
            page.wait_for_timeout(900)
            order_count = fr.locator('#order:visible').count()
            order_text = fr.locator('#order').inner_text() if fr.locator('#order').count() else ''
            shot_order = shot(page, '04-order-confirm.png')
            html_order = save_html(fr, '04-order-confirm-frame.html')
            step('open_order_confirm_dialog', order_count > 0 and '冠亚和 冠亚大' in order_text and '总金额' in order_text,
                 order_count=order_count, text=order_text[:320], screenshot=shot_order, frame_html=html_order)

            close_visible_layer(fr, page)
            page.wait_for_timeout(350)
            after_close = js_bet_state(fr).get('target') or {}
            order_visible = fr.locator('#order:visible').count()
            shot_closed_order = shot(page, '05-order-closed-selected-remains.png')
            step('close_order_no_mutation_selected_remains', order_visible == 0 and 'selected' in str(after_close.get('cls')),
                 order_visible=order_visible, target_after_close=after_close,
                 balance_api_before=before, balance_api_after=member_info(fr), screenshot=shot_closed_order)

            fr.fill('#betmoney', '2')
            fr.locator('#btn_orderconfirm').click(force=True)
            page.wait_for_timeout(750)
            reopened = fr.locator('#order:visible').count()
            shot_reopen = shot(page, '06-order-reopened-without-reclick.png')
            step('reopen_order_without_reclicking_selected_item', reopened > 0,
                 order_visible=reopened, screenshot=shot_reopen)

            if reopened:
                fr.locator('#order #btn_submit').click(force=True)
                page.wait_for_timeout(1900)
            dobet_req = rec.latest('/Bet/DoBet', kind='request')
            dobet_resp = rec.latest('/Bet/DoBet')
            feedback = ''
            if fr.locator('#bd_betitemlist').count():
                feedback = fr.locator('#bd_betitemlist').inner_text()
            row_after = account_row_snapshot()
            shot_feedback = shot(page, '07-submit-feedback.png')
            dobet_json = (dobet_resp or {}).get('json') or {}
            biz = dobet_json.get('Data') if isinstance(dobet_json.get('Data'), dict) else {}
            first = (biz.get('BetItems') or [{}])[0]
            feedback_ok = all(x in feedback for x in ('期数', '注单号', '下注额', '可赢额', '总金额'))
            step('submit_order_success_feedback', bool(dobet_json.get('Status') == 1 and first.get('Status') == 1 and first.get('FailReason') == '已确定' and feedback_ok),
                 request={k: dobet_req.get(k) for k in ('method', 'post_data') if dobet_req} if dobet_req else None,
                 response=(dobet_resp or {}).get('json'), feedback=feedback[:420], screenshot=shot_feedback)
            step('hyqa03_wallet_backend_scope_observation', bool(row_before and row_after and abs(float(row_before.get('Balance') or 0) - float(row_after.get('Balance') or 0)) >= 1.99),
                 account_row_before=row_before, account_row_after=row_after,
                 memberinfo_before=before, memberinfo_after=member_info(fr),
                 note='该步只验证 sim 账号行扣款；MemberInfo 仍读全局余额，已知账号上下文缺陷，不作为前端交互失败')
            close_all_frame_layers(fr, page)

            try:
                if fr.locator('.fn-cancel').count():
                    fr.locator('.fn-cancel').first.click(force=True)
                    page.wait_for_timeout(300)
            except Exception:
                pass
            empty_before_count = len((json.loads(BETS.read_text()) if BETS.exists() else []))
            fr.fill('#betmoney', '2')
            fr.locator('#btn_orderconfirm').click(force=True)
            page.wait_for_timeout(850)
            empty_text = ''
            if fr.locator('.layui-layer:visible').count():
                empty_text = fr.locator('.layui-layer:visible').first.inner_text()
            empty_after_count = len((json.loads(BETS.read_text()) if BETS.exists() else []))
            shot_empty = shot(page, '08-empty-submit-rejected.png')
            step('empty_submit_rejected_no_new_bet', '未选择任何号码' in empty_text and empty_after_count == empty_before_count,
                 message=empty_text[:260], bet_count_before=empty_before_count, bet_count_after=empty_after_count,
                 screenshot=shot_empty)
            close_all_frame_layers(fr, page)

            set_fast_closed(True)
            closed_state = js_bet_state(fr)
            for _ in range(7):
                refresh_bet_now(fr, page)
                closed_state = js_bet_state(fr)
                if closed_state.get('openItems') == 0:
                    break
                page.wait_for_timeout(700)
            closed_api = rec.latest('/Bet/GetBetData')
            shot_closed = shot(page, '09-fast-closed.png')
            html_closed = save_html(fr, '09-fast-closed-frame.html')
            step('fast_closed_ui_shows_no_open_items', closed_state.get('openItems') == 0,
                 state=closed_state, api=(closed_api or {}).get('json_summary'), screenshot=shot_closed, frame_html=html_closed)

            set_fast_closed(False)
            reopen_state = js_bet_state(fr)
            for _ in range(7):
                refresh_bet_now(fr, page)
                reopen_state = js_bet_state(fr)
                if reopen_state.get('openItems', 0) > 0:
                    break
                page.wait_for_timeout(700)
            shot_reopened_state = shot(page, '10-fast-open-restored.png')
            step('fast_open_ui_restores_open_items', reopen_state.get('openItems', 0) > 0,
                 state=reopen_state, screenshot=shot_reopened_state)

            close_layers(page)
            page.locator('#nav a[href="#!history"]').first.click(timeout=5000)
            fr = wait_module(page, 'history')
            page.wait_for_timeout(650)
            fr.locator('#game_list span.item[id="2001"]').click(timeout=5000)
            page.wait_for_timeout(700)
            home_rows = fr.locator('#wrap_data table tbody tr').all_inner_texts()
            shot_hist_home = shot(page, '11-history-home-2001.png')
            step('history_home_2001_rows_visible', any(HISTORY_DATE in x for x in home_rows),
                 rows=home_rows[:18], screenshot=shot_hist_home,
                 data_context='由 sim 后端缺陷可知该列表实际仍读 huiyuan111；此处只验前端交互/下钻，不验账号归属')

            fr.locator('a[href*="history.date?date=%s"]' % HISTORY_DATE).first.click(timeout=5000)
            fr = wait_module(page, 'history_date')
            page.wait_for_timeout(550)
            date_rows = fr.locator('#tbody tr').all_inner_texts()
            shot_hist_date = shot(page, '12-history-date.png')
            step('history_date_summary_visible', any('英国赛车' in x for x in date_rows),
                 rows=date_rows[:10], screenshot=shot_hist_date)

            fr.locator('a[href*="history.period"][href*="gameid=2001"]').first.click(timeout=5000)
            fr = wait_module(page, 'history_period')
            page.wait_for_timeout(550)
            period_rows = fr.locator('#tbody tr').all_inner_texts()
            shot_hist_period = shot(page, '13-history-period.png')
            step('history_period_summary_visible', any(HISTORY_PERIOD in x for x in period_rows),
                 rows=period_rows[:10], screenshot=shot_hist_period)

            fr.locator('a[href*="history.detail"][href*="period=%s"]' % HISTORY_PERIOD).first.click(timeout=5000)
            fr = wait_module(page, 'history_detail')
            page.wait_for_timeout(650)
            detail_rows = fr.locator('#dataListTbody tr').all_inner_texts()
            shot_hist_detail = shot(page, '14-history-detail.png')
            html_hist_detail = save_html(fr, '14-history-detail-frame.html')
            detail_api = rec.latest('/Member/GetBetDateDetail')
            step('history_detail_rows_visible', all(any(bid in x for x in detail_rows) for bid in HISTORY_BET_IDS),
                 rows=detail_rows[:10], api=(detail_api or {}).get('json_summary'), screenshot=shot_hist_detail, frame_html=html_hist_detail)

            def click_back_and_wait(expected, shot_name):
                btn = fr.locator('input[value="返回"]:visible')
                if not btn.count():
                    btn = fr.locator('input[value="返回"]')
                btn.first.click(timeout=4000)
                fr2 = wait_module(page, expected)
                page.wait_for_timeout(500)
                return fr2, shot(page, shot_name)

            fr, shot_back_period = click_back_and_wait('history_period', '15-back-to-period.png')
            step('history_detail_back_returns_period', True, screenshot=shot_back_period, frame_url=fr.url)
            fr, shot_back_date = click_back_and_wait('history_date', '16-back-to-date.png')
            step('history_period_back_returns_date', True, screenshot=shot_back_date, frame_url=fr.url)
            fr, shot_back_home = click_back_and_wait('history', '17-back-to-history-home.png')
            step('history_date_back_returns_home', True, screenshot=shot_back_home, frame_url=fr.url)

            result['network'] = rec.rows[-30:]
    except Exception as exc:
        msg = repr(exc)
        if password:
            msg = msg.replace(password, '***')
        result['exception'] = msg
        result['traceback'] = traceback.format_exc().replace(password, '***')
        print('EXCEPTION', msg, flush=True)
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        time.sleep(0.4)
        try:
            STATE.write_bytes(state0)
            BETS.write_bytes(bets0)
            restored = STATE.read_bytes() == state0 and BETS.read_bytes() == bets0
        except Exception as exc:
            result['restore_exception'] = repr(exc)
        result['state_bets_restored'] = restored

    required = {
        'login_member_pc_interactive', 'open_period_ready', 'select_item_200201_selected_state',
        'open_order_confirm_dialog', 'close_order_no_mutation_selected_remains',
        'reopen_order_without_reclicking_selected_item', 'submit_order_success_feedback',
        'empty_submit_rejected_no_new_bet', 'fast_closed_ui_shows_no_open_items',
        'fast_open_ui_restores_open_items', 'history_home_2001_rows_visible',
        'history_date_summary_visible', 'history_period_summary_visible',
        'history_detail_rows_visible', 'history_detail_back_returns_period',
        'history_period_back_returns_date', 'history_date_back_returns_home'
    }
    seen = {x['name'] for x in result['steps']}
    result['missing_steps'] = sorted(required - seen)
    result['pageerrors'] = pageerrors
    result['route_events'] = route_events[-30:]
    result['frontend_interactions_passed'] = all(x.get('passed') for x in result['steps'] if x['name'] in required) and not result['missing_steps'] and not pageerrors and not result.get('exception')
    result['passed'] = result['frontend_interactions_passed'] and restored
    result['blocking_issues'] = [{
        'issue': 'sim_member_account_context_not_isolated',
        'evidence': 'capture-evidence/local-verification/member-2001-pc-pair/account-context-probe.json',
        'impact': 'hyqa03 登录后 MemberInfo/GetPersonalInfo/GetHistory 仍读全局或 huiyuan111；金额/历史账号归属不能按 QA 账号断言'
    }]
    result['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'frontend_interactions_passed': result['frontend_interactions_passed'],
                      'restored': restored, 'missing': result['missing_steps'],
                      'steps': [(x['name'], x['passed']) for x in result['steps']],
                      'exception': result.get('exception')}, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
