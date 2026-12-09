#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D2 真实会员 2001 DoBet 小额契约取证。

安全纪律：
- 凭据只从 /opt/ops/secrets/daxin.env 读取，不写证据、日志或命令行。
- 默认只读 dry-run；必须显式 --execute 才会提交真实注单。
- 仅提交一笔最低额注单，失败不重试连扫；结束后登出 shell。
"""
import argparse
import json
import shutil
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

import sys
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'real-member-dobet-2001-20261209'


def step(res, name, passed=True, **detail):
    item = {'name': name, 'passed': bool(passed)}
    item.update(detail)
    res['steps'].append(item)
    print(('PASS' if passed else 'FAIL') + ' ' + name + (' ' + json.dumps(detail, ensure_ascii=False) if detail else ''), flush=True)
    return bool(passed)


def capture_post(response, taps):
    try:
        if '/Bet/DoBet' not in response.url:
            return
        req = response.request
        taps.append({
            'url': response.url,
            'status': response.status,
            'method': req.method,
            'post_data': req.post_data,
            'headers': {k: v for k, v in req.headers.items() if k.lower() not in ('cookie', 'authorization')},
        })
    except Exception as e:
        taps.append({'capture_error': repr(e)})



def wait_betting_frame(page, gid=2001, timeout_ms=25000):
    """等待真正的投注 iframe；期号状态小 iframe 也带 Global.GameId，不能误选。"""
    deadline = time.time() + timeout_ms / 1000.0
    samples = []
    while time.time() < deadline:
        samples = []
        for f in page.frames:
            try:
                item = f.evaluate('''() => ({
                  gid: (window.Global && Global.GameId) || 0,
                  items: document.querySelectorAll('.item').length,
                  has_order_button: !!document.querySelector('#btn_orderconfirm'),
                  has_period: !!document.querySelector('#PeriodId')
                })''')
                item['url'] = f.url
                samples.append(item)
                if str(item.get('gid')) == str(gid) and (item.get('items') or item.get('has_order_button')):
                    return f, samples
            except Exception:
                pass
        page.wait_for_timeout(500)
    return None, samples

def fetch_json(fr, path):
    return fr.evaluate('''async path => {
      const sid = (typeof SESSIONID !== 'undefined') ? SESSIONID : '';
      const r = await fetch(sid + path, {headers:{'X-Requested-With':'XMLHttpRequest'}});
      return {status:r.status, text:await r.text()};
    }''', path)


def parse_fetch(out):
    try:
        return {'status': out.get('status'), 'json': json.loads(out.get('text') or '')}
    except Exception:
        return {'status': out.get('status'), 'text': (out.get('text') or '')[:500]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--execute', action='store_true', help='真实提交一笔最低额注单；缺省只读 dry-run')
    ap.add_argument('--amount', type=float, default=2.0)
    args = ap.parse_args()
    if args.amount <= 0 or args.amount > 2:
        raise SystemExit('D2 只允许 0 < amount <= 2')
    if OUT.exists():
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    res = {
        'phase': 'real_member_2001_dobet',
        'execute': bool(args.execute),
        'amount': args.amount,
        'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'passed': False,
        'steps': [],
    }
    taps = []
    browser = ctx = page = None
    logged = False
    submitted = False
    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
            logged = '/App/Index' in page.url
            step(res, 'login_member_pc', logged, url=page.url)
            if not logged:
                raise RuntimeError('member login failed')
            page.on('response', lambda r: capture_post(r, taps))

            fr, frame_samples = wait_betting_frame(page, 2001, timeout_ms=25000)
            store.save_json('frame-selection-samples', frame_samples)
            step(res, 'game_frame_2001', bool(fr), url=fr.url if fr else None, samples=frame_samples)
            if not fr:
                raise RuntimeError('2001 game frame missing')
            store.save_page('bet-initial-frame', fr.content())
            store.shot(page, 'bet-initial')

            opened = False
            status_samples = []
            for _ in range(24):
                try:
                    sample = fr.evaluate('''() => ({
                      status: !!(window.G && G.instance && G.instance.bet && G.instance.bet.status),
                      bettype: G.instance && G.instance.bet && G.instance.bet.bettype,
                      period: document.querySelector('#PeriodId') && document.querySelector('#PeriodId').textContent,
                      close_time: document.querySelector('#CloseTime') && document.querySelector('#CloseTime').textContent,
                      item_count: document.querySelectorAll('.item').length
                    })''')
                except Exception as e:
                    sample = {'error': repr(e)}
                status_samples.append(sample)
                if sample.get('status'):
                    opened = True
                    break
                page.wait_for_timeout(2000)
            store.save_json('open-period-wait-samples', status_samples[-8:])
            step(res, 'wait_open_period', opened, sample=status_samples[-1] if status_samples else None)
            if not opened:
                raise RuntimeError('period did not open in wait window')

            before_raw = fetch_json(fr, '/Member/MemberInfo')
            before = parse_fetch(before_raw)
            store.save_json('memberinfo-before', before)
            balance_before = ((before.get('json') or {}).get('Data') or {}).get('Balance')
            step(res, 'memberinfo_before', balance_before is not None, balance=balance_before)

            item = fr.evaluate('''() => {
              const bad = /status-stop|stop|disabled/;
              const els = [...document.querySelectorAll('.item')].filter(el => {
                const cls = el.className || '';
                const inp = el.querySelector('input');
                return el.id && !bad.test(cls) && (!inp || !inp.disabled);
              });
              const el = els[0];
              if (!el) return null;
              return {
                id: el.id,
                text: (el.innerText || '').trim().replace(/\s+/g, '|'),
                odds: (el.querySelector('.status1') || {}).innerText || '',
                cls: el.className || ''
              };
            }''')
            step(res, 'selectable_item_found', bool(item and item.get('id')), item=item)
            if not item:
                raise RuntimeError('no selectable item')

            if not args.execute:
                res['dry_run_note'] = '未传 --execute，未提交真实注单。'
                res['passed'] = all(x['passed'] for x in res['steps'])
                return

            fr.locator('[id="%s"]' % item['id']).first.click(force=True)
            page.wait_for_timeout(350)
            selected = fr.evaluate('id => !!(document.getElementById(id) || {}).className && document.getElementById(id).className.includes("selected")', item['id'])
            step(res, 'item_selected', selected, betno=item['id'])
            amount_text = ('%g' % args.amount)
            fr.fill('#betmoney', amount_text)
            page.wait_for_timeout(250)
            store.shot(page, 'before-orderconfirm')
            fr.locator('#btn_orderconfirm').click(force=True)
            page.wait_for_timeout(1000)
            order_count = fr.locator('#order').count()
            order_text = fr.locator('#order').inner_text() if order_count else ''
            order_ok = order_count > 0 and '注数' in order_text and '总金额' in order_text
            step(res, 'order_dialog_opened', order_ok, text=order_text[:500])
            store.save_page('order-dialog-frame', fr.content())
            store.shot(page, 'order-dialog')
            if not order_ok:
                raise RuntimeError('order dialog did not open; no submit attempted')

            response = None
            response_json = None
            response_text = ''
            try:
                with page.expect_response(lambda r: '/Bet/DoBet' in r.url, timeout=15000) as ri:
                    fr.locator('#order #btn_submit').click(force=True)
                response = ri.value
                response_text = response.body().decode('utf-8', errors='replace')
                try:
                    response_json = json.loads(response_text)
                except Exception:
                    response_json = None
                submitted = True
            except PlaywrightTimeoutError:
                step(res, 'dobet_response_seen', False, note='click did not produce /Bet/DoBet response')
            except Exception as e:
                step(res, 'dobet_response_seen', False, error=repr(e))

            dobet_record = {
                'url': response.url if response else None,
                'status': response.status if response else None,
                'request_post_data': response.request.post_data if response else None,
                'response_text': response_text,
                'response_json': response_json,
            }
            store.save_json('dobet-request-response', dobet_record)
            step(res, 'dobet_response_seen', response is not None, status=response.status if response else None)
            step(res, 'dobet_business_success', bool(response_json and response_json.get('Status') == 1), response=response_json)
            page.wait_for_timeout(1800)
            store.shot(page, 'after-dobet-submit')

            after = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
            store.save_json('memberinfo-after', after)
            balance_after = ((after.get('json') or {}).get('Data') or {}).get('Balance')
            step(res, 'memberinfo_after', balance_after is not None, balance=balance_after)
            if balance_before is not None and balance_after is not None:
                expect_delta = round(float(balance_before) - float(balance_after), 2)
                step(res, 'balance_delta_matches_amount', abs(expect_delta - args.amount) < 0.001,
                     before=balance_before, after=balance_after, delta=expect_delta, amount=args.amount)

            details = parse_fetch(fetch_json(fr, '/App/GetBetDetails?gameid=2001&pageindex=1&pagesize=10&fail=0'))
            store.save_json('betdetails-after', details)
            detail_text = json.dumps(details, ensure_ascii=False)
            bet_ids = []
            if response_json and isinstance((response_json.get('Data') or {}).get('BetItems'), list):
                bet_ids = [x.get('BetId') for x in response_json['Data']['BetItems'] if x.get('Status') == 1]
            step(res, 'betdetail_contains_new_bet', bool(bet_ids and any(str(x) in detail_text for x in bet_ids)),
                 bet_ids=bet_ids)

            feedback = ''
            try:
                if fr.locator('#bd_betitemlist').count():
                    feedback = fr.locator('#bd_betitemlist').inner_text()
            except Exception:
                pass
            store.save_json('bet-feedback-text', {'text': feedback})
            step(res, 'bet_feedback_visible', '成功' in feedback or '注单' in feedback or bool(bet_ids), excerpt=feedback[:400])

            store.save_page('final-frame', fr.content())
            store.shot(page, 'final')
            res['taps'] = taps
            res['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
            res['passed'] = all(x['passed'] for x in res['steps'])
    except Exception as e:
        res['exception'] = repr(e)
        print('EXCEPTION ' + repr(e), flush=True)
    finally:
        try:
            if logged and page is not None:
                rec.logout(page, store)
        except Exception:
            pass
        try:
            if ctx: ctx.close()
            if browser: browser.close()
        except Exception:
            pass
        res['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        store.save_json('result', res)
        (OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
        print('RESULT ' + json.dumps({'passed': res.get('passed'), 'execute': res.get('execute'), 'exception': res.get('exception'), 'steps': [(x['name'], x['passed']) for x in res['steps']]}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
