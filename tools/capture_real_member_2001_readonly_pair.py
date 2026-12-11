#!/usr/bin/env python3
"""真实站会员 PC 2001 只读对照基线：当前开/闭盘态 + 历史日期→期号→明细→返回。

纪律：单会话低频；不点下注/提交/保存/删除；凭据只走 real_evidence_capture，不写产物。
"""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

import sys
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec  # noqa: E402

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/real-member-2001-readonly-20261211'
HISTORY_DATE = '2026-12-09'
PREFERRED_PERIOD = '20261209069'
PREFERRED_BET_ID = '3277703'


def step(res, name, passed=True, **detail):
    row = {'name': name, 'passed': bool(passed)}
    row.update(detail)
    res['steps'].append(row)
    print(('PASS' if passed else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:420], flush=True)


def close_layers(page, rounds=4):
    for _ in range(rounds):
        try:
            if not page.locator('.layui-layer:visible').count():
                return
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True, timeout=1200)
        except Exception:
            return
        page.wait_for_timeout(350)


def wait_betting_frame(page, gid=2001, timeout=16):
    end = time.time() + timeout
    samples = []
    while time.time() < end:
        samples = []
        for fr in page.frames:
            try:
                item = fr.evaluate('''() => ({
                  gid:(window.Global&&Global.GameId)||0,
                  items:document.querySelectorAll('.item').length,
                  has_order_button:!!document.querySelector('#btn_orderconfirm'),
                  has_period:!!document.querySelector('#PeriodId')
                })''')
                item['url'] = fr.url
                samples.append(item)
                if str(item.get('gid')) == str(gid) and (item.get('items') or item.get('has_order_button')):
                    return fr, samples
            except Exception:
                pass
        page.wait_for_timeout(450)
    return None, samples


