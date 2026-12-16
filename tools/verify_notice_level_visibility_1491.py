#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1491: 公告按 9 级 + 会员逐级可见、显示次序/有效，以及 H5/PC 公告读取口径。

隔离回环仿真（临时 state、临时端口、临时浏览器上下文），只读浏览 + 仅管理端公告维护这一处写操作。
不访问真实站、不碰共享 state，不写入凭据。
"""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

import local_sim_harness
import sim  # noqa: E402  harness 已写入隔离 state 环境变量

ROOT = local_sim_harness.ROOT
OUT = Path(os.environ.get('DX_OUT_DIR') or ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1491')
ENGINE = os.environ.get('DX_BROWSER') or 'chromium'
STATE = local_sim_harness.STATE_PATH

ADMIN_ACCOUNT = 'riz1491admin'
LV1_ACCOUNT, LV1_CUSTOM = 'zzk688', 'zzkk688888'
LV2_ACCOUNT, LV2_CUSTOM = 'dx78132730', 'zk53790077'
LV9_ACCOUNT = 'riz1491lv9'
MEMBER_ACCOUNT = 'huiyuan1111'

NOTICES = [
    {'NoticeId': 501, 'CreatedTime': '2026-12-10 09:00:00', 'NoticeContent': 'RIZ-1491 synthetic notice A (operator + lv1)',
     'IsUsed': True, 'ShowOrder': 0, 'IsOperatorEnabled': True, 'IsMemberEnabled': False,
     'lv': (1,)},
    {'NoticeId': 502, 'CreatedTime': '2026-12-11 09:00:00', 'NoticeContent': 'RIZ-1491 synthetic notice B (lv2 only)',
     'IsUsed': True, 'ShowOrder': 0, 'IsOperatorEnabled': False, 'IsMemberEnabled': False,
     'lv': (2,)},
    {'NoticeId': 503, 'CreatedTime': '2026-12-12 09:00:00', 'NoticeContent': 'RIZ-1491 synthetic notice C (lv9 only)',
     'IsUsed': True, 'ShowOrder': 0, 'IsOperatorEnabled': False, 'IsMemberEnabled': False,
     'lv': (9,)},
    {'NoticeId': 504, 'CreatedTime': '2026-12-13 09:00:00', 'NoticeContent': 'RIZ-1491 synthetic notice D (member)',
     'IsUsed': True, 'ShowOrder': 0, 'IsOperatorEnabled': False, 'IsMemberEnabled': True,
     'lv': ()},
    {'NoticeId': 505, 'CreatedTime': '2026-12-14 09:00:00', 'NoticeContent': 'RIZ-1491 synthetic notice E (disabled)',
     'IsUsed': False, 'ShowOrder': 0, 'IsOperatorEnabled': False, 'IsMemberEnabled': True,
     'lv': (1,)},
]
CONTENT = {row['NoticeId']: row['NoticeContent'] for row in NOTICES}


def notice_row(spec):
    row = {k: v for k, v in spec.items() if k != 'lv'}
    for i in range(1, 10):
        row['IsLv%dEnabled' % i] = i in spec['lv']
    return row


def seed_state():
    st = json.loads(STATE.read_text(encoding='utf-8'))
    st['agent_notices'] = [notice_row(spec) for spec in NOTICES]
    st['agent_notice_write_enabled'] = False
    operators = [x for x in (st.get('operators') or []) if x.get('Account') != ADMIN_ACCOUNT]
    operators.append({'MemberId': 4327791, 'Account': ADMIN_ACCOUNT,
                      'PasswordHash': sim._hash_local_password('x'),
                      'GroupId': 68665, 'IsDisabled': False, 'IsLocked': False})
    st['operators'] = operators
    accounts = [x for x in (st.get('agent_accounts') or []) if x.get('Account') != LV9_ACCOUNT]
    accounts.append({'MemberId': 9101491, 'ParentId': 4327465, 'ParentLevel': 2, 'MemberLevel': 10,
                     'Account': LV9_ACCOUNT, 'CustomAccount': LV9_ACCOUNT, 'IsCustomAccount': True,
                     'IsDisabled': False, 'IsLocked': False, 'ReturnWaterDone': True,
                     'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
                     'Amount': 0, 'Balance': 0, 'TotalHoldRate': 0})
    st['agent_accounts'] = accounts
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
    return st


def norm_path(url):
    path = urlsplit(url).path.rstrip('/')
    path = re.sub(r'^(?:/\(S\([^)]*\)\))+', '', path) or '/'
    return path


def entry_to_login(page, base, account, password='x'):
    page.goto(base + '/', wait_until='domcontentloaded')
    page.wait_for_timeout(500)
    if page.locator('input[name=SafeCode]').count():
        page.fill('input[name=SafeCode]', 'x')
    if page.locator('form[action="/App/TestSpeed"]').count():
        page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
        page.click('input[type=submit]')
        page.wait_for_timeout(600)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('a.url').count():
        page.locator('a.url').first.click()
        page.wait_for_timeout(700)
    page.fill('input[name=account]', account)
    page.fill('input[name=password]', password)
    page.click('#btn_submit')
    page.wait_for_timeout(2600)


def close_layers(page):
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            return
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(250)


def login_admin(page, base):
    info = entry_to_login(page, base, ADMIN_ACCOUNT)
    pub_file = ROOT / 'shared/local_rsa_public.hex'
    if '/App/Index' not in page.url and pub_file.exists():
        # 静态 app.js 打包的是真实站 RSA 公钥；只在浏览器内存替换为隔离夹具公钥。
        pub = pub_file.read_text().strip()
        page.evaluate('''pub => {
            window.callSecret = function (plain) {
                setMaxDigits(1290);
                var key = new RSAKeyPair("010001", "", pub);
                return encryptedString(key, plain);
            };
        }''', pub)
        entry_to_login(page, base, ADMIN_ACCOUNT)
    expect(page).to_have_url(re.compile(r'/App/Index'))
    close_layers(page)
    return info


def login_agent(page, base, account):
    entry_to_login(page, base, account)
    expect(page).to_have_url(re.compile(r'/App/Index'))
    close_layers(page)
    page.wait_for_timeout(1200)


def admin_notice_rows(page):
    return page.locator('#notice #tbody tr').evaluate_all('''trs => trs.map(tr => {
        const cells = Array.from(tr.children).map(td => td.innerText.trim());
        const icons = Array.from(tr.children).map(td => {
            const i = td.querySelector('i');
            return i ? (i.className.indexOf('ico-ok') >= 0 ? 'ok' : 'fail') : '';
        });
        return {id: cells[0], content: cells[2], operator: icons[3],
                levels: icons.slice(4, 13), member: icons[13], order: cells[14], used: icons[15]};
    })''')


def open_admin_notice(page):
    page.evaluate("G.util.setHash('#!notice.notice')")
    page.wait_for_timeout(1500)
    expect(page.locator('#notice #tbody tr').first).to_be_visible()


def edit_notice(page, notice_id, check=(), uncheck=(), order=None):
    row = page.locator('#notice #tbody tr').filter(
        has=page.locator('a.fn-edit[data-noticeid="%d"]' % notice_id))
    with page.expect_response(lambda r: norm_path(r.url) == '/Notice/GetNoticeData'
                              and r.request.method == 'GET') as detail_pending:
        row.locator('a.fn-edit').click()
    detail = detail_pending.value.json()
    dialog = page.locator('.layui-layer:visible').filter(has=page.locator('textarea[name=NoticeContent]')).last
    expect(dialog).to_be_visible()
    before = {
        'lv1': dialog.locator('input[name=IsLv1Enabled]').is_checked(),
        'lv2': dialog.locator('input[name=IsLv2Enabled]').is_checked(),
        'lv9': dialog.locator('input[name=IsLv9Enabled]').is_checked(),
        'member': dialog.locator('input[name=IsMemberEnabled]').is_checked(),
        'operator': dialog.locator('input[name=IsOperatorEnabled]').is_checked(),
        'order': dialog.locator('input[name=ShowOrder]').input_value(),
    }
    for name in uncheck:
        dialog.locator('input[name=%s]' % name).uncheck()
    for name in check:
        dialog.locator('input[name=%s]' % name).check()
    if order is not None:
        dialog.locator('input[name=ShowOrder]').fill(str(order))
    with page.expect_response(lambda r: norm_path(r.url) == '/Notice/UpdateNoticeData'
                              and r.request.method == 'POST') as save_pending:
        dialog.locator('input[type=submit]').click()
    saved = save_pending.value.json()
    page.wait_for_timeout(600)
    close_layers(page)
    return {'detail_status': detail.get('Status'), 'dialog_before': before, 'save': saved}


def agent_lastnews(page):
    page.evaluate("G.util.setHash('#!lastnews?DataLimit=30')")
    page.wait_for_timeout(1500)
    rows = page.locator('#lastnews .content').all_inner_texts()
    return [re.sub(r'\s+', ' ', x).strip() for x in rows]


def member_agreement_notices(page, base):
    entry_to_login(page, base, MEMBER_ACCOUNT)
    expect(page.locator('.fn-agree')).to_be_visible()
    layer = page.locator('.layui-layer:visible').filter(has_text='公告').last
    expect(layer).to_be_visible()
    rows = layer.locator('tbody tr').evaluate_all('''trs => trs.map(tr =>
        Array.from(tr.children).map(td => td.innerText.replace(/\\s+/g, ' ').trim()))''')
    return layer, rows


def main():
    for key in ('DAXIN_ADMIN_LOCAL', 'DAXIN_AGENT_LOCAL', 'DAXIN_MEMBER_LOCAL',
                'DAXIN_USE_SHARED_STATE'):
        if os.environ.get(key):
            raise RuntimeError('Run without endpoint or state overrides: ' + key)
    if not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable isolated state')
    OUT.mkdir(parents=True, exist_ok=True)
    seed_state()
    admin_base = local_sim_harness.base_url('admin')
    agent_base = local_sim_harness.base_url('agent')
    member_base = local_sim_harness.base_url('member')
    result = {'ticket': 'RIZ-1491', 'engine': ENGINE,
              'scope': 'disposable loopback sims (admin/agent/member) + %s' % ENGINE,
              'steps': [], 'notice_requests': {}, 'page_errors': 0}

    def step(name, ok, detail=None):
        result['steps'].append({'name': name, 'passed': bool(ok), 'detail': detail})

    # WebKit 不接受 Chromium 的 --host-resolver-rules；它本身也只在回环命名空间里跑。
    launch_args = (['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
                   if ENGINE == 'chromium' else [])
    with sync_playwright() as pw, getattr(pw, ENGINE).launch(args=launch_args) as browser:
        def new_page(viewport):
            context = browser.new_context(viewport=viewport, service_workers='block')
            page = context.new_page()
            page.set_default_timeout(10000)

            def on_page_error(exc):
                result['page_errors'] += 1
                result.setdefault('page_error_details', []).append(
                    {'url': page.url, 'error': str(exc)[:300]})

            page.on('pageerror', on_page_error)
            hits = []
            page.on('request', lambda r: hits.append({'path': norm_path(r.url), 'method': r.method,
                                                      'query': parse_qs(urlsplit(r.url).query)})
                    if '/Notice/' in r.url else None)
            return context, page, hits

        # ---------- 管理端：逐级勾选可见 ----------
        admin_ctx, admin, admin_hits = new_page({'width': 1680, 'height': 950})
        try:
            login_admin(admin, admin_base)
            open_admin_notice(admin)
            rows = admin_notice_rows(admin)
            by_id = {row['id']: row for row in rows}
            step('admin_notice_list_rows', len(rows) == len(NOTICES), {'rows': len(rows)})
            expect_ok = {
                '501': {'operator': 'ok', 'levels': ['ok'] + ['fail'] * 8, 'member': 'fail', 'used': 'ok'},
                '502': {'operator': 'fail', 'levels': ['fail', 'ok'] + ['fail'] * 7, 'member': 'fail', 'used': 'ok'},
                '503': {'operator': 'fail', 'levels': ['fail'] * 8 + ['ok'], 'member': 'fail', 'used': 'ok'},
                '504': {'operator': 'fail', 'levels': ['fail'] * 9, 'member': 'ok', 'used': 'ok'},
                '505': {'operator': 'fail', 'levels': ['ok'] + ['fail'] * 8, 'member': 'ok', 'used': 'fail'},
            }
            mismatches = {nid: {k: (by_id.get(nid) or {}).get(k) for k in want}
                          for nid, want in expect_ok.items()
                          if any((by_id.get(nid) or {}).get(k) != v for k, v in want.items())}
            step('admin_list_renders_each_level_flag', not mismatches, {'mismatches': mismatches})
            admin.screenshot(path=str(OUT / 'admin-notice-list.png'))

            def agent_check(name, account, expected_ids):
                ctx, page, hits = new_page({'width': 1600, 'height': 950})
                try:
                    login_agent(page, agent_base, account)
                    level = page.evaluate('window.Global && window.Global.Level')
                    rows_now = agent_lastnews(page)
                    expected = [CONTENT[nid] for nid in expected_ids]
                    step(name, rows_now == expected, {'level': level, 'rows': rows_now, 'expected': expected})
                    result['notice_requests'][name] = [h for h in hits if h['path'] == '/Notice/GetLatestNotices']
                    page.screenshot(path=str(OUT / (name + '.png')))
                except Exception as exc:  # noqa: BLE001
                    step(name, False, {'error': '%s: %s' % (type(exc).__name__, exc)})
                finally:
                    ctx.close()

            # ---------- 代理端：维护前，各层级各看自己勾选的那条 ----------
            agent_check('agent_lv1_lastnews_before_edit', LV1_CUSTOM, [501])
            agent_check('agent_lv2_lastnews_before_edit', LV2_CUSTOM, [502])
            agent_check('agent_lv9_lastnews_before_edit', LV9_ACCOUNT, [503])

            edited = edit_notice(admin, 502, check=('IsLv1Enabled',), uncheck=('IsLv2Enabled',), order=9)
            step('admin_edit_dialog_readback_lv2', edited['dialog_before']['lv2'] is True
                 and edited['dialog_before']['lv1'] is False and edited['dialog_before']['member'] is False,
                 edited['dialog_before'])
            step('admin_save_level_and_order', edited['save'] == {'Status': 1, 'Data': '保存成功'},
                 {'save': edited['save'], 'detail_status': edited['detail_status']})
            admin.reload(wait_until='domcontentloaded')
            open_admin_notice(admin)
            rows_after = admin_notice_rows(admin)
            step('admin_list_reordered_after_save', rows_after[0]['id'] == '502'
                 and rows_after[0]['order'] == '9' and rows_after[0]['levels'][0] == 'ok'
                 and rows_after[0]['levels'][1] == 'fail',
                 {'first_row': rows_after[0]})
            admin.screenshot(path=str(OUT / 'admin-notice-after-save.png'))
            result['notice_requests']['admin'] = [h for h in admin_hits if h['path'] in
                                                  ('/Notice/GetNoticeList', '/Notice/GetNoticeData',
                                                   '/Notice/UpdateNoticeData')]

            # ---------- 代理端：维护后，一级代理得到该条且按显示次序置顶，二级代理失去 ----------
            agent_check('agent_lv1_lastnews_after_edit', LV1_CUSTOM, [502, 501])
            agent_check('agent_lv2_lastnews_after_edit', LV2_CUSTOM, [])
        except Exception as exc:  # noqa: BLE001
            step('admin_flow', False, {'error': '%s: %s' % (type(exc).__name__, exc)})
        finally:
            admin_ctx.close()

        # ---------- 会员 PC：公告弹层与接口 ----------
        ctx, page, hits = new_page({'width': 1680, 'height': 900})
        try:
            layer, rows = member_agreement_notices(page, member_base)
            contents = [r[1] for r in rows if len(r) > 1]
            step('member_pc_agreement_popup_member_only', contents == [CONTENT[504]],
                 {'rows': rows})
            layer.screenshot(path=str(OUT / 'member-pc-agreement-notice.png'))
            page.goto(page.url.replace('/Member/GetAgreement', '/App/Index'), wait_until='domcontentloaded')
            page.wait_for_timeout(2500)
            api = page.request.get(member_base + '/Notice/GetLatestNotices?DataLimit=4')
            payload = api.json()
            details = (payload.get('Data') or {}).get('Details') or []
            step('member_pc_api_member_scope', payload.get('Status') == 1
                 and [x['NoticeContent'] for x in details] == [CONTENT[504]],
                 {'details': details})
            result['notice_requests']['member_pc'] = [h for h in hits if h['path'].startswith('/Notice/')]
        except Exception as exc:  # noqa: BLE001
            step('member_pc_flow', False, {'error': '%s: %s' % (type(exc).__name__, exc)})
        finally:
            ctx.close()

        # ---------- 会员 H5：同一隔离会员，H5 登录后公告弹层 ----------
        ctx, page, hits = new_page({'width': 390, 'height': 844})
        try:
            page.goto(member_base + '/H5/Member/Login', wait_until='domcontentloaded')
            page.wait_for_timeout(800)
            page.fill('input[name=account]', MEMBER_ACCOUNT)
            page.fill('input[name=password]', 'x')
            page.click('#btn_submit')
            page.wait_for_timeout(2500)
            if '/H5/Member/GetAgreement' not in page.url:
                raise RuntimeError('H5 login did not reach agreement: ' + page.url)
            popup = page.locator('.notice')
            expect(popup).to_be_visible()
            items = popup.locator('.notice-bd .item').evaluate_all('''nodes => nodes.map(node => ({
                time: node.querySelector('.hdd').innerText.trim(),
                content: node.querySelector('.bdd').innerText.trim(),
            }))''')
            step('h5_agreement_popup_member_only', [x['content'] for x in items] == [CONTENT[504]],
                 {'items': items})
            page.screenshot(path=str(OUT / 'member-h5-agreement-notice.png'))
            result['notice_requests']['member_h5'] = [h for h in hits if h['path'].startswith('/Notice/')]
        except Exception as exc:  # noqa: BLE001
            step('h5_flow', False, {'error': '%s: %s' % (type(exc).__name__, exc)})
        finally:
            ctx.close()

    result['passed'] = (all(x['passed'] for x in result['steps']) and result['page_errors'] == 0)
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'],
                      'steps': [(x['name'], x['passed']) for x in result['steps']],
                      'page_errors': result['page_errors']}, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
