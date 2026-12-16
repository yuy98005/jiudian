#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1544 代理下级开户、别名、限额退水、状态：冻结树隔离浏览器验收。

只使用脚本所在仓库的产品代码和一次性 state 副本。不访问真实站，不写 group2，
不把密码、安全码或加密载荷写入证据。
"""
import hashlib
import json
import os
import shutil
import socket
import tempfile
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MAIN_SHARED = Path('/opt/workspaces/other-project/shared')


def pick_existing(env_key, paths):
    chosen = os.environ.get(env_key)
    if chosen:
        return Path(chosen)
    for path in paths:
        if path.exists():
            return path
    return paths[-1]


# state.seed.json 没有 dxqa02。优先用带该账号的快照；检出目录没有 gitignore 的 state.json 时，
# 回退到主工作区只读副本，再退到已跟踪的 state.json.bak-seed。脚本只复制到一次性目录。
SEED_STATE = pick_existing('DX_1544_SEED_STATE', (
    ROOT / 'shared' / 'state.json',
    MAIN_SHARED / 'state.json',
    ROOT / 'shared' / 'state.json.bak-seed',
    ROOT / 'shared' / 'state.seed.json',
))
SEED_BETS = pick_existing('DX_1544_SEED_BETS', (
    ROOT / 'shared' / 'bets.json',
    MAIN_SHARED / 'bets.json',
    ROOT / 'shared' / 'bets.seed.json',
))
OUTROOT = Path(os.environ.get(
    'DX_1544_OUT',
    '/opt/workspaces/other-project/capture-evidence/local-verification/coordinator/RIZ-1544/verify-agent-subaccount-open-alias-limit-water-status',
))
RUN_NAME = os.environ.get('DX_1544_RUN', 'run-1')
OUTDIR = OUTROOT / RUN_NAME
SAFE_CODE = 'QaSafe1544'
LOGIN_ACCOUNT = 'dxqa02'
SIBLING_ACCOUNTS = ('dxqa01', 'hyqa01', 'hyqa03')
READ_ACCOUNT = 'hyqa02'
REQUIRED_CHECKS = (
    'shell_identity_dxqa02',
    'existing_member_account_distinct_from_id',
    'existing_member_basic_readback',
    'existing_member_limit_water_visible',
    'row_login_and_manage_log_routes',
    'subagent_add_button_opens_form',
    'subagent_form_has_parent_and_money_fields',
    'subagent_password_mismatch_no_write',
    'subagent_back_no_write',
    'subagent_created',
    'subagent_parent_is_logged_in_agent',
    'member_parent_picker_opens_form',
    'member_form_parent_and_money',
    'member_password_mismatch_no_write',
    'member_back_no_write',
    'member_created_identity',
    'member_parent_is_logged_in_agent',
    'member_limit_water_saved_and_reread',
    'subagent_limit_water_saved',
    'member_disable_cancel_no_write',
    'member_disable_enable_readback',
    'member_pause_resume_readback',
    'member_lock_unlock_readback',
    'member_manage_log_shows_create_or_status',
    'subagent_alias_distinct_and_login',
    'member_alias_distinct_and_login',
    'sibling_branch_unchanged',
)


def secret(key):
    path = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.startswith(key + '='):
            return line.split('=', 1)[1].strip().strip('"').strip("'")
    return ''


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_http(proc, port, timeout=15):
    url = 'http://127.0.0.1:%d/' % port
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            raise RuntimeError('server exited early rc=%s port=%s' % (proc.returncode, port))
        try:
            import urllib.request
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return url.rstrip('/')
        except Exception:
            time.sleep(0.15)
    raise RuntimeError('server not ready on %s' % port)


class Evidence:
    def __init__(self, outdir):
        self.outdir = Path(outdir)
        if self.outdir.exists():
            shutil.rmtree(self.outdir)
        (self.outdir / 'shots').mkdir(parents=True)
        (self.outdir / 'maps').mkdir(parents=True)

    def save_json(self, name, obj):
        safe = ''.join(c if c.isalnum() or c in '_.-' else '_' for c in name)[:120]
        fp = self.outdir / 'maps' / (safe + '.json')
        fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        return str(fp.relative_to(self.outdir))

    def shot(self, page, name):
        safe = ''.join(c if c.isalnum() or c in '_.-' else '_' for c in name)[:120]
        fp = self.outdir / 'shots' / (safe + '.png')
        try:
            page.screenshot(path=str(fp), full_page=True)
            return str(fp.relative_to(self.outdir))
        except Exception as e:
            return 'shot-error:' + type(e).__name__


def step(result, name, **kw):
    row = {'step': name, 'ts': time.strftime('%Y-%m-%d %H:%M:%S')}
    row.update(kw)
    result.setdefault('steps', []).append(row)
    print('STEP', name, json.dumps(kw, ensure_ascii=False)[:1200], flush=True)


def check(result, name, ok, **detail):
    result.setdefault('checks', {})[name] = bool(ok)
    row = {'name': name, 'passed': bool(ok)}
    row.update(detail)
    result.setdefault('check_details', []).append(row)
    print('CHECK', name, bool(ok), json.dumps(detail, ensure_ascii=False)[:800], flush=True)
    return bool(ok)


def clean_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        path = u.path
        if '/(S(' in path:
            sid = path.split('/(S(', 1)[1].split(')', 1)[0]
            path = path.replace('/(S(' + sid + '))', '/(S(x))')
        return path
    except Exception:
        return url


def scrub_post(post):
    if not post:
        return None
    try:
        form = urllib.parse.parse_qs(post, keep_blank_values=True)
        out = {}
        for k, v in form.items():
            val = v[0] if len(v) == 1 else v
            if str(k).lower() in ('info', 'infos'):
                out[k] = '<encrypted len=%s>' % (len(str(val)) if val is not None else 0)
            elif k == 'Data' and isinstance(val, str):
                try:
                    data = json.loads(val)
                except Exception:
                    out[k] = '<unparsed len=%s>' % len(val)
                    continue
                if isinstance(data, dict):
                    data.pop('Info', None)
                    data.pop('LoginPwd', None)
                    data.pop('AgainLoginPwd', None)
                out[k] = data
            else:
                out[k] = val
        return out
    except Exception as e:
        return {'parse_error': type(e).__name__}


def load_accounts(state_file):
    data = json.loads(Path(state_file).read_text(encoding='utf-8'))
    return data.get('agent_accounts') or []


def fingerprint(rows, account):
    row = next((x for x in rows if str(x.get('Account') or '') == account), None)
    if not row:
        return {'account': account, 'found': False}
    return {
        'found': True,
        'Account': row.get('Account'),
        'CustomAccount': row.get('CustomAccount') or '',
        'IsCustomAccount': bool(row.get('IsCustomAccount')),
        'MemberId': row.get('MemberId'),
        'ParentId': row.get('ParentId'),
        'MemberLevel': row.get('MemberLevel'),
        'MoneyType': row.get('MoneyType'),
        'Nickname': row.get('Nickname'),
        'Amount': row.get('Amount'),
        'Balance': row.get('Balance'),
        'TotalHoldRate': row.get('TotalHoldRate'),
        'IsDisabled': bool(row.get('IsDisabled')),
        'IsPaused': bool(row.get('IsPaused')),
        'IsLocked': bool(row.get('IsLocked')),
        'ReturnWaterDone': bool(row.get('ReturnWaterDone')),
        'CustomDone': bool(row.get('CustomDone')),
    }


def row_by_account(state_file, account):
    return next((x for x in load_accounts(state_file) if str(x.get('Account') or '') == account), None)


def api_recorder(page, events):
    wanted = (
        '/Member/CreateMember', '/Member/UpdateMemberSetting', '/Member/GetMemberSetting',
        '/Member/GetMemberQuickLimitWater', '/Member/UpdateMemberLimitWater',
        '/Member/GetMemberList', '/Member/GetLowerMember',
        '/Member/DisableMember', '/Member/ResumeDisabledMember',
        '/Member/PauseMember', '/Member/ResumePausedMember',
        '/Member/LockMember', '/Member/ResumeLockedMember',
        '/Member/GetLoginLog', '/Member/GetManageLog', '/Member/SetSafeCode',
        '/Member/SetCustomAccount',
    )

    def on_response(r):
        if not any(x in r.url for x in wanted):
            return
        row = {'url': clean_url(r.url), 'status': r.status, 'ts': time.strftime('%H:%M:%S')}
        try:
            row['postData'] = scrub_post(r.request.post_data)
        except Exception as e:
            row['post_error'] = type(e).__name__
        try:
            data = r.json()
            row['response_status'] = data.get('Status')
            if isinstance(data.get('Data'), str):
                row['data_text'] = data.get('Data')
            d = data.get('Data')
            if isinstance(d, dict):
                limits = d.get('LimitWaterSetting') or []
                first = limits[0] if limits and isinstance(limits[0], dict) else {}
                row['data_summary'] = {
                    'Account': d.get('Account'),
                    'MemberId': d.get('MemberId'),
                    'MoneyType': d.get('MoneyType'),
                    'RecordCount': d.get('RecordCount') if 'RecordCount' in d else (d.get('SearchModel') or {}).get('RecordCount'),
                    'LimitCount': len(limits),
                    'FirstOneBetMax': first.get('OneBetMax'),
                    'FirstOneBetMin': first.get('OneBetMin'),
                    'MemberListCount': len(d.get('MemberList') or []) if isinstance(d.get('MemberList'), list) else None,
                }
        except Exception as e:
            row['json_error'] = type(e).__name__
        events.append(row)
    page.on('response', on_response)


def frame_main(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def login(page, base, account, password):
    page.goto(base + '/Member/Login', wait_until='domcontentloaded', timeout=15000)
    page.wait_for_selector('input[name=account]', timeout=10000)
    page.fill('input[name=account]', account)
    page.fill('input[name=password]', password)
    page.locator('#btn_submit,input[type=submit]').first.evaluate('e=>e.click()')
    page.wait_for_timeout(2500)
    for _ in range(6):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def is_shell_hash(h):
    text = h or ''
    return text.startswith('#!log.') or text.startswith('#!account.parent') or text.startswith('#!account.edit_member') or text.startswith('#!account.add')


def shell_iframe_hidden(page):
    try:
        return bool(page.evaluate('''()=>{const ifr=document.getElementById("ifr_main"); return !!(ifr && ifr.classList.contains("hide"))}'''))
    except Exception:
        return False


def goto_hash(page, h, wait=2500):
    # 登录日志、管理日志、选择上级渲染在外壳 #main；游戏 iframe 的路由表没有这些模块。
    if is_shell_hash(h):
        page.evaluate('(h)=>G.util.setHash(h)', h)
        page.wait_for_timeout(wait)
        return page
    fr = frame_main(page)
    if not fr:
        raise RuntimeError('ifr_main missing')
    fr.evaluate('(h)=>G.util.setHash(h)', h)
    page.wait_for_timeout(wait)
    return frame_main(page)


def wait_selector(page, selector, timeout=8):
    deadline = time.time() + timeout
    fr = frame_main(page)
    while time.time() < deadline:
        try:
            if shell_iframe_hidden(page) and page.locator(selector).count():
                return page
        except Exception:
            pass
        fr = frame_main(page) or fr
        try:
            if fr and fr.locator(selector).count():
                return fr
        except Exception:
            pass
        page.wait_for_timeout(200)
    try:
        if shell_iframe_hidden(page) and page.locator(selector).count():
            return page
    except Exception:
        pass
    return frame_main(page) or fr


def find_layer(page, fr, needle, exclude=None):
    for scope in (fr, page):
        if not scope:
            continue
        try:
            found = scope.evaluate('''(x)=>{
              const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
              return [...document.querySelectorAll('.layui-layer')].filter(vis).some(l=>{
                const text=l.innerText||'';
                if(x.needle && !text.includes(x.needle)) return false;
                if(x.exclude && text.includes(x.exclude)) return false;
                return true;
              });
            }''', {'needle': needle or '', 'exclude': exclude or ''})
            if found:
                return True
        except Exception:
            continue
    return None


def fill_visible_layer_secret(page, fr, needle, exclude, value):
    # 层序号会在弹层关闭后前移。按当前 DOM 一次查找并填写，避免对已消失的 nth 等待。
    for scope in (fr, page):
        if not scope:
            continue
        try:
            ok = scope.evaluate('''(x)=>{
              const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
              const lay=[...document.querySelectorAll('.layui-layer')].filter(vis).find(l=>{
                const text=l.innerText||'';
                if(x.needle && !text.includes(x.needle)) return false;
                if(x.exclude && text.includes(x.exclude)) return false;
                return true;
              });
              if(!lay) return false;
              const input=lay.querySelector('input[name=infos]');
              const submit=lay.querySelector('input[type=submit]');
              const form=input&&input.form;
              const $=window.jQuery||window.$;
              // 模块未完成 validate 绑定时点击不会提交，停用第一次会只留下 Status=7。
              if(!input||!submit||!form||!$||!$(form).data('validator')) return false;
              input.value=x.value;
              input.dispatchEvent(new Event('input',{bubbles:true}));
              input.dispatchEvent(new Event('change',{bubbles:true}));
              submit.click();
              return true;
            }''', {'needle': needle or '', 'exclude': exclude or '', 'value': value})
            if ok:
                return True
        except Exception:
            continue
    return False


def api_rows(events, needle, start):
    return [x for x in events[start:] if needle in x.get('url', '') and x.get('response_status') is not None]


def complete_safe_flow(page, fr, timeout=9, require_layer=False, events=None, needle='', start=0):
    # Status=7 的安全码层在接口返回后才出现。require_layer 时不能因为层还没出来就返回。
    actions = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame_main(page) or fr
        if fill_visible_layer_secret(page, fr, '设定安全设置密码', '', SAFE_CODE):
            actions.append('set_safe_code')
            page.wait_for_timeout(1400)
            continue
        if fill_visible_layer_secret(page, fr, '安全设置密码', '设定安全设置密码', SAFE_CODE):
            actions.append('verify_safe_code')
            page.wait_for_timeout(800)
            return actions
        if events is not None and needle:
            got = api_rows(events, needle, start)
            if got and got[-1].get('response_status') != 7:
                return actions
        if not require_layer and not find_layer(page, fr, '安全设置密码'):
            return actions
        page.wait_for_timeout(250)
    return actions


def click_layer_button(page, fr, needle, sel, timeout=4):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame_main(page) or fr
        for scope in (fr, page):
            if not scope:
                continue
            try:
                clicked = scope.evaluate('''(x)=>{
                  const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
                  const layers=[...document.querySelectorAll('.layui-layer')].filter(vis);
                  const lay=x.needle?layers.find(l=>(l.innerText||'').includes(x.needle)):layers[0];
                  if(!lay) return false;
                  const btn=lay.querySelector(x.sel);
                  if(!btn) return false;
                  btn.click();
                  return true;
                }''', {'needle': needle or '', 'sel': sel})
                if clicked:
                    return True
            except Exception:
                pass
        page.wait_for_timeout(200)
    return False


def wait_api(events, needle, start, timeout, page, count=1):
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = [x for x in events[start:] if needle in x.get('url', '') and x.get('response_status') is not None]
        if len(rows) >= count:
            return rows[-1], rows
        page.wait_for_timeout(150)
    rows = [x for x in events[start:] if needle in x.get('url', '') and x.get('response_status') is not None]
    return (rows[-1] if rows else None), rows


def set_radio(fr, name, value):
    loc = fr.locator('input[name="%s"][value="%s"]' % (name, value))
    if loc.count():
        loc.first.evaluate('e=>{e.checked=true;e.dispatchEvent(new Event("change",{bubbles:true}))}')


def form_identity(fr):
    if not fr:
        return {}
    return fr.evaluate('''()=>{
      const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
      const val=name=>{const e=document.querySelector('[name="'+name+'"]');return e?e.value:null};
      const radios=[...document.querySelectorAll('input[name=MoneyType]')].map(e=>({type:e.type,value:e.value,checked:!!e.checked,visible:vis(e)}));
      const holds=[...document.querySelectorAll('input[name=ParentHoldRate],input.ParentHoldRate')].length;
      return {
        hash:location.hash,
        accountModule:document.querySelectorAll('#account_basic').length,
        accountText:(document.body.innerText||'').slice(0,500),
        accountField:val('Account'),
        memberId:val('MemberId'),
        parentId:val('ParentId'),
        memberLevel:val('MemberLevel'),
        moneyType:val('MoneyType'),
        nickname:val('Nickname'),
        moneyRadios:radios,
        holdInputs:holds,
        amountMax:(document.querySelector('[name=Amount]')||{}).getAttribute&&document.querySelector('[name=Amount]').getAttribute('max'),
        oddsGap:document.querySelectorAll('.fn-odds-gap-setting,a.fn-odds-gap-setting').length,
      }
    }''')


def list_row(fr, account):
    if not fr:
        return {'found': False}
    return fr.evaluate('''(account)=>{
      const txt=e=>(e&&e.innerText||'').trim().replace(/\\s+/g,' ');
      const row=[...document.querySelectorAll('#tbody > tr')].find(x=>(x.innerText||'').includes(account));
      if(!row) return {found:false,hash:location.hash,body:(document.body.innerText||'').slice(0,400)};
      const link=row.querySelector('.account-list-link');
      const bd=row.querySelector('.status-bd');
      return {
        found:true,hash:location.hash,text:txt(row).slice(0,500),
        accountText:(link&&link.innerText||'').trim(),
        statusButton:[...row.querySelectorAll('.fn-status-popup')].map(x=>x.value),
        actions:bd?[...bd.querySelectorAll('a')].map(a=>({text:txt(a),cls:a.className,memberid:a.getAttribute('data-memberid')})): [],
        ops:[...row.querySelectorAll('td.listop a')].map(a=>({text:txt(a),cls:a.className})),
      }
    }''', account)


def fill_create(fr, account, nickname, password, again):
    for name, value in (('Account', account), ('Nickname', nickname), ('LoginPwd', password), ('AgainLoginPwd', again)):
        loc = fr.locator('[name=%s]' % name)
        if loc.count():
            loc.first.fill(value)
    set_radio(fr, 'IsMultipleBet', '1')
    set_radio(fr, 'MoneyType', '1')
    amt = fr.locator('[name=Amount]')
    if amt.count():
        try:
            if not (amt.first.input_value() or '').strip():
                amt.first.fill('0')
        except Exception:
            pass


def open_create_via_list(page, level):
    fr = goto_hash(page, '#!account.list?MemberLevel=%s&status=1' % level)
    fr = wait_selector(page, '.fn-add-member', timeout=8)
    before = fr.evaluate('location.hash') if fr else ''
    param = None
    if fr and fr.locator('.fn-add-member').count():
        param = fr.locator('.fn-add-member').first.get_attribute('param')
        fr.locator('.fn-add-member').first.evaluate('e=>e.click()')
    page.wait_for_timeout(1800)
    fr = frame_main(page)
    iframe_after = fr.evaluate('location.hash') if fr else ''
    shell_after = page.evaluate('location.hash')
    after = shell_after if 'account.parent' in (shell_after or '') else iframe_after
    return fr, {
        'before': before, 'after': after, 'iframeAfter': iframe_after, 'shellAfter': shell_after, 'param': param,
        'openedBasic': 'account.account_basic' in (iframe_after or ''),
        'openedParent': 'account.parent' in (shell_after or ''),
    }


def submit_create(page, fr, events):
    before = len(events)
    fr.locator('.fn-submit').first.evaluate('e=>e.click()')
    page.wait_for_timeout(900)
    actions = complete_safe_flow(page, fr)
    resp, rows = wait_api(events, '/Member/CreateMember', before, 8, page)
    if not rows or (rows[-1].get('response_status') not in (1, 2)):
        actions += complete_safe_flow(page, frame_main(page) or fr, timeout=6)
        resp, rows = wait_api(events, '/Member/CreateMember', before, 6, page)
    payload = ((resp or {}).get('postData') or {}).get('Data') if isinstance((resp or {}).get('postData'), dict) else {}
    if not isinstance(payload, dict):
        payload = {}
    return {
        'actions': actions,
        'statuses': [x.get('response_status') for x in rows],
        'finalStatus': (resp or {}).get('response_status'),
        'memberIdText': (resp or {}).get('data_text'),
        'payloadParentId': payload.get('ParentId'),
        'payloadMoneyType': payload.get('MoneyType'),
        'payloadLevel': payload.get('MemberLevel'),
    }


def save_limit(page, fr, events, new_max):
    box = fr.locator('input[name=OneBetMax]')
    old = box.first.input_value() if box.count() else None
    if box.count():
        box.first.fill(str(new_max))
    before = len(events)
    submit = fr.locator('#form3 input[type=submit]')
    if submit.count():
        submit.first.evaluate('e=>e.click()')
    page.wait_for_timeout(800)
    actions = complete_safe_flow(page, fr)
    resp, rows = wait_api(events, '/Member/UpdateMemberLimitWater', before, 8, page)
    if not rows or rows[-1].get('response_status') != 1:
        actions += complete_safe_flow(page, frame_main(page) or fr, timeout=5)
        resp, rows = wait_api(events, '/Member/UpdateMemberLimitWater', before, 5, page)
    click_layer_button(page, fr, '保存成功', '.layui-layer-btn0', timeout=2)
    return {'old': old, 'actions': actions, 'statuses': [x.get('response_status') for x in rows], 'final': (resp or {}).get('response_status')}


def click_account_row(scope, account, selector):
    # 按当前文档里的账户行点击。不使用会卡住 30 秒的 nth / 链式 locator。
    return scope.evaluate('''(x)=>{
      const rows=[...document.querySelectorAll('#account #tbody > tr')];
      const row=rows.find(r=>(r.innerText||'').includes(x.account));
      const hash=location.hash;
      if(!row){
        return {ok:false, hash, rowCount:rows.length, sample:rows.slice(0,3).map(r=>(r.innerText||'').replace(/\\s+/g,' ').slice(0,80))};
      }
      const el=row.querySelector(x.selector);
      if(!el){
        const hd=row.querySelector('.status-hd');
        return {ok:false, hash, found:true, status:((hd&&hd.innerText)||'').replace(/\\s+/g,' ').slice(0,80), text:(row.innerText||'').replace(/\\s+/g,' ').slice(0,160)};
      }
      el.click();
      return {ok:true, hash};
    }''', {'account': account, 'selector': selector})


def list_scopes(page):
    scopes = []
    fr = frame_main(page)
    if fr:
        scopes.append(fr)
    if shell_iframe_hidden(page):
        scopes.append(page)
    return scopes


def click_account_row_visible(page, account, selector):
    last = {'ok': False, 'reason': 'no-scope'}
    for scope in list_scopes(page):
        try:
            last = click_account_row(scope, account, selector)
        except Exception as e:
            last = {'ok': False, 'error': type(e).__name__ + ':' + str(e)[:160]}
            continue
        if last.get('ok'):
            return last
    return last


def wait_account_row_click(page, account, selector, timeout):
    deadline = time.time() + timeout
    last = {'ok': False}
    while time.time() < deadline:
        last = click_account_row_visible(page, account, selector)
        if last.get('ok'):
            return last
        page.wait_for_timeout(200)
    return last


def click_confirm_choice(page, fr, needle, confirm, timeout=4):
    # 确认文案是「确定 停用 吗？」。只点该层按钮上的「确定」或「取消」，不按层序号。
    label = '确定' if confirm else '取消'
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame_main(page) or fr
        for scope in (page, fr):
            if not scope:
                continue
            try:
                clicked = scope.evaluate('''(x)=>{
                  const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
                  const lay=[...document.querySelectorAll('.layui-layer')].filter(vis).find(l=>{
                    const text=l.innerText||'';
                    if(text.includes('安全设置密码')) return false;
                    return text.includes(x.needle) && text.includes('吗');
                  });
                  if(!lay) return false;
                  const btn=[...lay.querySelectorAll('.layui-layer-btn a, .layui-layer-btn button')].find(b=>(b.innerText||'').trim()===x.label);
                  if(!btn) return false;
                  btn.click();
                  return true;
                }''', {'needle': needle, 'label': label})
                if clicked:
                    return True
            except Exception:
                pass
        page.wait_for_timeout(200)
    return False


def status_action(page, fr, events, account, cls, needle, api_name, confirm=True):
    target = '#!account.list?MemberLevel=11&status=0&account=%s' % account
    before = len(events)
    click_layer_button(page, frame_main(page) or fr, '保存成功', '.layui-layer-btn0', timeout=1)
    goto_hash(page, target, wait=1200)
    opened = wait_account_row_click(page, account, '.fn-status-popup', 8)
    if not opened.get('ok'):
        # 同一 hash 再次进入可能不换文档。先离开列表再回来，只重试这一次导航。
        goto_hash(page, '#!account.list?MemberLevel=11&status=1', wait=700)
        goto_hash(page, target, wait=1200)
        opened = wait_account_row_click(page, account, '.fn-status-popup', 6)
    if not opened.get('ok'):
        return {
            'clicked': False,
            'statuses': [],
            'final': None,
            'writeCount': 0,
            'popup': opened,
            'row': {'found': False, 'statusButton': [], 'actions': [], 'text': ''},
        }
    page.wait_for_timeout(250)
    acted = wait_account_row_click(page, account, cls, 4)
    if not acted.get('ok'):
        return {
            'clicked': False,
            'statuses': [],
            'final': None,
            'writeCount': 0,
            'popup': opened,
            'action': acted,
            'row': {'found': bool(opened.get('ok')), 'statusButton': [], 'actions': [], 'text': ''},
        }
    page.wait_for_timeout(400)
    clicked = click_confirm_choice(page, frame_main(page) or fr, needle, confirm, timeout=5)
    if confirm:
        complete_safe_flow(page, frame_main(page) or fr, timeout=10, require_layer=True, events=events, needle=api_name, start=before)
    resp, rows = wait_api(events, api_name, before, 8, page)
    if confirm and rows and rows[-1].get('response_status') == 7:
        complete_safe_flow(page, frame_main(page) or fr, timeout=8, require_layer=True, events=events, needle=api_name, start=before)
        deadline = time.time() + 8
        while time.time() < deadline:
            rows = api_rows(events, api_name, before)
            if rows and rows[-1].get('response_status') != 7:
                resp = rows[-1]
                break
            page.wait_for_timeout(150)
        else:
            rows = api_rows(events, api_name, before)
            resp = rows[-1] if rows else None
    page.wait_for_timeout(800)
    fr = goto_hash(page, target, wait=1500)
    summary = list_row(fr, account)
    return {
        'clicked': clicked,
        'statuses': [x.get('response_status') for x in rows],
        'final': (resp or {}).get('response_status'),
        'writeCount': len(rows),
        'popup': opened,
        'row': {k: summary.get(k) for k in ('found', 'statusButton', 'actions', 'text')},
    }


def skip_otp(page):
    page.wait_for_selector('#giveup', timeout=10000)
    page.locator('#giveup').click()
    page.wait_for_timeout(800)
    for _ in range(2):
        btn = page.locator('.layui-layer-btn a', has_text='暂不绑订')
        if not btn.count():
            break
        btn.last.click()
        page.wait_for_timeout(900)


def set_custom(page, custom, old_pw, new_pw):
    page.wait_for_selector('#custom_account', timeout=10000)
    page.locator('#custom_account').fill(custom)
    page.locator('#old_password').fill(old_pw)
    page.locator('#new_pwd').fill(new_pw)
    if page.locator('#confirm_password').count():
        page.locator('#confirm_password').fill(new_pw)
    page.locator('#btn_submit').click()


def shell_global(page):
    return page.evaluate('''()=>({
      Level:window.Global&&Global.Level,
      Account:window.Global&&Global.Account,
      MainAccount:window.Global&&Global.MainAccount,
      url:location.pathname
    })''')


def ensure_local_crypto_assets():
    """git archive 不含 sim 登录用的本地 RSA/会话文件；隔离检出需从主工作区 shared 复制。"""
    shared = ROOT / 'shared'
    fallback = Path('/opt/workspaces/other-project/shared')
    for name in ('local_rsa_private.pem', 'local_rsa_public.hex', 'local_session_secret'):
        dst = shared / name
        if dst.exists():
            continue
        src = fallback / name
        if not src.exists():
            continue
        shutil.copy2(src, dst)
        if name.endswith('.pem') or name.endswith('_secret'):
            try:
                dst.chmod(0o600)
            except Exception:
                pass


def prepare_isolation():
    iso = Path('/opt/ops/tmp/daxin-state-isolation')
    iso.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix='riz1544-%s-' % RUN_NAME, dir=str(iso)))
    state = dest / 'state.json'
    bets = dest / 'bets.json'
    if not SEED_STATE.exists():
        raise RuntimeError('seed state missing')
    shutil.copyfile(SEED_STATE, state)
    if SEED_BETS.exists():
        shutil.copyfile(SEED_BETS, bets)
    else:
        bets.write_text('[]', encoding='utf-8')
    return dest, state, bets


def start_server(end, env, logs):
    server_dir = ROOT / ('daxin-agent' if end == 'agent' else 'daxin-member')
    port = free_port()
    log_fp = logs / ('%s-%s.log' % (end, port))
    fh = open(log_fp, 'w')
    child = dict(env)
    child['PORT'] = str(port)
    child['PYTHONUNBUFFERED'] = '1'
    proc = subprocess.Popen([sys.executable, 'server.py'], cwd=str(server_dir), env=child, stdout=fh, stderr=subprocess.STDOUT)
    url = wait_http(proc, port)
    return {'end': end, 'proc': proc, 'url': url, 'log': fh, 'port': port}


def stop_servers(servers):
    for row in servers:
        proc = row['proc']
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            row['log'].close()
        except Exception:
            pass


def main():
    ev = Evidence(OUTDIR)
    suffix = str(int(time.time()))[-6:]
    agent_account = 's2' + suffix
    member_account = 'm2' + suffix
    agent_alias = 'a2' + suffix
    member_alias = 'b2' + suffix
    password = 'Qa' + suffix + 'Ax'
    alias_password = 'Qb' + suffix + 'Ax'
    result = {
        'script': 'tools/verify_riz1544_subaccount_open_alias_limit_water.py',
        'run': RUN_NAME,
        'root': str(ROOT),
        'base_commit': os.environ.get('DX_BASE', ''),
        'seed_state_sha256': sha256_file(SEED_STATE),
        'seed_state_name': SEED_STATE.name,
        'login_account': LOGIN_ACCOUNT,
        'created': {'agent': agent_account, 'member': member_account, 'agent_alias': agent_alias, 'member_alias': member_alias},
        'checks': {},
        'steps': [],
        'real_site': 'not_visited',
    }
    ensure_local_crypto_assets()
    iso, state, bets = prepare_isolation()
    result['isolation_dir'] = str(iso)
    before_fp = {name: fingerprint(load_accounts(state), name) for name in SIBLING_ACCOUNTS + (READ_ACCOUNT, LOGIN_ACCOUNT)}
    ev.save_json('sibling-before', before_fp)
    viewer = before_fp[LOGIN_ACCOUNT]
    env = os.environ.copy()
    env.update({
        'DAXIN_STATE_FILE': str(state),
        'DAXIN_BETS_FILE': str(bets),
        'DAXIN_STATE_ISOLATED': '1',
        'DAXIN_GO_CONTROL_SYNC': '0',
        'DAXIN_GO_ODDS_SYNC': '0',
    })
    for key in ('DAXIN_AGENT_LOCAL', 'DAXIN_MEMBER_LOCAL', 'DAXIN_ADMIN_LOCAL', 'DAXIN_FRONTEND_LOCAL'):
        env.pop(key, None)
    logs = OUTDIR / 'server-logs'
    logs.mkdir(parents=True, exist_ok=True)
    servers = []
    browser = None
    try:
        servers.append(start_server('agent', env, logs))
        servers.append(start_server('member', env, logs))
        agent_base = servers[0]['url']
        member_base = servers[1]['url']
        result['ports'] = {'agent': servers[0]['port'], 'member': servers[1]['port']}
        pw = secret('DAXIN_TEST_DXQA02_PASSWORD')
        if not pw:
            raise RuntimeError('missing dxqa02 local password key')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1500, 'height': 950})
            page = ctx.new_page()
            events = []
            api_recorder(page, events)
            login(page, agent_base, LOGIN_ACCOUNT, pw)
            logged = '/App/Index' in page.url
            shell = shell_global(page) if logged else {'url': clean_url(page.url)}
            ev.shot(page, 'shell')
            step(result, 'login_shell', logged=logged, shell=shell)
            check(result, 'shell_identity_dxqa02',
                  logged and shell.get('Account') == LOGIN_ACCOUNT and int(shell.get('Level') or 0) == int(viewer.get('MemberLevel') or 0),
                  shell=shell, expectedLevel=viewer.get('MemberLevel'), expectedId=viewer.get('MemberId'))

            fr = goto_hash(page, '#!account.list?MemberLevel=11&status=0&account=%s' % READ_ACCOUNT)
            fr = wait_selector(page, '#tbody', timeout=8)
            row = list_row(fr, READ_ACCOUNT)
            ev.save_json('hyqa02-row', row)
            ev.shot(page, 'hyqa02-list')
            step(result, 'hyqa02_list', found=row.get('found'), accountText=row.get('accountText'), ops=row.get('ops'))
            check(result, 'existing_member_account_distinct_from_id',
                  row.get('found') and row.get('accountText') == READ_ACCOUNT and str(viewer.get('MemberId')) != READ_ACCOUNT,
                  accountText=row.get('accountText'))

            edit = next((x for x in (row.get('ops') or []) if x.get('text') in ('修改', '查看')), None)
            if edit:
                fr.locator('#tbody > tr', has_text=READ_ACCOUNT).locator('td.listop a', has_text=edit['text']).first.evaluate('e=>e.click()')
                page.wait_for_timeout(1800)
            else:
                fr = goto_hash(page, '#!account.account_basic?MemberLevel=11&memberid=%s&parent_level=3&gameid=2001&type=edit' % before_fp[READ_ACCOUNT].get('MemberId'))
            fr = wait_selector(page, '#account_basic', timeout=8)
            ident = form_identity(fr)
            ev.save_json('hyqa02-basic', ident)
            ev.shot(page, 'hyqa02-basic')
            step(result, 'hyqa02_basic', parentId=ident.get('parentId'), moneyType=ident.get('moneyType'), holdInputs=ident.get('holdInputs'), memberId=ident.get('memberId'))
            check(result, 'existing_member_basic_readback',
                  ident.get('accountModule') == 1 and str(ident.get('memberId') or '') == str(before_fp[READ_ACCOUNT].get('MemberId')) and (READ_ACCOUNT in (ident.get('accountText') or '')),
                  memberId=ident.get('memberId'), moneyType=ident.get('moneyType'), holdInputs=ident.get('holdInputs'))

            fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=11&parent_level=3&gameid=2001' % before_fp[READ_ACCOUNT].get('MemberId'))
            fr = wait_selector(page, '#account_returnwater, input[name=OneBetMin]', timeout=8)
            water = fr.evaluate('''()=>({
              hash:location.hash,
              mins:document.querySelectorAll('input[name=OneBetMin]').length,
              waters:document.querySelectorAll('input.returnwaterrate').length,
              templateError:(document.body.innerText||'').includes('{Template Error}'),
              head:(document.body.innerText||'').slice(0,240)
            })''') if fr else {}
            ev.save_json('hyqa02-water-read', water)
            step(result, 'hyqa02_water_read', **water)
            check(result, 'existing_member_limit_water_visible',
                  water.get('mins', 0) > 0 and water.get('waters', 0) > 0 and not water.get('templateError'),
                  **water)

            fr = goto_hash(page, '#!account.list?MemberLevel=11&status=0&account=%s' % READ_ACCOUNT, wait=1800)
            log_click = False
            if fr and fr.locator('#tbody > tr', has_text=READ_ACCOUNT).locator('.fn-memberlogin').count():
                fr.locator('#tbody > tr', has_text=READ_ACCOUNT).locator('.fn-memberlogin').first.evaluate('e=>e.click()')
                page.wait_for_timeout(1800)
                log_click = True
            shell_hash = page.evaluate('location.hash')
            login_log = {'hash': shell_hash, 'module': False, 'text': '', 'rows': 0}
            if 'log.memberlogin' in (shell_hash or ''):
                page.wait_for_timeout(600)
                login_log = page.evaluate('''()=>({
                  hash:location.hash,
                  module:!!document.querySelector('#memberlogin'),
                  text:((document.querySelector('#main')||document.body).innerText||'').slice(0,400),
                  rows:document.querySelectorAll('#memberlogin #tbody tr').length
                })''')
            ev.save_json('hyqa02-login-log', login_log)
            manage_log = {'hash': '', 'module': False, 'text': ''}
            if login_log.get('module'):
                guide = page.locator('#memberlogin a, .guide a', has_text='账户管理日志')
                if guide.count():
                    guide.first.evaluate('e=>e.click()')
                else:
                    page.evaluate('(h)=>G.util.setHash(h)', '#!log.membermanage?memberid=%s&account=%s&nickname=&gameid=2001&link=manage' % (before_fp[READ_ACCOUNT].get('MemberId'), READ_ACCOUNT))
                page.wait_for_timeout(1800)
                manage_log = page.evaluate('''()=>({
                  hash:location.hash,
                  module:!!document.querySelector('#membermanage'),
                  text:((document.querySelector('#main')||document.body).innerText||'').slice(0,500)
                })''')
            ev.save_json('hyqa02-manage-log', manage_log)
            ev.shot(page, 'hyqa02-manage-log')
            step(result, 'hyqa02_logs', clicked=log_click, login=login_log, manage=manage_log)
            check(result, 'row_login_and_manage_log_routes',
                  bool(login_log.get('module')) and 'log.memberlogin' in (login_log.get('hash') or '') and bool(manage_log.get('module')) and 'log.membermanage' in (manage_log.get('hash') or ''),
                  loginHash=login_log.get('hash'), manageHash=manage_log.get('hash'))

            fr, add_info = open_create_via_list(page, 4)
            ev.save_json('agent-add-entry', add_info)
            step(result, 'agent_add_entry', **add_info)
            check(result, 'subagent_add_button_opens_form', add_info.get('openedBasic') is True, **{k: add_info.get(k) for k in ('before', 'after', 'openedBasic')})
            if not add_info.get('openedBasic'):
                fr = goto_hash(page, '#!account.account_basic?MemberLevel=4&parent_level=3&is_select=false&gameid=2001&memberid=0&type=add')
                fr = wait_selector(page, '#account_basic .fn-submit', timeout=8)
            ident = form_identity(fr)
            check(result, 'subagent_form_has_parent_and_money_fields',
                  ident.get('accountModule') == 1 and ident.get('parentId') is not None and ident.get('moneyType') is not None,
                  parentId=ident.get('parentId'), moneyType=ident.get('moneyType'), moneyRadios=ident.get('moneyRadios'))
            fill_create(fr, agent_account, '隔离下级代理', password, password + 'x')
            before_n = len(events)
            fr.locator('.fn-submit').first.evaluate('e=>e.click()')
            page.wait_for_timeout(800)
            mismatch = '你的输入不相同' in (fr.locator('body').inner_text() or '')
            mismatch_writes = [x for x in events[before_n:] if '/Member/CreateMember' in x.get('url', '')]
            check(result, 'subagent_password_mismatch_no_write', mismatch and not mismatch_writes, mismatch=mismatch, writes=len(mismatch_writes))
            fr.locator('[name=AgainLoginPwd]').first.fill(password)
            before_n = len(events)
            fr.locator('.fn-account-history-back').first.evaluate('e=>e.click()')
            page.wait_for_timeout(1200)
            back_writes = [x for x in events[before_n:] if '/Member/CreateMember' in x.get('url', '')]
            check(result, 'subagent_back_no_write', not back_writes, writes=len(back_writes))

            fr, direct_add = open_create_via_list(page, 4)
            ev.save_json('agent-direct-add', direct_add)
            if not direct_add.get('openedBasic'):
                fr = goto_hash(page, '#!account.account_basic?MemberLevel=4&parent_level=3&is_select=false&gameid=2001&memberid=0&type=add')
            fr = wait_selector(page, '#account_basic .fn-submit', timeout=8)
            fill_create(fr, agent_account, '隔离下级代理', password, password)
            created_agent = submit_create(page, fr, events)
            ev.save_json('agent-create', created_agent)
            step(result, 'agent_create', **{k: created_agent[k] for k in ('statuses', 'finalStatus', 'payloadParentId', 'payloadMoneyType', 'memberIdText', 'actions')})
            agent_row = row_by_account(state, agent_account) or {}
            check(result, 'subagent_created',
                  created_agent.get('finalStatus') == 1 and agent_row.get('Account') == agent_account and str(agent_row.get('MemberId')) != agent_account and not agent_row.get('CustomAccount'),
                  memberId=agent_row.get('MemberId'), parentId=agent_row.get('ParentId'), moneyType=agent_row.get('MoneyType'))
            sent_parent = created_agent.get('payloadParentId')
            check(result, 'subagent_parent_is_logged_in_agent',
                  str(agent_row.get('ParentId') or '') == str(viewer.get('MemberId')) and str(sent_parent if sent_parent is not None else '0') in ('0', ''),
                  parentId=agent_row.get('ParentId'), viewerId=viewer.get('MemberId'), payloadParentId=sent_parent)

            fr, member_add = open_create_via_list(page, 11)
            ev.save_json('member-add-entry', member_add)
            step(result, 'member_add_entry', **member_add)
            picker_opened = bool(member_add.get('openedParent'))
            picked = False
            picker_error = ''
            if picker_opened:
                try:
                    surface = wait_selector(page, '#select_parent', timeout=6) or page
                    if surface.locator('select[name=MemberLevel]').count():
                        surface.locator('select[name=MemberLevel]').select_option(str(viewer.get('MemberLevel')))
                        page.wait_for_timeout(1200)
                    if surface.locator('#select_parent input[name=account]').count():
                        surface.locator('#select_parent input[name=account]').fill(LOGIN_ACCOUNT)
                        surface.locator('#select_parent input[type=submit]').first.evaluate('e=>e.click()')
                        page.wait_for_timeout(1500)
                    link = surface.locator('#select_parent #tbody tr', has_text=LOGIN_ACCOUNT).locator('a.fn-addsub', has_text='直属会员')
                    if link.count():
                        link.first.evaluate('e=>e.click()')
                        page.wait_for_timeout(1800)
                        fr = frame_main(page)
                        picked = 'account.account_basic' in (fr.evaluate('location.hash') if fr else '')
                except Exception as e:
                    picker_error = type(e).__name__ + ':' + str(e)[:240]
                    step(result, 'member_picker_error', error=picker_error)
            check(result, 'member_parent_picker_opens_form', picker_opened and picked, picker=member_add.get('after'), picked=picked, error=picker_error)
            if not picked:
                fr = goto_hash(page, '#!account.account_basic?MemberLevel=11&parent_level=%s&parent_id=%s&gameid=2001&memberid=0&type=add' % (viewer.get('MemberLevel'), viewer.get('MemberId')))
                fr = wait_selector(page, '#account_basic .fn-submit', timeout=8)
            ident = form_identity(fr)
            ev.save_json('member-create-form', {k: ident.get(k) for k in ('parentId', 'memberLevel', 'moneyType', 'moneyRadios', 'holdInputs', 'amountMax')})
            check(result, 'member_form_parent_and_money',
                  str(ident.get('parentId') or '') == str(viewer.get('MemberId')) and ident.get('moneyType') not in (None, ''),
                  parentId=ident.get('parentId'), moneyType=ident.get('moneyType'), radios=ident.get('moneyRadios'))
            fill_create(fr, member_account, '隔离会员', password, password + 'x')
            before_n = len(events)
            fr.locator('.fn-submit').first.evaluate('e=>e.click()')
            page.wait_for_timeout(700)
            member_mismatch = '你的输入不相同' in (fr.locator('body').inner_text() or '')
            member_mismatch_writes = [x for x in events[before_n:] if '/Member/CreateMember' in x.get('url', '')]
            check(result, 'member_password_mismatch_no_write', member_mismatch and not member_mismatch_writes, mismatch=member_mismatch)
            fr.locator('[name=AgainLoginPwd]').first.fill(password)
            before_n = len(events)
            fr.locator('.fn-account-history-back').first.evaluate('e=>e.click()')
            page.wait_for_timeout(1000)
            check(result, 'member_back_no_write', not [x for x in events[before_n:] if '/Member/CreateMember' in x.get('url', '')])
            fr = goto_hash(page, '#!account.account_basic?MemberLevel=11&parent_level=%s&parent_id=%s&gameid=2001&memberid=0&type=add' % (viewer.get('MemberLevel'), viewer.get('MemberId')))
            fr = wait_selector(page, '#account_basic .fn-submit', timeout=8)
            fill_create(fr, member_account, '隔离会员', password, password)
            created_member = submit_create(page, fr, events)
            ev.save_json('member-create', created_member)
            step(result, 'member_create', **{k: created_member[k] for k in ('statuses', 'finalStatus', 'payloadParentId', 'payloadMoneyType', 'memberIdText', 'actions')})
            member_row = row_by_account(state, member_account) or {}
            check(result, 'member_created_identity',
                  created_member.get('finalStatus') == 1 and member_row.get('Account') == member_account and str(member_row.get('MemberId')) not in ('', member_account) and not member_row.get('CustomAccount'),
                  memberId=member_row.get('MemberId'), parentId=member_row.get('ParentId'), moneyType=member_row.get('MoneyType'))
            check(result, 'member_parent_is_logged_in_agent',
                  str(member_row.get('ParentId') or '') == str(viewer.get('MemberId')),
                  parentId=member_row.get('ParentId'), viewerId=viewer.get('MemberId'))

            new_max = '49999'
            if member_row.get('MemberId'):
                fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=11&parent_level=%s&gameid=2001' % (member_row.get('MemberId'), member_row.get('ParentLevel') or viewer.get('MemberLevel')))
                fr = wait_selector(page, 'input[name=OneBetMax]', timeout=8)
                saved = save_limit(page, fr, events, new_max)
                fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=11&parent_level=%s&gameid=2001' % (member_row.get('MemberId'), member_row.get('ParentLevel') or viewer.get('MemberLevel')))
                fr = wait_selector(page, '#account_returnwater, input[name=OneBetMax]', timeout=8)
                ui_max = None
                template_error = False
                if fr and fr.locator('input[name=OneBetMax]').count():
                    ui_max = fr.locator('input[name=OneBetMax]').first.input_value()
                if fr:
                    template_error = '{Template Error}' in (fr.locator('body').inner_text() or '')
                gets = [x for x in events if '/Member/GetMemberQuickLimitWater' in x.get('url', '') and x.get('response_status') == 1]
                api_max = ((gets[-1].get('data_summary') or {}).get('FirstOneBetMax') if gets else None)
                ev.save_json('member-water-readback', {'saved': saved, 'ui': ui_max, 'api': api_max, 'templateError': template_error})
                step(result, 'member_water', saved=saved, ui=ui_max, api=api_max, templateError=template_error)
                check(result, 'member_limit_water_saved_and_reread',
                      saved.get('final') == 1 and (str(ui_max) == new_max or str(api_max) == new_max),
                      ui=ui_max, api=api_max, templateError=template_error)
            else:
                check(result, 'member_limit_water_saved_and_reread', False, reason='member was not created')

            if agent_row.get('MemberId'):
                fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=4&parent_level=%s&gameid=2001' % (agent_row.get('MemberId'), agent_row.get('ParentLevel') or 2))
                fr = wait_selector(page, 'input[name=OneBetMax]', timeout=8)
                agent_water = save_limit(page, fr, events, new_max)
                step(result, 'agent_water', **agent_water)
                check(result, 'subagent_limit_water_saved', agent_water.get('final') == 1, statuses=agent_water.get('statuses'))
            else:
                check(result, 'subagent_limit_water_saved', False, reason='agent was not created')

            if member_row.get('MemberId'):
                cancel = status_action(page, fr, events, member_account, '.btn_isdisabled_member', '停用', '/Member/DisableMember', confirm=False)
                check(result, 'member_disable_cancel_no_write', cancel.get('clicked') and not cancel.get('writeCount'), writeCount=cancel.get('writeCount'))
                disabled = status_action(page, fr, events, member_account, '.btn_isdisabled_member', '停用', '/Member/DisableMember', confirm=True)
                enabled = status_action(page, fr, events, member_account, '.btn_isdisabled_member', '启用', '/Member/ResumeDisabledMember', confirm=True)
                paused = status_action(page, fr, events, member_account, '.btn_ispaused_member', '停押', '/Member/PauseMember', confirm=True)
                resumed = status_action(page, fr, events, member_account, '.btn_ispaused_member', '恢复', '/Member/ResumePausedMember', confirm=True)
                locked = status_action(page, fr, events, member_account, '.btn_islocked_member', '锁定', '/Member/LockMember', confirm=True)
                unlocked = status_action(page, fr, events, member_account, '.btn_islocked_member', '解锁', '/Member/ResumeLockedMember', confirm=True)
                ev.save_json('member-status', {'disabled': disabled, 'enabled': enabled, 'paused': paused, 'resumed': resumed, 'locked': locked, 'unlocked': unlocked})
                check(result, 'member_disable_enable_readback', disabled.get('final') == 1 and enabled.get('final') == 1, disable=disabled.get('statuses'), enable=enabled.get('statuses'), button=enabled.get('row', {}).get('statusButton'))
                check(result, 'member_pause_resume_readback', paused.get('final') == 1 and resumed.get('final') == 1, pause=paused.get('statuses'), resume=resumed.get('statuses'))
                check(result, 'member_lock_unlock_readback', locked.get('final') == 1 and unlocked.get('final') == 1, lock=locked.get('statuses'), unlock=unlocked.get('statuses'))
                fr = goto_hash(page, '#!log.membermanage?memberid=%s&account=%s&nickname=%s&gameid=2001&link=manage' % (member_row.get('MemberId'), member_account, urllib.parse.quote('隔离会员')))
                fr = wait_selector(page, '#membermanage', timeout=6)
                manage_text = ''
                manage_hash = ''
                on_manage = False
                if fr:
                    manage_hash = fr.evaluate('location.hash')
                    manage_text = fr.locator('#membermanage').inner_text() if fr.locator('#membermanage').count() else ''
                    on_manage = bool(fr.locator('#membermanage').count()) and 'log.membermanage' in (manage_hash or '')
                ev.save_json('new-member-manage-log', {'hash': manage_hash, 'onManage': on_manage, 'head': manage_text[:800]})
                check(result, 'member_manage_log_shows_create_or_status',
                      on_manage and any(token in manage_text for token in ('新增会员', '停用会员', '修改退水设定', '锁定会员')),
                      head=manage_text[:240])
            else:
                for name in ('member_disable_cancel_no_write', 'member_disable_enable_readback', 'member_pause_resume_readback', 'member_lock_unlock_readback', 'member_manage_log_shows_create_or_status'):
                    check(result, name, False, reason='member was not created')

            def alias_flow(base, original, alias, label):
                ctx2 = browser.new_context(viewport={'width': 1400, 'height': 900})
                pg = ctx2.new_page()
                try:
                    login(pg, base, original, password)
                    blocked = '初始设置未完成' in (pg.locator('body').inner_text() or '')
                    step(result, label + '_first_login', url=clean_url(pg.url), blocked=blocked)
                    if blocked:
                        check(result, label + '_alias_login', False, blocked=True)
                        return
                    if 'BindOtp' in pg.url:
                        skip_otp(pg)
                    if 'GetAgreement' in pg.url or pg.locator('#agreement').count():
                        for _ in range(3):
                            ok = pg.locator('.layui-layer:visible .layui-layer-btn0')
                            if not ok.count():
                                break
                            ok.first.click()
                            pg.wait_for_timeout(400)
                        pg.locator('.fn-agree').first.evaluate('e=>e.click()')
                        pg.wait_for_timeout(1500)
                    if 'ChangeCustomAccount' not in pg.url:
                        pg.wait_for_url('**/Member/ChangeCustomAccount*', timeout=8000)
                    set_custom(pg, alias, password, alias_password)
                    pg.wait_for_url('**/App/Index*', timeout=12000)
                    ctx3 = browser.new_context(viewport={'width': 1400, 'height': 900})
                    pg2 = ctx3.new_page()
                    login(pg2, base, alias, alias_password)
                    alias_ok = '/App/Index' in pg2.url
                    ctx4 = browser.new_context(viewport={'width': 1400, 'height': 900})
                    pg3 = ctx4.new_page()
                    login(pg3, base, original, alias_password)
                    original_ok = '/App/Index' in pg3.url
                    fresh = row_by_account(state, original) or {}
                    distinct = fresh.get('Account') == original and fresh.get('CustomAccount') == alias and str(fresh.get('MemberId')) not in (original, alias)
                    step(result, label + '_alias_state', account=fresh.get('Account'), custom=fresh.get('CustomAccount'), memberId=fresh.get('MemberId'), aliasLogin=alias_ok, originalLogin=original_ok)
                    check(result, label + '_alias_distinct_and_login', alias_ok and original_ok and distinct,
                          account=fresh.get('Account'), custom=fresh.get('CustomAccount'), memberId=fresh.get('MemberId'))
                    ctx4.close(); ctx3.close()
                except Exception as e:
                    step(result, label + '_alias_exception', error=type(e).__name__ + ':' + str(e)[:300])
                    check(result, label + '_alias_distinct_and_login', False, error=type(e).__name__)
                finally:
                    ctx2.close()

            if agent_row.get('MemberId'):
                alias_flow(agent_base, agent_account, agent_alias, 'subagent')
            else:
                check(result, 'subagent_alias_distinct_and_login', False, reason='agent was not created')
            if member_row.get('MemberId'):
                alias_flow(member_base, member_account, member_alias, 'member')
            else:
                check(result, 'member_alias_distinct_and_login', False, reason='member was not created')

            after_rows = load_accounts(state)
            after_fp = {name: fingerprint(after_rows, name) for name in SIBLING_ACCOUNTS + (READ_ACCOUNT,)}
            ev.save_json('sibling-after', after_fp)
            unchanged = all(before_fp[name] == after_fp[name] for name in SIBLING_ACCOUNTS + (READ_ACCOUNT,))
            check(result, 'sibling_branch_unchanged', unchanged, changed=[name for name in SIBLING_ACCOUNTS + (READ_ACCOUNT,) if before_fp[name] != after_fp[name]])
            ctx.close()
    except Exception as e:
        step(result, 'exception', error=repr(e)[:800])
        result['exception'] = type(e).__name__
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        stop_servers(servers)
        if os.environ.get('DX_1544_KEEP') != '1':
            shutil.rmtree(iso, ignore_errors=True)
    missing = [name for name in REQUIRED_CHECKS if result.get('checks', {}).get(name) is not True]
    result['missing_checks'] = missing
    result['passed'] = not missing and not result.get('exception')
    ev.save_json('result', result)
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('RESULT', json.dumps({'passed': result['passed'], 'checks': result['checks'], 'out': str(OUTDIR)}, ensure_ascii=False), flush=True)
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
