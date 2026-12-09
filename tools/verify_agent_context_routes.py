#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 9 游戏账户/注单上下文路由验证。

只访问本地代理端 127.0.0.1:18083，不登录真实站、不重启服务。
路径遵循真实用户操作：shell 切游戏 -> 外层“账户管理” -> 第一行“修改” ->
“退水设定”；外层“即时注单” -> 行内注额入口 -> 注单明细 dialog。
不直接拼上下文 hash，也不伪造缺失的账户行/注单行。
"""
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
BASE = local_sim_harness.base_url('agent')
OUT_BASE = ROOT / 'capture-evidence/local-verification'
GAMES = [int(x) for x in sys.argv[1:]] or [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
API_MARKERS = (
    '/Member/GetMemberList',
    '/Member/GetLowerMemberCount',
    '/Member/GetMemberSetting',
    '/Member/GetMemberQuickLimitWater',
    '/Monitor/GetPageInit',
    '/Monitor/GetPageRefresh',
    '/Monitor/GetBetList',
    '/SystemLog/GetOddsChangeMarquee',
)
EXTERNAL_NOISE_HOSTS = ('hinet.net', 'baidu.com')
EXPECTED_UPSTREAM_404_PATHS = (
    '/SystemLog/GetOddsChangeMarquee',
    '/Htmls/Report/betpackagelist.html',
    '/Htmls/Monitor/zongh.html',
)
MODULE_IDS = {
    'account.list': 'account',
    'account.account_basic': 'account_basic',
    'account.account_returnwater': 'account_returnwater',
    'monitor': 'monitor',
    'monitor.detail': 'betdetail',
}
SHOT_NAMES = {
    'account.list': 'account-list.png',
    'account.account_basic': 'account-basic.png',
    'account.account_returnwater': 'account-returnwater.png',
    'monitor': 'monitor.png',
    'monitor.detail': 'monitor-detail.png',
}
REQUIRED_DETAIL_HEADERS = ['注单ID', '盘口', '投注选项', '日期/时间', '会员', '下注金额', '赔率', '退水(%)', '您的结果', '补货', '下注状况']


def iso_now():
    return datetime.now().isoformat(timespec='seconds')


def hash_params(href):
    if not href or '?' not in href:
        return {}
    return dict(parse_qsl(href.split('?', 1)[1], keep_blank_values=True))


def norm_path(url):
    path = urlsplit(url).path
    return re.sub(r'^/\(S\([^)]+\)\)', '', path)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def safe_eval(fr, expression, default=None, arg=None):
    if not fr:
        return default
    try:
        if arg is not None:
            return fr.evaluate(expression, arg)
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
            out['data_keys'] = sorted(data.keys())[:30]
            for key in ('RecordCount', 'PageIndex', 'PageSize', 'PageCount'):
                if key in data:
                    out[key.lower()] = data.get(key)
            for key in ('MemberList', 'BetList', 'DataList', 'LimitWaterSetting', 'EarnWaterHandicap', 'MemberAvailableGames'):
                if isinstance(data.get(key), list):
                    out[key.lower() + '_len'] = len(data[key])
            if isinstance(data.get('SearchModel'), dict):
                sm = data['SearchModel']
                out['search_model'] = {k: sm.get(k) for k in ('PageIndex', 'PageSize', 'RecordCount') if k in sm}
            if isinstance(data.get('Condition'), dict):
                cond = data['Condition']
                out['condition'] = {k: cond.get(k) for k in ('PageIndex', 'PageSize', 'RecordCount', 'PageCount') if k in cond}
            if isinstance(data.get('MainData'), dict):
                md = data['MainData']
                out['maindata_keys'] = sorted(md.keys())[:20]
                if isinstance(md.get('OddsData'), list):
                    out['oddsdata_len'] = len(md['OddsData'])
        elif isinstance(data, list):
            out['data_list_len'] = len(data)
        elif data is not None:
            out['data_preview'] = str(data)[:180]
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


def is_expected_upstream_404(item):
    if int(item.get('status') or 0) != 404:
        return False
    path = norm_path(item.get('url') or '')
    return any(path.endswith(x) for x in EXPECTED_UPSTREAM_404_PATHS)


def split_bad(items):
    bad, expected = [], []
    for item in items:
        if is_expected_upstream_404(item):
            expected.append(item)
        else:
            bad.append(item)
    return bad, expected


def split_console(items, expected_bad):
    errors, noise = [], []
    expected_paths = [norm_path(x.get('url') or '') for x in expected_bad]
    for item in items:
        if item.get('type') != 'error':
            continue
        loc = ((item.get('location') or {}).get('url') or '')
        locp = norm_path(loc) if loc else ''
        expected_hit = any(lp and (lp in locp or locp.endswith(lp)) for lp in expected_paths)
        if is_external_console_noise(item) or expected_hit:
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
    page.fill('input[name=account]', 'zzkk688888')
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


def layer_snapshot(page):
    script = '''()=>Array.from(document.querySelectorAll('.layui-layer')).map(x=>({
        text:(x.innerText||'').trim().slice(0,500),
        cls:x.className||'',
        display:getComputedStyle(x).display,
        visible:!!(x.offsetWidth||x.offsetHeight),
        close_count:x.querySelectorAll('.layui-layer-close').length,
        button_count:x.querySelectorAll('.layui-layer-btn0').length,
        shade_count:document.querySelectorAll('.layui-layer-shade').length
    }))'''
    out = {'page': [], 'game_frame': []}
    try:
        out['page'] = page.evaluate(script)
    except Exception:
        pass
    fr = frame(page)
    if fr:
        try:
            out['game_frame'] = fr.evaluate(script)
        except Exception:
            pass
    return out


def dismiss_layers(page):
    """按真实用户方式关闭 blocking 弹窗；返回已关闭弹窗文本。"""
    dismissed = []
    for _ in range(6):
        closed = False
        scopes = [page]
        fr = frame(page)
        if fr:
            scopes.append(fr)
        for scope in scopes:
            try:
                layers = scope.locator('.layui-layer:visible')
                count = layers.count()
            except Exception:
                continue
            for idx in range(count):
                layer = layers.nth(idx)
                try:
                    text = layer.inner_text(timeout=800)
                except Exception:
                    text = ''
                btn = layer.locator('.layui-layer-btn0').first
                if not btn.count():
                    btn = layer.locator('.layui-layer-close').first
                if not btn.count():
                    continue
                try:
                    btn.click(timeout=1500)
                    closed = True
                    dismissed.append((text or '').strip()[:300])
                    page.wait_for_timeout(250)
                except Exception:
                    pass
        if not closed:
            break
    return [x for x in dismissed if x]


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
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                if fr.evaluate('(mid)=>!!document.getElementById(mid)', module_id):
                    return fr
            except Exception:
                pass
        time.sleep(0.25)
    raise TimeoutError('等待模块 #%s 超时' % module_id)


def wait_module_or_alert(page, module_id, timeout=7):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                if fr.evaluate('(mid)=>!!document.getElementById(mid)', module_id):
                    return 'module', fr
            except Exception:
                pass
        try:
            if page.locator('.layui-layer:visible').count():
                return 'page_alert', frame(page)
        except Exception:
            pass
        if fr:
            try:
                if fr.locator('.layui-layer:visible').count():
                    return 'frame_alert', fr
            except Exception:
                pass
        time.sleep(0.25)
    return 'timeout', frame(page)


def switch_game(page, gid):
    pre_dismissed = dismiss_layers(page)
    loc = page.locator('#lottery_list a.item[gameid="%s"]' % gid)
    if not loc.count():
        raise RuntimeError('shell 游戏入口不存在：%s' % gid)
    was_visible = loc.first.is_visible()
    used_more_menu = False
    if not was_visible:
        page.locator('#lottery_list .link-more').hover()
        page.wait_for_timeout(450)
        used_more_menu = True
    loc.first.click(timeout=5000)
    fr = wait_game_ready(page, gid)
    page.wait_for_timeout(900)
    post_dismissed = dismiss_layers(page)
    fr = frame(page) or fr
    return fr, {
        'result': 'passed',
        'initially_visible': was_visible,
        'used_more_menu': used_more_menu,
        'frame_url': fr.url if fr else '',
        'pre_switch_dismissed_alerts': pre_dismissed,
        'post_switch_dismissed_alerts': post_dismissed,
    }


def capture_state(page, fr, key, recorder, outdir, context=None, attempted=True, skip_reason=None, extra=None, module_required=True):
    fr = frame(page) or fr
    module_id = MODULE_IDS.get(key, '')
    body_text = safe_eval(fr, 'document.body?document.body.innerText:""', '') or ''
    textlen = safe_eval(fr, 'document.body?document.body.innerText.length:0', 0) or 0
    module_present = bool(safe_eval(fr, '(mid)=>!!document.getElementById(mid)', False, arg=module_id)) if module_id else False
    module_text = safe_eval(fr, '(mid)=>{const x=document.getElementById(mid);return x?x.innerText:""}', '', arg=module_id) if module_id else ''
    shot_name = SHOT_NAMES.get(key, key.replace('.', '-') + '.png')
    if skip_reason:
        shot_name = key.replace('.', '-') + '-skipped.png'
    shot_error = None
    try:
        page.screenshot(path=str(outdir / shot_name), full_page=True, timeout=6000)
    except Exception as exc:
        shot_error = str(exc).split('\n')[0]
    pe, pe_noise = split_pageerrors(recorder.pageerrors)
    bad, expected_bad = split_bad(recorder.bad)
    ce, ce_noise = split_console(recorder.console, expected_bad)
    template_error = bool('Template Error' in body_text or '{{' in module_text or '{template' in body_text.lower())
    missing_module = bool(attempted and module_required and module_id and not module_present)
    hard_error = bool(template_error or pe or ce or bad or missing_module)
    state = {
        'route': key,
        'attempted': attempted,
        'result': 'passed',
        'runtime_result': 'passed',
        'url': fr.url if fr else '',
        'hash': safe_eval(fr, 'location.hash', '') or '',
        'textlen': textlen,
        'key_text': (module_text or body_text)[:700],
        'module_id': module_id,
        'module_present': module_present,
        'template_error': template_error,
        'pageerrors': pe,
        'console_errors': ce,
        'external_noise': {'pageerrors': pe_noise, 'console_errors': ce_noise},
        'bad': bad,
        'expected_upstream404': expected_bad,
        'api_responses': recorder.drain_api(),
        'layers': layer_snapshot(page),
        'screenshot': shot_name,
        'context': context or {},
    }
    if extra:
        state.update(extra)
    if skip_reason:
        state['result'] = 'skipped_with_reason'
        state['runtime_result'] = 'not_attempted'
        state['skip_reason'] = skip_reason
    elif hard_error:
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
        reasons = []
        if missing_module:
            reasons.append('目标模块 #%s 未渲染' % module_id)
        if template_error:
            reasons.append('页面出现 Template Error/未渲染模板标记')
        if pe:
            reasons.append('存在 pageerror')
        if ce:
            reasons.append('存在本地 console error')
        if bad:
            reasons.append('存在本地 4xx/5xx 响应')
        state['failure_reasons'] = reasons
    if shot_error:
        state['screenshot_error'] = shot_error
    return state


def skip_route(page, key, recorder, outdir, reason, context=None):
    recorder.clear()
    return capture_state(page, frame(page), key, recorder, outdir, context=context or {}, attempted=False, skip_reason=reason)


def api_business_note(state, marker):
    rows = [x for x in state.get('api_responses', []) if marker in x.get('url', '')]
    if not rows:
        return
    row = rows[-1]
    state['business_api'] = row
    status = row.get('json_status')
    if status not in (None, 1):
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
        state.setdefault('failure_reasons', []).append('%s 返回 Status=%s：%s' % (marker, status, row.get('data_preview') or row.get('json_read_error') or '业务错误'))


def extract_element_counts(fr):
    return safe_eval(fr, '''()=>({
        inputs:document.querySelectorAll('input').length,
        selects:document.querySelectorAll('select').length,
        tables:document.querySelectorAll('table').length,
        buttons:document.querySelectorAll('input[type=button],input[type=submit],button').length,
        module_count:document.querySelectorAll('[name=module]').length
    })''', {}) or {}


def extract_account_list(fr):
    rows = safe_eval(fr, '''()=>Array.from(document.querySelectorAll('#tbody > tr')).map((tr,i)=>({
        index:i,
        text:(tr.innerText||'').trim().slice(0,260),
        edit_links:Array.from(tr.querySelectorAll('a[href*="account.account_basic"]')).map(a=>({
            text:(a.innerText||'').trim(),
            href:a.getAttribute('href')||''
        }))
    }))''', []) or []
    links = []
    for row in rows:
        for link in row.get('edit_links') or []:
            item = dict(link)
            item['row_index'] = row.get('index')
            item['row_text'] = row.get('text')
            item['params'] = hash_params(item.get('href'))
            links.append(item)
    return rows, links


def extract_monitor_entries(fr):
    rows = safe_eval(fr, '''()=>Array.from(document.querySelectorAll('tr[name=betno]')).map((tr,i)=>{
        const a=tr.querySelector('.fn-view-detail');
        const txt=a?(a.innerText||'').trim():'';
        const num=parseFloat((txt||'0').replace(/,/g,''))||0;
        return {anchor_index:i,betno:tr.id||tr.getAttribute('_id')||'',market_type:tr.getAttribute('marketType')||'',amount_text:txt,amount:num,row_text:(tr.innerText||'').trim().slice(0,220),has_entry:!!a};
    }).filter(x=>x.has_entry)''', []) or []
    return rows


def extract_betdetail(fr):
    return safe_eval(fr, '''()=>{
        const mod=document.getElementById('betdetail');
        const pagination=document.getElementById('pagination_betlist');
        const rows=Array.from(document.querySelectorAll('#bd_betdetail tbody tr'));
        const headers=Array.from(document.querySelectorAll('#bd_betdetail thead th')).map(x=>(x.innerText||'').trim()).filter(Boolean);
        const rowTexts=rows.map(tr=>(tr.innerText||'').trim()).filter(Boolean);
        const dataRows=rowTexts.filter(x=>x.indexOf('暂无数据')===-1);
        return {
            module_present:!!mod,
            pagination_text:pagination?(pagination.innerText||'').trim():'',
            headers:headers,
            row_count:rows.length,
            data_row_count:dataRows.length,
            empty_state_visible:rowTexts.some(x=>x.indexOf('暂无数据')!==-1),
            first_rows:rowTexts.slice(0,3).map(x=>x.slice(0,300)),
            total_text:(document.querySelector('#bd_betdetail tfoot')||{innerText:''}).innerText.trim()
        };
    }''', {}) or {}


def enrich_form_state(state, fr):
    counts = extract_element_counts(fr)
    state['element_counts'] = counts
    if state.get('route') == 'account.account_returnwater':
        state['returnwater_games'] = safe_eval(fr, '''()=>Array.from(document.querySelectorAll('select.fn-changeGame option')).map(o=>({
            value:o.value,text:(o.innerText||'').trim(),selected:o.selected
        }))''', []) or []
        state['limit_rows'] = safe_eval(fr, 'document.querySelectorAll("#bd_limitwater tr.fn-change-value").length', 0) or 0
        state['limit_row_texts'] = safe_eval(fr, '''()=>Array.from(document.querySelectorAll('#bd_limitwater tr.fn-change-value')).slice(0,5).map(tr=>(tr.innerText||'').trim().slice(0,220))''', []) or []
    if state.get('route') == 'account.account_basic':
        state['memberid_input_present'] = bool(safe_eval(fr, '!!document.querySelector("[name=MemberId], [name=memberid]")', False))


def click_shell_menu(page, name, module_id):
    last_error = None
    dismissed = []
    for attempt in range(2):
        try:
            page.locator('#nav a[name="%s"]' % name).first.click(timeout=5000)
            outcome, fr = wait_module_or_alert(page, module_id, timeout=7)
            page.wait_for_timeout(550)
            return fr, None, outcome, dismissed
        except Exception as exc:
            last_error = str(exc).split('\n')[0]
            dismissed.extend(dismiss_layers(page))
    return frame(page), last_error, 'click_failed', dismissed


def perform_click_route(page, key, module_id, selector, index, recorder, outdir, context):
    recorder.clear()
    click_error = None
    wait_error = None
    outcome = 'not_clicked'
    dismissed_before_retry = []
    for attempt in range(2):
        fr = frame(page)
        try:
            loc = fr.locator(selector).nth(index)
            loc.click(timeout=5000)
            click_error = None
            break
        except Exception as exc:
            click_error = str(exc).split('\n')[0]
            dismissed_before_retry.extend(dismiss_layers(page))
    if click_error is None:
        outcome, fr = wait_module_or_alert(page, module_id, timeout=7)
        page.wait_for_timeout(650)
        if outcome == 'timeout':
            wait_error = '等待模块 #%s 或业务错误弹窗超时' % module_id
    fr = frame(page)
    state = capture_state(page, fr, key, recorder, outdir, context=context, attempted=True)
    state['click_outcome'] = outcome
    if dismissed_before_retry:
        state['dismissed_before_click_retry'] = dismissed_before_retry
    if click_error:
        state['action_error'] = click_error
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
        state.setdefault('failure_reasons', []).append('真实点击失败：%s' % click_error)
    if wait_error:
        state['wait_error'] = wait_error
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
        state.setdefault('failure_reasons', []).append(wait_error)
    return state, frame(page)


def validate_betdetail_state(state):
    detail = state.get('betdetail') or {}
    missing = []
    headers = detail.get('headers') or []
    for header in REQUIRED_DETAIL_HEADERS:
        if header not in headers:
            missing.append('缺少表头字段：%s' % header)
    if not detail.get('pagination_text'):
        missing.append('分页文本为空')
    state['required_header_check'] = {
        'required': REQUIRED_DETAIL_HEADERS,
        'actual': headers,
        'missing': [x.replace('缺少表头字段：', '') for x in missing if x.startswith('缺少表头字段')],
    }
    rows = [x for x in state.get('api_responses', []) if '/Monitor/GetBetList' in x.get('url', '')]
    if rows:
        state['betlist_api'] = rows[-1]
        query = dict(parse_qsl(urlsplit(rows[-1].get('url') or '').query, keep_blank_values=True))
        clicked_betno = str((state.get('context') or {}).get('betno') or '')
        if clicked_betno:
            state['betlist_request_matches_clicked_betno'] = query.get('betNo') == clicked_betno
            if query.get('betNo') != clicked_betno:
                missing.append('GetBetList 请求 betNo=%s 与点击行 betno=%s 不一致' % (query.get('betNo'), clicked_betno))
        if rows[-1].get('json_status') != 1:
            missing.append('GetBetList 返回 Status=%s：%s' % (rows[-1].get('json_status'), rows[-1].get('data_preview') or '业务错误'))
    else:
        missing.append('未观察到 /Monitor/GetBetList 响应')
    alert_texts = []
    for scope in ('page', 'game_frame'):
        for layer in (state.get('layers') or {}).get(scope) or []:
            text = (layer.get('text') or '').replace('\n', ' / ').strip()
            cls = layer.get('cls') or ''
            if layer.get('visible') and text and 'layui-layer-dialog' in cls:
                alert_texts.append(text)
    if alert_texts:
        state['visible_alert_text'] = alert_texts[0]
        missing.append('页面弹出业务错误/提示：%s' % alert_texts[0][:160])
    if missing:
        state['result'] = 'failed'
        state['runtime_result'] = 'failed'
        state.setdefault('failure_reasons', []).extend(missing)
    elif state.get('result') == 'passed':
        state['business_state'] = 'dialog_rendered_with_pagination_and_required_headers'
        state['context_result'] = 'monitor_detail_context_rendered'


def finalize(result):
    counts = {'passed': 0, 'failed': 0, 'skipped_with_reason': 0}
    for key in ('account.account_basic', 'account.account_returnwater', 'monitor.detail'):
        state = result.get('routes', {}).get(key)
        if not state:
            counts['failed'] += 1
            continue
        counts[state.get('result', 'failed')] = counts.get(state.get('result', 'failed'), 0) + 1
    result['summary'] = counts
    result['summary_semantics'] = 'passed/failed 是本地真实点击路径运行时结果；skipped_with_reason 表示真实 UI 缺少上下文入口或前置页面失败，未伪造点击'


def verify_account_flow(page, recorder, gid, outdir, result):
    recorder.clear()
    fr, menu_error, outcome, dismissed = click_shell_menu(page, 'account.list', 'account')
    account_state = capture_state(page, fr, 'account.list', recorder, outdir, context={'source': '外层 shell“账户管理”菜单'})
    account_state['menu_click_outcome'] = outcome
    if dismissed:
        account_state['dismissed_alerts_before_menu'] = dismissed
    rows, links = extract_account_list(frame(page))
    account_state['account_rows_count'] = len(rows)
    account_state['edit_link_count'] = len(links)
    account_state['empty_state_visible'] = any('暂无数据' in (x.get('text') or '') for x in rows) or '暂无数据' in account_state.get('key_text', '')
    account_state['first_rows'] = rows[:3]
    api_business_note(account_state, '/Member/GetMemberList')
    if menu_error:
        account_state['action_error'] = menu_error
        account_state['result'] = 'failed'
        account_state['runtime_result'] = 'failed'
        account_state.setdefault('failure_reasons', []).append('点击外层“账户管理”失败：%s' % menu_error)
    result['account_list'] = account_state

    if account_state['result'] == 'failed':
        reason = '账户管理列表未能渲染，无法获得真实“修改”上下文'
        result['routes']['account.account_basic'] = skip_route(page, 'account.account_basic', recorder, outdir, reason)
        result['routes']['account.account_returnwater'] = skip_route(page, 'account.account_returnwater', recorder, outdir, reason)
        return

    if not links:
        reason = '账户管理列表没有可点击的“修改”入口（本游戏账户行数为 0 或仅显示暂无数据）'
        context = {'required_source': 'account.list 第一行“修改”', 'account_rows_count': len(rows), 'empty_state_visible': account_state.get('empty_state_visible')}
        result['routes']['account.account_basic'] = skip_route(page, 'account.account_basic', recorder, outdir, reason, context=context)
        result['routes']['account.account_returnwater'] = skip_route(page, 'account.account_returnwater', recorder, outdir, '未进入账户修改页，不能伪造退水设定上下文', context=context)
        return

    selected = next((x for x in links if x.get('text') == '修改'), links[0])
    selected_index = 0
    for i, item in enumerate(links):
        if item is selected:
            selected_index = i
            break
    basic_context = dict(selected.get('params') or {})
    basic_context.update({
        'source': '账户管理第一行“修改”锚点',
        'anchor_text': selected.get('text'),
        'row_text': (selected.get('row_text') or '')[:240],
        'href': selected.get('href'),
    })
    basic_state, fr = perform_click_route(page, 'account.account_basic', 'account_basic', 'a[href*="account.account_basic"]', selected_index, recorder, outdir, basic_context)
    enrich_form_state(basic_state, frame(page))
    api_business_note(basic_state, '/Member/GetMemberSetting')
    if basic_state.get('result') == 'passed':
        basic_state['business_state'] = 'account_basic_rendered'
        basic_state['context_result'] = 'account_context_found'
    result['routes']['account.account_basic'] = basic_state

    if basic_state['result'] != 'passed':
        result['routes']['account.account_returnwater'] = skip_route(page, 'account.account_returnwater', recorder, outdir, '账户修改页未通过运行时校验，不能继续伪造退水设定点击', context=basic_context)
        return

    fr = frame(page)
    if not fr or not fr.locator('.fn-go-returnwater').count():
        result['routes']['account.account_returnwater'] = skip_route(page, 'account.account_returnwater', recorder, outdir, '账户修改页没有可见“退水设定”入口', context=basic_context)
        return

    rw_context = dict(basic_context)
    rw_context.update({'source': '账户修改页“退水设定”按钮'})
    rw_state, fr = perform_click_route(page, 'account.account_returnwater', 'account_returnwater', '.fn-go-returnwater', 0, recorder, outdir, rw_context)
    enrich_form_state(rw_state, frame(page))
    api_business_note(rw_state, '/Member/GetMemberQuickLimitWater')
    if rw_state.get('result') == 'passed':
        rw_state['business_state'] = 'returnwater_rendered'
        rw_state['context_result'] = 'account_context_found'
    result['routes']['account.account_returnwater'] = rw_state


def verify_monitor_flow(page, recorder, gid, outdir, result):
    dismiss_layers(page)
    recorder.clear()
    fr, menu_error, outcome, dismissed = click_shell_menu(page, 'monitor', 'monitor')
    monitor_state = capture_state(page, fr, 'monitor', recorder, outdir, context={'source': '外层 shell“即时注单”菜单'})
    monitor_state['menu_click_outcome'] = outcome
    if dismissed:
        monitor_state['dismissed_alerts_before_menu'] = dismissed
    entries = extract_monitor_entries(frame(page))
    monitor_state['detail_entry_count'] = len(entries)
    monitor_state['first_detail_entries'] = entries[:5]
    api_business_note(monitor_state, '/Monitor/GetPageInit')
    if menu_error:
        monitor_state['action_error'] = menu_error
        monitor_state['result'] = 'failed'
        monitor_state['runtime_result'] = 'failed'
        monitor_state.setdefault('failure_reasons', []).append('点击外层“即时注单”失败：%s' % menu_error)
    result['monitor_home'] = monitor_state

    if monitor_state['result'] == 'failed':
        result['routes']['monitor.detail'] = skip_route(page, 'monitor.detail', recorder, outdir, '即时注单页面未能渲染，无法获得真实注单明细入口')
        return
    if not entries:
        result['routes']['monitor.detail'] = skip_route(page, 'monitor.detail', recorder, outdir, '即时注单页面没有 .fn-view-detail 注额入口，不能伪造点击', context={'detail_entry_count': 0})
        return

    nonzero = [x for x in entries if x.get('amount')]
    selected = nonzero[0] if nonzero else entries[0]
    detail_context = {
        'source': '即时注单行内 .fn-view-detail 注额入口',
        'betno': selected.get('betno'),
        'market_type': selected.get('market_type'),
        'amount_text': selected.get('amount_text'),
        'row_text': selected.get('row_text'),
        'selection_policy': 'first_nonzero_totalmoney' if nonzero else 'first_available_entry_all_amounts_zero',
    }
    detail_state, fr = perform_click_route(page, 'monitor.detail', 'betdetail', '.fn-view-detail', int(selected.get('anchor_index') or 0), recorder, outdir, detail_context)
    detail_state['betdetail'] = extract_betdetail(frame(page))
    validate_betdetail_state(detail_state)
    result['routes']['monitor.detail'] = detail_state
    closed = dismiss_layers(page)
    if closed:
        detail_state['post_capture_dismissed_layers'] = closed


def verify_game(page, recorder, gid):
    outdir = OUT_BASE / ('context-agent-%s' % gid)
    outdir.mkdir(parents=True, exist_ok=True)
    result = {
        'generated_at': iso_now(),
        'end': 'agent',
        'base': BASE,
        'game_id': str(gid),
        'constraints': {'local_only': True, 'real_site_login': False, 'port_restart': False, 'port': urlsplit(BASE).port},
        'interpretation': 'result/runtime_result 仅表示本地真实点击路径运行时结果；不声称上游成功 schema 已有真实证据',
        'routes': {},
        'evidence_dir': str(outdir.relative_to(ROOT)),
    }
    try:
        fr, switch_info = switch_game(page, gid)
    except Exception as exc:
        result['game_switch'] = {'result': 'failed', 'error': str(exc).split('\n')[0]}
        reason = '游戏切换失败，无法进入该游戏上下文'
        for key in ('account.account_basic', 'account.account_returnwater', 'monitor.detail'):
            result['routes'][key] = skip_route(page, key, recorder, outdir, reason)
        finalize(result)
        (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return result
    result['game_switch'] = switch_info
    verify_account_flow(page, recorder, gid, outdir, result)
    verify_monitor_flow(page, recorder, gid, outdir, result)
    finalize(result)
    (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def local_network_only(route, request):
    if request.url.startswith(BASE):
        route.continue_()
    else:
        route.abort()


def main():
    started = time.time()
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        context = browser.new_context(viewport={'width': 1650, 'height': 950}, ignore_https_errors=True)
        context.route('**/*', local_network_only)
        page = context.new_page()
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
                outdir = OUT_BASE / ('context-agent-%s' % gid)
                outdir.mkdir(parents=True, exist_ok=True)
                results[str(gid)] = {
                    'generated_at': iso_now(), 'end': 'agent', 'base': BASE, 'game_id': str(gid),
                    'fatal_error': str(exc).split('\n')[0],
                    'summary': {'passed': 0, 'failed': 3, 'skipped_with_reason': 0},
                }
                (outdir / 'result.json').write_text(json.dumps(results[str(gid)], ensure_ascii=False, indent=2), encoding='utf-8')
                print('游戏 %s 发生未捕获错误：%s' % (gid, results[str(gid)]['fatal_error']), flush=True)
        browser.close()
    table = []
    for gid in GAMES:
        r = results.get(str(gid), {})
        row = {'game_id': str(gid), 'summary': r.get('summary', {})}
        for key in ('account.account_basic', 'account.account_returnwater', 'monitor.detail'):
            st = (r.get('routes') or {}).get(key) or {}
            row[key] = {
                'result': st.get('result', 'missing'),
                'runtime_result': st.get('runtime_result'),
                'context_result': st.get('context_result'),
                'business_state': st.get('business_state'),
                'textlen': st.get('textlen'),
                'skip_reason': st.get('skip_reason'),
                'failure_reasons': st.get('failure_reasons'),
            }
        table.append(row)
    print(json.dumps({'elapsed_seconds': round(time.time() - started, 2), 'games': table}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
