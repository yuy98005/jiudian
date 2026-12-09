#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C7 代理个人中心/修改密码/安全码浏览器验收。

覆盖：
- 四个游戏类型代表站（2001/2102/2202/2300）个人资讯真实 schema 渲染；
- shell 修改密码：错误旧密码失败不变异、正确旧密码成功且只落 hash；
- securityInfo：绑定 IP 新增/删除真实 DOM 交互；
- SetUserSafePassword：Status=8 → 设置安全码 → Status=7 验证 → 原写操作重试成功。

只访问 127.0.0.1:18083；运行前后恢复 shared/state.json。证据写入
capture-evidence/local-verification/agent-c7-personal-security/。
"""
import json
import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402

BASE = local_sim_harness.base_url('agent')
OUT = ROOT / 'capture-evidence' / 'local-verification' / 'agent-c7-personal-security'
OUT.mkdir(parents=True, exist_ok=True)

INFO_CASES = {
    2001: {'marker': '冠亚,3～10单码', 'min_rows': 12, 'type': 1},
    2102: {'marker': '1～5单码', 'min_rows': 9, 'type': 2},
    2202: {'marker': '1~8单码', 'min_rows': 19, 'type': 3},
    2300: {'marker': '4点', 'min_rows': 28, 'type': 4},
}


def login(page):
    """走本地未知账号演示登录链路进入 shell；该链路是本项目既有本地验收入口。"""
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
            page.fill('input[name=account]', 'zzkk688888')
            page.fill('input[name=password]', 'x')
            page.click('#btn_submit')
            page.wait_for_timeout(2400)
    except Exception:
        pass
    # 登录后公告/条款弹层不属于 C7，关闭以免遮挡后续点击。
    for _ in range(3):
        if not page.locator('.layui-layer:visible').count():
            break
        try:
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.evaluate('e=>e.click()')
        except Exception:
            break
        page.wait_for_timeout(300)


def api_recorder(page):
    hits = []
    interesting = ('ChangePassword', 'AddMemberBindingIps', 'DeleteMemberBindingIp', 'LockMember', 'SetSafeCode', 'GetSafeCodeNonce')

    def on_request(req):
        if any(x in req.url for x in interesting):
            post = req.post_data or ''
            hits.append({'phase': 'request', 'url': req.url, 'post_len': len(post), 'post_keys': sorted(x.split('=')[0] for x in post.split('&') if x)})

    def on_response(resp):
        if any(x in resp.url for x in interesting):
            try:
                body = resp.json()
            except Exception:
                body = None
            hits.append({'phase': 'response', 'url': resp.url, 'status': resp.status, 'json': body})
    page.on('request', on_request)
    page.on('response', on_response)
    return hits


def visible_dialog_text(page, frame=None):
    for target in (frame, page):
        if target is None:
            continue
        try:
            loc = target.locator('.layui-layer:visible').last
            if loc.count():
                return loc.inner_text()
        except Exception:
            pass
    return ''


def wait_state(pred, timeout=5.0, interval=0.15):
    """等待共享 state.json 中最终一致的业务状态，避免只靠固定 sleep 造成浏览器/服务端竞态。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if pred():
                return True
        except Exception:
            pass
        time.sleep(interval)
    return bool(pred())


