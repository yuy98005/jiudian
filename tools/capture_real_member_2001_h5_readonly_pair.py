#!/usr/bin/env python3
"""RIZ-1281：真实会员 H5 2001 非提交交互基线。

只读/非提交边界：
- 单会话低频登录；只点导航、Picker、选注、取消/放弃/删除/返回等客户端控件。
- 可填写金额用于确认层证据，但绝不点击投注“确定/提交”。
- 记录并断言没有 /Bet/DoBet 请求；结束走既有 logout 流程。
"""
import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import real_evidence_capture as rec  # noqa: E402
import h5_e5_visual_lib as nav  # noqa: E402
import verify_member_2001_h5_pair_qa as h5qa  # noqa: E402

DEFAULT_OUT = ROOT / 'capture-evidence/real-member-2001-h5-readonly-20261211'


def norm_path(url):
    return urlparse(url).path


def select_first_item_real(fr, page, rounds=130):
    """真实站开盘窗口等待版选注；封盘时只轮询 DOM，不额外请求/提交。"""
    item, text = h5qa.wait_open_first_item(fr, rounds=rounds)
    before = h5qa.inner_state(fr)['selected']
    item.click(timeout=5000)
    page.wait_for_timeout(650)
    after = h5qa.inner_state(fr)['selected']
    attempts = 1
    if before == 0 and after == 0:
        item, text = h5qa.wait_open_first_item(fr, rounds=5)
        item.click(timeout=4000)
        page.wait_for_timeout(650)
        after = h5qa.inner_state(fr)['selected']
        attempts += 1
    return {'text': text, 'before': before, 'after': after, 'attempts': attempts,
            'class': item.get_attribute('class')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    args = ap.parse_args()
    base = Path(args.out)
    out = base
    if out.exists() and any(out.iterdir()):
        out = base.with_name(base.name + '-' + time.strftime('%H%M%S'))
    store = rec.EvidenceStore(out)

    result = {
        'ticket': 'RIZ-1281',
        'phase': 'real_member_h5_2001_non_submit_interaction_baseline',
        'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'boundary': '真实站非提交基线；不点击最终投注确定，不触发 /Bet/DoBet。',
        'account': 'huiyuan1111',
        'steps': [], 'blocking_issues': [], 'api_events': [], 'passed': False,
    }
    pageerrors = []
    browser = ctx = page = None
    logged = False

    def shoot(name):
        fp, _final = store.unique_path('shots', nav.safe(name), '.png')
        try:
            page.screenshot(path=str(fp), full_page=False, timeout=10000)
            store.emit(kind='screenshot', name=name, file=str(fp.relative_to(store.outdir)))
            return str(fp.relative_to(store.outdir))
        except Exception as e:
            store.emit(kind='screenshot_error', name=name, error=repr(e)[:180])
            return None

    def add_step(name, ok, **detail):
        row = {'name': name, 'passed': bool(ok)}
        row.update(detail)
        result['steps'].append(row)
        store.emit(kind='pair_step', **row)
        print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:500], flush=True)

    def current_frame():
        return h5qa.game_frame(page)

    def state_pair(fr):
        return h5qa.combined_state(page, fr)

    def recover_bet():
        """失败后的安全恢复：清取消类弹层/取消注单，回玩法投注；不做提交。"""
        try:
            fr = current_frame()
            st = h5qa.inner_state(fr)
            # 优先在取消确认框里点“取消”，避免误清空还要重造状态；后续会显式清理。
            if st.get('dialog_visible'):
                try:
                    h5qa.click_dialog(fr, 'cancel')
                except Exception:
                    pass
            st = h5qa.inner_state(fr)
            if st.get('order_visible'):
                try:
                    fr.locator('.order:visible .btn_cancel').first.click(timeout=2500)
                    page.wait_for_timeout(450)
                except Exception:
                    pass
            st = h5qa.inner_state(fr)
            if st.get('popup_visible'):
                try:
                    fr.locator('.popup-order:visible .btn_cancel').first.click(timeout=2500)
                    page.wait_for_timeout(450)
                    if h5qa.inner_state(fr).get('dialog_visible'):
                        h5qa.click_dialog(fr, 'confirm')
                except Exception:
                    pass
            # 若仍有 selected，直接点已选项切换掉；这不是提交。
            try:
                st = h5qa.inner_state(fr)
                if st.get('selected'):
                    fr.locator('.bet_group .item.selected').first.click(timeout=2500)
                    page.wait_for_timeout(350)
            except Exception:
                pass
            fr = current_frame()
            return h5qa.ensure_bet_route(page, fr)
        except Exception:
            return None

    def capture_step(name, fn, recover=True):
        try:
            detail = fn() or {}
            ok = bool(detail.pop('passed', True))
        except Exception as e:
            ok = False
            detail = {'error': repr(e)[:260], 'traceback_tail': traceback.format_exc()[-700:], 'screenshot': shoot('error-' + name)}
        add_step(name, ok, **detail)
        page.wait_for_timeout(550)
        if not ok and recover:
            recover_bet()
        return ok

    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'h5')
            logged = '/H5/App/Index' in page.url
            store.emit(kind='login_state', logged_in=logged, url=page.url)
            if not logged:
                raise RuntimeError('real H5 login did not reach /H5/App/Index; aborting without retry')
            page.set_default_timeout(6000)
            page.on('pageerror', lambda e: pageerrors.append(str(e)[:300]))

            def on_request(req):
                path = norm_path(req.url)
                if '/Bet/DoBet' in path or any(x in path for x in ('/Bet/GetBetData', '/App/GetHistory', '/Member/GetBetDateSummary', '/Member/GetBetDateDetail')):
                    result['api_events'].append({'method': req.method, 'path': path, 'resource_type': req.resource_type})
            page.on('request', on_request)

            holder = {'fr': None, 'selection_available': True}

            def s01_initial():
                fr = current_frame()
                st = state_pair(fr)
                initial_game = st['inner'].get('game_id')
                switched = False
                if initial_game != 2001:
                    fr = nav.switch_game(page, 2001)
                    switched = True
                    st = state_pair(fr)
                holder['fr'] = fr
                return {'passed': st['outer'].get('layout') == 'Layout_1' and st['inner'].get('game_id') == 2001 and st['inner'].get('items') > 0,
                        'initial_game': initial_game, 'switched_to_2001': switched, 'state': st,
                        'screenshot': shoot('01-layout1-bet-ready')}
            capture_step('real_layout1_bet_ready', s01_initial, recover=False)

            def s02_scroll():
                fr = current_frame()
                before, after = h5qa.drag_scroll_down(page, fr)
                ost = h5qa.outer_state(page)
                footer_in_view = bool(ost['footers']) and all((r['rect']['bottom'] <= ost['viewport']['h'] + 2 and r['rect']['height'] > 0) for r in ost['footers'])
                shot = shoot('02-layout1-scrolled-bottombar')
                h5qa.restore_scroll_top(page, fr)
                return {'passed': True, 'scroll_changed': after.get('scrollTop', 0) != before.get('scrollTop', 0),
                        'footer_in_view': footer_in_view, 'before': before, 'after': after,
                        'footers': ost['footers'], 'screenshot': shot}
            capture_step('real_layout1_touch_scroll_bottom_bar', s02_scroll)

            def s03_game_cancel():
                fr = current_frame()
                fr.locator('.game_dropdown:visible').first.click(timeout=5000)
                page.wait_for_timeout(700)
                items = h5qa.picker_items(page)
                shot = shoot('03-layout1-game-picker-open')
                h5qa.click_picker_item(page, h5qa.GAME2002)
                h5qa.picker_cancel(page)
                cur = int(current_frame().evaluate('window.Global&&Global.GameId') or 0)
                return {'passed': True, 'columns': items, 'after_cancel_game': cur,
                        'picker_visible': h5qa.safe_count(page.locator('.van-picker:visible')), 'screenshot': shot}
            capture_step('real_layout1_game_picker_cancel', s03_game_cancel)

            def s04_game_confirm():
                fr = current_frame()
                fr.locator('.game_dropdown:visible').first.click(timeout=5000)
                page.wait_for_timeout(650)
                h5qa.click_picker_item(page, h5qa.GAME2002)
                h5qa.picker_confirm(page)
                fr, wait = h5qa.wait_game(page, 2002)
                return {'passed': wait['game_id'] == 2002, 'wait': wait, 'screenshot': shoot('04-layout1-game-picker-2002')}
            capture_step('real_layout1_game_picker_confirm_2002', s04_game_confirm)

            def s05_game_return():
                fr = current_frame()
                fr.locator('.game_dropdown:visible').first.click(timeout=5000)
                page.wait_for_timeout(650)
                h5qa.click_picker_item(page, h5qa.GAME2001)
                h5qa.picker_confirm(page)
                fr, wait = h5qa.wait_game(page, 2001)
                return {'passed': wait['game_id'] == 2001, 'wait': wait, 'screenshot': shoot('05-layout1-game-picker-back-2001')}
            capture_step('real_layout1_game_picker_return_2001', s05_game_return)

            def s06_playtype_cancel():
                fr = current_frame()
                fr.locator('.playtype_dropdown:visible').first.click(timeout=5000)
                page.wait_for_timeout(700)
                cols = h5qa.picker_items(page)
                shot = shoot('06-layout1-playtype-picker-open')
                h5qa.click_picker_item(page, '1 ~ 10')
                h5qa.picker_cancel(page)
                rows = h5qa.inner_state(current_frame())['items']
                return {'passed': True, 'columns': cols, 'rows_after_cancel': rows,
                        'picker_visible': h5qa.safe_count(page.locator('.van-picker:visible')), 'screenshot': shot}
            capture_step('real_layout1_playtype_picker_cancel', s06_playtype_cancel)

            def s07_playtype_confirm_return():
                fr = current_frame()
                fr.locator('.playtype_dropdown:visible').first.click(timeout=5000)
                page.wait_for_timeout(650)
                h5qa.click_picker_item(page, '1 ~ 10')
                h5qa.picker_confirm(page)
                page.wait_for_timeout(800)
                rows10 = h5qa.inner_state(current_frame())['items']
                shot10 = shoot('07-layout1-playtype-1to10')
                fr.locator('.playtype_dropdown:visible').first.click(timeout=5000)
                page.wait_for_timeout(650)
                h5qa.click_picker_item(page, '两面盘')
                h5qa.picker_confirm(page)
                page.wait_for_timeout(800)
                rowslm = h5qa.inner_state(current_frame())['items']
                return {'passed': rows10 > 0 and rowslm > 0, 'rows_1to10': rows10, 'rows_liangm': rowslm,
                        'screenshot': shot10, 'return_screenshot': shoot('08-layout1-playtype-liangm')}
            capture_step('real_layout1_playtype_picker_confirm_return', s07_playtype_confirm_return)

            def s08_select_open_popup():
                fr = current_frame()
                sel = select_first_item_real(fr, page)
                if sel['after'] != 1:
                    holder['selection_available'] = False
                    return {'passed': False, 'blocking': 'no_open_selectable_item_or_click_not_selected', 'selection': sel,
                            'screenshot': shoot('09-layout1-item-not-selected')}
                h5qa.click_footer(page, '投注')
                st = h5qa.inner_state(current_frame())
                return {'passed': True, 'selection': sel, 'popup_visible': st['popup_visible'], 'popup_text': st['popup_text'],
                        'dialog_text': st['dialog_text'], 'screenshot': shoot('09-layout1-order-popup')}
            capture_step('real_layout1_select_and_open_order_popup', s08_select_open_popup)

            if holder['selection_available']:
                def s09_amount():
                    fr = current_frame()
                    fr.locator('.popup-order:visible tbody input.input-text').first.fill('2', timeout=5000)
                    page.wait_for_timeout(350)
                    st = h5qa.inner_state(fr)
                    return {'passed': st['popup_visible'], 'popup_text': st['popup_text'],
                            'confirm_control_count': h5qa.safe_count(fr.locator('.popup-order:visible input.btn_confirm')),
                            'boundary': '只填金额，不点确定', 'screenshot': shoot('10-layout1-order-amount-filled')}
                capture_step('real_layout1_order_amount_filled_no_submit', s09_amount)

                def s10_close_x():
                    fr = current_frame()
                    fr.locator('.popup-order:visible .van-popup__close-icon').first.click(timeout=4500)
                    page.wait_for_timeout(700)
                    st = h5qa.inner_state(fr)
                    return {'passed': True, 'state': st, 'screenshot': shoot('11-layout1-close-x-state')}
                capture_step('real_layout1_order_close_x_observed', s10_close_x)

                def s11_cancel_dialog_reopen():
                    fr = current_frame()
                    st0 = h5qa.inner_state(fr)
                    if st0.get('dialog_visible'):
                        h5qa.click_dialog(fr, 'cancel')
                    st1 = h5qa.inner_state(fr)
                    h5qa.click_footer(page, '投注')
                    st2 = h5qa.inner_state(fr)
                    return {'passed': True, 'after_cancel_click': st1, 'reopen_popup_visible': st2['popup_visible'],
                            'reopen_popup_text': st2['popup_text'], 'selected': st2['selected'],
                            'screenshot': shoot('12-layout1-order-reopened')}
                capture_step('real_layout1_cancel_reopen_order', s11_cancel_dialog_reopen)

                def s12_giveup():
                    fr = current_frame()
                    if not h5qa.inner_state(fr)['popup_visible']:
                        h5qa.click_footer(page, '投注')
                    fr.locator('.popup-order:visible .btn_cancel').first.click(timeout=4500)
                    page.wait_for_timeout(650)
                    st_prompt = h5qa.inner_state(fr)
                    shot = shoot('13-layout1-giveup-prompt')
                    if st_prompt.get('dialog_visible'):
                        h5qa.click_dialog(fr, 'confirm')
                    st_after = h5qa.inner_state(fr)
                    return {'passed': True, 'prompt_state': st_prompt, 'after_confirm_cancel_state': st_after,
                            'boundary': '确认的是取消注单，不是投注提交', 'screenshot': shot}
                capture_step('real_layout1_giveup_confirm_clears', s12_giveup)

                def s13_delete_row():
                    fr = current_frame()
                    sel = select_first_item_real(fr, page)
                    h5qa.click_footer(page, '投注')
                    cross_count = h5qa.safe_count(fr.locator('.popup-order:visible tbody .van-icon-cross'))
                    if cross_count:
                        fr.locator('.popup-order:visible tbody .van-icon-cross').first.click(timeout=4000)
                        page.wait_for_timeout(700)
                    st = h5qa.inner_state(fr)
                    return {'passed': sel['after'] == 1, 'selection': sel, 'cross_count': cross_count, 'after_delete_state': st,
                            'screenshot': shoot('14-layout1-delete-row-state')}
                capture_step('real_layout1_delete_row_observed', s13_delete_row)
            else:
                result['blocking_issues'].append({'scope': 'layout1_order_interactions', 'reason': '2001 no open selectable item during capture'})

            def s14_empty():
                fr = current_frame()
                # 安全清理残留选择，再点投注验证空提交前端提示；不会发 DoBet。
                recover_bet()
                fr = current_frame()
                h5qa.click_footer(page, '投注')
                st = h5qa.inner_state(fr)
                if st.get('dialog_visible'):
                    shot = shoot('15-layout1-empty-bet-dialog')
                    h5qa.click_dialog(fr, 'confirm')
                else:
                    shot = shoot('15-layout1-empty-bet-state')
                return {'passed': True, 'state': st, 'screenshot': shot}
            capture_step('real_layout1_empty_bet_observed', s14_empty)

            def drill_real(fr):
                h5qa.open_weekstat(page, fr)
                week_hash = fr.evaluate('location.hash')
                row = h5qa.click_weekstat_nonzero_row(fr, page)
                date_hash = fr.evaluate('location.hash')
                back_visible = h5qa.exact_count(fr, '.header:visible .bet-now', '返回')
                game = fr.locator('[data-gameid="2001"]')
                if not game.count():
                    game = fr.locator('[data-gameid]')
                game_count = game.count()
                if game_count:
                    game.first.click(timeout=5000)
                    page.wait_for_timeout(1100)
                detail_hash = fr.evaluate('location.hash')
                detail_text = fr.locator('body').inner_text()[:700] if detail_hash.startswith('#/WeekStatDetail') else ''
                return {'week_hash': week_hash, 'row': row, 'date_hash': date_hash, 'back_visible_at_date': back_visible,
                        'game_rows': game_count, 'detail_hash': detail_hash, 'detail_text': detail_text}

            def s15_history_l1():
                fr = current_frame()
                h = drill_real(fr)
                ok = h['detail_hash'].startswith('#/WeekStatDetail') and '投注选项' in h['detail_text'] and '小计' in h['detail_text']
                return {'passed': ok, 'history': h, 'screenshot': shoot('16-layout1-history-detail')}
            hist1_ok = capture_step('real_layout1_history_weekstat_date_detail', s15_history_l1)

            def s16_back_l1():
                fr = current_frame()
                back_count = h5qa.exact_count(fr, '.header:visible .bet-now', '返回')
                before = fr.evaluate('location.hash')
                if back_count:
                    h5qa.exact_locator(fr, '.header:visible .bet-now', '返回').click(timeout=4000)
                    page.wait_for_timeout(900)
                mid = fr.evaluate('location.hash')
                back_count_mid = h5qa.exact_count(fr, '.header:visible .bet-now', '返回')
                if back_count_mid:
                    h5qa.exact_locator(fr, '.header:visible .bet-now', '返回').click(timeout=4000)
                    page.wait_for_timeout(900)
                end = fr.evaluate('location.hash')
                return {'passed': True, 'initial_back_count': back_count, 'before': before, 'after_first_back': mid,
                        'second_back_count': back_count_mid, 'after_second_back': end,
                        'screenshot': shoot('17-layout1-history-back-state')}
            if hist1_ok:
                capture_step('real_layout1_history_return_path', s16_back_l1)
            else:
                result['blocking_issues'].append({'scope': 'layout1_history', 'reason': 'no nonzero real history row or drilldown unavailable'})

            def s17_switch_layout2():
                fr = current_frame()
                h5qa.click_menu(page, fr, '盘面切换')
                page.wait_for_timeout(1700)
                menu_after = h5qa.menu_open(page)
                menu_shot = shoot('18-layout2-switch-menu-state')
                h5qa.close_nav_by_outside_tap(page)
                fr = current_frame()
                fr = h5qa.ensure_bet_route(page, fr)
                st = state_pair(fr)
                return {'passed': st['outer'].get('layout') == 'Layout_2', 'menu_open_after_switch': menu_after,
                        'state': st, 'screenshot': menu_shot}
            layout2_ok = capture_step('real_layout2_after_switch', s17_switch_layout2)

            if layout2_ok:
                def s18_scroll2():
                    fr = current_frame()
                    before, after = h5qa.drag_scroll_down(page, fr)
                    ost = h5qa.outer_state(page)
                    footer_in_view = bool(ost['footers']) and all((r['rect']['bottom'] <= ost['viewport']['h'] + 2 and r['rect']['height'] > 0) for r in ost['footers'])
                    shot = shoot('19-layout2-scrolled-bottombar')
                    h5qa.restore_scroll_top(page, fr)
                    return {'passed': True, 'scroll_changed': after.get('scrollTop', 0) != before.get('scrollTop', 0),
                            'footer_in_view': footer_in_view, 'before': before, 'after': after,
                            'footers': ost['footers'], 'screenshot': shot}
                capture_step('real_layout2_touch_scroll_bottom_bar', s18_scroll2)

                def s19_structure2():
                    fr = current_frame()
                    struct = {
                        'game_dropdown_visible': h5qa.safe_count(fr.locator('.game_dropdown:visible')),
                        'playtype_dropdown_visible': h5qa.safe_count(fr.locator('.playtype_dropdown:visible')),
                        'playtype_tabs': h5qa.inner_state(fr)['playtype_tabs'],
                        'footer_texts': [x['text'] for x in h5qa.outer_state(page)['footers']],
                    }
                    return {'passed': True, 'structure': struct, 'screenshot': shoot('20-layout2-structure')}
                capture_step('real_layout2_structure', s19_structure2)

                def s20_inline_order():
                    fr = current_frame()
                    sel = select_first_item_real(fr, page)
                    st = h5qa.inner_state(fr)
                    if sel['after'] != 1:
                        return {'passed': False, 'blocking': 'no_open_selectable_item_or_click_not_selected', 'selection': sel,
                                'state': st, 'screenshot': shoot('21-layout2-inline-not-selected')}
                    if st.get('order_visible'):
                        try:
                            fr.locator('.order:visible input.bet_money').first.fill('2', timeout=3500)
                            page.wait_for_timeout(300)
                        except Exception:
                            pass
                    btnval = None
                    if h5qa.safe_count(fr.locator('.order:visible input.btn_confirm')):
                        btnval = fr.locator('.order:visible input.btn_confirm').first.get_attribute('value')
                    shot = shoot('21-layout2-inline-order')
                    if st.get('order_visible'):
                        fr.locator('.order:visible .btn_cancel').first.click(timeout=3500)
                        page.wait_for_timeout(650)
                    st_after = h5qa.inner_state(fr)
                    sel2 = select_first_item_real(fr, page)
                    st_reopen = h5qa.inner_state(fr)
                    if st_reopen.get('order_visible'):
                        fr.locator('.order:visible .btn_cancel').first.click(timeout=3500)
                        page.wait_for_timeout(450)
                    return {'passed': True, 'selection': sel, 'order_state': st, 'confirm_value_after_amount': btnval,
                            'after_cancel_state': st_after, 'reselect': sel2, 'reopen_state': st_reopen,
                            'boundary': '只填金额/取消，不点确定', 'screenshot': shot}
                capture_step('real_layout2_inline_order_cancel_reopen', s20_inline_order)

                def s21_tabs2():
                    fr = current_frame()
                    h5qa.click_exact(fr, '.playtype .item', '1 ~ 10')
                    page.wait_for_timeout(900)
                    rows10 = h5qa.inner_state(fr)['items']
                    h5qa.click_exact(fr, '.playtype .item', '两面盘')
                    page.wait_for_timeout(900)
                    rowslm = h5qa.inner_state(fr)['items']
                    return {'passed': rows10 > 0 and rowslm > 0, 'rows_1to10': rows10, 'rows_liangm': rowslm,
                            'screenshot': shoot('22-layout2-playtype-tabs')}
                capture_step('real_layout2_playtype_tabs', s21_tabs2)

                def s22_history2():
                    fr = current_frame()
                    fr = h5qa.ensure_bet_route(page, fr)
                    h = drill_real(fr)
                    ok = h['detail_hash'].startswith('#/WeekStatDetail') and '投注选项' in h['detail_text'] and '小计' in h['detail_text']
                    return {'passed': ok, 'history': h, 'screenshot': shoot('23-layout2-history-detail')}
                hist2_ok = capture_step('real_layout2_history_weekstat_date_detail', s22_history2)

                def s23_back2():
                    fr = current_frame()
                    back_visible = h5qa.exact_count(fr, '.header:visible .bet-now', '返回')
                    before = fr.evaluate('location.hash')
                    err = None
                    try:
                        page.go_back(timeout=5000)
                        page.wait_for_timeout(900)
                    except Exception as e:
                        err = repr(e)[:180]
                    after = fr.evaluate('location.hash')
                    return {'passed': True, 'back_visible': back_visible, 'before': before, 'after_browser_back': after,
                            'browser_back_error': err, 'screenshot': shoot('24-layout2-history-after-back')}
                if hist2_ok:
                    capture_step('real_layout2_history_return_path', s23_back2)
                else:
                    result['blocking_issues'].append({'scope': 'layout2_history', 'reason': 'no nonzero real history row or drilldown unavailable'})

                def s24_switch_back():
                    fr = current_frame()
                    fr = h5qa.ensure_bet_route(page, fr)
                    h5qa.click_menu(page, fr, '盘面切换')
                    page.wait_for_timeout(1700)
                    h5qa.close_nav_by_outside_tap(page)
                    fr = current_frame()
                    st = state_pair(fr)
                    return {'passed': st['outer'].get('layout') == 'Layout_1', 'state': st,
                            'screenshot': shoot('25-layout1-after-switch-back')}
                capture_step('real_layout1_after_switch_back', s24_switch_back)
            else:
                result['blocking_issues'].append({'scope': 'layout2', 'reason': 'layout switch did not reach Layout_2'})

            dobet_events = [x for x in result['api_events'] if '/Bet/DoBet' in x['path']]
            add_step('real_no_dobet_request_during_non_submit_pair', len(dobet_events) == 0,
                     dobet_events=dobet_events, api_event_count=len(result['api_events']))
    except rec.EntryIpLocked as e:
        result['exception'] = 'entry_ip_locked: ' + str(e)
        store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
    except Exception as e:
        result['exception'] = repr(e)
        result['traceback'] = traceback.format_exc()[-2500:]
        store.emit(kind='fatal', error=repr(e)[:240])
    finally:
        try:
            if logged and page is not None:
                rec.logout(page, store)
        except Exception:
            pass
        try:
            if ctx:
                ctx.close()
            if browser:
                browser.close()
        except Exception:
            pass
    result['pageerrors'] = pageerrors
    result['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    # passed 表示“取证完整且无非预期中断/无 DoBet”；行为差异由 pair-comparison 判断，不在这里当真站失败。
    dobet_events = [x for x in result['api_events'] if '/Bet/DoBet' in x['path']]
    result['passed'] = bool(result['steps']) and not result.get('exception') and not dobet_events
    result['summary'] = {'total': len(result['steps']), 'captured': sum(1 for x in result['steps'] if x['passed']),
                         'uncaptured_or_blocked': sum(1 for x in result['steps'] if not x['passed']),
                         'blocking_issues': len(result['blocking_issues'])}
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    store.emit(kind='done', passed=result['passed'], summary=result['summary'])
    print(json.dumps({'passed': result['passed'], 'summary': result['summary'], 'out': str(out), 'exception': result.get('exception')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
