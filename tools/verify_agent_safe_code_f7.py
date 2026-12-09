#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F7 安全码两段式统一复现 · 浏览器验收。

证明统一守卫对多个端点族一致生效，且与真实 shell G.post + 弹窗模块协作正确：
1. UpdateMemberSetting（账号设置族）：裸写 → Status=8 → 设定安全码弹窗 → 设置后
   usesafepassword 验证弹窗 → 重试成功 → 状态变异；
2. SubCompany/UpdateSubCompany（子分公司族）：安全码已设置后裸写 → Status=7 →
   按前端契约 success 分支打开 usesafepassword → 输入正确码 → 写成功；
3. 错误安全码：Status=2 且业务不变异；
4. 非 gated 对照：AddMemberBindingIps 直接成功，全程无安全码弹窗；
5. Global.UseSafePassword 在首个 7 后被置位（前端主动询问分支的前提）。

只访问 127.0.0.1:18083；运行前后恢复 shared/state.json。证据写入
capture-evidence/local-verification/agent-f7-safe-code/。
"""
import json
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402

BASE = local_sim_harness.base_url('agent')
OUT = ROOT / 'capture-evidence' / 'local-verification' / 'agent-f7-safe-code'
OUT.mkdir(parents=True, exist_ok=True)


def api_recorder(page):
    hits = []

    def on_request(req):
        if '/(S(' in req.url:
            body = req.post_data or ''
            hits.append({'phase': 'request', 'url': req.url, 'post_len': len(body),
                         'post_keys': sorted(x.split('=')[0] for x in body.split('&') if x) if body else []})

    def on_response(resp):
        if '/(S(' in resp.url:
            row = {'phase': 'response', 'url': resp.url, 'status': resp.status}
            try:
                row['json'] = resp.json()
            except Exception:
                pass
            hits.append(row)

    page.on('request', on_request)
    page.on('response', on_response)
    return hits


def wait_state(pred, timeout=5.0, interval=0.15):
    import time
    end = time.time() + timeout
    while time.time() < end:
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return False


def login(page):
    page.goto(BASE + '/', wait_until='domcontentloaded', timeout=15000)
    page.wait_for_timeout(500)
    try:
        if page.locator('input[name=SafeCode]').count():
            page.fill('input[name=SafeCode]', 'x')
            page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
            page.wait_for_timeout(500)
    except Exception:
        pass
    try:
        if page.locator('.fn-line-type[name="0"]').count():
            page.click('.fn-line-type[name="0"]')
            page.wait_for_timeout(250)
        if page.locator('.fn-device-type[name="0"]').count():
            page.click('.fn-device-type[name="0"]')
            page.wait_for_timeout(300)
        if page.locator('a.url').count():
            page.locator('a.url').first.click()
            page.wait_for_timeout(700)
    except Exception:
        pass
    try:
        if page.locator('input[name=account]').count():
            page.fill('input[name=account]', 'zzkk68888')
            page.fill('input[name=password]', 'x')
            if page.locator('input[name=captcha]').count():
                page.fill('input[name=captcha]', '8888')
            page.locator('input[type=submit],button[type=submit],#btn_submit').first.evaluate('e=>e.click()')
            page.wait_for_timeout(1600)
    except Exception:
        pass
    page.goto(BASE + '/(S(mock))/App/Index', wait_until='domcontentloaded', timeout=15000)
    page.wait_for_timeout(1600)


def visible_dialog_text(page):
    try:
        parts = page.locator('.layui-layer:visible').all_inner_texts()
        return '\n---\n'.join(parts)[:1200]
    except Exception:
        return ''


def main():
    state0 = open(sim.STATE_FILE, 'rb').read()
    result = {'passed': False, 'steps': [], 'requests': [], 'errors': [], 'evidence_dir': str(OUT)}

    def step(name, **kw):
        row = {'name': name, **kw}
        result['steps'].append(row)
        print('STEP', json.dumps(row, ensure_ascii=False), flush=True)

    browser = None
    try:
        # F7 初始条件：主号未设置安全码也未跳过；目标会员解锁；子分公司首行记录原值。
        main_row = sim._agent_account_find(4327465)
        main_row.pop('SafeCodeHash', None)
        main_row['IsSafeCode'] = False
        main_row['SafeCodeSkipped'] = False
        sim._agent_account_replace(main_row)
        sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)
        st = sim._state(); st['binding_ips'] = []; sim._save_json(sim.STATE_FILE, st)
        sub_row = sim._subcompany_store()[1][0]
        sub_id = sub_row['Id']

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1500, 'height': 950})
            page = ctx.new_page()
            page.on('pageerror', lambda e: result['errors'].append(str(e)))
            hits = api_recorder(page)
            login(page)
            probe = sim._agent_account_find(4327465)
            step('login_shell', url=page.url, shell_reached='/App/Index' in page.url,
                 probe_is_safe=bool(probe.get('IsSafeCode')), probe_has_hash=bool(probe.get('SafeCodeHash')),
                 probe_skipped=bool(probe.get('SafeCodeSkipped')))

            # 1) 账号设置族 UpdateMemberSetting：8 → 设置 → 验证 → 重试成功 → 变异。
            nick_payload = json.dumps({'MemberId': 4329962, 'Nickname': 'f7统一', 'AccountMemo': ''}, ensure_ascii=False)
            page.evaluate("""
              (dataPayload) => {
                window.__f7a = {first:null, done:null};
                const retry = (infoS) => G.post({
                  url:'/Member/UpdateMemberSetting',
                  data:{Data:dataPayload,InfoS:infoS},
                  fn:retry,
                  success:(r)=>{window.__f7a.done=r;}
                });
                G.post({
                  url:'/Member/UpdateMemberSetting',
                  data:{Data:dataPayload},
                  fn:retry,
                  success:(r)=>{window.__f7a.first=r;}
                });
              }
            """, nick_payload)
            page.wait_for_timeout(1300)
            # Status=8 被 shell G.post 全局拦截进 set_usesafepassword，不经 success 回调；
            # 首个裸写的状态码必须从响应记录器观测。
            first8 = 8 if any(x.get('phase') == 'response' and 'UpdateMemberSetting' in x.get('url', '') and (x.get('json') or {}).get('Status') == 8 for x in hits) else None
            set_text = visible_dialog_text(page)
            set_opened = '设定安全设置密码' in set_text and page.locator('#set_usesafepassword input[name=infos]').count() == 1
            if set_opened:
                page.locator('#set_usesafepassword input[name=infos]').fill('f7safe123')
                page.locator('#set_usesafepassword input[type=submit]').evaluate('e=>e.click()')
                page.wait_for_timeout(1300)
            verify_text = visible_dialog_text(page)
            verify_opened = '安全设置密码' in verify_text and page.locator('.layui-layer:visible input[name=infos]').count() >= 1
            page.screenshot(path=str(OUT / 'f7-verify-dialog.png'), full_page=True)
            if verify_opened:
                page.locator('.layui-layer:visible input[name=infos]').last.fill('f7safe123')
                page.locator('.layui-layer:visible input[type=submit]').last.evaluate('e=>e.click()')
                page.wait_for_timeout(600)
            wait_state(lambda: bool(page.evaluate('window.__f7a.done')), timeout=5)
            done1 = page.evaluate('window.__f7a.done && JSON.stringify(window.__f7a.done)')
            done1 = json.loads(done1) if done1 else None
            mutated1 = wait_state(lambda: sim._agent_account_find(4329962).get('Nickname') == 'f7统一', timeout=4)
            use_safe_flag = page.evaluate('!!window.Global && !!Global.UseSafePassword')
            step('family_member_setting_eight_to_success',
                 first_status8=first8 == 8, first_write_response=page.evaluate('window.__f7a.first && JSON.stringify(window.__f7a.first)'),
                 set_dialog_opened=set_opened, verify_dialog_opened=verify_opened,
                 retry_success=done1 == {'Status': 1, 'Data': None} or (done1 or {}).get('Status') == 1,
                 target_mutated=mutated1, use_safe_password_flag=use_safe_flag,
                 done=done1)

            # 2) 子分公司族：安全码已设置 → 裸写 Status=7 → 契约式 usesafepassword 重试成功。
            upd = {'Id': sub_id, 'SubCompanyId': sub_row['SubCompanyId'], 'SystemName': 'f7子分公司', 'SafeCode': 'abc123', 'SafeCodeType': '3'}
            upd_payload = json.dumps(upd, ensure_ascii=False)
            page.evaluate("""
              (dataPayload) => {
                window.__f7b = {first:null, done:null};
                const retry = (infoS) => G.post({
                  url:'/SubCompany/UpdateSubCompany',
                  data:{data:dataPayload,InfoS:infoS},
                  fn:retry,
                  success:(r)=>{window.__f7b.done=r;}
                });
                G.post({
                  url:'/SubCompany/UpdateSubCompany',
                  data:{data:dataPayload},
                  fn:retry,
                  success:(r)=>{
                    window.__f7b.first=r;
                    if (r.Status == 7) { Global.UseSafePassword = true; G.util.usesafepassword(retry); }
                  }
                });
              }
            """, upd_payload)
            page.wait_for_timeout(1200)
            first7 = page.evaluate('window.__f7b.first && window.__f7b.first.Status')
            v2_text = visible_dialog_text(page)
            v2_opened = '安全设置密码' in v2_text and page.locator('.layui-layer:visible input[name=infos]').count() >= 1
            if v2_opened:
                page.locator('.layui-layer:visible input[name=infos]').last.fill('f7safe123')
                page.locator('.layui-layer:visible input[type=submit]').last.evaluate('e=>e.click()')
                page.wait_for_timeout(600)
            wait_state(lambda: bool(page.evaluate('window.__f7b.done')), timeout=5)
            done2 = page.evaluate('window.__f7b.done && JSON.stringify(window.__f7b.done)')
            done2 = json.loads(done2) if done2 else None
            mutated2 = wait_state(lambda: sim._subcompany_store()[1][0].get('SystemName') == 'f7子分公司', timeout=4)
            step('family_subcompany_seven_to_success',
                 first_status7=first7 == 7, verify_dialog_opened=v2_opened,
                 retry_success=(done2 or {}).get('Status') == 1, target_mutated=mutated2, done=done2)

            # 3) 错误安全码：Status=2 被 G.post 全局拦截弹 alert，不进 success；
            # 从响应记录器与 alert 文本观测，且业务不得变异。
            page.evaluate("""
              () => {
                G.post({
                  url:'/Member/LockMember',
                  data:{MemberId:'4329962',GameId:'2001',InfoS:callSecret(encodeURIComponent('wrongcode'))},
                  success:(r)=>{}
                });
              }
            """)
            page.wait_for_timeout(1200)
            wrong_resp = next((x for x in hits if x.get('phase') == 'response' and 'LockMember' in x.get('url', '')), None)
            wrong_alert = visible_dialog_text(page)
            while page.locator('.layui-layer:visible .layui-layer-btn0').count():
                page.locator('.layui-layer:visible .layui-layer-btn0').first.evaluate('e=>e.click()')
                page.wait_for_timeout(300)
            step('wrong_safe_code_rejected',
                 status2=bool(wrong_resp) and (wrong_resp.get('json') or {}).get('Status') == 2,
                 message=(wrong_resp or {}).get('json', {}).get('Data'),
                 alert_shown='安全设置密码错误' in wrong_alert,
                 no_mutation=not sim._agent_account_find(4329962).get('IsLocked'))

            # 4) 非 gated 对照：绑定 IP 直接成功，全程无安全码弹窗。
            page.evaluate("""
              () => {
                window.__f7d = null;
                G.post({url:'/Member/AddMemberBindingIps',data:{BindingIps:'9.9.9.9'},success:(r)=>{window.__f7d=r;}});
              }
            """)
            wait_state(lambda: bool(page.evaluate('window.__f7d')), timeout=5)
            ctrl = page.evaluate('window.__f7d && JSON.stringify(window.__f7d)')
            ctrl = json.loads(ctrl) if ctrl else None
            ctrl_mutated = wait_state(lambda: sim._state().get('binding_ips') == ['9.9.9.9'], timeout=4)
            no_dialog = page.locator('.layui-layer:visible input[name=infos]').count() == 0
            step('ungated_control_binding_ip',
                 direct_success=(ctrl or {}).get('Status') == 1, mutated=ctrl_mutated, no_safe_dialog=no_dialog)

            nonce_seen = any(x.get('phase') == 'response' and 'GetSafeCodeNonce' in x.get('url', '') and (x.get('json') or {}).get('Data') == '' for x in hits)
            step('nonce_schema', empty_nonce_seen=nonce_seen)
            result['requests'] = hits
            ctx.close()

        def step_named(n):
            return next((x for x in result['steps'] if x['name'] == n), {})

        f1 = step_named('family_member_setting_eight_to_success')
        f2 = step_named('family_subcompany_seven_to_success')
        f3 = step_named('wrong_safe_code_rejected')
        f4 = step_named('ungated_control_binding_ip')
        checks = {
            'family_member_setting': all(bool(f1.get(k)) for k in ('first_status8', 'set_dialog_opened', 'verify_dialog_opened', 'retry_success', 'target_mutated', 'use_safe_password_flag')),
            'family_subcompany': all(bool(f2.get(k)) for k in ('first_status7', 'verify_dialog_opened', 'retry_success', 'target_mutated')),
            'wrong_code': all(bool(f3.get(k)) for k in ('status2', 'no_mutation', 'alert_shown')) and f3.get('message') == '安全设置密码错误',
            'ungated_control': all(bool(f4.get(k)) for k in ('direct_success', 'mutated', 'no_safe_dialog')),
            'nonce_schema': bool(step_named('nonce_schema').get('empty_nonce_seen')),
            'no_page_errors': not result['errors'],
        }
        result['checks'] = checks
        result['passed'] = all(checks.values())
    except Exception as e:
        result['exception'] = repr(e)
        step('exception', error=repr(e))
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(state0)
        os.replace(tmp, sim.STATE_FILE)

    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'checks': result.get('checks'), 'evidence': str(OUT)}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
