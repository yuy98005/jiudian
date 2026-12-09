#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端 9 游戏账户历史上下文路由验证。

只访问本地会员端 127.0.0.1:18084，不登录真实站、不重启服务。
路径遵循真实用户操作：shell 切游戏 -> shell“账户历史” -> 历史页游戏过滤 ->
点击模板生成的日期/按期数/注单明细链接。不会凭空拼接 detail/period 成功上下文。
"""
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
BASE = local_sim_harness.base_url('member')
OUT_BASE = ROOT / 'capture-evidence/local-verification'
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
API_MARKERS = ('/App/GetHistory', '/Member/GetBetDateSummary', '/Member/GetBetPeriodSummary', '/Member/GetBetDateDetail')
EXTERNAL_NOISE_HOSTS = ('hinet.net', 'baidu.com')
MODULE_IDS = {
    'history.home': 'history',
    'history.filter': 'history',
    'history.date': 'history_date',
    'history.period': 'history_period',
    'history.detail': 'history_detail',
}


def iso_now():
    return datetime.now().isoformat(timespec='seconds')


def css_attr(value):
    return value.replace('\\', '\\\\').replace('"', '\\"')


def hash_params(href):
    if not href or '?' not in href:
        return {}
    return dict(parse_qsl(href.split('?', 1)[1], keep_blank_values=True))


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def safe_eval(fr, expression, default=None):
    if not fr:
        return default
    try:
        return fr.evaluate(expression)
    except Exception:
        return default


class Recorder:
    def __init__(self, page, base):
        self.base = base
        self.pageerrors = []
        self.console = []
        self.bad = []
        self.api_raw = []
        page.on('pageerror', lambda e: self.pageerrors.append({'message': str(e), 'stack': getattr(e, 'stack', '')}))
        page.on('console', lambda m: self.console.append({'type': m.type, 'text': m.text, 'location': m.location}))
        page.on('response', self._response)

    def _response(self, response):
        url = response.url
        if url.startswith(self.base) and response.status >= 400:
            self.bad.append({'status': response.status, 'url': url})
        if url.startswith(self.base) and any(x in url for x in API_MARKERS):
            self.api_raw.append((time.time(), response))

    def clear(self):
        self.pageerrors[:] = []
        self.console[:] = []
        self.bad[:] = []
        self.api_raw[:] = []

    @staticmethod
    def _json_summary(obj):
        if not isinstance(obj, dict):
            return {'json_type': type(obj).__name__}
        out = {'json_status': obj.get('Status')}
        data = obj.get('Data')
        if isinstance(data, dict):
            out['data_keys'] = sorted(data.keys())[:20]
            for key in ('RecordCount', 'PageIndex', 'PageSize', 'PageCount'):
                if key in data:
                    out[key.lower()] = data.get(key)
            for key in ('Data', 'DataList', 'BetHistory'):
                if isinstance(data.get(key), list):
                    out[key.lower() + '_len'] = len(data[key])
        elif isinstance(data, list):
            out['data_list_len'] = len(data)
        elif data is not None:
            out['data_preview'] = str(data)[:160]
        return out

    def drain_api(self):
        rows = []
        for ts, response in list(self.api_raw):
            item = {'ts': round(ts, 3), 'url': response.url, 'status': response.status}
            try:
                item.update(self._json_summary(response.json()))
            except Exception as exc:
                item['json_read_error'] = str(exc).split('\n')[0]
            rows.append(item)
        self.api_raw[:] = []
        return rows


def is_external_console_noise(item):
    loc = ((item.get('location') or {}).get('url') or '').lower()
    text = (item.get('text') or '').lower()
    hay = loc + '\n' + text
    if any(host in hay for host in EXTERNAL_NOISE_HOSTS):
        return True
    if 'err_name_not_resolved' in hay and '127.0.0.1' not in hay:
        return True
    return False


def split_console(items):
    errors, noise = [], []
    for item in items:
        if item.get('type') != 'error':
            continue
        if is_external_console_noise(item):
            noise.append(item)
        else:
            errors.append(item)
    return errors, noise


def split_pageerrors(items):
    errors, noise = [], []
    for item in items:
        msg = item.get('message', '')
        if 'ERR_NAME_NOT_RESOLVED' in msg:
            noise.append(item)
        else:
            errors.append(item)
    return errors, noise


def login(page, base):
    page.goto(base + '/', wait_until='domcontentloaded', timeout=10000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(250)
    if page.locator('.fn-device-type').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(350)
    page.locator('a.url').first.click()
    page.wait_for_timeout(600)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    for _ in range(4):
        if not page.locator('.layui-layer').count():
            break
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(250)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2400)


def wait_game_ready(page, gid, timeout=10):
    deadline = time.time() + timeout
    last = ''
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                actual = fr.evaluate('window.Global && window.Global.GameId || null')
                if str(actual) == str(gid) and ('GameId=%s' % gid) in fr.url:
                    return fr
            except Exception as exc:
                last = str(exc).split('\n')[0]
        time.sleep(0.25)
    raise TimeoutError('等待游戏 iframe GameId=%s 超时%s' % (gid, ('：' + last) if last else ''))


def wait_module(page, module_id, timeout=7):
    deadline = time.time() + timeout
    last_fr = frame(page)
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            last_fr = fr
            try:
                ok = fr.evaluate('(mid)=>!!document.getElementById(mid)', module_id)
                if ok:
                    return fr
            except Exception:
                pass
        time.sleep(0.25)
    raise TimeoutError('等待模块 #%s 超时' % module_id)


def switch_game(page, gid):
    loc = page.locator('#lottery_list a.item[id="%s"]' % gid)
    if not loc.count():
        raise RuntimeError('shell 游戏入口不存在：%s' % gid)
    was_visible = loc.first.is_visible()
    used_more_menu = False
    if not was_visible:
        page.locator('#lottery_list .link-more').hover()
        page.wait_for_timeout(350)
        used_more_menu = True
    loc.first.click(timeout=5000)
    fr = wait_game_ready(page, gid)
    page.wait_for_timeout(700)
    return fr, {'result': 'passed', 'initially_visible': was_visible, 'used_more_menu': used_more_menu, 'frame_url': fr.url}


def open_account_history(page):
    page.locator('#nav a[href="#!history"]').first.click(timeout=5000)
    fr = wait_module(page, 'history')
    page.wait_for_timeout(500)
    return fr


def extract_history_rows(fr):
    return safe_eval(fr, '''()=>Array.from(document.querySelectorAll('#wrap_data table tbody tr')).map(tr=>{
        const a=tr.querySelector('a[href*="history.date"]');
        return {text:tr.innerText||'', href:a?a.getAttribute('href'):null, cls:tr.className||''};
    })''', []) or []


def extract_route_links(fr):
    rows = safe_eval(fr, '''()=>Array.from(document.querySelectorAll('#tbody a')).map(a=>({
        text:(a.innerText||'').trim(),
        href:a.getAttribute('href')||'',
        row:a.closest('tr')?(a.closest('tr').innerText||''):''
    }))''', []) or []
    for row in rows:
        row['params'] = hash_params(row.get('href'))
    return rows


def click_exact_href(fr, href):
    loc = fr.locator('a[href="%s"]' % css_attr(href))
    if not loc.count():
        raise RuntimeError('找不到真实生成的锚点：%s' % href)
    loc.first.click(timeout=5000)


def choose_date_row(rows):
    candidates = []
    for row in rows:
        href = row.get('href') or ''
        if 'history.date' not in href:
            continue
        cells = (row.get('text') or '').split('\t')
        try:
            count = int(cells[1])
        except Exception:
            count = 0
        item = dict(row)
        item['bet_count'] = count
        item['params'] = hash_params(href)
        candidates.append(item)
    for row in candidates:
        if row['bet_count'] > 0:
            return row, candidates
    return (candidates[0] if candidates else None), candidates


def capture_route(page, fr, key, recorder, outdir, context=None, attempted=True, skip_reason=None):
    module_id = MODULE_IDS.get(key, '')
    body_text = safe_eval(fr, 'document.body?document.body.innerText:""', '') or ''
    textlen = safe_eval(fr, 'document.body?document.body.innerText.length:0', 0) or 0
    module_text = ''
    if module_id:
        module_text = safe_eval(fr, '(mid)=>{const x=document.getElementById(mid);return x?x.innerText:""}', '') or ''
    shot_name = key + '.png'
    shot_error = None
    try:
        page.screenshot(path=str(outdir / shot_name), full_page=True, timeout=6000)
    except Exception as exc:
        shot_error = str(exc).split('\n')[0]
    pe, pe_noise = split_pageerrors(recorder.pageerrors)
    ce, ce_noise = split_console(recorder.console)
    bad = list(recorder.bad)
    template_error = bool('Template Error' in body_text or '{{' in module_text or '{template' in body_text.lower())
    hard_error = bool(template_error or pe or ce or bad)
    state = {
        'route': key,
        'attempted': attempted,
        'result': 'passed',
        'runtime_result': 'passed',
        'url': fr.url if fr else '',
        'hash': safe_eval(fr, 'location.hash', '') or '',
        'textlen': textlen,
        'key_text': (module_text or body_text)[:600],
        'module_id': module_id,
        'module_present': bool(module_text),
        'template_error': template_error,
        'pageerrors': pe,
        'console_errors': ce,
        'external_noise': {'pageerrors': pe_noise, 'console_errors': ce_noise},
        'bad': bad,
        'api_responses': recorder.drain_api(),
        'screenshot': shot_name,
        'context': context or {},
    }
    if skip_reason:
        state['result'] = 'skipped_no_context'
        state['runtime_result'] = 'not_attempted'
        state['skip_reason'] = skip_reason
    elif hard_error:
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
    if shot_error:
        state['screenshot_error'] = shot_error
    return state


def perform_click_route(page, key, module_id, href, recorder, outdir, context):
    recorder.clear()
    fr = frame(page)
    action_error = None
    try:
        click_exact_href(fr, href)
        fr = wait_module(page, module_id)
        page.wait_for_timeout(550)
    except Exception as exc:
        action_error = str(exc).split('\n')[0]
        fr = frame(page)
    state = capture_route(page, fr, key, recorder, outdir, context=context, attempted=True)
    if action_error:
        state['action_error'] = action_error
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
    return state, frame(page)


def skip_route(page, key, recorder, outdir, reason, context=None):
    recorder.clear()
    return capture_route(page, frame(page), key, recorder, outdir, context=context or {}, attempted=False, skip_reason=reason)


def link_sets(links, gid):
    detail = [x for x in links if x.get('href', '').startswith('#!history.detail')]
    period = [x for x in links if x.get('href', '').startswith('#!history.period')]
    target_detail = [x for x in detail if (x.get('params') or {}).get('gameid') == str(gid)]
    target_period = [x for x in period if (x.get('params') or {}).get('gameid') == str(gid)]
    all_ids = sorted({(x.get('params') or {}).get('gameid', '') for x in detail + period if (x.get('params') or {}).get('gameid')})
    return detail, period, target_detail, target_period, all_ids


def verify_game(page, recorder, gid):
    outdir = OUT_BASE / ('context-member-%s' % gid)
    outdir.mkdir(parents=True, exist_ok=True)
    result = {
        'generated_at': iso_now(),
        'end': 'member',
        'base': BASE,
        'game_id': str(gid),
        'constraints': {'local_only': True, 'real_site_login': False, 'port_restart': False},
        'interpretation': 'result/runtime_result 仅表示本地路由运行时导航结果；business_state/context_result 才表示目标游戏业务上下文是否成立',
        'routes': {},
        'evidence_dir': str(outdir.relative_to(ROOT)),
    }
    try:
        fr, switch_info = switch_game(page, gid)
    except Exception as exc:
        result['game_switch'] = {'result': 'failed', 'error': str(exc).split('\n')[0]}
        result['summary'] = {'passed': 0, 'failed': 3, 'skipped_no_context': 0, 'fatal': '游戏切换失败，未进入账户历史'}
        (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return result
    result['game_switch'] = switch_info

    recorder.clear()
    try:
        fr = open_account_history(page)
        home_error = None
    except Exception as exc:
        fr = frame(page)
        home_error = str(exc).split('\n')[0]
    home = capture_route(page, fr, 'history.home', recorder, outdir, context={'source': 'shell #nav 账户历史'})
    if home_error:
        home['action_error'] = home_error
        home['result'] = 'failed'
        home['runtime_result'] = 'failed'
    result['history_home'] = home
    if home['result'] == 'failed':
        result['routes']['history.date'] = skip_route(page, 'history.date', recorder, outdir, '账户历史首页未能渲染，无法获得真实日期上下文')
        result['routes']['history.period'] = skip_route(page, 'history.period', recorder, outdir, '账户历史首页未能渲染，无法获得真实期数上下文')
        result['routes']['history.detail'] = skip_route(page, 'history.detail', recorder, outdir, '账户历史首页未能渲染，无法获得真实明细上下文')
        finalize(result)
        (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return result

    # 在游戏 iframe 的账户历史页内点击当前游戏过滤项，让后续链接携带前端生成的 gameid。
    recorder.clear()
    filter_error = None
    try:
        fr = frame(page)
        floc = fr.locator('#game_list .item[id="%s"]' % gid)
        if not floc.count():
            raise RuntimeError('账户历史游戏过滤项不存在：%s' % gid)
        floc.first.click(timeout=5000)
        deadline = time.time() + 5
        rows = []
        while time.time() < deadline:
            page.wait_for_timeout(250)
            fr = frame(page)
            rows = extract_history_rows(fr)
            if any((hash_params(x.get('href')).get('gameid') == str(gid)) for x in rows if x.get('href')):
                break
    except Exception as exc:
        filter_error = str(exc).split('\n')[0]
        rows = extract_history_rows(frame(page))
    filter_state = capture_route(page, frame(page), 'history.filter', recorder, outdir, context={'source': '账户历史 #game_list 当前游戏过滤', 'gameid': str(gid)})
    filter_state['rows'] = rows
    if filter_error:
        filter_state['action_error'] = filter_error
        filter_state['result'] = 'failed'
        filter_state['runtime_result'] = 'failed'
    result['history_filter'] = filter_state

    pick, candidates = choose_date_row(rows)
    result['date_candidates'] = [
        {'text': x.get('text'), 'href': x.get('href'), 'bet_count': x.get('bet_count'), 'params': x.get('params')}
        for x in candidates
    ]
    if not pick:
        reason = '账户历史没有可点击的日期链接，无法获得真实 date 上下文'
        result['routes']['history.date'] = skip_route(page, 'history.date', recorder, outdir, reason)
        result['routes']['history.period'] = skip_route(page, 'history.period', recorder, outdir, reason)
        result['routes']['history.detail'] = skip_route(page, 'history.detail', recorder, outdir, reason)
        finalize(result)
        (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return result

    date_context = dict(pick.get('params') or {})
    date_context.update({'source': '账户历史日期锚点', 'anchor_text': (pick.get('text') or '')[:120], 'bet_count_in_history_row': pick.get('bet_count')})
    date_state, fr = perform_click_route(page, 'history.date', 'history_date', pick['href'], recorder, outdir, date_context)
    links = extract_route_links(fr)
    detail_links, period_links, target_detail, target_period, all_ids = link_sets(links, gid)
    date_state['summary_links'] = {
        'detail_count': len(detail_links), 'period_count': len(period_links),
        'target_detail_count': len(target_detail), 'target_period_count': len(target_period),
        'visible_gameids': all_ids,
    }
    if target_period or target_detail:
        date_state['business_state'] = 'target_game_rows_present'
        date_state['context_result'] = 'target_game_context_found'
    elif all_ids:
        date_state['business_state'] = 'no_target_game_rows_other_games_visible'
        date_state['context_result'] = 'target_game_context_missing_other_game_rows_visible'
        warning = '按日汇总可见明细/期数入口属于其他游戏 %s；未借用这些入口冒充游戏 %s 上下文' % (','.join(all_ids), gid)
        date_state.setdefault('warnings', []).append(warning)
        result['data_isolation_warning'] = warning
    else:
        date_state['business_state'] = 'empty_or_no_detail_period_entry'
        date_state['context_result'] = 'no_detail_period_entry'
    if '暂无数据' in date_state.get('key_text', ''):
        date_state['empty_state_visible'] = True
    result['routes']['history.date'] = date_state

    if not target_period:
        reason = '按日汇总中没有 gameid=%s 的“按期数查看”入口' % gid
        if all_ids:
            reason += '；页面仅有其他游戏 %s 的入口，按工单不伪造目标游戏上下文' % ','.join(all_ids)
        result['routes']['history.period'] = skip_route(page, 'history.period', recorder, outdir, reason, context={'required_gameid': str(gid), 'date': date_context.get('date')})
        result['routes']['history.detail'] = skip_route(page, 'history.detail', recorder, outdir, '未能进入目标游戏按期汇总，因此没有真实注单明细入口', context={'required_gameid': str(gid), 'date': date_context.get('date')})
        finalize(result)
        (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return result

    psel = target_period[0]
    period_context = dict(psel.get('params') or {})
    period_context.update({'source': '按日汇总“按期数查看”锚点', 'anchor_text': psel.get('text'), 'row_text': psel.get('row', '')[:180]})
    period_state, fr = perform_click_route(page, 'history.period', 'history_period', psel['href'], recorder, outdir, period_context)
    period_links_raw = extract_route_links(fr)
    detail_candidates = [x for x in period_links_raw if x.get('href', '').startswith('#!history.detail') and (x.get('params') or {}).get('gameid') == str(gid)]
    period_state['detail_entry_count'] = len(detail_candidates)
    if detail_candidates:
        period_state['business_state'] = 'target_game_period_rows_present'
        period_state['context_result'] = 'target_game_context_found'
    elif '暂无数据' in period_state.get('key_text', ''):
        period_state['business_state'] = 'empty_state_visible'
        period_state['context_result'] = 'empty_state'
    else:
        period_state['business_state'] = 'no_detail_entry'
        period_state['context_result'] = 'no_detail_entry'
    result['routes']['history.period'] = period_state

    if not detail_candidates:
        result['routes']['history.detail'] = skip_route(page, 'history.detail', recorder, outdir, '按期汇总中没有 gameid=%s 的注单明细链接' % gid, context={'required_gameid': str(gid), 'date': period_context.get('date')})
    else:
        dsel = detail_candidates[0]
        detail_context = dict(dsel.get('params') or {})
        detail_context.update({'source': '按期汇总行内日期锚点', 'anchor_text': dsel.get('text'), 'row_text': dsel.get('row', '')[:180]})
        detail_state, fr = perform_click_route(page, 'history.detail', 'history_detail', dsel['href'], recorder, outdir, detail_context)
        detail_state['business_state'] = 'target_game_detail_rendered' if detail_state['result'] == 'passed' else 'render_failed'
        detail_state['context_result'] = 'target_game_context_found' if detail_state['result'] == 'passed' else 'render_failed'
        result['routes']['history.detail'] = detail_state

    finalize(result)
    (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def finalize(result):
    counts = {'passed': 0, 'failed': 0, 'skipped_no_context': 0}
    for key in ('history.date', 'history.period', 'history.detail'):
        state = result.get('routes', {}).get(key)
        if not state:
            counts['failed'] += 1
            continue
        counts[state.get('result', 'failed')] = counts.get(state.get('result', 'failed'), 0) + 1
    result['summary'] = counts
    result['summary_semantics'] = 'passed/failed 是本地运行时导航结果；skipped_no_context 表示真实 UI 缺少目标游戏上下文入口，不按本地硬缺陷计数'


def main():
    started = time.time()
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1650, 'height': 950}, ignore_https_errors=True).new_page()
        recorder = Recorder(page, BASE)
        login(page, BASE)
        recorder.clear()
        for gid in GAMES:
            print('开始验证游戏 %s' % gid, flush=True)
            try:
                results[str(gid)] = verify_game(page, recorder, gid)
                sm = results[str(gid)].get('summary', {})
                print('完成游戏 %s：%s' % (gid, json.dumps(sm, ensure_ascii=False)), flush=True)
            except Exception as exc:
                outdir = OUT_BASE / ('context-member-%s' % gid)
                outdir.mkdir(parents=True, exist_ok=True)
                results[str(gid)] = {
                    'generated_at': iso_now(), 'end': 'member', 'base': BASE, 'game_id': str(gid),
                    'fatal_error': str(exc).split('\n')[0],
                    'summary': {'passed': 0, 'failed': 3, 'skipped_no_context': 0},
                }
                (outdir / 'result.json').write_text(json.dumps(results[str(gid)], ensure_ascii=False, indent=2), encoding='utf-8')
                print('游戏 %s 发生未捕获错误：%s' % (gid, results[str(gid)]['fatal_error']), flush=True)
        browser.close()
    table = []
    for gid in GAMES:
        r = results.get(str(gid), {})
        row = {'game_id': str(gid), 'summary': r.get('summary', {})}
        for key in ('history.date', 'history.period', 'history.detail'):
            st = (r.get('routes') or {}).get(key) or {}
            row[key] = {
                'result': st.get('result', 'missing'),
                'runtime_result': st.get('runtime_result'),
                'context_result': st.get('context_result'),
                'business_state': st.get('business_state'),
                'textlen': st.get('textlen'),
                'skip_reason': st.get('skip_reason'),
            }
        table.append(row)
    print(json.dumps({'elapsed_seconds': round(time.time() - started, 2), 'games': table}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
