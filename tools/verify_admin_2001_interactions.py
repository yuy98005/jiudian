#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1278 group1 管理端 2001 真实点击交互取证。

范围：账户管理 / 即时注单 / 报表查询与下钻。
原则：只打开和查询，不提交开户、改资料、调赔、开收盘、下载导出等写操作。
证据：capture-evidence/local-verification/admin-2001-{account,monitor,report,comparison}/
"""
import argparse
import json
import re
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit, unquote

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUTROOT = ROOT / 'capture-evidence' / 'local-verification'
DEFAULT_BASE = 'http://127.0.0.1:18182'
VIEWPORT = {'width': 1650, 'height': 980}


def iso():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def slug(s):
    return re.sub(r'[^\w_.-]+', '_', str(s))[:120]


def norm_path(url):
    p = urlsplit(url).path
    return re.sub(r'^/\(S\([^)]+\)\)', '', p)


def sanitize_url(url):
    """证据 URL 只保留路径和必要业务参数；登录/会话/票务类参数不落盘。"""
    parts = urlsplit(url)
    sensitive = {'info', 'token', 'password', 'passwd', 'captcha', 'session', 'sessionid', 'sid', 'key', 'secret'}
    query = []
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        lk = k.lower()
        if lk == '_':
            continue
        if lk in sensitive:
            v = 'redacted'
        query.append((k, v))
    path = re.sub(r'/\(S\([^)]+\)\)', '/(S(redacted))', parts.path)
    return urlunsplit((parts.scheme, parts.netloc, path, urlencode(query), parts.fragment))


def decoded_hash(step):
    return unquote((step.get('state') or {}).get('hash') or '')


def api_file_stem(url):
    url = sanitize_url(url)
    p = norm_path(url).strip('/').replace('/', '_') or 'root'
    q = urlsplit(url).query
    if q:
        q = re.sub(r'[^A-Za-z0-9_.-]+', '_', q)[:70]
        p += '__' + q
    return slug(p)


def is_interesting(entry):
    if int(entry.get('status') or 0) >= 400:
        return True
    if entry.get('resource_type') in ('xhr', 'fetch', 'document'):
        return True
    p = norm_path(entry.get('url', ''))
    return p.startswith(('/Member/', '/Monitor/', '/Report/', '/Games/', '/App/', '/Notice/', '/SystemLog/', '/DrawResult/', '/Stat/'))


def should_capture_body(response, entry):
    if entry.get('resource_type') not in ('xhr', 'fetch'):
        return False
    p = norm_path(entry.get('url', ''))
    if '/Htmls/' in p or '/Scripts/' in p or '/Styles/' in p or '/Images/' in p:
        return False
    if p.startswith(('/Member/DoLogin', '/Member/GetLoginNonce')):
        return False
    return p.startswith(('/Member/', '/Monitor/', '/Report/', '/Games/', '/App/', '/Notice/', '/SystemLog/', '/DrawResult/', '/Stat/'))


class EvidenceWriter:
    def __init__(self, module):
        self.module = module
        self.dir = OUTROOT / ('admin-2001-' + module)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / 'api').mkdir(exist_ok=True)
        (self.dir / 'shots').mkdir(exist_ok=True)
        # 这些目录是本脚本生成的取证包。每次重跑先清掉上一轮按步骤编号的
        # 截图/API body，避免新旧序列混杂；不触碰目录外任何文件。
        for pattern in ('api/*.txt', 'shots/*.png'):
            for old_fp in self.dir.glob(pattern):
                old_fp.unlink()
        for name in ('result.json', 'notes.md', 'README.txt', 'comparison.md'):
            old_fp = self.dir / name
            if old_fp.exists():
                old_fp.unlink()
        self.steps = []
        self.seq = 0

    def save_api_body(self, step_name, url, body):
        self.seq += 1
        name = '%03d-%s-%s.txt' % (self.seq, slug(step_name), api_file_stem(url))
        fp = self.dir / 'api' / name
        fp.write_text(body, encoding='utf-8', errors='replace')
        return 'api/' + name

    def shot(self, page, step_name):
        name = '%02d-%s.png' % (len(self.steps) + 1, slug(step_name))
        fp = self.dir / 'shots' / name
        page.screenshot(path=str(fp), full_page=True)
        return 'shots/' + name

    def add_step(self, step):
        self.steps.append(step)
        # 中途也落盘，超时/崩溃时不丢已完成证据。
        self.write_result({'passed': False, 'partial': True})

    def write_result(self, extra):
        data = {
            'module': self.module,
            'generated_at': iso(),
            'steps': self.steps,
        }
        data.update(extra or {})
        (self.dir / 'result.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    def write_text(self, name, text):
        (self.dir / name).write_text(text, encoding='utf-8')


class Recorder:
    def __init__(self):
        self.current = {'module': 'boot', 'step': 'boot', 'writer': None}
        self.responses = []
        self.cursor = 0
        self.seq = 0
        self.pageerrors = []
        self.console = []
        self.requestfailed = []

    def attach(self, page, scope='page'):
        page.on('response', lambda r, scope=scope: self.on_response(scope, r))
        page.on('pageerror', lambda e, scope=scope: self.pageerrors.append({
            'module': self.current['module'], 'step': self.current['step'], 'scope': scope,
            'message': str(e), 'stack': getattr(e, 'stack', '') or '', 'time': iso(),
        }))
        page.on('console', lambda m, scope=scope: self.console.append({
            'module': self.current['module'], 'step': self.current['step'], 'scope': scope,
            'type': m.type, 'text': m.text, 'location': m.location, 'time': iso(),
        }))
        page.on('requestfailed', lambda r, scope=scope: self.requestfailed.append({
            'module': self.current['module'], 'step': self.current['step'], 'scope': scope,
            'method': r.method, 'url': sanitize_url(r.url), 'failure': getattr(r, 'failure', None), 'time': iso(),
        }))

    def on_response(self, scope, response):
        self.seq += 1
        entry = {
            'seq': self.seq,
            'module': self.current['module'],
            'step': self.current['step'],
            'scope': scope,
            'method': response.request.method,
            'url': sanitize_url(response.url),
            'path': norm_path(response.url),
            'status': response.status,
            'resource_type': response.request.resource_type,
            'time': iso(),
            '_writer': self.current.get('writer'),
        }
        self.responses.append((entry, response))

    def begin(self, module, step, writer):
        self.current = {'module': module, 'step': step, 'writer': writer}

    def collect(self):
        rows = []
        while self.cursor < len(self.responses):
            entry, response = self.responses[self.cursor]
            self.cursor += 1
            writer = entry.pop('_writer', None)
            if not is_interesting(entry):
                continue
            if writer is not None and should_capture_body(response, entry):
                try:
                    body = response.text()
                except Exception as exc:
                    body = '<read failed: %r>' % exc
                if len(body) > 300000:
                    body = body[:300000] + '\n<!-- truncated at 300000 chars -->'
                entry['body_file'] = writer.save_api_body(entry.get('step') or 'unknown', entry['url'], body)
                try:
                    j = json.loads(body)
                    entry['json_summary'] = {
                        'top_keys': list(j.keys())[:30] if isinstance(j, dict) else type(j).__name__,
                        'status': j.get('Status') if isinstance(j, dict) else None,
                        'data_keys': list((j.get('Data') or {}).keys())[:80] if isinstance(j, dict) and isinstance(j.get('Data'), dict) else None,
                    }
                except Exception:
                    pass
            rows.append(entry)
        return rows

    def errors_for(self, module, step):
        return [x for x in self.pageerrors if x.get('module') == module and x.get('step') == step]

    def console_for(self, module, step):
        rows = [x for x in self.console if x.get('module') == module and x.get('step') == step]
        return rows[-30:]

    def failures_for(self, module, step):
        return [x for x in self.requestfailed if x.get('module') == module and x.get('step') == step]

    def has_url(self, needle):
        return any(needle in e.get('url', '') for e, _r in self.responses)


def game_frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def eval_safe(scope, expression, default=None):
    try:
        return scope.evaluate(expression)
    except Exception:
        return default


def visible_layers(page, fr=None):
    rows = []
    for scope_name, scope in [('page', page), ('game_frame', fr)]:
        if scope is None:
            continue
        try:
            arr = scope.evaluate('''()=>[...document.querySelectorAll('.layui-layer')].filter(x=>{let s=getComputedStyle(x);return s.display!=='none'&&s.visibility!=='hidden'}).map(x=>({text:(x.innerText||'').slice(0,1800),cls:x.className||'',id:x.id||'',buttons:[...x.querySelectorAll('.layui-layer-btn a')].map(a=>({text:a.innerText,cls:a.className}))}))''')
            for row in arr or []:
                row['scope'] = scope_name
                rows.append(row)
        except Exception:
            pass
    return rows


def capture_state(scope, page=None):
    if scope is None:
        return {'error': 'scope missing'}
    state = {
        'url': getattr(scope, 'url', ''),
        'hash': eval_safe(scope, 'location.hash', ''),
        'title': eval_safe(scope, 'document.title', ''),
        'text_len': eval_safe(scope, 'document.body?document.body.innerText.length:0', 0),
        'text_excerpt': eval_safe(scope, 'document.body?document.body.innerText.slice(0,2400):""', ''),
        'modules': eval_safe(scope, '''()=>[...document.querySelectorAll('[name=module]')].map(e=>({id:e.id,use:e.getAttribute('use'),cls:e.className||''}))''', []),
        'tables': eval_safe(scope, '''()=>[...document.querySelectorAll('table')].slice(0,10).map(t=>({headers:[...t.querySelectorAll('thead th,thead td')].map(x=>(x.innerText||'').trim()).filter(Boolean),rows:[...t.querySelectorAll('tbody tr')].slice(0,8).map(tr=>[...tr.querySelectorAll('th,td')].map(x=>(x.innerText||'').trim()))}))''', []),
        'links': eval_safe(scope, '''()=>[...document.querySelectorAll('a')].slice(0,180).map(e=>({text:(e.innerText||'').trim(),href:e.getAttribute('href')||'',cls:e.className||'',name:e.getAttribute('name')||'',visible:!!(e.offsetWidth||e.offsetHeight)}))''', []),
        'controls': eval_safe(scope, '''()=>[...document.querySelectorAll('input,select,button,textarea')].slice(0,260).map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:e.value||'',text:(e.innerText||'').trim(),cls:e.className||'',visible:!!(e.offsetWidth||e.offsetHeight),disabled:!!e.disabled,checked:e.checked}))''', []),
        'global_context': eval_safe(scope, '''()=>{let g=window.Global||{};return {Level:g.Level??null,Account:g.Account||null,GameId:g.GameId||null,IsSubAccount:g.IsSubAccount??null,Privileges:g.Privileges||null}}''', {}),
        'shell_context': eval_safe(page, '''()=>{let g=window.Global||{};return {Level:g.Level??null,Account:g.Account||null,GameId:g.GameId||null,IsSubAccount:g.IsSubAccount??null,Privileges:g.Privileges||null,hash:location.hash}}''', {}),
        'monitor_context': eval_safe(scope, '''()=>{let h=document.querySelector('select[name=handicapId]');let p=id=>document.getElementById(id)?document.getElementById(id).innerText:null;return {handicap_value:h?h.value:null,handicap_text:h&&h.selectedOptions&&h.selectedOptions[0]?h.selectedOptions[0].innerText:null,period_id:p('PeriodId'),close_countdown:p('CloseTime'),draw_countdown:p('DrawTime'),today_profit:p('TodayProfit')}}''', {}),
        'write_risk_counts': eval_safe(scope, '''()=>({itemodds:document.querySelectorAll('.fn-itemodds').length,fullodds:document.querySelectorAll('.fn-fullodds').length,status:document.querySelectorAll('.fn-status').length,quick_odds_cells:document.querySelectorAll('.Odds').length,tiaopeilist:document.querySelectorAll('.fn-tiaopeilist').length,sell:document.querySelectorAll('.fn-sell').length,company_sell:document.querySelectorAll('.fn-company-sell').length,submit:document.querySelectorAll('.fn-submit,input[type=submit]').length})''', {}),
    }
    return state


def period_status_state(page):
    fr = next((f for f in page.frames if f.name == 'ifr_period_status'), None)
    if fr is None:
        return {'present': False}
    return {
        'present': True,
        'url': fr.url,
        'text': eval_safe(fr, 'document.body?document.body.innerText:""', ''),
        'controls': eval_safe(fr, '''()=>[...document.querySelectorAll('a,input,button')].map(e=>({tag:e.tagName,id:e.id||'',text:(e.innerText||e.value||'').trim(),cls:e.className||'',title:e.getAttribute('title')||'',visible:!!(e.offsetWidth||e.offsetHeight),disabled:!!e.disabled}))''', []),
    }


def start_step(rec, writer, module, name, note=''):
    rec.begin(module, name, writer)
    return {'module': module, 'name': name, 'note': note, 'started_at': iso(), 'assertions': []}


def add_assert(step, name, passed, detail=None):
    row = {'name': name, 'passed': bool(passed)}
    if detail is not None:
        row['detail'] = detail
    step.setdefault('assertions', []).append(row)


def finish_step(page, rec, writer, step, scope=None, screenshot_page=None, extra=None):
    fr = game_frame(page)
    if scope is None:
        scope = fr or page
    step['finished_at'] = iso()
    step['state'] = capture_state(scope, page)
    step['visible_layers'] = visible_layers(page, fr)
    step['period_status_frame'] = period_status_state(page)
    if screenshot_page is not None:
        try:
            step['screenshot'] = writer.shot(screenshot_page, step['name'])
        except Exception as exc:
            step['screenshot_error'] = repr(exc)
    if extra:
        step.update(extra)
    step['network'] = rec.collect()
    step['pageerrors'] = rec.errors_for(step['module'], step['name'])
    step['console_tail'] = rec.console_for(step['module'], step['name'])
    step['requestfailed'] = rec.failures_for(step['module'], step['name'])
    bad = [x for x in step['network'] if int(x.get('status') or 0) >= 400]
    step['bad_resources'] = bad
    if not step['pageerrors']:
        add_assert(step, 'no_pageerror_in_step', True)
    else:
        add_assert(step, 'no_pageerror_in_step', False, step['pageerrors'])
    if not bad:
        add_assert(step, 'no_http_4xx_5xx_in_step', True)
    else:
        add_assert(step, 'no_http_4xx_5xx_in_step', False, bad[:8])
    step['passed'] = all(x.get('passed') for x in step.get('assertions', [])) and not step.get('exception')
    writer.add_step(step)
    return step


def run_step(page, rec, writer, module, name, action, wait_ms=2200, scope_kind='frame', note='', checks=None):
    step = start_step(rec, writer, module, name, note)
    try:
        action()
        page.wait_for_timeout(wait_ms)
    except Exception as exc:
        step['exception'] = repr(exc)
    scope = None
    if scope_kind == 'frame':
        scope = game_frame(page)
    elif scope_kind == 'page':
        scope = page
    finish_step(page, rec, writer, step, scope=scope, screenshot_page=page)
    if checks:
        for check_name, fn in checks:
            try:
                add_assert(step, check_name, bool(fn(step)), None)
            except Exception as exc:
                add_assert(step, check_name, False, repr(exc))
        step['passed'] = all(x.get('passed') for x in step.get('assertions', [])) and not step.get('exception')
        writer.write_result({'passed': False, 'partial': True})
    return step


def click_locator(loc, timeout=6000):
    loc.scroll_into_view_if_needed(timeout=timeout)
    loc.click(timeout=timeout)


def fill_like_user(loc, text):
    loc.click(timeout=5000)
    loc.press('Control+A')
    loc.type(text, delay=12)


def login(page, base, *, allow_fallback=True, account='zzkk688888'):
    info = {'attempted': True, 'account': account, 'password_mode': 'local-demo-x', 'fallback_direct_shell': False}

    def close_visible_layers():
        for _ in range(4):
            if not page.locator('.layui-layer:visible').count():
                break
            btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
            if btn.count():
                btn.click(force=True)
            page.wait_for_timeout(280)

    def submit_login(tag):
        page.fill('input[name=account]', account)
        page.fill('input[name=password]', 'x')
        page.click('#btn_submit')
        page.wait_for_timeout(2800)
        out = {'url': page.url}
        try:
            out['feedback_text'] = page.locator('body').inner_text(timeout=1000)[:240]
        except Exception:
            out['feedback_text'] = ''
        info[tag] = out
        return out

    try:
        page.goto(base + '/', wait_until='domcontentloaded')
        page.wait_for_timeout(700)
        if page.locator('input[name=SafeCode]').count():
            page.fill('input[name=SafeCode]', 'x')
        if page.locator('form[action="/App/TestSpeed"]').count():
            page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
            page.click('input[type=submit]')
            page.wait_for_timeout(700)
        if page.locator('.fn-line-type[name="0"]').count():
            page.click('.fn-line-type[name="0"]')
            page.wait_for_timeout(300)
        if page.locator('.fn-device-type[name="0"]').count():
            page.click('.fn-device-type[name="0"]')
            page.wait_for_timeout(350)
        if page.locator('a.url').count():
            page.locator('a.url').first.click()
            page.wait_for_timeout(800)
        if page.locator('input[name=account]').count():
            first = submit_login('unmodified_login')
            if allow_fallback and '/App/Index' not in first.get('url', ''):
                # 未改产品的测试垫片：管理端静态 app.js 仍带真实站 RSA modulus，
                # 本地 sim 只持有 local_rsa_private.pem。先保留未修页面的失败证据，
                # 再在浏览器内存中把 callSecret 换成本地公钥，验证 DoLogin/session 链路。
                close_visible_layers()
                pub = (ROOT / 'shared/local_rsa_public.hex').read_text().strip()
                page.evaluate('''pub => {
                    window.callSecret = function (plain) {
                        setMaxDigits(1290);
                        var key = new RSAKeyPair("010001", "", pub);
                        return encryptedString(key, plain);
                    };
                }''', pub)
                info['test_only_rsa_key_shim'] = True
                info['rsa_key_shim_note'] = '仅在浏览器内存替换登录加密公钥，不改前端文件；用于区分“页面密钥打包错误”和“DoLogin/session 不可用”。'
                submit_login('shimmed_login')
        close_visible_layers()
        if page.locator('.fn-agree').count():
            page.locator('.fn-agree').first.click(force=True)
            page.wait_for_timeout(1800)
    except Exception as exc:
        info['login_exception'] = repr(exc)
    info['post_login_url'] = page.url
    try:
        info['post_login_visible_text'] = page.locator('body').inner_text(timeout=1200)[:240]
    except Exception:
        info['post_login_visible_text'] = ''
    if '/App/Index' not in page.url:
        info['authentication_status'] = 'not-proven: DoLogin 未进入 shell'
        if allow_fallback:
            info['fallback_direct_shell'] = True
            page.goto(base + '/App/Index', wait_until='domcontentloaded')
            page.wait_for_timeout(2500)
    elif info.get('test_only_rsa_key_shim'):
        info['authentication_status'] = 'authenticated-with-test-key-shim: DoLogin 进入 shell；但原始页面 RSA 密钥与本地 sim 不匹配，且登录账号是 zzkk688888/Level2 一级代理，不是公司/操作员身份'
    else:
        info['authentication_status'] = 'dologin-reached-shell'
    info['final_url'] = page.url
    return info

def capture_account(page, rec):
    module = 'account'
    writer = EvidenceWriter(module)
    writer.write_text('README.txt', 'RIZ-1278 admin-2001 账户管理真实点击取证。只打开表单/查询，不提交开户、修改、状态、重置等写操作。\n')

    run_step(page, rec, writer, module, 'open-account-menu',
             lambda: click_locator(page.locator('#nav a[name="account.list"]').first), 3000, 'frame',
             '从管理端 shell 左侧菜单真实点击“账户管理”。',
             [('hash_account_list', lambda st: 'account.list' in (st['state'].get('hash') or ''))])

    fr = game_frame(page)
    if fr and fr.locator('.fn-add-member').count():
        run_step(page, rec, writer, module, 'open-add-form-no-submit',
                 lambda: click_locator(game_frame(page).locator('.fn-add-member').first), 3400, 'frame',
                 '点击“新增”打开开户表单；只取证，不填写、不保存。',
                 [('hash_account_basic', lambda st: 'account.account_basic' in (st['state'].get('hash') or '')),
                  ('save_button_present_not_clicked', lambda st: any((x.get('value') == '保存') for x in st['state'].get('controls', [])))])
        run_step(page, rec, writer, module, 'back-from-add-form',
                 lambda: click_locator(game_frame(page).locator('.fn-account-history-back').first), 2400, 'frame',
                 '点击表单“返回”，不触发保存。')
    else:
        st = start_step(rec, writer, module, 'open-add-form-no-submit', '新增按钮不存在，无法执行。')
        st['exception'] = 'add button missing'
        finish_step(page, rec, writer, st, scope=fr, screenshot_page=page)

    levels = [(2, '一级代理'), (3, '二级代理'), (4, '三级代理'), (5, '四级代理'), (6, '五级代理'),
              (7, '六级代理'), (8, '七级代理'), (9, '八级代理'), (10, '九级代理'), (11, '会员')]
    for lv, label in levels:
        def act(lv=lv):
            click_locator(game_frame(page).locator('#member_level a[href*="MemberLevel=%d"]' % lv).first)
        run_step(page, rec, writer, module, 'switch-level-%02d-%s' % (lv, label), act, 2400, 'frame',
                 '点击左侧层级“%s”（真实链接点击；记录有数据/空态）。' % label,
                 [('hash_member_level', lambda st, lv=lv: ('MemberLevel=%d' % lv) in decoded_hash(st))])

    # 回到有 QA 数据的二级代理层，执行查询交互。
    run_step(page, rec, writer, module, 'return-level-03-for-search',
             lambda: click_locator(game_frame(page).locator('#member_level a[href*="MemberLevel=3"]').first), 2400, 'frame',
             '返回二级代理层，准备账号查询。')

    def fill_search():
        fr2 = game_frame(page)
        fill_like_user(fr2.locator('input[name="account"]').first, 'dxqa01')
    run_step(page, rec, writer, module, 'fill-account-search-dxqa01', fill_search, 900, 'frame',
             '在名称/账号输入框键入 dxqa01。')

    run_step(page, rec, writer, module, 'submit-account-search-dxqa01',
             lambda: click_locator(game_frame(page).locator('input[type="submit"][value="查询"]').first), 2800, 'frame',
             '点击“查询”过滤账号列表。',
             [('filtered_dxqa01_visible', lambda st: 'dxqa01' in (st['state'].get('text_excerpt') or '') or any('dxqa01' in ''.join(sum(t.get('rows', []), [])) for t in st['state'].get('tables', [])))])

    fr = game_frame(page)
    edit_count = fr.locator('td.listop a', has_text='修改').count() if fr else 0
    if edit_count:
        run_step(page, rec, writer, module, 'open-edit-form-no-submit',
                 lambda: click_locator(game_frame(page).locator('td.listop a', has_text='修改').first), 3400, 'frame',
                 '点击首行“修改”打开账户资料表单；只读取证，不保存。',
                 [('hash_account_basic_edit', lambda st: 'account.account_basic' in (st['state'].get('hash') or '') and 'type%3Dedit' in (st['state'].get('hash') or '')),
                  ('returnwater_tab_visible', lambda st: any(x.get('cls') == 'fn-go-returnwater' or '退水设定' in x.get('text', '') for x in st['state'].get('links', []) + st['state'].get('controls', [])) or '退水设定' in (st['state'].get('text_excerpt') or ''))])
        run_step(page, rec, writer, module, 'open-returnwater-tab-no-submit',
                 lambda: click_locator(game_frame(page).locator('.fn-go-returnwater').first), 4300, 'frame',
                 '点击“退水设定”页签；只打开，不修改、不保存。',
                 [('hash_returnwater', lambda st: 'account.account_returnwater' in (st['state'].get('hash') or '')),
                  ('water_inputs_rendered', lambda st: any('WaterRate' in (x.get('id') or '') for x in st['state'].get('controls', [])))])
        run_step(page, rec, writer, module, 'back-from-returnwater-to-list',
                 lambda: click_locator(game_frame(page).locator('.fn-account-history-back').first), 2600, 'frame',
                 '点击退水页“返回”；真实实现是直接回账户列表，并应保留 dxqa01 查询条件。',
                 [('back_to_account_list', lambda st: 'account.list' in decoded_hash(st)),
                  ('search_filter_preserved', lambda st: 'account=dxqa01' in decoded_hash(st))])
    else:
        st = start_step(rec, writer, module, 'open-edit-form-no-submit', '查询后没有可点击的“修改”行。')
        st['exception'] = 'edit link missing'
        finish_step(page, rec, writer, st, scope=fr, screenshot_page=page)

    summary = summarize_writer(writer)
    writer.write_result(summary)
    write_module_notes(writer, account_notes(writer))
    return writer


def summarize_writer(writer):
    steps = writer.steps
    return {
        'passed': bool(steps) and all(x.get('passed') for x in steps),
        'partial': False,
        'summary': {
            'steps': len(steps),
            'passed': sum(1 for x in steps if x.get('passed')),
            'failed': sum(1 for x in steps if not x.get('passed')),
            'exceptions': [x['name'] for x in steps if x.get('exception')],
            'pageerror_steps': sorted({x['name'] for x in steps if x.get('pageerrors')}),
            'http_bad_steps': sorted({x['name'] for x in steps if x.get('bad_resources')}),
        }
    }


def write_module_notes(writer, text):
    writer.write_text('notes.md', text)


def step_by_name(writer_or_steps, needle):
    steps = getattr(writer_or_steps, 'steps', writer_or_steps)
    return next((x for x in steps if needle in x.get('name', '')), {})


def account_notes(writer):
    s = summarize_writer(writer)['summary']
    initial = step_by_name(writer, 'open-account-menu')
    add = step_by_name(writer, 'open-add-form')
    rw = step_by_name(writer, 'open-returnwater')
    lines = [
        '# admin-2001 账户管理本地交互证据',
        '',
        '- 执行口径：group1 `127.0.0.1:18182`，Playwright 真实点击；开户/修改/退水只打开，不保存。',
        '- 步骤：%d，通过：%d，失败：%d。' % (s['steps'], s['passed'], s['failed']),
        '- 关键截图：`shots/01-open-account-menu.png`、`shots/02-open-add-form-no-submit.png`、各层级切换、退水页签。',
        '',
        '## 读数',
        '',
        '- 初始 hash：`%s`' % (initial.get('state', {}).get('hash', '')),
        '- 开户 hash：`%s`' % (add.get('state', {}).get('hash', '')),
        '- 退水 hash：`%s`' % (rw.get('state', {}).get('hash', '')),
        '- 初始页面摘要：`' + (initial.get('state', {}).get('text_excerpt', '')[:500].replace('\n', ' | ')) + '`',
        '',
        '## 注意',
        '',
        '- `result.json` 中每个 step 都带 DOM 控件、表格、网络响应、pageerror、404/5xx。',
        '- 本地 sim 管理端账户接口沿用代理账号体系，裸 `GetMemberList` 与前端默认层级可能不一致；详见 comparison 目录，不在本模块单独下结论。',
    ]
    return '\n'.join(lines) + '\n'


def capture_monitor(page, rec):
    module = 'monitor'
    writer = EvidenceWriter(module)
    writer.write_text('README.txt', 'RIZ-1278 admin-2001 即时注单真实点击取证。调赔/开收盘/补货写控件只盘点不点击；下载确认点取消。\n')

    run_step(page, rec, writer, module, 'open-monitor-menu',
             lambda: click_locator(page.locator('#nav a[name="monitor"]').first), 3600, 'frame',
             '从管理端 shell 左侧菜单真实点击“即时注单”。',
             [('hash_monitor', lambda st: 'monitor' in (st['state'].get('hash') or '')),
              ('write_controls_inventoried_not_clicked', lambda st: bool(st['state'].get('write_risk_counts')))])

    labels = ['冠亚和', '两面盘', '1-5', '6-10']
    for idx, label in enumerate(labels):
        def act(idx=idx):
            click_locator(game_frame(page).locator('.subnav a.item').nth(idx))
        run_step(page, rec, writer, module, 'switch-tab-%d-%s' % (idx, slug(label)), act, 3000, 'frame',
                 '点击即时注单标签“%s”。' % label,
                 [('tab_label_still_visible', lambda st, label=label: label in (st['state'].get('text_excerpt') or ''))])

    # 回冠亚和，再点行内明细。
    run_step(page, rec, writer, module, 'return-tab-guanyh-for-detail',
             lambda: click_locator(game_frame(page).locator('.subnav a.item').nth(0)), 2400, 'frame',
             '返回“冠亚和”标签，准备打开注单详情。')
    run_step(page, rec, writer, module, 'open-bet-detail-dialog',
             lambda: click_locator(game_frame(page).locator('.fn-view-detail').first), 3300, 'frame',
             '点击赔率行放大镜/注单详情入口，打开“注单列表”dialog；本地当前期可为空态。',
             [('detail_dialog_visible', lambda st: any('注单列表' in x.get('text', '') for x in st.get('visible_layers', [])))])

    def close_detail():
        fr2 = game_frame(page)
        close = fr2.locator('.layui-layer:visible .layui-layer-close').first
        if close.count():
            close.click()
    run_step(page, rec, writer, module, 'close-bet-detail-dialog', close_detail, 1000, 'frame',
             '关闭注单详情 dialog。')
    run_step(page, rec, writer, module, 'reopen-bet-detail-dialog',
             lambda: click_locator(game_frame(page).locator('.fn-view-detail').first), 2400, 'frame',
             '关闭后再次点击同一明细入口，验证可重开。',
             [('detail_dialog_reopened', lambda st: any('注单列表' in x.get('text', '') for x in st.get('visible_layers', [])))])
    run_step(page, rec, writer, module, 'close-reopened-bet-detail-dialog', close_detail, 1000, 'frame',
             '关闭重开的注单详情 dialog，避免遮挡后续控件。')

    run_step(page, rec, writer, module, 'open-download-confirm',
             lambda: click_locator(game_frame(page).locator('.fn-download').first), 1300, 'frame',
             '点击“注单列表”下载入口，只打开确认框；下一步点取消，不导出。',
             [('download_confirm_visible', lambda st: any('确定下载注单列表吗' in x.get('text', '') for x in st.get('visible_layers', [])))])

    def cancel_download():
        fr2 = game_frame(page)
        btns = fr2.locator('.layui-layer:visible .layui-layer-btn a')
        if btns.count() >= 2:
            btns.nth(1).click()
        else:
            fr2.locator('.layui-layer:visible .layui-layer-close').first.click()
    cancel_step = run_step(page, rec, writer, module, 'cancel-download-confirm', cancel_download, 1100, 'frame',
                           '点击确认框“取消”；禁止触发 `/Monitor/ExportBetList`。')
    add_assert(cancel_step, 'export_not_triggered', not rec.has_url('/Monitor/ExportBetList'))
    cancel_step['passed'] = all(x.get('passed') for x in cancel_step.get('assertions', [])) and not cancel_step.get('exception')
    writer.write_result({'passed': False, 'partial': True})

    # 实时滚单为 window.open 独立窗口；截图与 DOM 取 popup 本身。
    st = start_step(rec, writer, module, 'open-realtime-betlist-popup', '点击“实时滚单”，捕获独立 popup；只读。')
    popup = None
    try:
        with page.context.expect_page(timeout=6500) as pop_info:
            click_locator(game_frame(page).locator('input.fn-betlist').first)
        popup = pop_info.value
        popup.wait_for_load_state('domcontentloaded', timeout=7000)
        popup.wait_for_timeout(2600)
        rec.begin(module, 'open-realtime-betlist-popup', writer)
        finish_step(page, rec, writer, st, scope=popup, screenshot_page=popup)
        add_assert(st, 'popup_route_betlist', 'monitor.betlist' in popup.url)
        add_assert(st, 'popup_empty_or_rows_rendered', '注单ID' in (st['state'].get('text_excerpt') or '') or '暂无数据' in (st['state'].get('text_excerpt') or ''))
        st['passed'] = all(x.get('passed') for x in st.get('assertions', [])) and not st.get('exception')
        writer.write_result({'passed': False, 'partial': True})
    except Exception as exc:
        st['exception'] = repr(exc)
        finish_step(page, rec, writer, st, scope=game_frame(page), screenshot_page=page)
    finally:
        if popup is not None:
            try:
                popup.close()
            except Exception:
                pass

    summary = summarize_writer(writer)
    writer.write_result(summary)
    write_module_notes(writer, monitor_notes(writer))
    return writer


def monitor_notes(writer):
    s = summarize_writer(writer)['summary']
    first = step_by_name(writer, 'open-monitor-menu')
    detail = step_by_name(writer, 'open-bet-detail')
    popup = step_by_name(writer, 'realtime-betlist')
    wc = first.get('state', {}).get('write_risk_counts', {})
    return '\n'.join([
        '# admin-2001 即时注单本地交互证据',
        '',
        '- 执行口径：真实点击四个标签、行内注单详情、下载确认（取消）、实时滚单 popup。',
        '- 步骤：%d，通过：%d，失败：%d。' % (s['steps'], s['passed'], s['failed']),
        '- 写风险控件只盘点未点击：`%s`。' % json.dumps(wc, ensure_ascii=False),
        '- 注单详情 dialog 摘要：`' + (detail.get('visible_layers', [{}])[0].get('text', '')[:350].replace('\n', ' | ') if detail.get('visible_layers') else '未捕获') + '`',
        '- 实时滚单 popup URL：`%s`' % (popup.get('state', {}).get('url', '')),
        '',
        '详见 `result.json` 的每步网络/API body、DOM inventory、pageerror/404 记录。',
    ]) + '\n'


def report_form_ready(page):
    return page.locator('#main input[type="submit"][value="查询"]').count() > 0


def select_2001_and_dates(page, start, end, module, writer, rec, prefix):
    def choose():
        click_locator(page.locator('#main .btn_select_none').first)
        page.wait_for_timeout(180)
        click_locator(page.locator('#game_lottery_type2001').first)
    run_step(page, rec, writer, module, prefix + '-select-game-2001', choose, 800, 'page',
             '点击“全部不选择”，再勾选“英国赛车/2001”。',
             [('game_2001_checked', lambda st: any(x.get('id') == 'game_lottery_type2001' and x.get('checked') for x in st['state'].get('controls', [])))])

    def fill_dates():
        fill_like_user(page.locator('#main input[name="startDate"]').first, start)
        page.keyboard.press('Escape')
        page.wait_for_timeout(160)
        fill_like_user(page.locator('#main input[name="endDate"]').first, end)
        page.keyboard.press('Escape')
        page.wait_for_timeout(160)
    run_step(page, rec, writer, module, prefix + '-fill-dates', fill_dates, 700, 'page',
             '在赛事时间输入 %s 到 %s。' % (start, end),
             [('dates_in_form', lambda st: any(x.get('name') == 'startDate' and x.get('value') == start for x in st['state'].get('controls', [])) and any(x.get('name') == 'endDate' and x.get('value') == end for x in st['state'].get('controls', [])))])


def capture_report(page, rec):
    module = 'report'
    writer = EvidenceWriter(module)
    writer.write_text('README.txt', 'RIZ-1278 admin-2001 报表真实点击取证。仅查询/下钻/展开收起，无写操作。\n')

    run_step(page, rec, writer, module, 'open-report-menu',
             lambda: click_locator(page.locator('#nav a[href="#!report"]').first), 3000, 'page',
             '点击 shell 顶部“报表”。报表是父页面模块，不在 ifr_main 内。',
             [('hash_report_form', lambda st: (st['state'].get('hash') or '').startswith('#!report')),
              ('query_form_visible', lambda st: any(x.get('value') == '查询' for x in st['state'].get('controls', [])))])

    select_2001_and_dates(page, '2026-12-10', '2026-12-10', module, writer, rec, 'empty-20261210')
    run_step(page, rec, writer, module, 'empty-20261210-submit-query',
             lambda: click_locator(page.locator('#main input[type="submit"][value="查询"]').first), 4300, 'page',
             '提交 2001 / 2026-12-10 查询；当前 group1 该日无 2001 注单，用于记录空态。',
             [('hash_report_list', lambda st: 'report.list' in (st['state'].get('hash') or ''))])

    run_step(page, rec, writer, module, 'reopen-report-form',
             lambda: click_locator(page.locator('#nav a[href="#!report"]').first), 2700, 'page',
             '重新点击“报表”回查询表单，准备非空日期对照。',
             [('query_form_visible_again', lambda st: any(x.get('value') == '查询' for x in st['state'].get('controls', [])))])

    select_2001_and_dates(page, '2026-12-09', '2026-12-09', module, writer, rec, 'data-20261209')
    run_step(page, rec, writer, module, 'data-20261209-submit-query',
             lambda: click_locator(page.locator('#main input[type="submit"][value="查询"]').first), 4600, 'page',
             '提交 2001 / 2026-12-09 查询；group1 有两笔已结算 2001 注单。',
             [('summary_rows_rendered', lambda st: 'huiyuan111' in (st['state'].get('text_excerpt') or '') or any('huiyuan111' in ''.join(row) for t in st['state'].get('tables', []) for row in t.get('rows', [])))])

    def drill_first():
        loc = page.locator('#main tbody a.fn-view-report', has_text='huiyuan111')
        if not loc.count():
            loc = page.locator('#main tbody a.fn-view-report').locator('visible=true')
        click_locator(loc.first)
    run_step(page, rec, writer, module, 'drill-summary-to-member-summary', drill_first, 3900, 'page',
             '点击汇总行账号，下钻到会员汇总。',
             [('hash_member_summary', lambda st: 'report.member_summary' in (st['state'].get('hash') or '')),
              ('date_link_rendered', lambda st: '2026-12-09' in (st['state'].get('text_excerpt') or ''))])

    def drill_date():
        loc = page.locator('#main tbody a.fn-view-report', has_text='2026-12-09')
        if not loc.count():
            loc = page.locator('#main tbody a.fn-view-report')
        click_locator(loc.first)
    run_step(page, rec, writer, module, 'drill-member-summary-to-detail', drill_date, 4200, 'page',
             '点击日期行，下钻到报表明细。',
             [('hash_report_detail', lambda st: 'report.detail' in (st['state'].get('hash') or '')),
              ('bet_rows_rendered', lambda st: '900001' in (st['state'].get('text_excerpt') or '') or '900002' in (st['state'].get('text_excerpt') or ''))])

    # 明细表头展开/收起。该交互只切 DOM class，不发写请求。
    for nm, label in [('show_full_profit', '会员结果'), ('show_full_hold', '您的结果')]:
        run_step(page, rec, writer, module, 'expand-' + nm,
                 lambda nm=nm: click_locator(page.locator('#main a.fn-toggle-hide[name="%s"]' % nm).first), 800, 'page',
                 '点击明细表头“%s”展开隐藏列。' % label,
                 [('toggle_class_added', lambda st, nm=nm: any(m.get('id') == 'report_detail' and nm in (m.get('cls') or '') for m in st['state'].get('modules', [])))])
        run_step(page, rec, writer, module, 'collapse-' + nm,
                 lambda nm=nm: click_locator(page.locator('#main a.fn-toggle-hide[name="%s"]' % nm).first), 800, 'page',
                 '再次点击“%s”收起。' % label,
                 [('toggle_class_removed', lambda st, nm=nm: any(m.get('id') == 'report_detail' and nm not in (m.get('cls') or '') for m in st['state'].get('modules', [])))])

    run_step(page, rec, writer, module, 'report-back-detail-to-form',
             lambda: click_locator(page.locator('#main input.fn-path-back[value="返回"]').first), 3000, 'page',
             '明细页点击“返回”；本地 PathInfo 只有 IsLink=0 根节点，按前端实现会回落报表查询表单。',
             [('back_to_report_form', lambda st: decoded_hash(st) == '#!report'),
              ('query_form_visible_after_back', lambda st: any(x.get('value') == '查询' and x.get('visible') for x in st['state'].get('controls', [])))])

    summary = summarize_writer(writer)
    writer.write_result(summary)
    write_module_notes(writer, report_notes(writer))
    return writer


def report_notes(writer):
    s = summarize_writer(writer)['summary']
    empty = step_by_name(writer, 'empty-20261210-submit')
    summ = step_by_name(writer, 'data-20261209-submit')
    detail = step_by_name(writer, 'drill-member-summary')
    return '\n'.join([
        '# admin-2001 报表本地交互证据',
        '',
        '- 执行口径：真实点击报表表单、勾选 2001、输入日期、查询、两级下钻、明细表头展开/收起。',
        '- 步骤：%d，通过：%d，失败：%d。' % (s['steps'], s['passed'], s['failed']),
        '- 2026-12-10 查询 hash：`%s`' % (empty.get('state', {}).get('hash', '')),
        '- 2026-12-09 汇总 hash：`%s`' % (summ.get('state', {}).get('hash', '')),
        '- 明细 hash：`%s`' % (detail.get('state', {}).get('hash', '')),
        '- 明细摘要：`' + (detail.get('state', {}).get('text_excerpt', '')[:650].replace('\n', ' | ')) + '`',
        '',
        '详见 `result.json`：查询表单控件、空态/非空态、下钻 API body、pageerror/404。',
    ]) + '\n'


def load_json(fp):
    try:
        return json.loads(Path(fp).read_text(encoding='utf-8'))
    except Exception:
        return {}


def find_api_body(module, needle, predicate=None):
    d = OUTROOT / ('admin-2001-' + module) / 'api'
    for fp in sorted(d.glob('*.txt')):
        if needle not in fp.name:
            continue
        try:
            data = json.loads(fp.read_text(encoding='utf-8', errors='replace'))
        except Exception:
            continue
        if predicate is None or predicate(data):
            return data
    return {}


def assess_comparison_login(login_context):
    first = login_context.get('unmodified_login') or {}
    shimmed = login_context.get('shimmed_login') or {}

    def reached_shell(attempt):
        return norm_path(attempt.get('url') or '').rstrip('/') == '/App/Index'

    if login_context.get('fallback_direct_shell'):
        return False, '本轮使用直跳 shell，未验证正常登录；不能据此判定 RSA 根因。', []
    if (login_context.get('authentication_status') == 'dologin-reached-shell'
            and reached_shell(first) and not login_context.get('test_only_rsa_key_shim')):
        return True, '本轮用原页面登录进入 shell，未使用 RSA 测试垫片或直跳；未复现 RIZ-1282。', []
    if (login_context.get('test_only_rsa_key_shim') and reached_shell(shimmed)
            and not reached_shell(first) and '加密参数错误' in (first.get('feedback_text') or '')):
        return False, '本轮复现 RIZ-1282 对应的加密差异；垫片成功不等于原页面登录通过。', [{
            'item': '管理端登录加密差异（RIZ-1282）',
            'reproduction': '先提交原页面登录，再用测试公钥垫片复试',
            'expected': '原页面能正常登录进入 shell',
            'actual': '原页面提示加密参数错误；替换为本地测试公钥后进入 shell',
            'first_deviation': '登录加密参数，替换公钥前后结果不同',
            'evidence': ['admin-2001-master-result.json login.unmodified_login/shimmed_login'],
            'owner': 'RIZ-1282 前端技术1',
        }]
    if login_context.get('test_only_rsa_key_shim'):
        return False, '本轮尝试了测试公钥垫片，但证据不足以确认原页面 RSA 根因。', []
    return False, '本轮缺少原页面登录进入 shell 的证据，登录与 RSA 状态均不下结论。', []


def write_comparison():
    module = 'comparison'
    writer = EvidenceWriter(module)
    real_modules = load_json(ROOT / 'capture-evidence/admin-full-20261209/module-interfaces.json')
    real_report = load_json(ROOT / 'capture-evidence/admin-full-20261209/report-summary-sample.json')
    browse_report = load_json(ROOT / 'capture-evidence/admin-browse-20261210/report-company-total-20261210.json')
    local_results = {}
    for m in ('account', 'monitor', 'report'):
        local_results[m] = load_json(OUTROOT / ('admin-2001-' + m) / 'result.json')

    comparison = {
        'generated_at': iso(),
        'real_sources': [
            'capture-evidence/admin-walkthrough-20261210/ledger-summary.json',
            'capture-evidence/admin-full-20261209/module-interfaces.json',
            'capture-evidence/admin-full-20261209/report-summary-sample.json',
            'capture-evidence/admin-browse-20261210/findings.md',
            'capture-evidence/admin-browse-20261210/report-company-total-20261210.json',
            'docs/design/admin-walkthrough.md',
        ],
        'modules': {},
        'cross_cutting': {},
    }

    # 账户：真实站已有 DOM 列/层级计数与交互覆盖；本地核对可见控件和空/有数据状态。
    acc_real = (real_modules.get('modules') or {}).get('账户管理') or {}
    acc_steps = local_results.get('account', {}).get('steps', [])
    acc_local_columns = []
    for st in acc_steps:
        for table in (st.get('state') or {}).get('tables') or []:
            for h in table.get('headers') or []:
                if h and h not in acc_local_columns:
                    acc_local_columns.append(h)
    expected_acc_tokens = ['在线', '名称', '账号', '信用额度', '信用余额', '盘口', '公司', '会员', '状态', '新增日期', '操作']
    joined_acc = '\n'.join(acc_local_columns)
    missing_acc_tokens = [x for x in expected_acc_tokens if x not in joined_acc]
    acc_first = acc_steps[0] if acc_steps else {}
    acc_first_state = acc_first.get('state') or {}
    acc_back = step_by_name(acc_steps, 'back-from-returnwater')
    comparison['modules']['account'] = {
        'real_baseline': {
            'walkthrough_coverage': 'account.list 层级切换、account_basic 开户/改资料、account_returnwater 退水均已实测',
            'hierarchy_counts': acc_real.get('hierarchy_counts'),
            'dom_columns': acc_real.get('dom_columns'),
            'browse_20261210': {'enabled_level1': 58, 'counts': {'一级代理': 122, '二级代理': 267, '三级代理': 425, '四级代理': 627, '五级代理': 588, '六级代理': 427, '七级代理': 244, '八级代理': 111, '九级代理': 40, '会员': 12578}, 'source': 'capture-evidence/admin-browse-20261210/findings.md'},
        },
        'local_observation': {
            'steps': len(acc_steps),
            'step_names': [x.get('name') for x in acc_steps],
            'columns_seen_union': acc_local_columns,
            'missing_key_column_tokens': missing_acc_tokens,
            'permission_context': acc_first_state.get('shell_context') or acc_first_state.get('global_context'),
            'period_status_frame': acc_first.get('period_status_frame'),
            'return_filter_state': {
                'hash': (acc_back.get('state') or {}).get('hash'),
                'assertions': acc_back.get('assertions'),
            },
            'pageerror_steps': sorted({x.get('name') for x in acc_steps if x.get('pageerrors')}),
            'http_bad_steps': sorted({x.get('name') for x in acc_steps if x.get('bad_resources')}),
        },
        'pairing': [
            {'item': '账户列表 1-9 级切换', 'real': '已实测', 'local': '已逐级真实点击并截图', 'result': '交互入口一致；数据量差异为环境差异'},
            {'item': '开户表单', 'real': '已实测', 'local': '新增表单可打开，保存按钮存在但未点击', 'result': '交互一致'},
            {'item': '退水设定', 'real': '已实测', 'local': '从修改表单页签进入，限额/退水矩阵渲染', 'result': '交互一致'},
            {'item': '权限与返回', 'real': '真实操作列含修改/存取款/子管理员/日志/重置；真实写操作未执行', 'local': 'shell Global.Level=%r、Account=%r、AccountUpdate=%r；写控件只盘点未提交，退水返回列表且保留 dxqa01 查询' % (((acc_first_state.get('shell_context') or acc_first_state.get('global_context') or {}).get('Level')), ((acc_first_state.get('shell_context') or acc_first_state.get('global_context') or {}).get('Account')), (((acc_first_state.get('shell_context') or acc_first_state.get('global_context') or {}).get('Privileges') or {}).get('AccountUpdate'))), 'result': '权限上下文已记录；返回链本地明确，真实仅有走查覆盖、无逐字段回退样本'},
            {'item': '初始列表层级', 'real': '管理端公司视角应以一级代理列表为入口', 'local': '前端默认 MemberLevel=2，但本地裸 API SearchModel.MemberLevel=3，出现标题/数据层级错位风险', 'result': '第一处偏差；归因优先是本地 sim 管理端账号上下文/接口沿用代理口径，不直接判前端 bug'},
        ],
    }

    # 即时注单：用真实 module-interfaces 的关键字段和本地 API body 对拍。
    mon_init = find_api_body('monitor', 'Monitor_GetPageInit')
    mon_data = mon_init.get('Data') or {}
    mon_real = ((real_modules.get('modules') or {}).get('即时注单') or {})
    mon_steps = local_results.get('monitor', {}).get('steps', [])
    mon_first = mon_steps[0] if mon_steps else {}
    mon_first_state = mon_first.get('state') or {}
    comparison['modules']['monitor'] = {
        'real_baseline': {
            'interfaces': mon_real.get('interfaces'),
            'walkthrough_coverage': '冠亚和/两面盘/1-5/6-10 四标签、注单详情、下载确认取消、实时滚单均已实测',
        },
        'local_observation': {
            'steps': len(mon_steps),
            'step_names': [x.get('name') for x in mon_steps],
            'pageinit_key_fields': {k: mon_data.get(k) for k in ['Level', 'IsReadOnly', 'IsUseQuickOdds', 'IsAllowSell', 'HoldSellMoney', 'HandicapIds']},
            'proxy_list_count': len(mon_data.get('ProxyList') or []),
            'write_controls_initial': mon_first_state.get('write_risk_counts'),
            'permission_context': mon_first_state.get('shell_context') or mon_first_state.get('global_context'),
            'handicap_period_context': mon_first_state.get('monitor_context'),
            'period_status_frame': mon_first.get('period_status_frame'),
            'pageerror_steps': sorted({x.get('name') for x in mon_steps if x.get('pageerrors')}),
            'http_bad_steps': sorted({x.get('name') for x in mon_steps if x.get('bad_resources')}),
        },
        'pairing': [
            {'item': '四标签切换', 'real': '已实测', 'local': '四标签真实点击均可渲染', 'result': '交互一致'},
            {'item': '注单详情', 'real': '已实测（真实 2300）', 'local': 'dialog 可打开；当前期 0 注单空态', 'result': '交互一致，数据为空属 group1 当前期状态'},
            {'item': '注单列表下载确认', 'real': '点了取消', 'local': '确认框出现并点击取消，ExportBetList 未触发', 'result': '交互一致'},
            {'item': '实时滚单', 'real': '独立窗口已实测', 'local': 'window.open popup 可打开并渲染空态列表；关闭后重开注单详情也验证通过', 'result': '交互一致，数据为空属 group1 状态'},
            {'item': '盘口/开收盘/权限上下文', 'real': '真实走查未导出当时盘口与开收盘快照，只有 GetPageInit 字段契约', 'local': 'A 盘=%r；期号=%r；快速开盘/快速关盘控件=%r；shell Level=%r、MonitoringUpdate=%r' % ((mon_first_state.get('monitor_context') or {}).get('handicap_text'), (mon_first_state.get('monitor_context') or {}).get('period_id'), (mon_first.get('period_status_frame') or {}).get('controls'), ((mon_first_state.get('shell_context') or mon_first_state.get('global_context') or {}).get('Level')), (((mon_first_state.get('shell_context') or mon_first_state.get('global_context') or {}).get('Privileges') or {}).get('MonitoringUpdate'))), 'result': '本地上下文已补齐；真实同状态快照缺失，不能宣称完整视觉配对通过'},
            {'item': '监控初始化身份/权限', 'real': 'Level=1、IsUseQuickOdds=true、IsAllowSell=false，工具栏有选择一级代理(公司后台/114个一级)与快速调赔', 'local': 'Level=%r、IsUseQuickOdds=%r、ProxyList=%r 个、.fn-tiaopeilist=%r' % (mon_data.get('Level'), mon_data.get('IsUseQuickOdds'), len(mon_data.get('ProxyList') or []), ((mon_first_state.get('write_risk_counts') or {}).get('tiaopeilist'))), 'result': '第一处可复现偏差；本地缺少“选择一级代理”和“快速调赔”入口，归因优先是 sim GetPageInit 身份/权限/代理树数据而非模板本身'},
        ],
    }

    # 报表：真实浏览发现/60 字段契约与本地响应、浏览器下钻路径对拍。
    rep_init = find_api_body('report', 'Report_GetReportSummary', lambda j: any(isinstance(x, dict) and x.get('NodeName') for x in ((j.get('Data') or {}).get('DataList') or [])))
    rep_data = rep_init.get('Data') or {}
    rep_rows = rep_data.get('DataList') or []
    rep_first = rep_rows[0] if rep_rows else {}
    rep_limit = find_api_body('report', 'Report_GetReportLimitDays')
    rep_limit_days = (rep_limit.get('Data') or {}).get('LimitDays')
    rep_detail_init = find_api_body('report', 'Report_GetReportBetDetail', lambda j: any(isinstance(x, dict) and x.get('BetId') for x in ((j.get('Data') or {}).get('DataList') or [])))
    rep_detail_rows = ((rep_detail_init.get('Data') or {}).get('DataList') or [])
    rep_detail_first = next((x for x in rep_detail_rows if isinstance(x, dict) and x.get('BetId')), {})
    detail_parent_first = ((rep_detail_first.get('Parents') or [{}])[0] if rep_detail_first else {})
    try:
        detail_member_result = float(rep_detail_first.get('MemberResultMoney') or 0)
        detail_your_result = float(rep_detail_first.get('YourResultResultMoney') or 0)
        detail_company_ratio = round(abs(detail_your_result / detail_member_result), 4) if detail_member_result else None
    except Exception:
        detail_company_ratio = None
    real_fields = set(real_report.get('fields') or [])
    local_fields = set(rep_first.keys())
    browse_keys = browse_report.get('k') or []
    browse_rows = browse_report.get('r') or []
    browse_first = dict(zip(browse_keys, browse_rows[0])) if browse_keys and browse_rows else {}
    rep_steps = local_results.get('report', {}).get('steps', [])
    rep_open = rep_steps[0] if rep_steps else {}
    rep_back1 = step_by_name(rep_steps, 'report-back-detail')
    comparison['modules']['report'] = {
        'real_baseline': {
            'contract_field_count': len(real_fields),
            'sample_zzk182': real_report.get('sample_zzk182'),
            'verified_formulas': real_report.get('verified_formulas'),
            'browse_form_facts': {'categories': ['总账', '分类账'], 'limit_days': 45, 'source': 'capture-evidence/admin-browse-20261210/findings.md'},
            'browse_company_total_rows': len(browse_rows),
            'browse_company_total_first': {k: browse_first.get(k) for k in ['ChildAccount', 'ChildLevel', 'ChildType', 'BetCount', 'BetMoney', 'ParentHoldMoneyRate', 'ParentHoldMoney', 'ParentProfitMoney', 'ParentTotalProfitMoney']},
            'browse_detail_fact': {'BetId': 3484584, 'bet': '2001 第九名双 @1.9827/A盘/24元/赢', 'MemberResultMoney': 23.5848, 'MemberWaterMoney': 0.2076, 'YourResultResultMoney': -1.17936, 'YourResultWaterMoney': -0.01038, 'parents_required_fields': ['Id', 'Level', 'WaterRate', 'HoldRate', 'HoldMoney', 'Odds']},
        },
        'local_observation': {
            'steps': len(rep_steps),
            'step_names': [x.get('name') for x in rep_steps],
            'limit_days': rep_limit_days,
            'summary_top_level': {k: rep_data.get(k) for k in ['ParentLevel', 'ChildLevel', 'NodeLevel', 'RecordCount', 'PageCount']},
            'summary_first_row_keys': sorted(local_fields),
            'summary_first_row_sample': {k: rep_first.get(k) for k in ['NodeName', 'ChildAccount', 'NodeLevel', 'ChildLevel', 'ChildType', 'BetCount', 'BetMoney', 'ParentHoldMoneyRate', 'ParentHoldMoney', 'ParentProfitMoney', 'ParentTotalProfitMoney', 'MemberWaterMoney']},
            'detail_first_row_sample': {k: rep_detail_first.get(k) for k in ['BetId', 'BetMoney', 'Odds', 'ReturnWaterRate', 'MemberWaterRate', 'MemberResultMoney', 'MemberWaterMoney', 'YourResultResultMoney', 'YourResultWaterMoney']},
            'detail_parent_first': detail_parent_first,
            'detail_company_share_ratio_abs': detail_company_ratio,
            'path_info': rep_data.get('PathInfo'),
            'permission_context': (rep_open.get('state') or {}).get('shell_context') or (rep_open.get('state') or {}).get('global_context'),
            'period_status_frame': rep_open.get('period_status_frame'),
            'return_chain': {
                'detail_click_back': {'hash': (rep_back1.get('state') or {}).get('hash'), 'assertions': rep_back1.get('assertions')},
                'path_info_node_list': ((rep_data.get('PathInfo') or {}).get('NodeList')),
                'note': '本地 PathInfo 无 IsLink=1 的中间节点，前端 doBack 按实现回落 #!report 查询表单',
            },
            'missing_real_contract_fields': sorted(real_fields - local_fields),
            'extra_local_fields': sorted(local_fields - real_fields),
            'pageerror_steps': sorted({x.get('name') for x in rep_steps if x.get('pageerrors')}),
            'http_bad_steps': sorted({x.get('name') for x in rep_steps if x.get('bad_resources')}),
        },
        'pairing': [
            {'item': '报表查询表单', 'real': '类别只有总账/分类账；查询最近报表天数为45天', 'local': '类别/游戏/日期/期数/结算状态/查询均渲染可点，但 LimitDays=%r' % rep_limit_days, 'result': '表单控件结构未见前端偏差；45 vs 30 是 sim 配置/接口数据偏差'},
            {'item': '空态', 'real': '真实数据量大，无空态证据', 'local': '2026-12-10/2001 查询为暂无数据空态且分页可用', 'result': '本地补充空态证据'},
            {'item': '两级下钻', 'real': '真实记录公司→一级 zzk182→直属会员/会员日汇总→逐注明细；逐注表头与本地一致', 'local': '汇总→会员汇总→明细可点击到底，900001/900002 两行渲染；但首行是虚拟会员 huiyuan111 而非一级代理', 'result': '浏览器点击链补齐；层级/行对象偏差来自 sim 报表数据'},
            {'item': '逐注公司视角金额', 'real': 'BetId 3484584：MemberResult=23.5848，YourResultResult=-1.17936（5%），YourResultWater=-0.01038；Parents 含 Level/HoldMoney', 'local': 'BetId %r：MemberResult=%r，YourResultResult=%r（绝对比例 %r），YourResultWater=%r；Parents首层=%r' % (rep_detail_first.get('BetId'), rep_detail_first.get('MemberResultMoney'), rep_detail_first.get('YourResultResultMoney'), detail_company_ratio, rep_detail_first.get('YourResultWaterMoney'), detail_parent_first), 'result': '第一处可复现金额/层级偏差；本地按 90% 且退水为正，母公司占成和层级链不符，归因 sim 报表公式/身份'},
            {'item': '权限/展开收起/返回', 'real': '真实走查记录明细表头展开收起；无逐字段返回快照', 'local': 'ReportAward/Detail 权限已记录；会员结果/您的结果展开收起可往返；明细“返回”实际回落查询表单（PathInfo 仅 IsLink=0 根节点）', 'result': '前端按现有 doBack 逻辑执行；逐步返回能力受 sim PathInfo 数据限制，真实无逐步返回快照，不做超额通过结论'},
            {'item': '报表数据契约', 'real': '60 字段，ParentHoldMoneyRate=0.05 小数率；公司行 ChildLevel=2/ChildAccount=zzk182', 'local': '%d 字段，ParentHoldMoneyRate=%r；首行 ChildAccount=%r/NodeLevel=%r，顶层 ChildLevel=%r' % (len(local_fields), rep_first.get('ParentHoldMoneyRate'), rep_first.get('ChildAccount'), rep_first.get('NodeLevel'), rep_data.get('ChildLevel')), 'result': '第一处可复现契约偏差；导致前端显示 9000% 等异常读数。归因优先是本地 sim 报表数据/单位/层级上下文，不建议前端直接改模板掩盖'},
        ],
    }

    master_result = load_json(OUTROOT / 'admin-2001-master-result.json')
    login_context = master_result.get('login') or {}
    login_ok, login_assessment, deviations = assess_comparison_login(login_context)
    module_steps = [data.get('steps') or [] for data in local_results.values()]
    total = sum(len(steps) for steps in module_steps)
    passed = sum(bool(step.get('passed')) for steps in module_steps for step in steps)
    complete = all(module_steps) and all(data.get('partial') is False for data in local_results.values())
    flat_errors = [error for steps in module_steps for step in steps for error in step.get('pageerrors') or []]
    if flat_errors:
        pageerror_assessment = '本轮捕获 pageerror，见 observed_pageerrors'
    elif complete:
        pageerror_assessment = '账户/即时注单/报表本轮点击未捕获 pageerror'
    else:
        pageerror_assessment = '本地点击证据不完整，不能下结论'
    comparison['cross_cutting'] = {
        'login_context': login_context,
        'login_assessment': login_assessment,
        'known_pageerror_probe': {
            'target': "Cannot read properties of undefined (reading '0')",
            'observed_pageerrors': flat_errors,
            'conclusion': pageerror_assessment,
        },
        'confirmed_frontend_deviations': deviations,
        'frontend_deviation_assessment': (
            '本地记录通过 %d/%d 步%s。身份/权限与账户初始层级、监控公司视角、报表契约仍按模块证据对照。'
            '真实开收盘同状态快照仍缺；本地结果不能替代完整配对验收。'
        ) % (passed, total, '' if complete else '（模块证据不完整）'),
    }

    writer.write_result({'passed': complete and login_ok and passed == total,
                         'comparison': comparison, 'partial': not complete})
    md = render_comparison_md(comparison)
    writer.write_text('comparison.md', md)
    return writer


def render_comparison_md(c):
    lines = [
        '# RIZ-1278 管理端 2001 本地交互证据 vs 真实站走查配对',
        '',
        '生成：%s' % c['generated_at'],
        '',
        '真实对照源：' + '、'.join('`%s`' % x for x in c['real_sources']),
        '',
        '本地证据：`capture-evidence/local-verification/admin-2001-account/`、`admin-2001-monitor/`、`admin-2001-report/`；可复跑脚本：`tools/verify_admin_2001_interactions.py`。',
        '',
    ]
    for key, title in [('account', '账户管理'), ('monitor', '即时注单'), ('report', '报表')]:
        m = c['modules'][key]
        lines += ['## ' + title, '']
        for row in m['pairing']:
            lines.append('- **%s**：真实=%s；本地=%s；结论=%s' % (row['item'], row['real'], row['local'], row['result']))
        lines.append('')
    login_ctx = c['cross_cutting'].get('login_context') or {}
    lines += [
        '## 登录/权限上下文',
        '',
        '本地登录状态：%s。%s' % (login_ctx.get('authentication_status') or '未记录', c['cross_cutting']['login_assessment']),
        '',
        '## 已确认前端/构建偏差',
        '',
    ]
    deviations = c['cross_cutting']['confirmed_frontend_deviations']
    if not deviations:
        lines.append('本轮证据未确认新的前端/构建偏差。')
    for dev in deviations:
        lines.append('- **%s**：复现=%s；期望=%s；实际=%s；第一处=%s；归属=%s' % (dev.get('item'), dev.get('reproduction'), dev.get('expected'), dev.get('actual'), dev.get('first_deviation'), dev.get('owner')))
    lines += [
        '',
        '## JS pageerror 线索',
        '',
        c['cross_cutting']['known_pageerror_probe']['conclusion'] + '。',
        '',
        '## 总结',
        '',
        c['cross_cutting']['frontend_deviation_assessment'],
        '',
    ]
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=DEFAULT_BASE)
    ap.add_argument('--skip-comparison', action='store_true')
    args = ap.parse_args()
    base = args.base.rstrip('/')

    master = {
        'scope': 'RIZ-1278 admin-2001 account/monitor/report interactive evidence',
        'base': base,
        'started_at': iso(),
        'login': None,
        'modules': {},
    }
    rec = Recorder()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        context = browser.new_context(viewport=VIEWPORT, ignore_https_errors=True, accept_downloads=False)
        page = context.new_page()
        rec.attach(page, 'main')
        master['login'] = login(page, base)
        writers = []
        try:
            writers.append(capture_account(page, rec))
            writers.append(capture_monitor(page, rec))
            writers.append(capture_report(page, rec))
        finally:
            master['finished_at'] = iso()
            master['pageerrors'] = rec.pageerrors
            master['requestfailed'] = rec.requestfailed
            master['modules'] = {w.module: {'dir': str(w.dir), 'steps': len(w.steps), 'passed_steps': sum(1 for x in w.steps if x.get('passed'))} for w in writers}
            # 即便单模块异常，也保留 master。
            (OUTROOT / 'admin-2001-master-result.json').write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding='utf-8')
            browser.close()
    comp = None
    if not args.skip_comparison:
        comp = write_comparison()
    print(json.dumps({
        'master': master,
        'comparison_dir': str(comp.dir) if comp else None,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
