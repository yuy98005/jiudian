#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员 PC 指定游戏下注验收（参数化版）。

用法: python3 tools/verify_member_dobet_game.py <game_id>

真实执行：登录 → 切到指定游戏 → 等开盘 → 选注 → 填金额 → 确认 →
提交 → 核对余额/注单 → 空提交拒绝。失败记录真实原因，不虚构通过。
"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401

ROOT = Path('/opt/workspaces/other-project')
GAME_ID = int(sys.argv[1]) if len(sys.argv) > 1 else 2001
OUT = ROOT / ('capture-evidence/local-verification/member-dobet-game-%d.json' % GAME_ID)
BASE = local_sim_harness.base_url('member')
STATE = local_sim_harness.STATE_PATH
BETS = local_sim_harness.BETS_PATH
state0 = STATE.read_bytes() if STATE.exists() else None
bets0 = BETS.read_bytes() if BETS.exists() else b'[]'


def api(fr, path):
    return fr.evaluate('''async path => {
  const sid=(typeof SESSIONID!=='undefined')?SESSIONID:'';
  const r=await fetch(sid+path,{headers:{'X-Requested-With':'XMLHttpRequest'}});
  const text=await r.text();
  try{return JSON.parse(text)}catch(_){return {http_status:r.status,text:text.slice(0,300)}}
 }''', path)


def login(page):
    page.goto(BASE + '/')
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
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2400)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2600)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def switch_game(page, gid):
    """从游戏列表点击切到指定游戏，等 iframe 加载对应 GameId。"""
    sel = '#lottery_list a.item[id="%d"]' % gid
    # 隐藏游戏（如 2301）在“更多游戏”溢出菜单，需先展开。
    if page.locator(sel).count():
        try:
            page.locator(sel).first.click(force=True, timeout=2000)
        except Exception:
            if page.locator('#lottery_list .link-more').count():
                page.locator('#lottery_list .link-more').first.hover()
                page.wait_for_timeout(400)
            page.locator(sel).first.click(force=True)
        page.wait_for_timeout(1800)
    # 等待 ifr_main 加载目标游戏
    deadline = time.time() + 10
    while time.time() < deadline:
        fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
        if fr and ('GameId=%d' % gid) in fr.url:
            return fr
        page.wait_for_timeout(300)
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def close_layers(fr):
    for _ in range(3):
        if not fr.locator('.layui-layer:visible').count():
            break
        fr.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        fr.page.wait_for_timeout(250)