def wait_module_frame(page, module_id, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        for fr in page.frames:
            try:
                if fr.evaluate('mid=>!!document.getElementById(mid)', module_id):
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(350)
    return None


def click_hash_link(fr, fragments):
    return fr.evaluate('''fragments => {
      const arr=Array.isArray(fragments)?fragments:[fragments];
      const a=[...document.querySelectorAll('a')].find(x=>{
        const h=x.href||''; return arr.every(f=>h.includes(f));
      });
      if(a){a.click(); return a.href}
      return null;
    }''', fragments)


def rows(fr, selector):
    try:
        return fr.locator(selector).all_inner_texts()
    except Exception:
        return []


def bet_probe(fr):
    return fr.evaluate('''() => {
      const items=[...document.querySelectorAll('.item[id]')];
      const isOpen=(e)=>{
        const cls=e.className||''; const txt=e.innerText||''; const inp=e.querySelector('input');
        return !cls.includes('status-stop') && !cls.includes('close') && !txt.includes('封盘') && !(inp&&inp.disabled);
      };
      const target=document.getElementById('200201');
      const pack=(e)=>e?{id:e.id,cls:e.className,text:(e.innerText||'').trim().replace(/\s+/g,'|'),inputDisabled:!!(e.querySelector('input')||{}).disabled}:null;
      let gstatus=null;
      try{gstatus=window.G&&G.instance&&G.instance.bet&&G.instance.bet.status}catch(e){}
      return {
        gstatus, items:items.length, openItems:items.filter(isOpen).length,
        target:pack(target), hash:location.hash,
        periodText:(document.querySelector('.period-info')||document.body).innerText.trim().replace(/\s+/g,' ').slice(0,220),
        betmoneyDisabled:!!(document.querySelector('#betmoney')||{}).disabled
      };
    }''')


def click_shell_history(page):
    return page.evaluate('''() => {
      const a=[...document.querySelectorAll('#nav a')].find(x=>((x.innerText||'').includes('账户历史') || (x.href||'').includes('history')));
      if(a){a.click(); return a.href||a.innerText}
      return null;
    }''')


def main():
    store = rec.EvidenceStore(OUT)
    res = {
        'phase': 'real_member_pc_2001_readonly_pair', 'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'readonly': True, 'steps': [], 'passed': False,
    }
    browser = ctx = page = None
    logged = False
    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
            logged = '/App/Index' in page.url
            step(res, 'login_member_pc_readonly', logged, url=page.url)
            if not logged:
                raise RuntimeError('member login failed')
            page.wait_for_timeout(1800)
            close_layers(page)

            fr, samples = wait_betting_frame(page, 2001)
            step(res, 'game_frame_2001', bool(fr), samples=samples[-4:])
            if not fr:
                raise RuntimeError('2001 game frame missing')
            probe = bet_probe(fr)
            store.save_json('current-2001-probe', probe)
            store.save_page('current-2001-frame', fr.content())
            store.shot(page, '01-current-2001-state')
            step(res, 'current_2001_state_probe', probe.get('items') == 54, probe=probe, screenshot='shots/01-current-2001-state.png')
            page.wait_for_timeout(1100)

            clicked = click_shell_history(page)
            fr = wait_module_frame(page, 'history')
            step(res, 'open_history_home', bool(fr), clicked=clicked)
            if not fr:
                raise RuntimeError('history module missing')
            page.wait_for_timeout(800)
            try:
                fr.evaluate('''() => {const el=document.querySelector('#game_list span.item[id="2001"]'); if(el) el.click();}''')
            except Exception:
                pass
            page.wait_for_timeout(1100)
            home_rows = rows(fr, '#wrap_data table tbody tr')
            store.save_page('history-home-2001-frame', fr.content())
            store.shot(page, '02-history-home-2001')
            step(res, 'history_home_2001_rows_visible', any(HISTORY_DATE in x for x in home_rows), rows=home_rows[:18], screenshot='shots/02-history-home-2001.png')

            href = click_hash_link(fr, ['history.date?date=' + HISTORY_DATE])
            fr = wait_module_frame(page, 'history_date')
            page.wait_for_timeout(900)
            date_rows = rows(fr, '#tbody tr') if fr else []
            store.save_page('history-date-frame', fr.content() if fr else '')
            store.shot(page, '03-history-date')
            step(res, 'history_date_summary_visible', bool(fr) and any('英国赛车' in x for x in date_rows), clicked_href=href, rows=date_rows[:10], screenshot='shots/03-history-date.png')

            href = click_hash_link(fr, ['history.period', 'gameid=2001']) if fr else None
            fr = wait_module_frame(page, 'history_period')
            page.wait_for_timeout(900)
            period_rows = rows(fr, '#tbody tr') if fr else []
            store.save_page('history-period-frame', fr.content() if fr else '')
            store.shot(page, '04-history-period')
            period_rows_have_period = any(any(part.strip().isdigit() and len(part.strip()) >= 10 for part in x.split('\t')) for x in period_rows)
            step(res, 'history_period_summary_visible', bool(fr) and period_rows_have_period, clicked_href=href, rows=period_rows[:10], preferred_period_observed=any(PREFERRED_PERIOD in x for x in period_rows), screenshot='shots/04-history-period.png')

            href = click_hash_link(fr, ['history.detail', 'period=' + PREFERRED_PERIOD]) if fr else None
            if not href and fr:
                href = click_hash_link(fr, ['history.detail'])
            fr = wait_module_frame(page, 'history_detail')
            page.wait_for_timeout(1000)
            detail_rows = rows(fr, '#dataListTbody tr') if fr else []
            period_cells = []
            for row in detail_rows:
                parts = row.split('\t')
                if len(parts) > 2 and parts[0].strip().isdigit():
                    period_cells.append(parts[2].strip())
            store.save_page('history-detail-frame', fr.content() if fr else '')
            store.shot(page, '05-history-detail')
            detail_rows_have_bet = any((x.split('\t') or [''])[0].strip().isdigit() for x in detail_rows)
            step(res, 'history_detail_rows_visible', bool(fr) and detail_rows_have_bet,
                 clicked_href=href, rows=detail_rows[:12], period_cells=period_cells,
                 preferred_bet_id=PREFERRED_BET_ID, preferred_bet_observed=any(PREFERRED_BET_ID in x for x in detail_rows),
                 screenshot='shots/05-history-detail.png')

            def back_to(expected, shot_name):
                if not fr:
                    return None
                try:
                    btn = fr.locator('input[value="返回"]:visible')
                    if not btn.count():
                        btn = fr.locator('input[value="返回"]')
                    btn.first.click(timeout=4000)
                except Exception:
                    return None
                fr2 = wait_module_frame(page, expected)
                page.wait_for_timeout(800)
                store.shot(page, shot_name)
                return fr2

            fr2 = back_to('history_period', '06-back-to-period')
            step(res, 'history_detail_back_returns_period', bool(fr2), frame_url=fr2.url if fr2 else None)
            fr = fr2 or fr
            fr2 = back_to('history_date', '07-back-to-date')
            step(res, 'history_period_back_returns_date', bool(fr2), frame_url=fr2.url if fr2 else None)
            fr = fr2 or fr
            fr2 = back_to('history', '08-back-to-history-home')
            step(res, 'history_date_back_returns_home', bool(fr2), frame_url=fr2.url if fr2 else None)
    except Exception as exc:
        res['exception'] = repr(exc)
        print('EXCEPTION', repr(exc), flush=True)
    finally:
        try:
            if logged and page is not None:
                rec.logout(page, store)
                res['logout'] = True
        except Exception:
            pass
        try:
            if ctx:
                ctx.close()
            if browser:
                browser.close()
        except Exception:
            pass

    res['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    res['passed'] = bool(res['steps']) and all(x['passed'] for x in res['steps']) and not res.get('exception')
    store.save_json('result', res)
    (OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print('RESULT ' + json.dumps({'passed': res['passed'], 'exception': res.get('exception'), 'steps': [(x['name'], x['passed']) for x in res['steps']]}, ensure_ascii=False), flush=True)
    return 0 if res['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
