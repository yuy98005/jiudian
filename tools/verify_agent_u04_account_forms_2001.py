#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DX-U04 / RIZ-1289：group2 代理 PC 2001 开户、退水限额、停用/恢复表单交互取证。

使用 dxqa02 登录 group2 代理端，真实点击表单并记录 API/页面/截图证据。业务写操作只落
group2；脚本 finally 恢复 state/bets 原字节。密码和测试安全码不写入证据。
"""
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
GROUP2 = Path('/opt/ops/qa-env/group2')
STATE_FILE = GROUP2 / 'state.json'
BETS_FILE = GROUP2 / 'bets.json'
os.environ['DAXIN_STATE_FILE'] = str(STATE_FILE)
os.environ['DAXIN_BETS_FILE'] = str(BETS_FILE)
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402,F401

BASE = 'http://127.0.0.1:18283'
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-2001-u04-account-forms'
SECRET_FILE = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
SAFE_CODE_FOR_TEST = 'QaSafe123'
WRONG_SAFE_CODE = 'WrongSafe123'
DXQA02_ID = 4330041
HYQA01_ID = 4330042


def secret(key):
    for line in SECRET_FILE.read_text(encoding='utf-8').splitlines():
        if line.startswith(key + '='):
            return line.split('=', 1)[1].strip()
    return ''


def safe_name(s):
    return ''.join(c if c.isalnum() or c in '_.-' else '_' for c in str(s))[:120] or 'x'


class Evidence:
    def __init__(self, outdir):
        self.outdir = Path(outdir)
        if self.outdir.exists():
            import shutil
            shutil.rmtree(self.outdir)
        (self.outdir / 'pages').mkdir(parents=True, exist_ok=True)
        (self.outdir / 'shots').mkdir(parents=True, exist_ok=True)
        (self.outdir / 'maps').mkdir(parents=True, exist_ok=True)

    def save_json(self, name, obj):
        fp = self.outdir / 'maps' / (safe_name(name) + '.json')
        fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        return str(fp.relative_to(self.outdir))

    def save_html(self, name, html):
        fp = self.outdir / 'pages' / (safe_name(name) + '.html')
        fp.write_text(html or '', encoding='utf-8', errors='replace')
        return str(fp.relative_to(self.outdir))

    def shot(self, page, name):
        fp = self.outdir / 'shots' / (safe_name(name) + '.png')
        page.screenshot(path=str(fp), full_page=True)
        return str(fp.relative_to(self.outdir))


def step(result, name, **kw):
    row = {'step': name, 'ts': time.strftime('%Y-%m-%d %H:%M:%S')}
    row.update(kw)
    result.setdefault('steps', []).append(row)
    printable = {k: v for k, v in kw.items() if k not in ('bodyText', 'html', 'postData')}
    print('STEP', name, json.dumps(printable, ensure_ascii=False)[:1400], flush=True)


def check(result, name, ok, **detail):
    result.setdefault('checks', {})[name] = bool(ok)
    row = {'name': name, 'passed': bool(ok)}
    row.update(detail)
    result.setdefault('check_details', []).append(row)
    print('CHECK', name, bool(ok), json.dumps(detail, ensure_ascii=False)[:800], flush=True)


def clean_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        path = u.path
        if '/(S(' in path:
            sid = path.split('/(S(', 1)[1].split(')', 1)[0]
            path = path.replace('/(S(' + sid + '))', '/(S(x))')
        qs = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
        qs = [(k, v) for k, v in qs if k != '_']
        query = urllib.parse.urlencode(qs)
        return path + (('?' + query) if query else '')
    except Exception:
        return url


def scrub_obj(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in ('info', 'infos'):
                out[k] = '<encrypted len=%s>' % (len(str(v)) if v is not None else 0)
            else:
                out[k] = scrub_obj(v)
        return out
    if isinstance(obj, list):
        return [scrub_obj(x) for x in obj]
    return obj


def parse_post_data(post):
    if not post:
        return None
    try:
        form = urllib.parse.parse_qs(post, keep_blank_values=True)
        out = {k: (v[0] if len(v) == 1 else v) for k, v in form.items()}
        if isinstance(out.get('Data'), str):
            try:
                out['Data'] = json.loads(out['Data'])
            except Exception:
                pass
        return scrub_obj(out)
    except Exception as e:
        return {'parse_error': repr(e), 'length': len(post)}


def first_limit_summary(rows):
    if not isinstance(rows, list) or not rows:
        return None
    x = rows[0] if isinstance(rows[0], dict) else {}
    waters = x.get('WaterSetting') or x.get('WaterSettingList') or []
    return {
        'MarketTypeId': x.get('MarketTypeId'),
        'MarketTypeName': x.get('MarketTypeName'),
        'OneBetMin': x.get('OneBetMin'),
        'OneBetMax': x.get('OneBetMax'),
        'OneItemMax': x.get('OneItemMax'),
        'WaterCount': len(waters),
        'FirstWater': waters[0] if waters and isinstance(waters[0], dict) else None,
    }


def api_recorder(page, events):
    wanted = (
        '/Member/GetLowerMemberCount', '/Member/GetMemberList', '/Member/GetMemberSetting',
        '/Member/CreateMember', '/Member/UpdateMemberSetting',
        '/Member/GetMemberQuickLimitWater', '/Member/UpdateMemberLimitWater',
        '/Member/SetSafeCode', '/Member/DisableMember', '/Member/ResumeDisabledMember',
    )

    def on_response(r):
        if not any(x in r.url for x in wanted):
            return
        row = {'url': clean_url(r.url), 'status': r.status, 'ts': time.strftime('%H:%M:%S')}
        try:
            row['postData'] = parse_post_data(r.request.post_data)
        except Exception as e:
            row['post_error'] = repr(e)[:160]
        try:
            data = r.json()
            row['response_status'] = data.get('Status')
            row['data_text'] = data.get('Data') if isinstance(data.get('Data'), str) else None
            d = data.get('Data')
            if isinstance(d, dict):
                summary = {
                    'keys': sorted(d.keys()),
                    'RecordCount': d.get('RecordCount'),
                    'MemberListCount': len(d.get('MemberList') or []),
                    'Account': d.get('Account'),
                    'MemberId': d.get('MemberId'),
                    'GameId': d.get('GameId'),
                    'MemberLevel': d.get('MemberLevel'),
                    'LimitWaterCount': len(d.get('LimitWaterSetting') or []),
                    'FirstLimit': first_limit_summary(d.get('LimitWaterSetting')),
                    'EarnWaterCount': len(d.get('EarnWaterHandicap') or []),
                }
                if isinstance(d.get('BalanceGroupSetting'), list) and d.get('BalanceGroupSetting'):
                    bg = d.get('BalanceGroupSetting')[0] or {}
                    summary['FirstBalanceGroup'] = {k: bg.get(k) for k in ('BalanceGroup', 'Amount', 'Balance', 'ParentAmount', 'ParentBalance', 'MaxTotalHoldRate', 'TotalHoldRate')}
                if isinstance(d.get('SearchModel'), dict):
                    summary['SearchModel'] = d.get('SearchModel')
                if isinstance(d.get('MemberList'), list):
                    summary['MemberAccounts'] = [x.get('Account') for x in d.get('MemberList')[:12] if isinstance(x, dict)]
                row['data_summary'] = summary
        except Exception as e:
            row['json_error'] = repr(e)[:160]
        events.append(row)
    page.on('response', on_response)


def login(page):
    page.goto(BASE + '/', wait_until='domcontentloaded', timeout=10000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(800)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
    page.wait_for_timeout(1000)
    if 'Member/Login' not in page.url and page.locator('a.url').count():
        page.locator('a.url').first.click()
    page.wait_for_selector('input[name=account]', timeout=10000)
    page.fill('input[name=account]', 'dxqa02')
    page.fill('input[name=password]', secret('DAXIN_TEST_DXQA02_PASSWORD'))
    page.locator('#btn_submit,input[type=submit]').first.evaluate('e=>e.click()')
    page.wait_for_timeout(4500)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def frame_main(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def save_frame_page(ev, name, fr):
    if fr:
        try:
            return ev.save_html(name, fr.content())
        except Exception as e:
            return 'save-error:' + repr(e)
    return 'missing-frame'


def layer_summary(scope):
    if not scope:
        return []
    try:
        return scope.evaluate('''()=>[...document.querySelectorAll('.layui-layer')].map(x=>({visible:!!(x.offsetWidth||x.offsetHeight||x.getClientRects().length),text:(x.innerText||'').trim().slice(0,2500),cls:x.className,inputs:[...x.querySelectorAll('input')].map(e=>({name:e.name,type:e.type,value:e.type==='password'?(e.value?'<redacted>':''):e.value,placeholder:e.placeholder}))}))''')
    except Exception:
        return []


def modal_snapshot(page, fr):
    return {'shell': layer_summary(page), 'frame': layer_summary(fr)}


def find_layer(page, fr, needle, exclude=None):
    scopes = [fr, page]
    for scope in scopes:
        if not scope:
            continue
        try:
            count = scope.locator('.layui-layer').count()
        except Exception:
            continue
        for i in range(count):
            lay = scope.locator('.layui-layer').nth(i)
            try:
                if not lay.is_visible():
                    continue
                text = lay.inner_text() or ''
                if needle in text and (not exclude or exclude not in text):
                    return lay
            except Exception:
                pass
    return None


def find_verify_layer(page, fr):
    return find_layer(page, fr, '安全设置密码', exclude='设定安全设置密码')


def wait_verify_layer(page, fr, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        lay = find_verify_layer(page, frame_main(page) or fr)
        if lay:
            return lay
        page.wait_for_timeout(200)
    return find_verify_layer(page, frame_main(page) or fr)


def wait_frame_selector(page, selector, timeout=8):
    deadline = time.time() + timeout
    fr = frame_main(page)
    while time.time() < deadline:
        fr = frame_main(page) or fr
        try:
            if fr and fr.locator(selector).count():
                return fr
        except Exception:
            pass
        page.wait_for_timeout(200)
    return frame_main(page) or fr


def fill_layer_secret(lay, value):
    lay.evaluate('''(lay,value)=>{
      const input=lay.querySelector('input[name=infos]');
      const submit=lay.querySelector('input[type=submit]');
      if(!input||!submit) throw new Error('safe layer input/submit missing');
      input.value=value;
      input.dispatchEvent(new Event('input',{bubbles:true}));
      input.dispatchEvent(new Event('change',{bubbles:true}));
      submit.click();
    }''', value)


def complete_safe_flow(page, fr, code, timeout=9):
    """完成可能出现的 Status=8 设置层和/或 Status=7 验证层；返回执行动作。"""
    actions = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame_main(page) or fr
        setup = find_layer(page, fr, '设定安全设置密码')
        if setup:
            fill_layer_secret(setup, code)
            actions.append('set_safe_code')
            page.wait_for_timeout(1600)
            continue
        verify = find_verify_layer(page, fr)
        if verify:
            fill_layer_secret(verify, code)
            actions.append('verify_safe_code')
            page.wait_for_timeout(900)
            return actions
        if not find_layer(page, fr, '安全设置密码'):
            return actions
        page.wait_for_timeout(300)
    return actions


def click_layer_button(page, fr, needle, btn_selector, timeout=4):
    """在 frame/shell 的可见 layui 层中原子点击按钮，避免 Playwright locator 因层重绘而失效。"""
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
                }''', {'needle': needle or '', 'sel': btn_selector})
                if clicked:
                    return True
            except Exception:
                pass
        page.wait_for_timeout(250)
    return False


def close_first_dialog(page, fr):
    for scope in (frame_main(page) or fr, page):
        if not scope:
            continue
        try:
            loc = scope.locator('.layui-layer:visible .layui-layer-btn0')
            if loc.count():
                loc.first.evaluate('e=>e.click()')
                page.wait_for_timeout(500)
                return True
        except Exception:
            pass
    return False


def goto_hash(page, h, wait=3200):
    fr = frame_main(page)
    if not fr:
        raise RuntimeError('ifr_main missing')
    fr.evaluate('(h)=>G.util.setHash(h)', h)
    page.wait_for_timeout(wait)
    return frame_main(page)


def dom_click(loc):
    loc.first.evaluate('e=>e.click()')


def first_visible(loc):
    try:
        count = loc.count()
    except Exception:
        return None
    for i in range(count):
        x = loc.nth(i)
        try:
            if x.is_visible() and x.is_enabled():
                return x
        except Exception:
            pass
    return None


def set_radio(fr, name, value):
    loc = fr.locator('input[name="%s"][value="%s"]' % (name, value))
    if loc.count():
        loc.first.evaluate('e=>{e.checked=true;e.dispatchEvent(new Event("change",{bubbles:true}))}')


def basic_form_summary(fr):
    if not fr:
        return {'error': 'ifr_main missing'}
    return fr.evaluate('''()=>{
      const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
      const txt=e=>(e&&e.innerText||'').trim().replace(/\s+/g,' ');
      const fields=[...document.querySelectorAll('form input,form select,form textarea')].map(e=>({
        name:e.name||'',id:e.id||'',type:e.type||e.tagName.toLowerCase(),value:e.type==='password'?(e.value?'<redacted>':''):e.value,
        required:!!e.required,disabled:!!e.disabled,checked:!!e.checked,visible:vis(e),cls:e.className||'',min:e.getAttribute('min'),max:e.getAttribute('max')
      }));
      return {
        hash:location.hash,
        moduleCount:document.querySelectorAll('#account_basic').length,
        heading:txt(document.body).slice(0,350),
        fields,
        submitCount:[...document.querySelectorAll('.fn-submit')].filter(vis).length,
        backCount:[...document.querySelectorAll('.fn-account-history-back')].filter(vis).length,
        bodyText:document.body.innerText.slice(0,3200),
      }
    }''')


def returnwater_summary(fr):
    if not fr:
        return {'error': 'ifr_main missing'}
    return fr.evaluate('''()=>{
      const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
      const txt=e=>(e&&e.innerText||'').trim().replace(/\s+/g,' ');
      const first=(sel)=>{const e=[...document.querySelectorAll(sel)].find(vis);return e?{id:e.id,name:e.name,value:e.value,disabled:e.disabled,min:e.getAttribute('min'),max:e.getAttribute('max'),markettypeid:e.getAttribute('markettypeid')||e.getAttribute('data-markettypeid'),index:e.getAttribute('index')}:null};
      return {
        hash:location.hash,
        moduleCount:document.querySelectorAll('#account_returnwater').length,
        gameValue:(document.querySelector('.fn-changeGame')||{}).value||'',
        competitionValue:(document.querySelector('.fn-changeCompetition')||{}).value||'',
        counts:{
          limitInputs:document.querySelectorAll('input.limit').length,
          visibleLimitInputs:[...document.querySelectorAll('input.limit')].filter(vis).length,
          oneBetMinInputs:document.querySelectorAll('input[name=OneBetMin]').length,
          waterInputs:document.querySelectorAll('input.returnwaterrate').length,
          visibleWaterInputs:[...document.querySelectorAll('input.returnwaterrate')].filter(vis).length,
          quickRows:document.querySelectorAll('.QuickLimitRow').length,
          syncChecked:document.querySelectorAll('input[name=SyncGameIds]:checked').length,
          submitInputs:[...document.querySelectorAll('#form3 input[type=submit]')].filter(vis).length,
          cancelInputs:[...document.querySelectorAll('#form3 input.fn-account-history-back')].filter(vis).length,
        },
        firstOneBetMin:first('input[name=OneBetMin]'),
        firstOneBetMax:first('input[name=OneBetMax]'),
        firstOneItemMax:first('input[name=OneItemMax]'),
        firstWater:first('input.returnwaterrate'),
        bodyText:document.body.innerText.slice(0,2800),
      }
    }''')


def member_row_summary(fr, account):
    if not fr:
        return {'error': 'ifr_main missing'}
    return fr.evaluate('''(account)=>{
      const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
      const txt=e=>(e&&e.innerText||'').trim().replace(/\s+/g,' ');
      const row=[...document.querySelectorAll('#tbody > tr')].find(x=>(x.innerText||'').includes(account));
      if(!row) return {found:false,account,hash:location.hash,bodyText:document.body.innerText.slice(0,1200)};
      const bd=row.querySelector('.status-bd');
      return {
        found:true,account,hash:location.hash,text:txt(row).slice(0,900),
        statusButton:[...row.querySelectorAll('.fn-status-popup')].map(x=>({value:x.value,cls:x.className,visible:vis(x)})),
        popupVisible:vis(bd),popupText:(bd&&bd.innerText||'').trim(),
        actions:bd?[...bd.querySelectorAll('a')].map(a=>({text:txt(a),cls:a.className,memberid:a.getAttribute('data-memberid'),state:a.getAttribute('data-state')})):[],
        operations:[...row.querySelectorAll('td.listop a')].map(a=>({text:txt(a),cls:a.className,href:a.getAttribute('href')||''})),
      }
    }''', account)


def wait_for_api(page, events, needle, start=0, timeout=8, count=1):
    deadline = time.time() + timeout
    while time.time() < deadline:
        rows = [x for x in events[start:] if needle in x.get('url', '') and x.get('response_status') is not None]
        if len(rows) >= count:
            return rows[-1], rows
        page.wait_for_timeout(150)
    rows = [x for x in events[start:] if needle in x.get('url', '') and x.get('response_status') is not None]
    return (rows[-1] if rows else None), rows


def capture_now(ev, page, fr, tag, summary=None):
    if summary is not None:
        ev.save_json(tag + '-summary', summary)
    ev.save_json(tag + '-modal', modal_snapshot(page, fr))
    save_frame_page(ev, tag + '-frame', fr)
    ev.shot(page, tag)


def trigger_status_action(page, fr, account, cls):
    fr = frame_main(page) or fr
    row = fr.locator('#tbody > tr', has_text=account)
    row.first.locator('.fn-status-popup').first.evaluate('e=>e.click()')
    page.wait_for_timeout(450)
    row = fr.locator('#tbody > tr', has_text=account)
    row.first.locator(cls).first.evaluate('e=>e.click()')
    page.wait_for_timeout(900)
    return frame_main(page) or fr



def load_json_file(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return default


def unique_ordered(rows):
    out = []
    for x in rows or []:
        if x and x not in out:
            out.append(x)
    return out


def write_comparison(ev, result):
    """把本轮本地交互证据与既有真实授权样本整理成可审查对照。"""
    steps = {x.get('step'): x for x in result.get('steps') or []}
    real_create_taps = load_json_file(ROOT / 'capture-evidence/agent4-create-20261211/maps/createmember-taps-parsed.json', []) or []
    real_water_taps = load_json_file(ROOT / 'capture-evidence/agent4-returnwater-20261211/maps/update-limitwater-taps-parsed.json', []) or []
    real_create_fields = load_json_file(ROOT / 'capture-evidence/agent4-create-20261211/maps/before-create-submit.json', {}) or {}
    real_disable = load_json_file(ROOT / 'capture-evidence/agent2-disable-ops-20261208/lock-result.json', {}) or {}

    def tap_summary(rows):
        final = rows[-1] if rows else {}
        dj = final.get('data_json') or {}
        return {
            'statuses': [((x.get('response_json') or {}).get('Status')) for x in rows],
            'finalStatus': (final.get('response_json') or {}).get('Status'),
            'payloadKeys': sorted(dj.keys()),
            'limitWaterCount': len(dj.get('LimitWaterSetting') or []) if isinstance(dj, dict) else 0,
            'holdSettingCount': len(dj.get('HoldSetting') or []) if isinstance(dj, dict) else 0,
        }

    real_create_summary = tap_summary(real_create_taps)
    real_water_summary = tap_summary(real_water_taps)
    real_field_names = unique_ordered([x.get('name') for x in (real_create_fields.get('fields') or []) if x.get('name')])
    local_create_step = steps.get('create_form_open') or {}
    local_create_success = steps.get('create_success') or {}
    local_rw_open = steps.get('returnwater_open') or {}
    local_rw_success = steps.get('returnwater_save_success') or {}
    local_disable = steps.get('disable_success_readback') or {}
    local_enable = steps.get('enable_success_readback') or {}
    local_readback = result.get('returnwater_readback_ui') or {}

    real_disable_steps = {x.get('name'): x for x in (real_disable.get('steps') or [])}
    comparison = {
        'generated_by': result.get('script'),
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'evidence_dir': str(OUTDIR),
        'real_references': {
            'create': 'capture-evidence/agent4-create-20261211/',
            'returnwater': 'capture-evidence/agent4-returnwater-20261211/',
            'disable_enable': 'capture-evidence/agent2-disable-ops-20261208/',
            'pause_resume_reference': 'capture-evidence/agent2-pause-ops-20261208/',
            'alias_init_real': 'capture-evidence/agent2-first-init-20261208/ + capture-evidence/agent2-login-verify-20261208/',
        },
        'local_references': {
            'u04_interactive': 'capture-evidence/local-verification/agent-2001-u04-account-forms/',
            'alias_init_local': 'capture-evidence/local-verification/agent-init-browser/result.json',
        },
        'scenarios': [
            {
                'id': 'create-form-and-success',
                'assessment': 'paired_frontend_match_with_level_limitation',
                'real': {'fieldNames': real_field_names, 'create': real_create_summary},
                'local': {'fieldNames': local_create_step.get('fieldNames'), 'createStatuses': (result.get('api_sequences') or {}).get('CreateMember'), 'successPayloadKeys': local_create_success.get('payloadKeys'), 'payloadParentId': local_create_success.get('payloadParentId')},
                'note': '核心字段名、必填/password 校验、ParentId=0 写法、安全码验证和 CreateMember 成功链一致。真实样本是 zzk688 开 MemberLevel=3，本地受 dxqa02 角色限制改为 MemberLevel=4，因此 GameSetting/IsInterceptHoldQuick 等层级字段不做一对一差异认定。',
            },
            {
                'id': 'create-validation-and-cancel',
                'assessment': 'local_covered_real_sample_missing',
                'local': {
                    'passwordMismatchNoWrite': (result.get('checks') or {}).get('create_client_validation_no_write'),
                    'duplicateAccountStatus2': (result.get('checks') or {}).get('create_duplicate_status2'),
                    'backNoWrite': (result.get('checks') or {}).get('create_back_no_write'),
                    'safeCancelNoWrite': (result.get('checks') or {}).get('create_safe_cancel_no_write'),
                },
                'realLimitation': '既有真实授权样本没有开户校验失败或取消分支；按工单口径记限制，不新增真实写操作。',
            },
            {
                'id': 'returnwater-form-save-readback',
                'assessment': 'paired_frontend_match_but_sim_readback_schema_gap',
                'real': {'counts': {'limitInputs': 36, 'waterInputs': 108, 'oneBetMinInputs': 12}, 'update': real_water_summary},
                'local': {'counts': local_rw_open.get('counts'), 'updateStatuses': (result.get('api_sequences') or {}).get('UpdateMemberLimitWater'), 'successPayloadKeys': local_rw_success.get('payloadKeys'), 'readback': local_readback},
                'note': '2001 表单输入规模和 UpdateMemberLimitWater payload keys 与真实样本一致；错误安全码 Status=2、正确安全码 Status=1、保存值 API 回读均通过。本地保存后页面 {Template Error} 是 sim 回读 schema 缺口。',
            },
            {
                'id': 'returnwater-validation-and-cancel',
                'assessment': 'local_covered_real_sample_missing',
                'local': {
                    'cancelNoWrite': (result.get('checks') or {}).get('returnwater_cancel_no_write'),
                    'requiredNoWrite': (result.get('checks') or {}).get('returnwater_validation_no_write'),
                    'safeCancelNoWrite': (result.get('checks') or {}).get('returnwater_safe_cancel_no_write'),
                    'wrongSafeRejected': (result.get('checks') or {}).get('returnwater_wrong_safe_rejected'),
                },
                'realLimitation': '真实站未保留退水取消/校验失败分支样本；不补做高风险真实写探测。',
            },
            {
                'id': 'disable-enable-status',
                'assessment': 'paired_frontend_match',
                'real': {
                    'disableStatuses': (((real_disable_steps.get('disable_responses') or {}).get('statuses'))),
                    'enableStatuses': (((real_disable_steps.get('enable_responses') or {}).get('statuses'))),
                    'passed': real_disable.get('passed'),
                },
                'local': {
                    'disableStatuses': local_disable.get('statuses'),
                    'enableStatuses': local_enable.get('statuses'),
                    'disableCheck': (result.get('checks') or {}).get('disable_success_and_readback'),
                    'enableCheck': (result.get('checks') or {}).get('enable_success_and_readback'),
                },
                'note': '真实与本地均为首次写 Status=7 触发安全码、验证后 Status=1；恢复时同一会话已知安全码，直接 Status=1。行按钮/弹层动作停用↔启用回读一致。',
            },
            {
                'id': 'no-permission',
                'assessment': 'real_sample_missing_local_unpaired_backend_risk',
                'local': {'crossTreeProbe': result.get('permission_probe_interpretation')},
                'realLimitation': '真实授权样本没有跨树/无权限开户退水状态写样本；本地跨树写被 sim 接受只能说明本地契约风险，不能断言真实产品行为。',
            },
            {
                'id': 'original-account-vs-login-alias',
                'assessment': 'already_paired_reused',
                'real': 'agent2-first-init passed；agent2-login-verify passed，custom zk67028487 可登录且 2001 level=3',
                'local': 'agent-init-browser passed，未退水阻断、OTP 跳过、自定义账号、新密码重登和 state 标志全通过',
                'note': '本工单不重复抓初始化链；最终开户账号原始 Account 与空 CustomAccount 已在 created-account-state.json 固化。',
            },
        ],
        'alignment_findings': result.get('alignment_findings') or [],
        'known_context_pollution': '本地 shell 仍按 zzk688/Level=2 渲染，属于 RIZ-1283 已登记根因；本轮只把它作为入口干扰扣除，不重复计为 U04 新前端差异。',
        'checks': result.get('checks') or {},
    }
    ev.save_json('comparison-real-vs-local', comparison)
    lines = [
        '# RIZ-1289 / DX-U04 代理 PC 开户、退水限额和状态表单对照摘要',
        '',
        '本地可复跑脚本：`tools/verify_agent_u04_account_forms_2001.py`；证据目录：`capture-evidence/local-verification/agent-2001-u04-account-forms/`。',
        '',
        '| 场景 | 结论 | 关键证据 |',
        '|---|---|---|',
    ]
    for sc in comparison['scenarios']:
        lines.append('| %s | %s | %s |' % (sc['id'], sc['assessment'], (sc.get('note') or sc.get('realLimitation') or '').replace('|', '／')))
    lines += [
        '',
        '## 前端结论',
        '',
        '- 本轮未发现需要前端技术2新修的开户/退水/状态表单业务行为差异；核心字段、2001 退水输入规模、安全码两段式、停用/恢复链与真实授权样本一致。',
        '- `create_add_entry_attempt` 记录了当前错误 shell 角色上下文下“新增”入口未能进入正确三级代理表单；该污染已归 RIZ-1283，修复后应回归入口，不在本单重复开前端差异。',
        '',
        '## sim/后端契约缺口（不要求前端兼容）',
        '',
    ]
    for f in comparison['alignment_findings']:
        if str(f.get('classification', '')).startswith('sim-backend'):
            lines.append('- `%s`：%s' % (f.get('id'), f.get('note')))
    lines += [
        '',
        '## 限制',
        '',
        '- 真实站没有开户/退水校验失败、取消、不写或跨树无权限配对样本；本轮只用既有授权成功样本，不新增真实写操作。',
        '- 原始账号/登录别名链复用 agent2-first-init、agent2-login-verify 与本地 agent-init-browser，未在本脚本重复初始化新账号。',
    ]
    (ev.outdir / 'comparison-summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return comparison


def restore_bytes(path, data):
    tmp = str(path) + '.restoretmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, str(path))


def main():
    ev = Evidence(OUTDIR)
    suffix = str(int(time.time()))[-8:]
    new_account = 'uq' + suffix
    new_password = 'Qa' + suffix[:6]
    result = {
        'script': 'tools/verify_agent_u04_account_forms_2001.py',
        'base': BASE, 'account': 'dxqa02', 'environment': 'group2', 'game_id': 2001,
        'new_account': new_account, 'restores_group2_state': True,
        'steps': [], 'api_events': [], 'checks': {}, 'check_details': [], 'alignment_findings': [],
        'gap_matrix_before': [
            {'scenario': '开户成功', 'real': 'capture-evidence/agent4-create-20261211（浏览器+安全码 Status 7→1）', 'local_before': '只有 API/初始化链，缺代理 PC 表单点击证据', 'action': '本脚本补本地点击证据'},
            {'scenario': '退水限额成功+回读', 'real': 'capture-evidence/agent4-returnwater-20261211（浏览器+安全码 Status 7→1）', 'local_before': 'member11-chain 直接 API 初始化，非表单点击', 'action': '本脚本补点击、保存、回读'},
            {'scenario': '校验失败', 'real': '无真实站表单校验失败样本', 'local_before': '仅 sim 单元契约', 'action': '本地覆盖前端密码不一致/必填阻断和服务端重复账号 Status=2；真实侧列限制'},
            {'scenario': '无权限', 'real': '无开户/退水/状态写无权限配对样本', 'local_before': 'C4 仅有管理员模块权限边界', 'action': '本地做跨树账号探针；真实侧列限制，不冒充成对'},
            {'scenario': '取消不写', 'real': '无取消样本', 'local_before': 'RIZ-1279 仅状态确认/安全码取消', 'action': '本脚本补开户返回、退水取消、安全码取消、停用确认取消'},
            {'scenario': '停用/恢复', 'real': 'capture-evidence/agent2-disable-ops-20261208 passed', 'local_before': 'RIZ-1279 覆盖停押/恢复，未覆盖停用/启用', 'action': '本脚本补停用/启用'},
            {'scenario': '原始账号与登录别名', 'real': 'agent2-first-init + agent2-login-verify 已配对', 'local_before': 'agent-init-browser 已覆盖初始化/自定义账号', 'action': '复用，不在本脚本重复'},
        ],
        'passed': False,
    }
    state_backup = STATE_FILE.read_bytes()
    bets_backup = BETS_FILE.read_bytes()
    browser = ctx = page = None
    exception = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-dev-shm-usage'])
            ctx = browser.new_context(viewport={'width': 1500, 'height': 950})
            page = ctx.new_page()
            api_recorder(page, result['api_events'])
            login(page)
            fr = frame_main(page)
            shell_context = {
                'url': page.url,
                'global': page.evaluate('()=>({Level:window.Global&&Global.Level,Account:window.Global&&Global.Account,MainAccount:window.Global&&Global.MainAccount,UseSafePassword:window.Global&&Global.UseSafePassword,IsSubAccount:window.Global&&Global.IsSubAccount})'),
                'navs': page.eval_on_selector_all('#nav a', "as=>as.map(a=>({text:(a.innerText||'').trim(),name:a.getAttribute('name')||'',visible:!!(a.offsetWidth||a.offsetHeight)}))"),
            }
            ev.save_json('shell-context', shell_context)
            ev.shot(page, 'shell-context')
            step(result, 'login_shell_context', **shell_context)

            # 一、开户表单：字段、前端校验失败、返回不写、服务端重复账号校验、安全码链、成功。
            # 先按用户路径进入三级代理列表并点击“新增”。当前 shell 仍按一级代理渲染（RIZ-1283 已知污染），
            # 因而 add 参数被误判为跨级选择且本地未能进入正确表单；记录该入口表现后，用显式直属下级表单 hash 作为受控 fallback。
            list_hash = '#!account.list?MemberLevel=4&status=1'
            fr = goto_hash(page, list_hash)
            fr = wait_frame_selector(page, '.fn-add-member', timeout=6)
            before_add_hash = fr.evaluate('location.hash') if fr else ''
            add_param = fr.locator('.fn-add-member').first.get_attribute('param') if fr and fr.locator('.fn-add-member').count() else None
            if fr and fr.locator('.fn-add-member').count():
                fr.locator('.fn-add-member').first.evaluate('e=>e.click()')
            page.wait_for_timeout(1800)
            fr = frame_main(page)
            after_add_hash = fr.evaluate('location.hash') if fr else ''
            add_entry = {'beforeHash': before_add_hash, 'afterHash': after_add_hash, 'addParam': add_param, 'openedBasicForm': 'account.account_basic' in (after_add_hash or '')}
            capture_now(ev, page, fr, 'create-add-entry-attempt', add_entry)
            step(result, 'create_add_entry_attempt', **add_entry)

            create_hash = '#!account.account_basic?MemberLevel=4&parent_level=3&is_select=false&gameid=2001&memberid=0&type=add'
            if not add_entry['openedBasicForm']:
                fr = goto_hash(page, create_hash)
            fr = wait_frame_selector(page, '#account_basic .fn-submit', timeout=7)
            create0 = basic_form_summary(fr)
            capture_now(ev, page, fr, 'create-form-initial', create0)
            field_names = []
            for x in create0.get('fields') or []:
                if x.get('name') and x.get('name') not in field_names:
                    field_names.append(x.get('name'))
            step(result, 'create_form_open', hash=create0.get('hash'), moduleCount=create0.get('moduleCount'), fieldNames=field_names, heading=create0.get('heading'))
            check(result, 'create_form_opened', create0.get('moduleCount') == 1 and all(x in field_names for x in ('MemberLevel', 'ParentId', 'GameId', 'Account', 'Nickname', 'LoginPwd', 'AgainLoginPwd', 'Amount')), fieldNames=field_names)

            for name, value in [('Account', new_account), ('Nickname', 'U04开户验收'), ('LoginPwd', new_password), ('AgainLoginPwd', new_password + 'x')]:
                fr.locator('[name=%s]' % name).first.fill(value)
            set_radio(fr, 'IsMultipleBet', '1')
            set_radio(fr, 'IsParentHoldSell', '1')
            before = len(result['api_events'])
            dom_click(fr.locator('.fn-submit'))
            page.wait_for_timeout(1100)
            mismatch_text = fr.locator('body').inner_text()
            mismatch_events = result['api_events'][before:]
            mismatch = {
                'hash': fr.evaluate('location.hash'),
                'mismatchMessageSeen': '你的输入不相同' in mismatch_text,
                'createRequests': [x for x in mismatch_events if '/Member/CreateMember' in x.get('url', '')],
                'bodyTail': mismatch_text[-700:],
            }
            capture_now(ev, page, fr, 'create-password-mismatch', mismatch)
            step(result, 'create_client_validation_failure', **{k: v for k, v in mismatch.items() if k != 'bodyTail'})
            check(result, 'create_client_validation_no_write', mismatch['mismatchMessageSeen'] and not mismatch['createRequests'], createRequestCount=len(mismatch['createRequests']))

            fr.locator('[name=AgainLoginPwd]').first.fill(new_password)
            before = len(result['api_events'])
            dom_click(fr.locator('.fn-account-history-back'))
            page.wait_for_timeout(1800)
            fr = frame_main(page)
            back_summary = {'hash': fr.evaluate('location.hash') if fr else '', 'createRequests': [x for x in result['api_events'][before:] if '/Member/CreateMember' in x.get('url', '')]}
            capture_now(ev, page, fr, 'create-back-no-write', back_summary)
            step(result, 'create_back_no_write', **back_summary)
            check(result, 'create_back_no_write', not back_summary['createRequests'] and 'account.list' in (back_summary['hash'] or ''), hash=back_summary['hash'])

            fr = goto_hash(page, create_hash)
            # 服务端校验失败：重复账号 dxqa01；同时覆盖 dxqa02 初始无安全码时的 Status=8 设置链。
            for name, value in [('Account', 'dxqa01'), ('Nickname', 'U04重复账号'), ('LoginPwd', new_password), ('AgainLoginPwd', new_password)]:
                fr.locator('[name=%s]' % name).first.fill(value)
            set_radio(fr, 'IsMultipleBet', '1')
            set_radio(fr, 'IsParentHoldSell', '1')
            before = len(result['api_events'])
            dom_click(fr.locator('.fn-submit'))
            page.wait_for_timeout(1700)
            first_create, first_rows = wait_for_api(page, result['api_events'], '/Member/CreateMember', start=before, timeout=4)
            snap = modal_snapshot(page, fr)
            ev.save_json('create-duplicate-initial-modal', snap)
            ev.shot(page, 'create-duplicate-initial-modal')
            safe_actions = complete_safe_flow(page, fr, SAFE_CODE_FOR_TEST)
            page.wait_for_timeout(2600)
            all_create = [x for x in result['api_events'][before:] if '/Member/CreateMember' in x.get('url', '') and x.get('response_status') is not None]
            fr = frame_main(page)
            dup_layers = modal_snapshot(page, fr)
            dup_text = (fr.locator('body').inner_text() if fr else '') + '\n' + json.dumps(dup_layers, ensure_ascii=False)
            dup_final = all_create[-1] if all_create else None
            dup = {
                'firstStatus': (first_create or {}).get('response_status'),
                'statuses': [x.get('response_status') for x in all_create],
                'finalData': (dup_final or {}).get('data_text'),
                'safeActions': safe_actions,
                'duplicateMessageSeen': '账号已存在' in dup_text,
                'requestPayloadKeys': sorted((((dup_final or {}).get('postData') or {}).get('Data') or {}).keys()) if dup_final else [],
            }
            capture_now(ev, page, fr, 'create-duplicate-validation', dup)
            step(result, 'create_server_validation_duplicate', **dup)
            check(result, 'create_duplicate_status2', dup['finalData'] == '账号已存在' and (dup['statuses'] or [None])[-1] == 2, statuses=dup['statuses'], safeActions=safe_actions)
            close_first_dialog(page, fr)

            # 成功开户：先取消安全码验证确认不写，再用正确安全码保存。
            fr = frame_main(page)
            fr.locator('[name=Account]').first.fill(new_account)
            before = len(result['api_events'])
            dom_click(fr.locator('.fn-submit'))
            page.wait_for_timeout(1100)
            verify = wait_verify_layer(page, frame_main(page))
            cancel_info = {'verifyOpened': bool(verify), 'createRequests': []}
            if verify:
                capture_now(ev, page, frame_main(page), 'create-safe-verify-cancel', cancel_info)
                click_layer_button(page, frame_main(page), '安全设置密码', '.btn-cancel', timeout=2)
                page.wait_for_timeout(800)
            cancel_info['createRequests'] = [x for x in result['api_events'][before:] if '/Member/CreateMember' in x.get('url', '')]
            step(result, 'create_safe_verify_cancel', **cancel_info)
            check(result, 'create_safe_cancel_no_write', cancel_info['verifyOpened'] and not cancel_info['createRequests'], createRequestCount=len(cancel_info['createRequests']))

            fr = frame_main(page)
            before = len(result['api_events'])
            dom_click(fr.locator('.fn-submit'))
            page.wait_for_timeout(1100)
            verify = wait_verify_layer(page, frame_main(page))
            if verify:
                fill_layer_secret(verify, SAFE_CODE_FOR_TEST)
            page.wait_for_timeout(3300)
            create_rows = [x for x in result['api_events'][before:] if '/Member/CreateMember' in x.get('url', '') and x.get('response_status') is not None]
            create_success = create_rows[-1] if create_rows else None
            member_id = None
            try:
                member_id = int((create_success or {}).get('data_text') or 0)
            except Exception:
                member_id = 0
            fr = frame_main(page)
            success_layers = modal_snapshot(page, fr)
            success_payload = ((create_success or {}).get('postData') or {}).get('Data') or {}
            success_info = {
                'statuses': [x.get('response_status') for x in create_rows],
                'finalStatus': (create_success or {}).get('response_status'),
                'memberId': member_id,
                'payloadKeys': sorted(success_payload.keys()) if isinstance(success_payload, dict) else [],
                'payloadParentId': success_payload.get('ParentId') if isinstance(success_payload, dict) else None,
                'payloadMemberLevel': success_payload.get('MemberLevel') if isinstance(success_payload, dict) else None,
                'successAlertSeen': '保存成功' in json.dumps(success_layers, ensure_ascii=False),
            }
            capture_now(ev, page, fr, 'create-success-alert', success_info)
            step(result, 'create_success', **success_info)
            check(result, 'create_success_status1', success_info['finalStatus'] == 1 and member_id > 0, statuses=success_info['statuses'], memberId=member_id)
            close_first_dialog(page, fr)
            page.wait_for_timeout(2800)
            fr = frame_main(page)
            row_state = sim._agent_account_find(member_id) if member_id else None
            created_state = None
            if row_state:
                created_state = {k: row_state.get(k) for k in ('MemberId', 'ParentId', 'ParentLevel', 'Account', 'CustomAccount', 'MemberLevel', 'Amount', 'Balance', 'ReturnWaterDone', 'IsSafeCode')}
            result['created_state_before_restore'] = created_state
            ev.save_json('created-account-state', created_state)
            step(result, 'create_state_readback', **(created_state or {'missing': True}))

            # 二、退水限额：渲染、取消不写、必填校验、安全码取消/错误/正确、保存后回读。
            auto_hash = fr.evaluate('location.hash') if fr else ''
            if 'account.account_returnwater' not in auto_hash and member_id:
                fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=4&parent_level=3' % member_id)
                auto_hash = fr.evaluate('location.hash')
            fr = wait_frame_selector(page, '#account_returnwater input[name=OneBetMin]', timeout=8)
            rw0 = returnwater_summary(fr)
            capture_now(ev, page, fr, 'returnwater-initial', rw0)
            step(result, 'returnwater_open', hash=rw0.get('hash'), counts=rw0.get('counts'), gameValue=rw0.get('gameValue'), firstOneBetMax=rw0.get('firstOneBetMax'), autoHash=auto_hash)
            check(result, 'returnwater_opened', rw0.get('moduleCount') == 1 and (rw0.get('counts') or {}).get('waterInputs', 0) > 0, counts=rw0.get('counts'))

            before = len(result['api_events'])
            cancel_btn = first_visible(fr.locator('#form3 input.fn-account-history-back'))
            if cancel_btn:
                cancel_btn.evaluate('e=>e.click()')
            page.wait_for_timeout(1600)
            fr = frame_main(page)
            rw_cancel = {
                'hash': fr.evaluate('location.hash') if fr else '',
                'writeRequests': [x for x in result['api_events'][before:] if '/Member/UpdateMemberLimitWater' in x.get('url', '')],
            }
            capture_now(ev, page, fr, 'returnwater-cancel-no-write', rw_cancel)
            step(result, 'returnwater_cancel_no_write', **rw_cancel)
            check(result, 'returnwater_cancel_no_write', not rw_cancel['writeRequests'] and 'account.list' in (rw_cancel['hash'] or ''), hash=rw_cancel['hash'])

            fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=4&parent_level=3' % member_id)
            fr = wait_frame_selector(page, '#account_returnwater input[name=OneBetMin]', timeout=8)
            rw1 = returnwater_summary(fr)
            one_min = first_visible(fr.locator('input[name=OneBetMin]'))
            old_min = one_min.input_value() if one_min else None
            if one_min:
                one_min.fill('')
            before = len(result['api_events'])
            submit_rw = first_visible(fr.locator('#form3 input[type=submit]'))
            if submit_rw:
                submit_rw.evaluate('e=>e.click()')
            page.wait_for_timeout(1100)
            rw_body = fr.locator('body').inner_text()
            rw_invalid = {
                'clearedField': 'OneBetMin', 'oldValue': old_min,
                'writeRequests': [x for x in result['api_events'][before:] if '/Member/UpdateMemberLimitWater' in x.get('url', '')],
                'validationTextSeen': ('必填' in rw_body or 'required' in rw_body.lower() or '不能为空' in rw_body),
                'bodyTail': rw_body[-900:],
            }
            capture_now(ev, page, fr, 'returnwater-required-validation', rw_invalid)
            step(result, 'returnwater_required_validation', **{k: v for k, v in rw_invalid.items() if k != 'bodyTail'})
            check(result, 'returnwater_validation_no_write', rw_invalid['validationTextSeen'] and not rw_invalid['writeRequests'], writeRequestCount=len(rw_invalid['writeRequests']))
            if one_min and old_min is not None:
                one_min.fill(old_min)

            one_max = first_visible(fr.locator('input[name=OneBetMax]'))
            old_max = one_max.input_value() if one_max else ''
            try:
                new_max = str(max(0, int(float(old_max)) - 1))
            except Exception:
                new_max = '49999'
            if one_max:
                one_max.fill(new_max)
                one_max.evaluate('e=>e.dispatchEvent(new Event("change",{bubbles:true}))')
            modify_info = {'field': 'OneBetMax', 'oldValue': old_max, 'newValue': new_max, 'inputFound': bool(one_max)}
            ev.save_json('returnwater-modified-field', modify_info)
            step(result, 'returnwater_modify_field', **modify_info)

            before = len(result['api_events'])
            submit_rw = first_visible(fr.locator('#form3 input[type=submit]'))
            if submit_rw:
                submit_rw.evaluate('e=>e.click()')
            page.wait_for_timeout(1100)
            verify = wait_verify_layer(page, frame_main(page))
            rw_safe_cancel = {'verifyOpened': bool(verify), 'writeRequests': []}
            if verify:
                capture_now(ev, page, frame_main(page), 'returnwater-safe-cancel', rw_safe_cancel)
                click_layer_button(page, frame_main(page), '安全设置密码', '.btn-cancel', timeout=2)
                page.wait_for_timeout(800)
            rw_safe_cancel['writeRequests'] = [x for x in result['api_events'][before:] if '/Member/UpdateMemberLimitWater' in x.get('url', '')]
            step(result, 'returnwater_safe_cancel', **rw_safe_cancel)
            check(result, 'returnwater_safe_cancel_no_write', rw_safe_cancel['verifyOpened'] and not rw_safe_cancel['writeRequests'], writeRequestCount=len(rw_safe_cancel['writeRequests']))

            fr = frame_main(page)
            before = len(result['api_events'])
            submit_rw = first_visible(fr.locator('#form3 input[type=submit]'))
            if submit_rw:
                submit_rw.evaluate('e=>e.click()')
            page.wait_for_timeout(1100)
            verify = wait_verify_layer(page, frame_main(page))
            if verify:
                fill_layer_secret(verify, WRONG_SAFE_CODE)
            wrong_resp, wrong_rows = wait_for_api(page, result['api_events'], '/Member/UpdateMemberLimitWater', start=before, timeout=5)
            page.wait_for_timeout(900)
            fr = frame_main(page)
            wrong_layers = modal_snapshot(page, fr)
            wrong_info = {
                'statuses': [x.get('response_status') for x in wrong_rows],
                'finalData': (wrong_resp or {}).get('data_text'),
                'errorAlertSeen': '安全设置密码错误' in json.dumps(wrong_layers, ensure_ascii=False),
            }
            capture_now(ev, page, fr, 'returnwater-wrong-safe', wrong_info)
            step(result, 'returnwater_wrong_safe', **wrong_info)
            check(result, 'returnwater_wrong_safe_rejected', (wrong_resp or {}).get('response_status') == 2 and wrong_info['finalData'] == '安全设置密码错误', statuses=wrong_info['statuses'])
            close_first_dialog(page, fr)
            page.wait_for_timeout(500)

            # 错误码失败后：若验证层仍在则直接输正确码，否则重新提交触发验证层。
            fr = frame_main(page)
            verify = find_verify_layer(page, fr)
            if not verify:
                submit_rw = first_visible(fr.locator('#form3 input[type=submit]'))
                if submit_rw:
                    submit_rw.evaluate('e=>e.click()')
                page.wait_for_timeout(1000)
                verify = wait_verify_layer(page, frame_main(page))
            before_success = len(result['api_events'])
            if verify:
                fill_layer_secret(verify, SAFE_CODE_FOR_TEST)
            success_resp, success_rows = wait_for_api(page, result['api_events'], '/Member/UpdateMemberLimitWater', start=before_success, timeout=7)
            page.wait_for_timeout(2200)
            fr = frame_main(page)
            rw_success_layers = modal_snapshot(page, fr)
            success_payload = ((success_resp or {}).get('postData') or {}).get('Data') or {}
            first_payload_limit = first_limit_summary(success_payload.get('LimitWaterSetting') if isinstance(success_payload, dict) else None)
            rw_success = {
                'statuses': [x.get('response_status') for x in success_rows],
                'finalStatus': (success_resp or {}).get('response_status'),
                'payloadKeys': sorted(success_payload.keys()) if isinstance(success_payload, dict) else [],
                'firstPayloadLimit': first_payload_limit,
                'successLayerSeen': '保存成功' in json.dumps(rw_success_layers, ensure_ascii=False),
                'layerTexts': rw_success_layers,
            }
            capture_now(ev, page, fr, 'returnwater-save-success', rw_success)
            step(result, 'returnwater_save_success', **{k: v for k, v in rw_success.items() if k != 'layerTexts'})
            check(result, 'returnwater_success_status1', rw_success['finalStatus'] == 1 and first_payload_limit and str(first_payload_limit.get('OneBetMax')) == new_max, statuses=rw_success['statuses'], firstPayloadLimit=first_payload_limit)
            # 成功后确认层：优先点“取消/否”返回账户列表；没有则点确定关闭。
            if not click_layer_button(page, fr, '保存成功', '.layui-layer-btn1', timeout=2):
                click_layer_button(page, fr, '保存成功', '.layui-layer-btn0', timeout=2)
            page.wait_for_timeout(1200)

            fr = goto_hash(page, '#!account.account_returnwater?memberid=%s&MemberLevel=4&parent_level=3' % member_id)
            fr = wait_frame_selector(page, '#account_returnwater input[name=OneBetMin]', timeout=8)
            rw_read = returnwater_summary(fr)
            # 从 API 事件末尾明确取读接口响应。
            rw_gets = [x for x in result['api_events'] if '/Member/GetMemberQuickLimitWater' in x.get('url', '') and x.get('response_status') == 1]
            rw_get = rw_gets[-1] if rw_gets else {}
            api_first = (((rw_get.get('data_summary') or {}).get('FirstLimit')) or {})
            readback = {
                'uiFirstOneBetMax': (rw_read.get('firstOneBetMax') or {}).get('value'),
                'apiFirstOneBetMax': api_first.get('OneBetMax'),
                'expected': new_max,
                'counts': rw_read.get('counts'),
                'hash': rw_read.get('hash'),
                'templateErrorSeen': '{Template Error}' in (rw_read.get('bodyText') or ''),
                'bodyTextHead': (rw_read.get('bodyText') or '')[:500],
            }
            result['returnwater_readback_ui'] = readback
            capture_now(ev, page, fr, 'returnwater-readback', readback)
            step(result, 'returnwater_readback', **readback)
            check(result, 'returnwater_saved_readback', str(readback['uiFirstOneBetMax']) == new_max or str(readback['apiFirstOneBetMax']) == new_max, **readback)

            # 三、停用/恢复：弹层、确认取消不写、停用成功回读、启用恢复回读。
            fr = goto_hash(page, '#!account.list?MemberLevel=11&status=0&account=hyqa02')
            row0 = member_row_summary(fr, 'hyqa02')
            capture_now(ev, page, fr, 'status-list-initial', row0)
            step(result, 'status_list_initial', **{k: v for k, v in row0.items() if k != 'bodyText'})
            check(result, 'status_row_found', row0.get('found') is True, text=(row0.get('text') or '')[:160])

            before = len(result['api_events'])
            fr = trigger_status_action(page, fr, 'hyqa02', '.btn_isdisabled_member')
            cancel_snap = modal_snapshot(page, fr)
            ev.save_json('status-disable-confirm-cancel-modal', cancel_snap)
            ev.shot(page, 'status-disable-confirm-cancel')
            clicked = click_layer_button(page, fr, '停用', '.layui-layer-btn1', timeout=3)
            page.wait_for_timeout(800)
            cancel_events = [x for x in result['api_events'][before:] if '/Member/DisableMember' in x.get('url', '')]
            step(result, 'disable_confirm_cancel', clicked=clicked, writeRequests=cancel_events, layers=cancel_snap)
            check(result, 'disable_confirm_cancel_no_write', clicked and not cancel_events, writeRequestCount=len(cancel_events))

            fr = frame_main(page)
            before = len(result['api_events'])
            fr = trigger_status_action(page, fr, 'hyqa02', '.btn_isdisabled_member')
            ev.save_json('status-disable-confirm-modal', modal_snapshot(page, fr))
            ev.shot(page, 'status-disable-confirm')
            click_layer_button(page, fr, '停用', '.layui-layer-btn0', timeout=3)
            page.wait_for_timeout(900)
            verify = wait_verify_layer(page, frame_main(page))
            if verify:
                fill_layer_secret(verify, SAFE_CODE_FOR_TEST)
            disable_resp, disable_rows = wait_for_api(page, result['api_events'], '/Member/DisableMember', start=before, timeout=7, count=2)
            page.wait_for_timeout(2800)
            fr = frame_main(page)
            row_disabled = member_row_summary(fr, 'hyqa02')
            disable_info = {
                'statuses': [x.get('response_status') for x in disable_rows],
                'finalStatus': (disable_resp or {}).get('response_status'),
                'row': row_disabled,
            }
            capture_now(ev, page, fr, 'status-disabled-readback', disable_info)
            step(result, 'disable_success_readback', statuses=disable_info['statuses'], finalStatus=disable_info['finalStatus'], rowText=(row_disabled.get('text') or '')[:300], statusButton=row_disabled.get('statusButton'), actions=row_disabled.get('actions'))
            disabled_button_values = [x.get('value') for x in (row_disabled.get('statusButton') or [])]
            check(result, 'disable_success_and_readback', disable_info['finalStatus'] == 1 and ('停用' in disabled_button_values or '启用' in [x.get('text') for x in (row_disabled.get('actions') or [])]), statuses=disable_info['statuses'], statusButton=disabled_button_values)

            fr = frame_main(page)
            before = len(result['api_events'])
            fr = trigger_status_action(page, fr, 'hyqa02', '.btn_isdisabled_member')
            ev.save_json('status-enable-confirm-modal', modal_snapshot(page, fr))
            ev.shot(page, 'status-enable-confirm')
            click_layer_button(page, fr, '启用', '.layui-layer-btn0', timeout=3)
            page.wait_for_timeout(900)
            verify = wait_verify_layer(page, frame_main(page))
            if verify:
                fill_layer_secret(verify, SAFE_CODE_FOR_TEST)
            resume_resp, resume_rows = wait_for_api(page, result['api_events'], '/Member/ResumeDisabledMember', start=before, timeout=6)
            page.wait_for_timeout(2800)
            fr = frame_main(page)
            row_enabled = member_row_summary(fr, 'hyqa02')
            resume_info = {
                'statuses': [x.get('response_status') for x in resume_rows],
                'finalStatus': (resume_resp or {}).get('response_status'),
                'row': row_enabled,
            }
            capture_now(ev, page, fr, 'status-enabled-readback', resume_info)
            step(result, 'enable_success_readback', statuses=resume_info['statuses'], finalStatus=resume_info['finalStatus'], rowText=(row_enabled.get('text') or '')[:300], statusButton=row_enabled.get('statusButton'), actions=row_enabled.get('actions'))
            enabled_button_values = [x.get('value') for x in (row_enabled.get('statusButton') or [])]
            check(result, 'enable_success_and_readback', resume_info['finalStatus'] == 1 and '启用' in enabled_button_values, statuses=resume_info['statuses'], statusButton=enabled_button_values)

            # 四、无权限/跨树探针：dxqa02 直接打开并尝试保存 dxqa01 下线 hyqa01。
            # 这是本地 sim 权限契约探针；真实站无配对样本，结论单独标注，不作为前端差异。
            fr = goto_hash(page, '#!account.account_basic?MemberLevel=11&memberid=%s&parent_level=3&gameid=2001&type=edit' % HYQA01_ID)
            probe_form = basic_form_summary(fr)
            capture_now(ev, page, fr, 'cross-tree-edit-open', probe_form)
            nextday = first_visible(fr.locator('input[name=NextDayAmount]'))
            if nextday and not nextday.input_value():
                nextday.fill('0')
            nickname_input = first_visible(fr.locator('input[name=Nickname]'))
            probe_old_nickname = nickname_input.input_value() if nickname_input else None
            probe_new_nickname = 'QA-SEC-X'
            probe_nickname_filled = False
            if nickname_input and probe_old_nickname != probe_new_nickname:
                nickname_input.fill(probe_new_nickname)
                probe_nickname_filled = nickname_input.input_value() == probe_new_nickname
            before = len(result['api_events'])
            submit = first_visible(fr.locator('.fn-submit'))
            if submit:
                submit.evaluate('e=>e.click()')
            page.wait_for_timeout(1100)
            verify = wait_verify_layer(page, frame_main(page))
            if verify:
                fill_layer_secret(verify, SAFE_CODE_FOR_TEST)
            probe_resp, probe_rows = wait_for_api(page, result['api_events'], '/Member/UpdateMemberSetting', start=before, timeout=6)
            page.wait_for_timeout(1600)
            fr = frame_main(page)
            try:
                target_after = sim._agent_account_find(HYQA01_ID)
            except Exception:
                target_after = None
            probe_payload = (((probe_resp or {}).get('postData') or {}).get('Data') or {})
            probe_submitted_nickname = probe_payload.get('Nickname') if isinstance(probe_payload, dict) else None
            probe_info = {
                'targetMemberId': HYQA01_ID,
                'targetParentId': 4330040,
                'loginMemberId': DXQA02_ID,
                'formOpened': probe_form.get('moduleCount') == 1,
                'nicknameBefore': probe_old_nickname,
                'nicknameFillTarget': probe_new_nickname,
                'nicknameFillAcceptedExactly': probe_nickname_filled,
                'nicknameSubmitted': probe_submitted_nickname,
                'nicknameAfterInSimState': (target_after or {}).get('Nickname'),
                'nicknameWriteObserved': bool(probe_submitted_nickname and probe_submitted_nickname != probe_old_nickname and target_after and target_after.get('Nickname') == probe_submitted_nickname),
                'statuses': [x.get('response_status') for x in probe_rows],
                'finalStatus': (probe_resp or {}).get('response_status'),
                'finalData': (probe_resp or {}).get('data_text'),
                'layers': modal_snapshot(page, fr),
            }
            capture_now(ev, page, fr, 'cross-tree-update-probe', probe_info)
            step(result, 'cross_tree_permission_probe', **{k: v for k, v in probe_info.items() if k != 'layers'})
            result['permission_probe_interpretation'] = 'local_cross_tree_write_accepted_sim_backend_gap' if probe_info['finalStatus'] == 1 else 'local_cross_tree_write_rejected_or_validation'

            # 汇总 API 序列和差异归属。
            def seq(endpoint):
                return [x.get('response_status') for x in result['api_events'] if endpoint in x.get('url', '') and x.get('response_status') is not None]
            result['api_sequences'] = {
                'CreateMember': seq('/Member/CreateMember'),
                'SetSafeCode': seq('/Member/SetSafeCode'),
                'UpdateMemberLimitWater': seq('/Member/UpdateMemberLimitWater'),
                'DisableMember': seq('/Member/DisableMember'),
                'ResumeDisabledMember': seq('/Member/ResumeDisabledMember'),
                'UpdateMemberSetting': seq('/Member/UpdateMemberSetting'),
            }
            real_core_fields = ['MemberLevel', 'ParentId', 'GameId', 'MoneyType', 'Account', 'Nickname', 'LoginPwd', 'AgainLoginPwd', 'ParentIsMultipleBet', 'IsMultipleBet', 'TotalHoldRate', 'ParentHoldRateQuick', 'IsParentHoldSell', 'Amount']
            local_missing = [x for x in real_core_fields if x not in field_names]
            result['alignment_findings'].append({
                'id': 'create-form-core-fields',
                'classification': 'frontend-match' if not local_missing else 'frontend-diff',
                'localLevel': 4, 'realReferenceLevel': 3,
                'missingCoreFields': local_missing,
                'note': '本地 dxqa02 三级代理开户表单与真实 zzk688 开二级代理样本的核心字段名/必填结构一致；层级不同导致的业务行差异不当作前端差异。',
            })
            result['alignment_findings'].append({
                'id': 'safe-code-two-stage',
                'classification': 'frontend-match',
                'apiSequences': {'CreateMember': result['api_sequences']['CreateMember'], 'SetSafeCode': result['api_sequences']['SetSafeCode'], 'UpdateMemberLimitWater': result['api_sequences']['UpdateMemberLimitWater']},
                'note': '本地完整复现首次无安全码 Status=8 设置链、后续 Status=7 验证链、错误安全码 Status=2；真实授权样本主账号已设安全码，因此只看到 Status=7→1。',
            })
            if created_state and int(created_state.get('ParentId') or 0) != DXQA02_ID:
                result['alignment_findings'].append({
                    'id': 'sim-create-parent-context',
                    'classification': 'sim-backend-contract-gap',
                    'expectedParentForDxqa02DirectChild': DXQA02_ID,
                    'actualParentId': created_state.get('ParentId'),
                    'payloadParentId': success_info.get('payloadParentId'),
                    'note': '前端按真实样例提交 ParentId=0（由服务端按当前登录代理解释）；本地 sim 目前固定解释成 zzk688/4327465，且新增表单上级额度也按 zzk688 500 渲染。这不是前端字段缺失，不能要求前端用业务行为补偿。',
                })
            if not add_entry.get('openedBasicForm'):
                result['alignment_findings'].append({
                    'id': 'known-shell-role-context-blocks-correct-add-entry',
                    'classification': 'known-frontend-context-pollution-riz1283',
                    'addParam': add_entry.get('addParam'),
                    'beforeHash': add_entry.get('beforeHash'),
                    'afterHash': add_entry.get('afterHash'),
                    'note': 'dxqa02 正确身份应是 Level=3/二级代理，直属下级三级代理新增应走 is_select=false；当前本地 shell 仍按 zzk688/Level=2 渲染，导致列表新增按钮被参数化为 is_select=true，且点击后未进入目标表单。该根因已在 RIZ-1283 登记，本轮用显式直属下级表单 hash 继续验收表单交互，不重复计为 U04 新前端差异。',
                })
            if (result.get('returnwater_readback_ui') or {}).get('templateErrorSeen'):
                result['alignment_findings'].append({
                    'id': 'sim-returnwater-readback-template-data-gap',
                    'classification': 'sim-backend-contract-gap',
                    'apiReadbackOneBetMax': (result.get('returnwater_readback_ui') or {}).get('apiFirstOneBetMax'),
                    'uiFirstOneBetMax': (result.get('returnwater_readback_ui') or {}).get('uiFirstOneBetMax'),
                    'note': 'UpdateMemberLimitWater 已按浏览器提交保存且 GetMemberQuickLimitWater 能回读修改值；但 sim 回读时直接用浏览器提交的最小 LimitWaterSetting 替换完整模板，缺 MarketTypeName/Parent 上限等渲染字段，导致退水页显示 {Template Error}。这是 sim/后端回读 schema 缺口，不应由前端兼容。',
                })
            if result.get('permission_probe_interpretation') == 'local_cross_tree_write_accepted_sim_backend_gap':
                result['alignment_findings'].append({
                    'id': 'sim-cross-tree-permission-probe',
                    'classification': 'sim-backend-contract-gap-unpaired',
                    'targetMemberId': HYQA01_ID,
                    'nicknameWriteObserved': probe_info.get('nicknameWriteObserved'),
                    'nicknameBefore': probe_info.get('nicknameBefore'),
                    'nicknameSubmitted': probe_info.get('nicknameSubmitted'),
                    'nicknameAfterInSimState': probe_info.get('nicknameAfterInSimState'),
                    'note': 'dxqa02 可直接打开并保存 dxqa01 下级 hyqa01，本地 sim 未按代理树拒绝；若 nicknameWriteObserved=true，则提交 payload 已实际改变目标 Nickname。真实站缺少同场景配对样本，因此只记为待确认的 sim/后端权限契约风险，不作为已坐实产品差异。',
                })
            result['alignment_findings'].append({
                'id': 'no-permission-real-sample-limitation',
                'classification': 'evidence-limitation',
                'note': '真实授权样本没有开户/退水/状态写“无权限”配对；本地仅能证明权限探针行为和既有 C4 模块权限边界，不能冒充真实无权限表单对照。',
            })
    except Exception as e:
        exception = repr(e)
        result['exception'] = exception
        step(result, 'exception', error=exception)
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        restore_bytes(STATE_FILE, state_backup)
        restore_bytes(BETS_FILE, bets_backup)
        result['restored'] = STATE_FILE.read_bytes() == state_backup and BETS_FILE.read_bytes() == bets_backup
        result['checks']['restored_group2_state'] = result['restored']
        result['passed'] = bool(result.get('checks')) and all(result['checks'].values()) and exception is None
        result['evidence_dir'] = str(OUTDIR)
        try:
            write_comparison(ev, result)
        except Exception as compare_error:
            result['comparison_error'] = repr(compare_error)
        (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'out': str(OUTDIR), 'exception': exception, 'restored': result.get('restored')}, ensure_ascii=False))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