res = {'game_id': GAME_ID, 'steps': [], 'restored_state_after_evidence': True}
try:
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = b.new_context(viewport={'width': 1600, 'height': 950}).new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        login(page)
        fr = switch_game(page, GAME_ID)
        res['errors'] = errors

        def step(name, ok, extra=None):
            res['steps'].append({'name': name, 'passed': bool(ok), 'detail': extra})

        step('open_game_iframe', bool(fr and ('GameId=%d' % GAME_ID) in fr.url),
             {'url': fr.url if fr else None})

        if not fr:
            raise RuntimeError('no game frame after switch to %d' % GAME_ID)

        # 等待开盘
        opened = False
        for _ in range(30):
            try:
                if fr.evaluate('window.G && G.instance && G.instance.bet && G.instance.bet.status === true'):
                    opened = True
                    break
            except Exception:
                pass
            try:
                if fr.locator('.fn-refresh-bet').count():
                    fr.locator('.fn-refresh-bet').first.click(force=True)
            except Exception:
                pass
            page.wait_for_timeout(2000)
        step('wait_open_period', opened,
             {'status': fr.evaluate('G.instance.bet && G.instance.bet.status') if fr else None})

        balance_before = api(fr, '/Member/MemberInfo')['Data']['Balance']
        # 选一个可用投注格（通用 .item 结构）
        item = fr.evaluate('''() => {
   const els=[...document.querySelectorAll('.item[id]')].filter(x=>{
     const cls=x.className||'';
     if(cls.includes('item-historymodel')||cls.includes('item-sub'))return false;
     if(cls.includes('status-stop'))return false;
     const inp=x.querySelector('input');
     if(inp&&inp.disabled)return false;
     return true;
   });
   const el=els[0];
   if(!el) return null;
   return {id:el.id,text:el.innerText.trim().replace(/\\s+/g,'|').slice(0,120),cls:el.className};
  }''')
        step('find_open_bet_item', bool(item and item.get('id')), item)

        if item:
            fr.locator('[id="' + item['id'] + '"]').first.click(force=True)
            page.wait_for_timeout(250)
            selected = fr.evaluate('document.getElementById("' + item['id'] + '").className.includes("selected")')
            step('select_bet_item', selected, {'id': item['id']})

            fr.fill('#betmoney', '2')
            fr.locator('#btn_orderconfirm').click(force=True)
            page.wait_for_timeout(1000)
            order_count = fr.locator('#order').count()
            order_text = fr.locator('#order').inner_text() if order_count else ''
            step('open_order_dialog', order_count > 0 and ('注数' in order_text and '总金额' in order_text),
                 {'order_count': order_count, 'text': order_text[:300]})

            if order_count:
                fr.locator('#order #btn_submit').click(force=True)
                page.wait_for_timeout(1800)
                result_text = ''
                if fr.locator('#bd_betitemlist:visible').count():
                    result_text = fr.locator('#bd_betitemlist').inner_text()
                elif fr.locator('#bd_betitemlist').count():
                    result_text = fr.locator('#bd_betitemlist').inner_text()
                balance_after = api(fr, '/Member/MemberInfo')['Data']['Balance']
                step('submit_order_success_feedback', '成功' in result_text or '注单' in result_text,
                     {'result_text': result_text[:500]})
                step('balance_decreased', abs((balance_before - 2) - balance_after) < 0.001,
                     {'before': balance_before, 'after': balance_after})
                # 用注单 API 核对，避免中文名/数字 betno 显示差异误判。
                detail = api(fr, '/App/GetBetDetails?pageindex=1&pagesize=10&gameid=%d&fail=0' % GAME_ID)
                drows = (detail.get('Data') or {}).get('BetDetails') or []
                hit = next((x for x in drows if float(x.get('BetMoney') or 0) == 2.0), None)
                step('latest_bet_visible', bool(hit),
                     {'betid': (hit or {}).get('BetId'), 'betno': (hit or {}).get('BetNo'),
                      'period': (hit or {}).get('PeriodNo'), 'raw_count': len(drows)})

            # 空提交拒绝
            close_layers(fr)
            before_invalid = api(fr, '/Member/MemberInfo')['Data']['Balance']
            if fr.locator('.fn-cancel').count():
                fr.locator('.fn-cancel').first.click(force=True)
                page.wait_for_timeout(200)
            fr.fill('#betmoney', '2')
            fr.locator('#btn_orderconfirm').click(force=True)
            page.wait_for_timeout(800)
            txt = ''
            if fr.locator('.layui-layer:visible').count():
                txt = fr.locator('.layui-layer:visible').first.inner_text()
            after_invalid = api(fr, '/Member/MemberInfo')['Data']['Balance']
            step('empty_submit_rejected_no_mutation',
                 '未选择任何号码' in txt and after_invalid == before_invalid,
                 {'message': txt, 'before': before_invalid, 'after': after_invalid})

        required = {'open_game_iframe', 'wait_open_period', 'find_open_bet_item', 'select_bet_item',
                    'open_order_dialog', 'submit_order_success_feedback', 'balance_decreased',
                    'latest_bet_visible', 'empty_submit_rejected_no_mutation'}
        seen = {x['name'] for x in res['steps']}
        res['missing_steps'] = sorted(required - seen)
        res['passed'] = all(x['passed'] for x in res['steps']) and not errors and not res['missing_steps']
        b.close()
except Exception as e:
    res['exception'] = str(e)
    res['passed'] = False
finally:
    if state0 is not None:
        STATE.write_bytes(state0)
    if bets0 is not None:
        BETS.write_bytes(bets0)
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'game_id': GAME_ID, 'passed': res.get('passed'),
                      'steps': [(x['name'], x['passed']) for x in res.get('steps', [])],
                      'missing': res.get('missing_steps'), 'errors': res.get('errors'),
                      'exception': res.get('exception')}, ensure_ascii=False, indent=2))