def main():
    state0 = open(sim.STATE_FILE, 'rb').read()
    result = {'passed': False, 'steps': [], 'requests': [], 'errors': [], 'evidence_dir': str(OUT)}

    def step(name, **kw):
        row = {'name': name, **kw}
        result['steps'].append(row)
        print('STEP', json.dumps(row, ensure_ascii=False), flush=True)

    browser = None
    try:
        # C7 初始条件：主号使用本地演示旧密码 pw123456；绑定 IP 清空；锁定对象复位。
        main_row = sim._agent_account_find(4327465)
        main_row.pop('PasswordHash', None)
        main_row['IsSafeCode'] = True
        main_row.pop('SafeCodeHash', None)
        main_row['SafeCodeSkipped'] = False
        sim._agent_account_replace(main_row)
        st = sim._state(); st['binding_ips'] = []; sim._save_json(sim.STATE_FILE, st)
        sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1500, 'height': 950})
            page = ctx.new_page()
            page.on('pageerror', lambda e: result['errors'].append(str(e)))
            hits = api_recorder(page)
            login(page)
            step('login_shell', url=page.url, shell_reached='/App/Index' in page.url)

            # 1) 个人资讯：四个游戏类型代表都必须是真实成功 schema 渲染，不再是 demo001/null 空壳。
            info_results = []
            for gid, expect in INFO_CASES.items():
                page.goto(BASE + '/g/App/Index?GameId=%d#!info' % gid, wait_until='domcontentloaded')
                page.wait_for_timeout(1800)
                text = page.locator('body').inner_text()
                row_count = page.locator('#tbody tr').count() or page.locator('table.t-1 tbody tr').count()
                ok = all([
                    'zzkk68888' in text,
                    '信用额度' in text and '500' in text,
                    'A,B,C,D,E,F,G,H,I' in text,
                    expect['marker'] in text,
                    row_count >= expect['min_rows'],
                    'demo001' not in text,
                ])
                info_results.append({'game_id': gid, 'ok': ok, 'row_count': row_count, 'marker': expect['marker'], 'text_len': len(text)})
                if gid == 2001:
                    page.screenshot(path=str(OUT / 'info-2001.png'), full_page=True)
                    (OUT / 'info-2001.txt').write_text(text, encoding='utf-8')
            step('personal_info_rendered', cases=info_results, passed=all(x['ok'] for x in info_results))

            # 2) shell 修改密码：入口 href 存在；错误旧密码失败；正确旧密码成功且状态只保存 hash。
            page.goto(BASE + '/(S(mock))/App/Index#!password', wait_until='domcontentloaded')
            page.wait_for_timeout(1800)
            entry_href = page.locator('a', has_text='修改密码').first.get_attribute('href') if page.locator('a', has_text='修改密码').count() else ''
            form_ready = page.locator('#old_password').count() == 1
            page.screenshot(path=str(OUT / 'password-form.png'), full_page=True)
            page.locator('#old_password').fill('wrong-old')
            page.locator('#new_pwd').fill('c7pw456')
            page.locator('#confirm_password').fill('c7pw456')
            page.locator('#btn_submit').evaluate('e=>e.click()')
            page.wait_for_timeout(1300)
            wrong_text = visible_dialog_text(page)
            wrong_state = sim._agent_account_find(4327465).get('PasswordHash')
            if page.locator('.layui-layer:visible .layui-layer-btn0').count():
                page.locator('.layui-layer:visible .layui-layer-btn0').first.evaluate('e=>e.click()')
                page.wait_for_timeout(300)
            page.locator('#old_password').fill('pw123456')
            page.locator('#new_pwd').fill('c7pw456')
            page.locator('#confirm_password').fill('c7pw456')
            page.locator('#btn_submit').evaluate('e=>e.click()')
            page.wait_for_timeout(1400)
            ok_text = visible_dialog_text(page)
            row = sim._agent_account_find(4327465)
            password_checks = {
                'entry_href': entry_href == '#!password',
                'form_ready': form_ready,
                'wrong_rejected': '旧密码错误' in wrong_text,
                'wrong_no_mutation': wrong_state is None,
                'success_alert': '密码修改成功' in ok_text,
                'hash_rotated': row.get('PasswordHash') == sim._hash_local_password('c7pw456'),
                'no_plaintext': 'c7pw456' not in json.dumps(row, ensure_ascii=False),
            }
            step('change_password_flow', **password_checks, wrong_text=wrong_text, ok_text=ok_text)

            # 3) securityInfo：在 shell 的真实 iframe 里打开，新增再删除绑定 IP。
            page.goto(BASE + '/(S(mock))/App/Index', wait_until='domcontentloaded')
            page.wait_for_timeout(2400)
            fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
            if not fr:
                raise RuntimeError('ifr_main missing')
            fr.evaluate("G.util.setHash('#!securityInfo')")
            page.wait_for_timeout(1500)
            security_ready = fr.locator('.fn-ip-bind-unbind').count() == 1 and fr.locator('.fn-otp-bind').count() == 1
            fr.locator('.fn-ip-bind-unbind').evaluate('e=>e.click()')
            page.wait_for_timeout(1100)
            fr.locator('input[name=ip0]').first.fill('10.9.8.7')
            fr.locator('#ip_bind_unbind input[type=submit]').evaluate('e=>e.click()')
            # 新增写库是服务端异步落盘，必须等待最终一致，不能固定 sleep 后裸读。
            added = wait_state(lambda: sim._state().get('binding_ips') == ['10.9.8.7'], timeout=6)
            # 关掉"保存成功" alert；其确认回调会触发 location_reload，需等 iframe 重载稳定后再操作。
            if page.locator('.layui-layer:visible .layui-layer-btn0').count():
                page.locator('.layui-layer:visible .layui-layer-btn0').first.evaluate('e=>e.click()')
                page.wait_for_timeout(2500)
            fr = next((f for f in page.frames if f.name == 'ifr_main'), fr)
            # 重新打开弹窗并点击第一条“删除”，验证 DeleteMemberBindingIp 业务闭环。
            fr.locator('.fn-ip-bind-unbind').evaluate('e=>e.click()')
            page.wait_for_timeout(1100)
            if fr.locator('.fn-delete-bind-ip').count():
                fr.locator('.fn-delete-bind-ip').first.evaluate('e=>e.click()')
            deleted = wait_state(lambda: sim._state().get('binding_ips') == [], timeout=6)
            security_text = fr.locator('body').inner_text()
            security_checks = {
                'security_ready': security_ready,
                'otp_button_present': '谷歌验证' in security_text,
                'ip_added': added,
                'ip_deleted': deleted,
            }
            page.screenshot(path=str(OUT / 'security-info.png'), full_page=True)
            step('security_info_binding_ip', **security_checks)

            # 4) 安全码两段式：先让主号处于未设置状态，用 LockMember 作为已支持 fn 回调的真实写入口。
            main_row = sim._agent_account_find(4327465)
            main_row.pop('SafeCodeHash', None)
            main_row['IsSafeCode'] = False
            main_row['SafeCodeSkipped'] = False
            sim._agent_account_replace(main_row)
            sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)
            while page.locator('.layui-layer:visible .layui-layer-btn0').count():
                page.locator('.layui-layer:visible .layui-layer-btn0').first.evaluate('e=>e.click()')
                page.wait_for_timeout(400)
            page.evaluate("""
              () => {
                window.__safeDone = null; window.__firstWrite = null;
                const retry = (infoS) => G.post({
                  url:'/Member/LockMember',
                  data:{MemberId:'4329962',GameId:'2001',InfoS:infoS},
                  fn:retry,
                  success:(r)=>{window.__safeDone=r;}
                });
                G.post({
                  url:'/Member/LockMember',
                  data:{MemberId:'4329962',GameId:'2001'},
                  fn:retry,
                  success:(r)=>{window.__firstWrite=r;}
                });
              }
            """)
            page.wait_for_timeout(1300)
            set_dialog = visible_dialog_text(page, fr)
            set_opened = '设定安全设置密码' in set_dialog and page.locator('#set_usesafepassword input[name=infos]').count() == 1
            if set_opened:
                page.locator('#set_usesafepassword input[name=infos]').fill('c7safe456')
                page.locator('#set_usesafepassword input[type=submit]').evaluate('e=>e.click()')
                page.wait_for_timeout(1300)
            verify_dialog = visible_dialog_text(page, fr)
            verify_opened = '安全设置密码' in verify_dialog and page.locator('.layui-layer:visible input[name=infos]').count() >= 1
            if verify_opened:
                page.locator('.layui-layer:visible input[name=infos]').last.fill('c7safe456')
                page.locator('.layui-layer:visible input[type=submit]').last.evaluate('e=>e.click()')
                page.wait_for_timeout(500)
            wait_state(lambda: bool(page.evaluate('window.__safeDone')), timeout=5)
            done_raw = page.evaluate('window.__safeDone && JSON.stringify(window.__safeDone)')
            done = json.loads(done_raw) if done_raw else None
            safe_row = sim._agent_account_find(4327465)
            nonce_seen = any(x.get('phase') == 'response' and 'GetSafeCodeNonce' in x.get('url', '') and (x.get('json') or {}).get('Data') == '' for x in hits)
            safe_checks = {
                'nonce_empty_schema_seen': nonce_seen,
                'set_dialog_opened': set_opened,
                'verify_dialog_opened': verify_opened,
                'retry_success': done == {'Status': 1, 'Data': None},
                'target_mutated': wait_state(lambda: bool(sim._agent_account_find(4329962).get('IsLocked')), timeout=4),
                'safe_marked': bool(safe_row.get('IsSafeCode')),
                'safe_hash_only': wait_state(lambda: bool(sim._agent_account_find(4327465).get('SafeCodeHash')), timeout=4) and 'c7safe456' not in json.dumps(safe_row, ensure_ascii=False),
            }
            page.screenshot(path=str(OUT / 'safe-code-flow.png'), full_page=True)
            step('safe_code_two_stage_flow', **safe_checks, set_dialog=set_dialog, verify_dialog=verify_dialog)

            result['requests'] = hits
            ctx.close()

        groups = {}
        for strow in result['steps']:
            if 'passed' in strow:
                groups[strow['name']] = bool(strow['passed'])
        groups['change_password_flow'] = all(v for k, v in result['steps'][2].items() if k in password_checks) if len(result['steps']) > 2 else False
        # 显式按各业务检查集合汇总，避免步骤顺序依赖。
        def step_named(n):
            return next((x for x in result['steps'] if x['name'] == n), {})
        checks = {
            'personal_info': all(x['ok'] for x in step_named('personal_info_rendered').get('cases', [])),
            'password': all(bool(step_named('change_password_flow').get(k)) for k in ('entry_href', 'form_ready', 'wrong_rejected', 'wrong_no_mutation', 'success_alert', 'hash_rotated', 'no_plaintext')),
            'security_info': all(bool(step_named('security_info_binding_ip').get(k)) for k in ('security_ready', 'otp_button_present', 'ip_added', 'ip_deleted')),
            'safe_code': all(bool(step_named('safe_code_two_stage_flow').get(k)) for k in ('nonce_empty_schema_seen', 'set_dialog_opened', 'verify_dialog_opened', 'retry_success', 'target_mutated', 'safe_marked', 'safe_hash_only')),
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
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
