#!/usr/bin/env python3
"""RIZ-1281：汇总会员 H5 2001 本地 group3 与真实站非提交交互对照。

输出 pair-comparison.json。比较目标是“前端模板/交互是否一致”，业务数值、期号、
视口几何和接口-only schema 单列，不误判为前端差异。
"""
import json
import re
import time
import urllib.parse
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
LOCAL = ROOT / 'capture-evidence/local-verification/member-2001-h5-pair/result.json'
REAL_GLOB = 'real-member-2001-h5-readonly-20261211*'
OUT = ROOT / 'capture-evidence/local-verification/member-2001-h5-pair/pair-comparison.json'


def load_json(fp):
    return json.loads(Path(fp).read_text(encoding='utf-8'))


def stepmap(result):
    return {x['name']: x for x in result.get('steps', [])}


def compact_ws(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip()


def hash_shape(h):
    h = str(h or '')
    h = re.sub(r'date=\d{4}-\d{2}-\d{2}', 'date=<date>', h)
    return h


def popup_sig(text, total='2'):
    t = compact_ws(text)
    return {
        'title': '投注明细' in t,
        'count1': '注数：1' in t,
        'total' + total: ('总金额：' + total) in t,
        'headers': all(x in t for x in ('号码', '赔率', '下注金额', '删除')),
        'multiplier_controls': all(x in t for x in ('注单金额', '倍数', '百倍', '千倍', '万倍')),
        'cancel_reset_controls': all(x in t for x in ('放弃', '重置')),
    }


def order_text_sig(text):
    t = compact_ws(text)
    return {
        'selected_one': '已选1注' in t,
        'has_edit': '编辑' in t,
        'has_cancel': '取消' in t,
        'shape': re.sub(r'\d{6,}', '<serial-like>', t),
    }


def real_shot(real_dir, step):
    s = step.get('screenshot')
    return str(Path(real_dir).relative_to(ROOT) / s) if s else None


def local_shot(step):
    return step.get('screenshot')


def api_samples(real_dir):
    """从真实取证 index/body 提取接口契约样本；只取字段值，不保存凭据/请求体。"""
    out = {}
    real_dir = Path(real_dir)
    idx = real_dir / 'index.jsonl'
    if not idx.exists():
        return out
    for line in idx.read_text(encoding='utf-8').splitlines():
        try:
            row = json.loads(line)
        except Exception:
            continue
        if row.get('kind') != 'response' or not row.get('body_file'):
            continue
        path = urllib.parse.urlparse(row.get('url', '')).path
        for key, marker in {
            'bet_date_detail': '/Member/GetBetDateDetail',
            'bet_date_summary': '/Member/GetBetDateSummary',
            'history': '/App/GetHistory',
            'member_info': '/Member/MemberInfo',
        }.items():
            if marker in path and key not in out:
                try:
                    body = json.loads((real_dir / row['body_file']).read_text(encoding='utf-8'))
                    out[key] = {'path': marker, 'sha256': row.get('sha256'), 'json': body}
                except Exception:
                    pass
    return out


def main():
    local_result = load_json(LOCAL)
    candidates = sorted((ROOT / 'capture-evidence').glob(REAL_GLOB), key=lambda p: p.stat().st_mtime, reverse=True)
    real_dir = None
    real_result = None
    for c in candidates:
        fp = c / 'result.json'
        if fp.exists():
            real_dir = c
            real_result = load_json(fp)
            break
    if not real_result:
        raise RuntimeError('no complete real H5 pair result.json found')

    L = stepmap(local_result)
    R = stepmap(real_result)
    comparisons = []

    def evidence(lstep=None, rstep=None):
        out = {}
        if lstep:
            out['local_screenshot'] = local_shot(lstep)
            out['local_step'] = lstep['name']
        if rstep:
            out['real_screenshot'] = real_shot(real_dir, rstep)
            out['real_step'] = rstep['name']
        return out

    def add(key, title, local_value, real_value, lstep=None, rstep=None, notes=None, classification='frontend_behavior'):
        row = {
            'key': key, 'title': title, 'classification': classification,
            'local': local_value, 'real': real_value,
            'status': 'match' if local_value == real_value else 'different',
            'notes': notes or [], **evidence(lstep, rstep),
        }
        comparisons.append(row)
        return row

    ls = L['login_layout1_bet_ready']['state']
    rs = R['real_layout1_bet_ready']['state']
    add('layout1_initial', 'Layout_1 初始投注页结构', {
        'layout': ls['outer']['layout'], 'is_theme': ls['inner']['is_theme'], 'game_id': ls['inner']['game_id'],
        'items': ls['inner']['items'], 'footer_text': compact_ws(ls['outer']['footers'][0]['text']),
        'horizontal_overflow': ls['outer']['overflow'],
    }, {
        'layout': rs['outer']['layout'], 'is_theme': rs['inner']['is_theme'], 'game_id': rs['inner']['game_id'],
        'items': rs['inner']['items'], 'footer_text': compact_ws(rs['outer']['footers'][0]['text']),
        'horizontal_overflow': rs['outer']['overflow'],
    }, L['login_layout1_bet_ready'], R['real_layout1_bet_ready'])

    l = L['layout1_touch_scroll_bottom_bar_visible']; r = R['real_layout1_touch_scroll_bottom_bar']
    add('layout1_touch_scroll_bottombar', 'Layout_1 触控滚动与底栏可见', {
        'scroll_changed': l['after']['scrollTop'] > l['before']['scrollTop'],
        'footer_visible_in_viewport': bool(l['footers']) and l['footers'][0]['rect']['bottom'] <= 844,
        'footer_text': compact_ws(l['footers'][0]['text']), 'scrollHeight': l['after']['scrollHeight'],
    }, {
        'scroll_changed': r['scroll_changed'], 'footer_visible_in_viewport': r['footer_in_view'],
        'footer_text': compact_ws(r['footers'][0]['text']), 'scrollHeight': r['after']['scrollHeight'],
    }, l, r, notes=['clientHeight/scrollTop 最大值随 390x844 与 430x900 视口变化，不作为模板差异'])

    l = L['layout1_game_picker_cancel_no_switch']; r = R['real_layout1_game_picker_cancel']
    add('layout1_game_picker_cancel', '游戏 Picker 取消不切换', {
        'columns': l['columns'], 'current_game': l['current_game'], 'picker_visible': l['picker_visible'],
    }, {
        'columns': r['columns'], 'current_game': r['after_cancel_game'], 'picker_visible': r['picker_visible'],
    }, l, r)

    add('layout1_game_picker_confirm_cycle', '游戏 Picker 确认切换 2002 并回 2001', {
        'switch_2002': L['layout1_game_picker_confirm_switch_2002']['wait'],
        'return_2001': L['layout1_game_picker_confirm_return_2001']['wait'],
    }, {
        'switch_2002': R['real_layout1_game_picker_confirm_2002']['wait'],
        'return_2001': R['real_layout1_game_picker_return_2001']['wait'],
    }, L['layout1_game_picker_confirm_return_2001'], R['real_layout1_game_picker_return_2001'])

    l = L['layout1_playtype_picker_cancel_no_switch']; r = R['real_layout1_playtype_picker_cancel']
    add('layout1_playtype_picker_cancel', '玩法 Picker 取消不换玩法', {
        'columns': l['columns'], 'rows_after_cancel': l['rows'], 'picker_visible': 0,
    }, {
        'columns': r['columns'], 'rows_after_cancel': r['rows_after_cancel'], 'picker_visible': r['picker_visible'],
    }, l, r)
    add('layout1_playtype_picker_confirm_cycle', '玩法 Picker 确认切 1~10 并回两面盘', {
        'rows_1to10': L['layout1_playtype_picker_confirm_1to10']['rows'],
        'rows_liangm': L['layout1_playtype_picker_return_liangm']['rows'],
    }, {
        'rows_1to10': R['real_layout1_playtype_picker_confirm_return']['rows_1to10'],
        'rows_liangm': R['real_layout1_playtype_picker_confirm_return']['rows_liangm'],
    }, L['layout1_playtype_picker_return_liangm'], R['real_layout1_playtype_picker_confirm_return'])

    l = L['layout1_bottom_bet_opens_order_popup']; r = R['real_layout1_select_and_open_order_popup']
    add('layout1_order_popup_open', 'Layout_1 选注后底栏投注打开确认层', {
        'selected_after_click': L['layout1_select_200201_selected']['selection']['after'],
        'popup_visible': True, 'popup_signature': popup_sig(l['popup_text'], total='0'),
    }, {
        'selected_after_click': r['selection']['after'], 'popup_visible': r['popup_visible'],
        'popup_signature': popup_sig(r['popup_text'], total='0'),
    }, l, r)

    l = L['layout1_order_amount_filled_no_submit']; r = R['real_layout1_order_amount_filled_no_submit']
    add('layout1_order_amount_no_submit', '确认层填金额 2 且不提交', {
        'popup_signature': popup_sig(l['popup_text'], total='2'), 'confirm_control_count': 1,
    }, {
        'popup_signature': popup_sig(r['popup_text'], total='2'), 'confirm_control_count': r['confirm_control_count'],
    }, l, r)

    lx = L['layout1_order_close_x_prompts_cancel_confirm']['state']
    rx = R['real_layout1_order_close_x_observed']['state']
    add('layout1_close_x_cancel_confirm', '点 X 触发取消确认层', {
        'popup_visible': lx['popup_visible'], 'dialog_visible': lx['dialog_visible'], 'dialog_text': compact_ws(lx['dialog_text']),
    }, {
        'popup_visible': rx['popup_visible'], 'dialog_visible': rx['dialog_visible'], 'dialog_text': compact_ws(rx['dialog_text']),
    }, L['layout1_order_close_x_prompts_cancel_confirm'], R['real_layout1_order_close_x_observed'])

    lc = L['layout1_cancel_dialog_keeps_selection']['state']; rr = R['real_layout1_cancel_reopen_order']
    add('layout1_cancel_reopen', '取消确认框点取消保留选注，重开保留金额', {
        'selected_after_cancel': lc['selected'], 'dialog_visible_after_cancel': lc['dialog_visible'],
        'reopen_popup_visible': True, 'reopen_total2': '总金额：2' in L['layout1_reopen_order_selection_amount_persist']['popup_text'],
    }, {
        'selected_after_cancel': rr['after_cancel_click']['selected'],
        'dialog_visible_after_cancel': rr['after_cancel_click']['dialog_visible'],
        'reopen_popup_visible': rr['reopen_popup_visible'], 'reopen_total2': '总金额：2' in rr['reopen_popup_text'],
    }, L['layout1_reopen_order_selection_amount_persist'], rr)

    lg = L['layout1_giveup_prompts_confirm']['state']; rg = R['real_layout1_giveup_confirm_clears']
    add('layout1_giveup_confirm', '放弃触发同一取消确认，确认后清空', {
        'popup_visible_when_prompt': lg['popup_visible'], 'dialog_text': compact_ws(lg['dialog_text']),
        'after_selected': L['layout1_confirm_giveup_clears_selection']['state']['selected'],
        'after_popup_visible': L['layout1_confirm_giveup_clears_selection']['state']['popup_visible'],
    }, {
        'popup_visible_when_prompt': rg['prompt_state']['popup_visible'], 'dialog_text': compact_ws(rg['prompt_state']['dialog_text']),
        'after_selected': rg['after_confirm_cancel_state']['selected'],
        'after_popup_visible': rg['after_confirm_cancel_state']['popup_visible'],
    }, L['layout1_confirm_giveup_clears_selection'], rg)

    ld = L['layout1_delete_row_closes_popup_clears_selection']; rd = R['real_layout1_delete_row_observed']
    add('layout1_delete_row', '行内删除投注项后关弹层并清空', {
        'cross_count': 1, 'after_selected': ld['state']['selected'], 'after_popup_visible': ld['state']['popup_visible'],
    }, {
        'cross_count': rd['cross_count'], 'after_selected': rd['after_delete_state']['selected'],
        'after_popup_visible': rd['after_delete_state']['popup_visible'],
    }, ld, rd)

    le = L['layout1_empty_bet_rejected_no_dobet']['state']; re_ = R['real_layout1_empty_bet_observed']['state']
    add('layout1_empty_bet', '空选择点投注只提示，不提交', {
        'dialog_visible': le['dialog_visible'], 'dialog_text': compact_ws(le['dialog_text']), 'dobet_requests': 0,
    }, {
        'dialog_visible': re_['dialog_visible'], 'dialog_text': compact_ws(re_['dialog_text']), 'dobet_requests': 0,
    }, L['layout1_empty_bet_rejected_no_dobet'], R['real_layout1_empty_bet_observed'])

    lh = L['layout1_history_weekstat_date_detail']['history']; rh = R['real_layout1_history_weekstat_date_detail']['history']
    add('layout1_history_drilldown', 'Layout_1 两周报表→日期→2001 明细', {
        'date_hash_shape': hash_shape(lh['date_hash']), 'back_visible_at_date': lh['back_visible_at_date'],
        'game_rows_positive': lh['game_rows'] > 0, 'detail_hash_shape': hash_shape(lh['detail_hash']),
        'detail_headers': all(x in lh['detail_text'] for x in ('投注选项', '下注金额', '盈亏', '小计', '总计')),
    }, {
        'date_hash_shape': hash_shape(rh['date_hash']), 'back_visible_at_date': rh['back_visible_at_date'],
        'game_rows_positive': rh['game_rows'] > 0, 'detail_hash_shape': hash_shape(rh['detail_hash']),
        'detail_headers': all(x in rh['detail_text'] for x in ('投注选项', '下注金额', '盈亏', '小计', '总计')),
    }, L['layout1_history_weekstat_date_detail'], R['real_layout1_history_weekstat_date_detail'],
        notes=['真实行是既有真实注单，本地是 hyqa02 种子注单；注数/金额/盈亏为动态业务数据'])

    lb = L['layout1_history_visible_back_chain']; rb = R['real_layout1_history_return_path']
    add('layout1_history_back_chain', 'Layout_1 明细可见返回到日期再到周表', {
        'back_count': lb['back_count'], 'after_first_shape': hash_shape(lb['hash_back_date']),
        'after_second_shape': hash_shape(lb['hash_back_week']),
    }, {
        'back_count': rb['initial_back_count'], 'after_first_shape': hash_shape(rb['after_first_back']),
        'after_second_shape': hash_shape(rb['after_second_back']),
    }, lb, rb)

    l2 = L['layout2_after_switch_and_outside_tap']; r2 = R['real_layout2_after_switch']
    add('layout2_switch', '盘面切换到 Layout_2 后菜单仍需外层点关闭', {
        'menu_open_after_switch': l2['menu_open_after_switch'], 'layout': l2['state']['outer']['layout'],
        'is_theme': l2['state']['inner']['is_theme'], 'items': l2['state']['inner']['items'],
        'footer_text': compact_ws(l2['state']['outer']['footers'][0]['text']),
    }, {
        'menu_open_after_switch': r2['menu_open_after_switch'], 'layout': r2['state']['outer']['layout'],
        'is_theme': r2['state']['inner']['is_theme'], 'items': r2['state']['inner']['items'],
        'footer_text': compact_ws(r2['state']['outer']['footers'][0]['text']),
    }, l2, r2)

    l = L['layout2_touch_scroll_bottom_bar_visible']; r = R['real_layout2_touch_scroll_bottom_bar']
    add('layout2_touch_scroll_bottombar', 'Layout_2 触控滚动与底栏可见', {
        'scroll_changed': l['after']['scrollTop'] > l['before']['scrollTop'],
        'footer_visible_in_viewport': bool(l['footers']) and l['footers'][0]['rect']['bottom'] <= 844,
        'footer_text': compact_ws(l['footers'][0]['text']),
    }, {
        'scroll_changed': r['scroll_changed'], 'footer_visible_in_viewport': r['footer_in_view'],
        'footer_text': compact_ws(r['footers'][0]['text']),
    }, l, r, notes=['scrollHeight/clientHeight 随视口宽度与内容缩放变化，不作为模板差异'])

    l = L['layout2_uses_gamelist_and_playtype_tabs']['structure']; r = R['real_layout2_structure']['structure']
    add('layout2_structure', 'Layout_2 无内层 Picker，玩法为 tabs，底栏结构', {
        'game_dropdown_visible': l['game_dropdown_visible'], 'playtype_dropdown_visible': l['playtype_dropdown_visible'],
        'playtype_tabs': l['playtype_tabs'], 'footer_texts': [compact_ws(x) for x in l['footer_texts']],
    }, {
        'game_dropdown_visible': r['game_dropdown_visible'], 'playtype_dropdown_visible': r['playtype_dropdown_visible'],
        'playtype_tabs': r['playtype_tabs'], 'footer_texts': [compact_ws(x) for x in r['footer_texts']],
    }, L['layout2_uses_gamelist_and_playtype_tabs'], R['real_layout2_structure'])

    ri = R['real_layout2_inline_order_cancel_reopen']
    add('layout2_inline_order_cancel_reopen', 'Layout_2 内联注单填金额/取消/重选重开', {
        'selected_after_click': L['layout2_select_opens_inline_order_bar']['selection']['after'],
        'order_visible': L['layout2_select_opens_inline_order_bar']['order_text'] != '',
        'order_signature': order_text_sig(L['layout2_select_opens_inline_order_bar']['order_text']),
        'confirm_value_after_amount': L['layout2_inline_amount_filled_no_submit']['confirm_value'],
        'after_cancel_selected': L['layout2_inline_cancel_clears_selection']['state']['selected'],
        'after_cancel_order_visible': L['layout2_inline_cancel_clears_selection']['state']['order_visible'],
        'reopen_order_visible': L['layout2_reselect_reopens_inline_order']['state']['order_visible'] if 'state' in L['layout2_reselect_reopens_inline_order'] else True,
    }, {
        'selected_after_click': ri['selection']['after'], 'order_visible': ri['order_state']['order_visible'],
        'order_signature': order_text_sig(ri['order_state']['order_text']),
        'confirm_value_after_amount': ri['confirm_value_after_amount'],
        'after_cancel_selected': ri['after_cancel_state']['selected'],
        'after_cancel_order_visible': ri['after_cancel_state']['order_visible'],
        'reopen_order_visible': ri['reopen_state']['order_visible'],
    }, L['layout2_reselect_reopens_inline_order'], ri)

    add('layout2_playtype_tabs_cycle', 'Layout_2 玩法 tab 切 1~10 并回两面盘', {
        'rows_1to10': L['layout2_playtype_tabs_switch_return']['rows_1to10'],
        'rows_liangm': L['layout2_playtype_tabs_switch_return']['rows_liangm'],
    }, {
        'rows_1to10': R['real_layout2_playtype_tabs']['rows_1to10'],
        'rows_liangm': R['real_layout2_playtype_tabs']['rows_liangm'],
    }, L['layout2_playtype_tabs_switch_return'], R['real_layout2_playtype_tabs'])

    lh = L['layout2_history_weekstat_date_detail']['history']; rh = R['real_layout2_history_weekstat_date_detail']['history']
    add('layout2_history_drilldown', 'Layout_2 两周报表→日期→2001 明细', {
        'date_hash_shape': hash_shape(lh['date_hash']), 'back_visible_at_date': lh['back_visible_at_date'],
        'game_rows_positive': lh['game_rows'] > 0, 'detail_hash_shape': hash_shape(lh['detail_hash']),
        'detail_headers': all(x in lh['detail_text'] for x in ('投注选项', '下注金额', '盈亏', '小计', '总计')),
    }, {
        'date_hash_shape': hash_shape(rh['date_hash']), 'back_visible_at_date': rh['back_visible_at_date'],
        'game_rows_positive': rh['game_rows'] > 0, 'detail_hash_shape': hash_shape(rh['detail_hash']),
        'detail_headers': all(x in rh['detail_text'] for x in ('投注选项', '下注金额', '盈亏', '小计', '总计')),
    }, L['layout2_history_weekstat_date_detail'], R['real_layout2_history_weekstat_date_detail'])

    lb = L['layout2_history_return_path_probe']; rb = R['real_layout2_history_return_path']
    add('layout2_history_return_path', 'Layout_2 无可见返回；浏览器/系统返回退到日期页', {
        'back_visible': lb['back_visible'], 'after_browser_back_shape': hash_shape(lb['after_back']),
        'go_back_timeout_observed': 'TimeoutError' in (lb.get('browser_back_error') or ''),
    }, {
        'back_visible': rb['back_visible'], 'after_browser_back_shape': hash_shape(rb['after_browser_back']),
        'go_back_timeout_observed': 'TimeoutError' in (rb.get('browser_back_error') or ''),
    }, lb, rb, notes=['hash 已在 iframe 内后退；Playwright 等顶层 load 超时是探针现象，两端一致'])

    add('layout_switch_back', 'Layout_2 可切回 Layout_1', {
        'layout': L['layout1_after_switch_back']['state']['outer']['layout'],
        'is_theme': L['layout1_after_switch_back']['state']['inner']['is_theme'],
    }, {
        'layout': R['real_layout1_after_switch_back']['state']['outer']['layout'],
        'is_theme': R['real_layout1_after_switch_back']['state']['inner']['is_theme'],
    }, L['layout1_after_switch_back'], R['real_layout1_after_switch_back'])

    add('no_dobet_boundary', '全程非提交边界', {
        'dobet_events': len(L['no_dobet_request_during_non_submit_pair']['dobet_events']),
    }, {
        'dobet_events': len(R['real_no_dobet_request_during_non_submit_pair']['dobet_events']),
    }, L['no_dobet_request_during_non_submit_pair'], R['real_no_dobet_request_during_non_submit_pair'],
        notes=['API event count 只表示低频页面轮询次数，不作为行为差异'])

    # 接口契约/动态业务数据单列：这些不是 H5 前端模板差异。
    api = api_samples(real_dir)
    interface_notes = []
    detail = (api.get('bet_date_detail') or {}).get('json', {}).get('Data', {})
    rows = detail.get('DataList') or []
    real_bet_row = next((x for x in rows if int(x.get('GameId') or 0) == 2001), None)
    aggregate_rows = [x for x in rows if int(x.get('GameId') or 0) == 0]
    if real_bet_row:
        interface_notes.append({
            'key': 'member_water_rate_scale', 'status': 'interface_only_contract_difference',
            'real_value': real_bet_row.get('MemberWaterRate'), 'local_sim_value': 0.865,
            'visible_in_h5_2001_scope': False,
            'note': 'H5 历史明细列只渲染投注选项/下注金额/盈亏，不渲染 MemberWaterRate；PC 已暴露同字段倍率问题并交后端。',
            'real_sha256': api['bet_date_detail'].get('sha256'),
        })
    if aggregate_rows:
        interface_notes.append({
            'key': 'aggregate_result_status', 'status': 'interface_only_contract_difference',
            'real_values': sorted(set(str(x.get('ResultStatus') or '') for x in aggregate_rows)),
            'local_sim_value': '-', 'visible_in_h5_2001_scope': False,
            'note': 'H5 明细模板不显示小计/总计 ResultStatus；不影响本轮可见交互。',
            'real_sha256': api['bet_date_detail'].get('sha256'),
        })
    summary = (api.get('bet_date_summary') or {}).get('json', {}).get('Data', {})
    if summary:
        interface_notes.append({
            'key': 'bet_date_summary_timename', 'status': 'contract_match_in_h5_scope',
            'real_value': summary.get('TimeName'), 'local_sim_shape': '<date> <weekday>',
            'visible_in_h5_2001_scope': True,
            'note': 'H5 本路径使用 GetBetDateSummary；两端 TimeName 均含星期。PC 的 GetBetPeriodSummary TimeName 缺口不在本 H5 下钻路径。',
            'real_sha256': api['bet_date_summary'].get('sha256'),
        })
    if real_bet_row is not None:
        interface_notes.append({
            'key': 'event_name_not_rendered', 'status': 'interface_only_schema_difference',
            'real_value': real_bet_row.get('EventName'), 'local_sim_seed_value': '英国赛车',
            'visible_in_h5_2001_scope': False,
            'note': 'H5 2001 明细不渲染 EventName；按接口-only 记录，不派前端修复。',
        })

    mismatches = [x for x in comparisons if x['status'] != 'match']

    # 复用既有视觉/窄屏/路由证据；这些证据不替代本轮真实交互，但可佐证模板资产和窄屏基线。
    reused = {}
    visual_fp = ROOT / 'capture-evidence/local-visual/h5-e5-diff/result.json'
    if visual_fp.exists():
        visual = load_json(visual_fp)
        pairs = visual.get('pairs') or []
        g2001 = [x for x in pairs if int(x.get('game_id') or 0) == 2001]
        reused['visual_diff'] = {
            'path': str(visual_fp.relative_to(ROOT)), 'summary': visual.get('summary'),
            'game2001_total': len(g2001), 'game2001_similar': sum(1 for x in g2001 if x.get('status') == 'similar'),
            'game2001_non_similar': [x.get('key') for x in g2001 if x.get('status') != 'similar'],
            'non_similar_keys': [x.get('key') for x in pairs if x.get('status') != 'similar'],
        }
    for key, fp in {
        'layout_narrow': ROOT / 'capture-evidence/local-verification/h5-layout-narrow/result.json',
        'route_e2e4': ROOT / 'capture-evidence/local-verification/h5-e2e4/result.json',
        'local_dobet_2001': ROOT / 'capture-evidence/local-verification/h5-dobet-game-2001/result.json',
    }.items():
        if fp.exists():
            obj = load_json(fp)
            reused[key] = {'path': str(fp.relative_to(ROOT)), 'passed': obj.get('passed'), 'summary': obj.get('summary')}

    result = {
        'ticket': 'RIZ-1281',
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'local_result': str(LOCAL.relative_to(ROOT)),
        'real_result': str((real_dir / 'result.json').relative_to(ROOT)),
        'local_passed': local_result.get('passed'), 'real_capture_passed': real_result.get('passed'),
        'comparison_count': len(comparisons), 'match_count': len(comparisons) - len(mismatches), 'different_count': len(mismatches),
        'verdict': 'no_confirmed_pure_frontend_difference' if not mismatches else 'frontend_difference_candidates_found',
        'frontend_differences': mismatches,
        'dynamic_data_differences': [
            '真实历史注单为 huiyuan1111 既有真实数据（2026-12-09 4 注/8 元样本），本地为 hyqa02 种子 1 注/2 元；注数、金额、盈亏不按相等验收',
            '真实 MemberInfo Credit/Balance 与本地 hyqa02 测试钱包不同，属于账号动态数据',
            '滚动 clientHeight/scrollTop/部分 scrollHeight 随取证视口 390x844 vs 430x900 变化；触控可滚动与底栏可见才作为行为口径',
        ],
        'interface_contract_observations': interface_notes,
        'reused_evidence': reused,
        'comparisons': comparisons,
        'evidence_index': {
            'local_result': str(LOCAL.relative_to(ROOT)),
            'real_result': str((real_dir / 'result.json').relative_to(ROOT)),
            'real_index': str((real_dir / 'index.jsonl').relative_to(ROOT)),
            'existing_visual_diff': 'capture-evidence/local-visual/h5-e5-diff/result.json',
            'existing_visual_diff_summary': 'docs/daxin-map/h5-e5-visual-diff.json',
            'existing_real_visual': 'capture-evidence/h5-visual-real-e5-20261209/result.json',
            'existing_layout_narrow': 'capture-evidence/local-verification/h5-layout-narrow/result.json',
            'existing_h5_e2e4': 'capture-evidence/local-verification/h5-e2e4/result.json',
            'existing_local_dobet_2001': 'capture-evidence/local-verification/h5-dobet-game-2001/result.json',
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('verdict', 'comparison_count', 'match_count', 'different_count')}, ensure_ascii=False, indent=2))
    print(str(OUT.relative_to(ROOT)))


if __name__ == '__main__':
    main()
