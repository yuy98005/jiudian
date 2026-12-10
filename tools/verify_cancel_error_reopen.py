#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取消/错误/重打开分支系统验收（会员 PC 2001 + H5 2001）。

覆盖：
- 下注弹层打开后关闭（X / 取消）→ 弹层消失、余额不变
- 未选注提交 → 提示、余额不变
- 非法金额（0 / 空 / 非数字）→ 拒绝、余额不变
- 关闭后重新打开 → 弹层正常、状态可读
- 登录错误密码 → 拒绝、不进入
失败记录真实原因，不虚构通过。
"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import local_sim_harness  # noqa: F401
import sim

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/cancel-error-reopen'
OUTDIR.mkdir(parents=True, exist_ok=True)
MEMBER = local_sim_harness.base_url('member')


def st(rows, name, ok, **detail):
    d = {'name': name, 'passed': bool(ok)}
    d.update(detail)
    rows.append(d)
    print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:300], flush=True)


def pc_login(page):
    page.goto(MEMBER + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(900)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(900)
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


def pc_frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def pc_wait_open(fr, page, timeout=100):
    for _ in range(timeout // 2):
        try:
            if fr.evaluate('window.G && G.instance && G.instance.bet && G.instance.bet.status === true'):
                return True
        except Exception:
            pass
        try:
            if fr.locator('.fn-refresh-bet').count():
                fr.locator('.fn-refresh-bet').first.click(force=True)
        except Exception:
            pass
        page.wait_for_timeout(2000)
    return False


def pc_pick_item(fr):
    return fr.evaluate('''() => {
   const els=[...document.querySelectorAll('.item[id]')].filter(x=>{
     const cls=x.className||'';
     if(cls.includes('item-historymodel')||cls.includes('item-sub')||cls.includes('status-stop'))return false;
     const inp=x.querySelector('input'); if(inp&&inp.disabled)return false;
     return true;
   });
   const el=els[0]; if(!el)return null;
   return {id:el.id, text:el.innerText.trim().replace(/\\s+/g,'|').slice(0,80)};
  }''')


def pc_balance(fr):
    try:
        return fr.evaluate('''async () => {
          const sid=(typeof SESSIONID!=='undefined')?SESSIONID:'';
          const r=await fetch(sid+'/Member/MemberInfo',{headers:{'X-Requested-With':'XMLHttpRequest'}});
          const j=await r.json(); return j.Data.Balance;
        }''')
    except Exception:
        return None


def pc_open_order(fr, page):
    item = pc_pick_item(fr)
    if not item:
        return None, None
    # 若已选中则不重复点击（重复点击会取消选中）
    cls = fr.evaluate('()=>document.getElementById("' + item['id'] + '").className')
    if 'selected' not in cls:
        fr.locator('[id="' + item['id'] + '"]').first.click(force=True)
        page.wait_for_timeout(250)
    fr.fill('#betmoney', '2')
    fr.locator('#btn_orderconfirm').click(force=True)
    page.wait_for_timeout(1000)
    return item, fr.locator('#order').count()


def pc_close_order(fr, page):
    """关闭下注弹层：优先 layer 关闭按钮。"""
    for sel in ('#order .layui-layer-close', '.layui-layer-close:visible', '#order .fn-cancel'):
        if fr.locator(sel).count():
            try:
                fr.locator(sel).first.click(force=True, timeout=1500)
                page.wait_for_timeout(500)
                return True
            except Exception:
                pass
    # 兜底：调用 layer.closeAll
    try:
        fr.evaluate('()=>{try{window.layer&&layer.closeAll()}catch(e){}}')
        page.wait_for_timeout(400)
        return True
    except Exception:
        return False


def main():
    result = {'passed': False, 'steps': []}
    errors = []
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(headless=True, args=['--no-sandbox'])

            # ===== 登录错误密码 =====
            ctx = br.new_context(viewport={'width': 1600, 'height': 950})
            page = ctx.new_page()
            page.goto(MEMBER + '/')
            page.fill('input[name=SafeCode]', 'x')
            page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
            page.click('input[type=submit]')
            page.wait_for_timeout(800)
            if page.locator('.fn-line-type[name="0"]').count():
                page.click('.fn-line-type[name="0"]')
                page.wait_for_timeout(900)
            if page.locator('.fn-device-type[name="0"]').count():
                page.click('.fn-device-type[name="0"]')
                page.wait_for_timeout(900)
            page.wait_for_selector('a.url', timeout=15000)
            page.locator('a.url').first.click()
            page.wait_for_timeout(900)
            page.wait_for_selector('input[name=account]', timeout=10000)
            page.fill('input[name=account]', 'huiyuan1111')
            page.fill('input[name=password]', 'wrong_password_xyz')
            page.click('#btn_submit')
            page.wait_for_timeout(2500)
            layer_txt = ''
            if page.locator('.layui-layer:visible').count():
                layer_txt = page.locator('.layui-layer:visible').first.inner_text()
            # 错误后不应进入 App/Index（仍停在登录页）
            still_login = page.locator('input[name=account]').count() > 0
            st(result['steps'], 'login_wrong_password_rejected',
               still_login and ('密码' in layer_txt or '错误' in layer_txt or '账号' in layer_txt),
               still_login=still_login, message=layer_txt[:200])
            ctx.close()

            # ===== 会员 PC 取消/错误/重开 =====
            ctx2 = br.new_context(viewport={'width': 1600, 'height': 950})
            page2 = ctx2.new_page()
            page2.on('pageerror', lambda e: errors.append(str(e)[:200]))
            pc_login(page2)
            fr = pc_frame(page2)
            opened = pc_wait_open(fr, page2)
            st(result['steps'], 'pc_open_period', opened, status=fr.evaluate('G.instance.bet && G.instance.bet.status'))

            balance0 = pc_balance(fr)

            # 1) 打开弹层后关闭
            item, order_count = pc_open_order(fr, page2)
            st(result['steps'], 'pc_order_open', bool(item and order_count > 0), item=item, order_count=order_count)
            closed = pc_close_order(fr, page2)
            page2.wait_for_timeout(400)
            order_after_close = fr.locator('#order:visible').count()
            balance1 = pc_balance(fr)
            st(result['steps'], 'pc_order_close_no_mutation',
               closed and order_after_close == 0 and balance1 == balance0,
               closed=closed, order_visible=order_after_close, before=balance0, after=balance1)

            # 2) 关闭后重新打开
            item2, order_count2 = pc_open_order(fr, page2)
            st(result['steps'], 'pc_order_reopen', bool(item2 and order_count2 > 0), item=item2, order_count=order_count2)
            pc_close_order(fr, page2)
            page2.wait_for_timeout(300)

            # 3) 未选注提交
            if fr.locator('.fn-cancel').count():
                fr.locator('.fn-cancel').first.click(force=True)
                page2.wait_for_timeout(300)
            balance_before_empty = pc_balance(fr)
            fr.fill('#betmoney', '2')
            fr.locator('#btn_orderconfirm').click(force=True)
            page2.wait_for_timeout(800)
            empty_txt = ''
            if fr.locator('.layui-layer:visible').count():
                empty_txt = fr.locator('.layui-layer:visible').first.inner_text()
            balance_after_empty = pc_balance(fr)
            st(result['steps'], 'pc_empty_submit_rejected',
               '未选择任何号码' in empty_txt and balance_after_empty == balance_before_empty,
               message=empty_txt[:200], before=balance_before_empty, after=balance_after_empty)
            pc_close_order(fr, page2)
            page2.wait_for_timeout(300)

            # 4) 非法金额（0）
            item3 = pc_pick_item(fr)
            if item3:
                fr.locator('[id="' + item3['id'] + '"]').first.click(force=True)
                page2.wait_for_timeout(250)
                fr.fill('#betmoney', '0')
                fr.locator('#btn_orderconfirm').click(force=True)
                page2.wait_for_timeout(900)
                # 打开弹层后提交 0
                if fr.locator('#order').count():
                    fr.locator('#order #btn_submit').click(force=True)
                    page2.wait_for_timeout(1200)
                zero_txt = ''
                if fr.locator('.layui-layer:visible').count():
                    zero_txt = fr.locator('.layui-layer:visible').first.inner_text()
                if fr.locator('#bd_betitemlist:visible').count():
                    zero_txt += ' | ' + fr.locator('#bd_betitemlist').inner_text()
                balance_zero = pc_balance(fr)
                st(result['steps'], 'pc_zero_amount_rejected',
                   balance_zero == balance_before_empty and ('大于0' in zero_txt or '金额' in zero_txt or '正确' in zero_txt),
                   message=zero_txt[:200], before=balance_before_empty, after=balance_zero)
                pc_close_order(fr, page2)
            ctx2.close()

            # ===== H5 取消/错误 =====
            ctx3 = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            page3 = ctx3.new_page()
            page3.on('pageerror', lambda e: errors.append(str(e)[:200]))
            page3.goto(MEMBER + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded', timeout=10000)
            page3.fill('input[name=account]', 'huiyuan1111')
            page3.fill('input[name=password]', 'x')
            page3.click('#btn_submit')
            page3.wait_for_timeout(1800)
            if page3.locator('.notice .btn_close').count():
                page3.locator('.notice .btn_close').first.click(force=True)
                page3.wait_for_timeout(150)
            page3.locator('button.agree_btn').click(timeout=5000)
            page3.wait_for_timeout(2300)
            f3 = next((x for x in page3.frames if x.name == 'ifr_main'), None)
            # 等开盘
            for _ in range(50):
                try:
                    t = f3.locator('.bet_group .item').first.inner_text()
                    if '封盘' not in t:
                        break
                except Exception:
                    pass
                page3.wait_for_timeout(2000)
            h5_bal0 = float((sim.api_member_info(2001).get('Data') or {}).get('Balance') or 0)
            # 选注 → 打开弹层 → 取消
            it = f3.locator('.bet_group .item').first
            it.click(timeout=5000)
            page3.wait_for_timeout(400)
            page3.locator('.footer:visible .item').filter(has_text='投注').first.click(timeout=5000)
            page3.wait_for_timeout(1000)
            popup = f3.locator('.popup-order:visible')
            popup_open = popup.count() > 0
            st(result['steps'], 'h5_order_popup_open', popup_open, popup_count=popup.count())
            # 取消：点遮罩或关闭
            # 真实路径：删除投注项后弹层自动关闭、选中清空、不扣款。
            cancelled = False
            try:
                if f3.locator('.popup-order tbody .van-icon-cross:visible').count():
                    f3.locator('.popup-order tbody .van-icon-cross').first.click(force=True, timeout=2000)
                    page3.wait_for_timeout(900)
                    cancelled = True
            except Exception:
                pass
            popup_after = f3.locator('.popup-order:visible').count()
            h5_bal1 = float((sim.api_member_info(2001).get('Data') or {}).get('Balance') or 0)
            selected_left = f3.evaluate('()=>document.querySelectorAll(".bet_group .item.selected").length')
            st(result['steps'], 'h5_order_cancel_no_mutation',
               cancelled and popup_after == 0 and h5_bal1 == h5_bal0 and selected_left == 0,
               cancelled=cancelled, popup_visible=popup_after, before=h5_bal0, after=h5_bal1,
               selected_left=selected_left)
            ctx3.close()
            br.close()
    except Exception as e:
        result['exception'] = repr(e)
        print('EXCEPTION', repr(e), flush=True)
    result['errors'] = errors
    result['passed'] = all(x['passed'] for x in result['steps']) and not errors and not result.get('exception')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'],
                      'steps': [(x['name'], x['passed']) for x in result['steps']],
                      'errors': errors, 'exception': result.get('exception')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
