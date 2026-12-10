#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第二个 0 额度测试代理完整初始化链真实取证。

分四个低速会话执行，互不覆盖：
1. agent2-create-20261208       主号开户，抓 CreateMember 请求/响应
2. agent2-returnwater-20261208  主号退水初始化，抓 UpdateMemberLimitWater 请求/响应
3. agent2-first-init-20261208   新账号 OTP 跳过 + 自定义账号，抓 SkipOtp/SetCustomAccount
4. agent2-login-verify-20261208 新自定义账号独立登录验证

凭据和生成密码只写 /opt/ops/secrets/daxin.env；终端和证据索引不输出明文密码。
"""
import json, os, re, secrets, string, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

ROOT = Path('/opt/workspaces/other-project')
BASE_OUT = ROOT / 'capture-evidence'
SECRET_FILE = Path('/opt/ops/secrets/daxin.env')
DATE = '20261208'
WRITE_ENDPOINTS = ('CreateMember', 'UpdateMemberLimitWater', 'SkipOtp', 'SetCustomAccount')


def secret(key):
    if SECRET_FILE.exists():
        for line in SECRET_FILE.read_text(encoding='utf-8').splitlines():
            if line.startswith(key + '='):
                return line.split('=', 1)[1].strip()
    return os.environ.get(key, '')


def upsert_secret(key, value):
    txt = SECRET_FILE.read_text(encoding='utf-8') if SECRET_FILE.exists() else ''
    lines = [l for l in txt.splitlines() if not l.startswith(key + '=')]
    lines.append(key + '=' + value)
    SECRET_FILE.write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
    os.chmod(SECRET_FILE, 0o600)


def pwgen():
    """真实站密码策略：8-12 位，至少各含 1 个大写、小写字母和数字。"""
    while True:
        pw = (secrets.choice(string.ascii_uppercase) + secrets.choice(string.ascii_lowercase) +
              secrets.choice(string.digits) +
              ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(7)))
        if any(c.isupper() for c in pw) and any(c.islower() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def accountgen():
    return 'dx' + ''.join(secrets.choice(string.digits) for _ in range(8))


def customgen():
    return 'zk' + ''.join(secrets.choice(string.digits) for _ in range(8))


def step(store, res, name, **kw):
    res['steps'].append(dict(name=name, **kw))
    store.emit(kind='chain_step', name=name, **kw)


def close_all(ctx, browser):
    try:
        if ctx: ctx.close()
    except Exception:
        pass
    try:
        if browser: browser.close()
    except Exception:
        pass


def tap_write_endpoints(ctx, store):
    """代理转发目标写接口，立即保存 request postData 与 response body，再原样返回给页面。"""
    tap_fp = store.outdir / 'maps' / 'write-taps.jsonl'
    tap_fp.parent.mkdir(parents=True, exist_ok=True)

    def handler(route):
        req = route.request
        if not any('/Member/' + ep in req.url for ep in WRITE_ENDPOINTS):
            route.continue_(); return
        recd = {
            'kind': 'write_tap', 'url': req.url, 'method': req.method,
            'post_data': req.post_data or '', 'resource_type': req.resource_type,
        }
        try:
            resp = route.fetch()
            body = resp.body()
            text = body.decode('utf-8', 'replace')
            recd.update({'status': resp.status, 'response_text': text, 'response_bytes': len(body)})
            try:
                recd['response_json'] = json.loads(text)
            except Exception:
                pass
            with open(tap_fp, 'a', encoding='utf-8') as f:
                f.write(json.dumps(recd, ensure_ascii=False) + '\n')
            store.emit(kind='write_tap', url=req.url, method=req.method, status=resp.status,
                       post_bytes=len(recd['post_data']), response_bytes=len(body))
            route.fulfill(response=resp)
        except Exception as e:
            recd['tap_error'] = repr(e)
            with open(tap_fp, 'a', encoding='utf-8') as f:
                f.write(json.dumps(recd, ensure_ascii=False) + '\n')
            try:
                route.continue_()
            except Exception:
                pass

    for ep in WRITE_ENDPOINTS:
        ctx.route('**/Member/%s*' % ep, handler)


def read_taps(outdir, endpoint):
    fp = Path(outdir) / 'maps' / 'write-taps.jsonl'
    rows = []
    if fp.exists():
        for line in fp.read_text(encoding='utf-8').splitlines():
            try:
                x = json.loads(line)
            except Exception:
                continue
            if endpoint in x.get('url', ''):
                rows.append(x)
    return rows


def extract_form_data(post_data):
    try:
        qs = urllib.parse.parse_qs(post_data or '', keep_blank_values=True)
    except Exception:
        return {}
    out = {k: (v[0] if len(v) == 1 else v) for k, v in qs.items()}
    raw = out.get('Data')
    if isinstance(raw, str) and raw:
        try:
            out['DataJson'] = json.loads(raw)
        except Exception:
            pass
    return out


def wait_game_frame_fixed(page, gid=2001):
    fr = rec.wait_game_frame(page, gid, timeout_ms=15000)
    if not fr:
        raise RuntimeError('game frame missing')
    state = page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(!f)return {found:false};const r=f.getBoundingClientRect();const cs=getComputedStyle(f);return {found:true,display:cs.display,visibility:cs.visibility,width:r.width,height:r.height,cls:f.className}}''')
    page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.visibility='visible';f.style.width='1450px';f.style.height='900px';f.setAttribute('width','1450');f.setAttribute('height','900')}}''')
    return fr, state


def fill_name(fr, name, value):
    fr.evaluate('''(x)=>{const e=document.querySelector(`[name="${x.name}"]`);if(!e)throw new Error('missing '+x.name);e.value=x.value;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}''', {'name': name, 'value': value})


def handle_safe_dialog(fr, page, store, res):
    page.wait_for_timeout(2600)
    count = fr.locator('#usesafepassword [name="infos"],[name="infos"]').count()
    step(store, res, 'safe_dialog_check', count=count)
    store.save_page('safe-dialog-rendered', fr.content())
    store.shot(page, 'safe-dialog')
    if not count:
        return False
    safe = secret('DAXIN_AGENT_SAFE_PASSWORD')
    if not safe:
        raise RuntimeError('missing DAXIN_AGENT_SAFE_PASSWORD')
    fr.locator('#usesafepassword [name="infos"],[name="infos"]').first.fill(safe)
    fr.locator('#usesafepassword input[type=submit]').first.click()
    page.wait_for_timeout(7000)
    return True


def install_payload_hook(fr):
    fr.evaluate("""()=>{window.__writePosts=[];if(!window.__writeHooked&&window.G&&G.post){window.__writeHooked=true;const old=G.post;G.post=function(o){try{window.__writePosts.push({url:o.url,data:String(o.data&&o.data.Data||''),keys:Object.keys(o.data||{}),hasInfoS:Object.prototype.hasOwnProperty.call(o.data||{},'InfoS')})}catch(e){};return old.apply(this,arguments)}}}""")


def phase_create(p):
    out = BASE_OUT / ('agent2-create-' + DATE)
    if out.exists():
        import shutil; shutil.rmtree(out)
    store = rec.EvidenceStore(out)
    res = {'passed': False, 'steps': [], 'phase': 'create'}
    acct = accountgen(); pwd = pwgen()
    browser = ctx = page = None; logged = False
    try:
        browser, ctx, page = rec.login_flow(p, store, 'agent', 'pc')
        logged = '/App/Index' in page.url
        step(store, res, 'login', logged=logged, url=page.url)
        if not logged: raise RuntimeError('login failed')
        tap_write_endpoints(ctx, store)
        fr, iframe_state = wait_game_frame_fixed(page, 2001)
        step(store, res, 'iframe_fixed', before=iframe_state)
        fr.evaluate("() => G.util.setHash('#!account.list')")
        page.wait_for_timeout(3500)
        fr.locator('.fn-add-member').first.click()
        page.wait_for_timeout(4500)
        h = fr.evaluate('location.hash')
        step(store, res, 'open_add_form', hash=h)
        if 'account.account_basic' not in h: raise RuntimeError('add form not opened')
        store.save_page('create-form-rendered', fr.content()); store.shot(page, 'create-form')
        install_payload_hook(fr)
        for name, val in [('Account', acct), ('Nickname', '本地仿真测试'), ('LoginPwd', pwd), ('AgainLoginPwd', pwd)]:
            fill_name(fr, name, val)
        fill_name(fr, 'Amount', '0')
        fields = fr.evaluate('''()=>[...document.querySelectorAll('form input,form select,form textarea')].filter(e=>e.name).map(e=>({name:e.name,type:e.type,value:e.type==='password'?'<redacted>':e.value,required:e.required,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
        store.save_json('before-create-submit', {'account': acct, 'fields': fields})
        step(store, res, 'before_submit', account=acct, field_count=len(fields))
        fr.locator('.fn-submit').first.click()
        handle_safe_dialog(fr, page, store, res)
        store.save_page('after-create-submit', fr.content()); store.shot(page, 'after-create-submit')
        try:
            posts = fr.evaluate('()=>window.__writePosts||[]')
        except Exception:
            posts = []
        store.save_json('create-post-hook', posts)
        taps = read_taps(out, 'CreateMember')
        parsed = []
        for t in taps:
            item = {'status': t.get('status'), 'response_json': t.get('response_json'), 'response_text': t.get('response_text'), 'form': extract_form_data(t.get('post_data'))}
            if item['form'].get('DataJson') is not None:
                # 明文 Data 是业务设置；Info/InfoS 仍只保留加密形态。
                item['data_json'] = item['form'].pop('DataJson')
            parsed.append(item)
        store.save_json('createmember-taps-parsed', parsed)
        final = parsed[-1].get('response_json') if parsed else None
        ok = bool(final and final.get('Status') == 1 and str(final.get('Data') or '').isdigit())
        step(store, res, 'create_response', count=len(parsed), statuses=[x.get('response_json',{}).get('Status') for x in parsed], final=final)
        if not ok:
            raise RuntimeError('CreateMember success not confirmed')
        mid = str(final['Data'])
        upsert_secret('DAXIN_TEST_AGENT2_ORIGINAL_ACCOUNT', acct)
        upsert_secret('DAXIN_TEST_AGENT2_PASSWORD', pwd)
        upsert_secret('DAXIN_TEST_AGENT2_MEMBER_ID', mid)
        res.update({'passed': True, 'account': acct, 'member_id': mid})
        step(store, res, 'credential_saved', account=acct, member_id=mid)
    except Exception as e:
        step(store, res, 'exception', error=repr(e)); res['exception'] = repr(e)
    finally:
        if logged and page is not None: rec.logout(page, store)
        close_all(ctx, browser)
    (out/'create-result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    return res


def phase_returnwater(p):
    out = BASE_OUT / ('agent2-returnwater-' + DATE)
    if out.exists():
        import shutil; shutil.rmtree(out)
    store = rec.EvidenceStore(out)
    res = {'passed': False, 'steps': [], 'phase': 'returnwater'}
    mid = secret('DAXIN_TEST_AGENT2_MEMBER_ID')
    browser = ctx = page = None; logged = False
    try:
        if not mid: raise RuntimeError('missing DAXIN_TEST_AGENT2_MEMBER_ID')
        browser, ctx, page = rec.login_flow(p, store, 'agent', 'pc')
        logged = '/App/Index' in page.url
        step(store, res, 'login', logged=logged)
        if not logged: raise RuntimeError('login failed')
        tap_write_endpoints(ctx, store)
        fr, iframe_state = wait_game_frame_fixed(page, 2001)
        step(store, res, 'iframe_fixed', before=iframe_state)
        fr.evaluate("() => G.util.setHash('#!account.account_returnwater?memberid=%s&MemberLevel=3&parent_level=2&gameid=2001')" % mid)
        page.wait_for_timeout(6500)
        store.save_page('returnwater-rendered', fr.content()); store.shot(page, 'returnwater')
        step(store, res, 'open', hash=fr.evaluate('location.hash'))
        install_payload_hook(fr)
        vis = fr.evaluate('''()=>{const all=document.querySelectorAll('.returnwaterrate').length;const visible=window.jQuery?window.jQuery('.returnwaterrate:visible').length:-1;return {all,visible,bodyW:document.body.offsetWidth,bodyH:document.body.offsetHeight}}''')
        step(store, res, 'returnwater_visibility', **vis)
        fr.evaluate('''()=>{if(window.jQuery&&window.jQuery('.returnwaterrate').length&&!window.jQuery('.returnwaterrate:visible').length){window.jQuery.expr.pseudos.visible=function(){return true};if(window.jQuery.expr[":"])window.jQuery.expr[":"].visible=function(){return true};window.__rwVisibilityPatched=true}}''')
        fr.locator('#account_returnwater input[type=submit][value*="保存"],input[type=submit][value*="保存"]').first.click()
        handle_safe_dialog(fr, page, store, res)
        store.save_page('after-returnwater-submit', fr.content()); store.shot(page, 'after-returnwater-submit')
        try:
            posts = fr.evaluate('()=>window.__writePosts||[]')
        except Exception:
            posts = []
        store.save_json('rw-post-hook', posts)
        taps = read_taps(out, 'UpdateMemberLimitWater')
        parsed = []
        for t in taps:
            item = {'status': t.get('status'), 'response_json': t.get('response_json'), 'response_text': t.get('response_text'), 'form': extract_form_data(t.get('post_data'))}
            if item['form'].get('DataJson') is not None:
                item['data_json'] = item['form'].pop('DataJson')
            parsed.append(item)
        store.save_json('update-limitwater-taps-parsed', parsed)
        final = parsed[-1].get('response_json') if parsed else None
        ok = bool(final and final.get('Status') == 1)
        step(store, res, 'rw_response', count=len(parsed), statuses=[x.get('response_json',{}).get('Status') for x in parsed], final=final)
        if not ok: raise RuntimeError('UpdateMemberLimitWater success not confirmed')
        res['passed'] = True
    except Exception as e:
        step(store, res, 'exception', error=repr(e)); res['exception'] = repr(e)
    finally:
        if logged and page is not None: rec.logout(page, store)
        close_all(ctx, browser)
    (out/'returnwater-result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    return res


def phase_first_init(p):
    out = BASE_OUT / ('agent2-first-init-' + DATE)
    if out.exists():
        import shutil; shutil.rmtree(out)
    store = rec.EvidenceStore(out)
    res = {'passed': False, 'steps': [], 'phase': 'first_init'}
    acct = secret('DAXIN_TEST_AGENT2_ORIGINAL_ACCOUNT'); oldpw = secret('DAXIN_TEST_AGENT2_PASSWORD')
    custom = customgen(); newpw = pwgen()
    browser = ctx = page = None; logged = False
    try:
        if not acct or not oldpw: raise RuntimeError('missing agent2 original credential')
        browser, ctx, page = rec.login_flow(p, store, 'agent', 'pc', account_override=acct, password_override=oldpw)
        logged = 'Login' not in page.url
        step(store, res, 'first_login', url=page.url, logged=logged)
        store.save_page('after-first-login', page.content()); store.shot(page, 'after-first-login')
        if not logged: raise RuntimeError('first login failed')
        tap_write_endpoints(ctx, store)
        if '/Member/BindOtp' not in page.url:
            raise RuntimeError('expected BindOtp page, got ' + page.url)
        step(store, res, 'bind_otp_page', url=page.url)
        # 拷下 OTP 初始页、脚本和二维码接口已由 response capture 保存；这里额外保存可交互状态。
        otp_state = page.evaluate('''()=>({text:document.body.innerText,inputs:[...document.querySelectorAll('input,button')].map(e=>({id:e.id,name:e.name,type:e.type,value:e.type==='password'?'<redacted>':e.value,visible:!!(e.offsetWidth||e.offsetHeight)})),scripts:[...document.scripts].map(s=>s.src).filter(Boolean)})''')
        store.save_json('bind-otp-state', otp_state)
        page.locator('#giveup').click()
        page.wait_for_timeout(1500)
        store.save_page('otp-confirm-1', page.content()); store.shot(page, 'otp-confirm-1')
        step(store, res, 'otp_confirm_1', text=page.locator('body').inner_text()[-800:])
        page.locator('.layui-layer-btn a', has_text='暂不绑订').last.click()
        page.wait_for_timeout(1800)
        store.save_page('otp-confirm-2', page.content()); store.shot(page, 'otp-confirm-2')
        step(store, res, 'otp_confirm_2', text=page.locator('body').inner_text()[-800:])
        page.locator('.layui-layer-btn a', has_text='暂不绑订').last.click()
        page.wait_for_timeout(7000)
        store.save_page('after-otp-skip', page.content()); store.shot(page, 'after-otp-skip')
        step(store, res, 'after_otp_skip', url=page.url)
        skip_taps = read_taps(out, 'SkipOtp')
        store.save_json('skipotp-taps', skip_taps)
        if '/Member/ChangeCustomAccount' not in page.url:
            raise RuntimeError('expected ChangeCustomAccount after SkipOtp, got ' + page.url)
        # 自定义账号页面取证。
        store.save_page('custom-account-form-rendered', page.content()); store.shot(page, 'custom-account-form')
        fields = page.evaluate('''()=>[...document.querySelectorAll('input,select,textarea,button')].map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:e.type==='password'?'<redacted>':(e.value||''),required:e.required,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
        store.save_json('custom-form-fields', fields)
        step(store, res, 'custom_fields', count=len(fields), fields=fields)
        # 候选凭证先以 PENDING 保存；成功后才转正式键，避免失败时覆盖可用凭证。
        upsert_secret('DAXIN_TEST_AGENT2_CUSTOM_ACCOUNT_PENDING', custom)
        upsert_secret('DAXIN_TEST_AGENT2_CUSTOM_PASSWORD_PENDING', newpw)
        for sel, val in [('#custom_account', custom), ('#old_password', oldpw), ('#new_pwd', newpw), ('#confirm_password', newpw)]:
            page.locator(sel).fill(val)
        step(store, res, 'custom_filled', account=custom)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(8000)
        store.save_page('after-custom-submit', page.content()); store.shot(page, 'after-custom-submit')
        custom_taps = read_taps(out, 'SetCustomAccount')
        parsed = []
        for t in custom_taps:
            item = dict(t)
            item['form'] = extract_form_data(t.get('post_data'))
            parsed.append(item)
        store.save_json('setcustom-taps-parsed', parsed)
        final = parsed[-1].get('response_json') if parsed else None
        ok = bool(final and final.get('Status') == 1) or '/App/Index' in page.url
        step(store, res, 'set_custom_result', count=len(parsed), statuses=[x.get('response_json',{}).get('Status') for x in parsed], final=final, after_url=page.url)
        if not ok: raise RuntimeError('SetCustomAccount success not confirmed')
        upsert_secret('DAXIN_TEST_AGENT2_CUSTOM_ACCOUNT', custom)
        upsert_secret('DAXIN_TEST_AGENT2_CUSTOM_PASSWORD', newpw)
        # 成功后才清理 pending 键；不打印值。
        txt = SECRET_FILE.read_text(encoding='utf-8')
        txt = '\n'.join([l for l in txt.splitlines() if not l.startswith('DAXIN_TEST_AGENT2_CUSTOM_ACCOUNT_PENDING=') and not l.startswith('DAXIN_TEST_AGENT2_CUSTOM_PASSWORD_PENDING=')]) + '\n'
        SECRET_FILE.write_text(txt, encoding='utf-8'); os.chmod(SECRET_FILE, 0o600)
        res.update({'passed': True, 'custom_account': custom})
        step(store, res, 'custom_credential_saved', account=custom)
    except Exception as e:
        step(store, res, 'exception', error=repr(e)); res['exception'] = repr(e)
    finally:
        if logged and page is not None: rec.logout(page, store)
        close_all(ctx, browser)
    (out/'first-init-result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    return res


def phase_verify(p):
    out = BASE_OUT / ('agent2-login-verify-' + DATE)
    if out.exists():
        import shutil; shutil.rmtree(out)
    store = rec.EvidenceStore(out)
    res = {'passed': False, 'steps': [], 'phase': 'verify'}
    acct = secret('DAXIN_TEST_AGENT2_CUSTOM_ACCOUNT'); pw = secret('DAXIN_TEST_AGENT2_CUSTOM_PASSWORD')
    browser = ctx = page = None; logged = False
    try:
        if not acct or not pw: raise RuntimeError('missing agent2 custom credential')
        browser, ctx, page = rec.login_flow(p, store, 'agent', 'pc', account_override=acct, password_override=pw)
        logged = '/App/Index' in page.url
        step(store, res, 'login', url=page.url, logged=logged, account=acct)
        store.save_page('custom-login-index', page.content()); store.shot(page, 'custom-login-index')
        fr = rec.wait_game_frame(page, 2001, timeout_ms=15000) if logged else None
        step(store, res, 'game_frame', found=bool(fr), url=fr.url if fr else None)
        if fr:
            data = fr.evaluate('''()=>({href:location.href,hash:location.hash,gameId:window.Global&&Global.GameId,level:window.Global&&Global.Level,text:document.body.innerText.slice(0,1000)})''')
            store.save_json('custom-login-game-state', data)
            step(store, res, 'game_state', gameId=data.get('gameId'), level=data.get('level'))
        res['passed'] = bool(logged and fr)
    except Exception as e:
        step(store, res, 'exception', error=repr(e)); res['exception'] = repr(e)
    finally:
        if logged and page is not None: rec.logout(page, store)
        close_all(ctx, browser)
    (out/'verify-result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    return res


def main():
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    results = []
    with sync_playwright() as p:
        for name, fn in [('create', phase_create), ('returnwater', phase_returnwater), ('first_init', phase_first_init), ('verify', phase_verify)]:
            print('PHASE_START', name, flush=True)
            r = fn(p)
            results.append({'phase': name, 'passed': r.get('passed'), 'account': r.get('account'), 'custom_account': r.get('custom_account'), 'member_id': r.get('member_id'), 'exception': r.get('exception')})
            print('PHASE_END', json.dumps(results[-1], ensure_ascii=False), flush=True)
            if not r.get('passed'):
                break
            time.sleep(5)
    summary = {'started': started, 'finished': time.strftime('%Y-%m-%d %H:%M:%S'), 'passed': bool(results and all(x['passed'] for x in results) and len(results) == 4), 'results': results}
    fp = BASE_OUT / ('agent2-init-chain-summary-' + DATE + '.json')
    fp.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print('CHAIN_RESULT ' + json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
