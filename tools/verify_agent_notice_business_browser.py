#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理公告 notice.notice 本地浏览器业务闭环。

覆盖：公告列表渲染、显式授权仿真 persona 下的新增发布、会员端协议弹窗/顶部滚动/
更多公告可见性联动、修改取消会员可见、删除恢复。默认 zzk688 无 NotifyUpdate 的
权限边界仍由 verify_agent_notice_browser.py 单独证明；本验证明确开启本地授权开关，
不冒充真实站写权限。
"""
import json
import os
import time
import urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
import sim
ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/local-verification/agent-notice-business-browser.json'
AGENT = local_sim_harness.base_url('agent')
MEMBER = local_sim_harness.base_url('member')
STATE = local_sim_harness.STATE_PATH


def req(base, path, data=None):
    parsed = urllib.parse.urlsplit(path)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    body = urllib.parse.parse_qs(urllib.parse.urlencode(data), keep_blank_values=True) if data else {}
    end = 'member' if base == MEMBER else 'agent'
    return sim.handle(parsed.path, query, body, end=end)


def close_layers(page, rounds=4):
    for _ in range(rounds):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)


def login_agent(page):
    page.goto(AGENT + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(200)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2500)
    close_layers(page)


def login_member(page, notice_text=None):
    page.goto(MEMBER + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(200)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2400)
    agreement_notice_seen = False
    if page.locator('.layui-layer:visible').count():
        txt = page.locator('.layui-layer:visible').first.inner_text()
        agreement_notice_seen = bool(notice_text and notice_text in txt)
    close_layers(page)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2600)
    close_layers(page)
    return agreement_notice_seen


def layer_scope(page):
    return page.locator('.layui-layer:visible').last


def main():
    state0 = STATE.read_bytes() if STATE.exists() else None
    res = {'steps': [], 'mode': 'explicit_local_authorized_notice_persona', 'restored_state_after_evidence': True}
    content = 'C5公告联动验证-%s' % int(time.time())
    updated = content + '-已修改'
    notice_id = 0
    try:
        st = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
        # 本验证依赖真实静态基线的精确行序；先排除历史验证残留，结束后仍按 state0 原子恢复。
        st.pop('agent_notices', None)
        st['agent_notice_write_enabled'] = True
        # 只在隔离夹具中模拟“已跳过安全码设置”；安全码提示/校验由专用用例覆盖。
        for row in st.get('agent_accounts') or []:
            if int(row.get('MemberId') or 0) == 4327465:
                row['IsSafeCode'] = False
                row['SafeCodeHash'] = ''
                row['SafeCodeSkipped'] = True
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1600, 'height': 950}).new_page()
            errors = []
            notice_responses = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            def capture_notice_response(response):
                if '/Notice/' not in response.url:
                    return
                item = {'url': response.url, 'status': response.status}
                try:
                    item['body'] = response.text()[:500]
                except Exception as exc:
                    item['body_error'] = str(exc).splitlines()[0]
                notice_responses.append(item)
            page.on('response', capture_notice_response)
            res['errors'] = errors

            def step(name, ok, extra=None):
                res['steps'].append({'name': name, 'passed': bool(ok), 'detail': extra})

            login_agent(page)
            page.evaluate("G.util.setHash('#!notice.notice')")
            page.wait_for_timeout(1800)
            text0 = page.locator('#notice').inner_text() if page.locator('#notice').count() else ''
            shot_dir = ROOT / 'capture-evidence/local-verification/agent/shell'
            shot_dir.mkdir(parents=True, exist_ok=True)
            shot_path = shot_dir / 'notice.notice.png'
            page.screenshot(path=str(shot_path), full_page=True)
            res['visual_evidence'] = str(shot_path.relative_to(ROOT))
            step('open_notice_list_baseline', '公告详情' in text0 and '546' in text0 and '显示次序' in text0,
                 {'excerpt': text0[:500], 'hash': page.evaluate('location.hash'), 'screenshot': res['visual_evidence']})
            agent_base = req(AGENT, '/Notice/GetLatestNotices?DataLimit=30')['Data']['Details']
            member_base = req(MEMBER, '/Notice/GetLatestNotices?DataLimit=30')['Data']['Details']
            agent_base_times = [x.get('CreatedTime') for x in agent_base]
            member_base_times = [x.get('CreatedTime') for x in member_base]
            step('latest_baseline_matches_real_audience_split',
                 agent_base_times == ['2024-10-22 14:47:52', '2022-11-25 02:59:49', '2022-11-25 00:55:35', '2022-07-05 17:07:30', '2022-01-28 15:09:27']
                 and member_base_times == ['2022-11-25 02:59:49', '2022-11-25 00:55:35', '2022-07-05 17:07:30', '2022-01-28 15:09:27'],
                 {'agent_times': agent_base_times, 'member_times': member_base_times})
            upd0 = req(AGENT, '/Notice/GetUpdateData')['Data']
            step('update_endpoint_baseline_schema',
                 upd0.get('Details') == [] and bool(upd0.get('DataTime')) and upd0.get('IsPaused') is False and upd0.get('PageSize') == 30,
                 {'keys': sorted(upd0.keys()), 'DataTime': upd0.get('DataTime')})
            priv = page.evaluate('window.Global && window.Global.Privileges ? window.Global.Privileges : {}')
            step('authorized_persona_notifyupdate_rendered', priv.get('NotifyUpdate') is True and page.locator('#notice .fn-add').count() == 1,
                 {'NotifyUpdate': priv.get('NotifyUpdate'), 'add_count': page.locator('#notice .fn-add').count()})

            # 新增发布：走真实前端表单、序列化与 /Notice/CreateNoticeData 写端点。
            page.locator('#notice .fn-add').first.click(force=True)
            page.wait_for_timeout(700)
            scope = layer_scope(page)
            form_count = scope.locator('textarea[name=NoticeContent]').count()
            step('open_add_dialog_form', form_count == 1, {'textarea_count': form_count})
            scope.locator('textarea[name=NoticeContent]').fill(content)
            scope.locator('input[name=ShowOrder]').fill('9')
            for name in ('IsUsed', 'IsLv1Enabled', 'IsMemberEnabled'):
                box = scope.locator('input[name=%s]' % name)
                if not box.is_checked():
                    box.check(force=True)
            scope.locator('input[type=submit]').click(force=True)
            page.wait_for_timeout(1100)
            layer_text = [x.strip() for x in page.locator('.layui-layer:visible').all_inner_texts()]
            if page.locator('.layui-layer-btn0').count():
                page.locator('.layui-layer-btn0').last.click(force=True)
                page.wait_for_timeout(900)
            list_text = page.locator('#notice').inner_text()
            step('create_submit_row_visible', content in list_text, {
                'excerpt': list_text[:700], 'layers_before_dismiss': layer_text,
                'notice_responses': notice_responses[-5:],
            })
            lst = req(AGENT, '/Notice/GetNoticeList')
            row = next((x for x in lst['Data']['Details'] if x.get('NoticeContent') == content), None)
            notice_id = int((row or {}).get('NoticeId') or 0)
            step('create_api_row_and_order', bool(row) and row.get('ShowOrder') == 9 and lst['Data']['Details'][0].get('NoticeId') == notice_id,
                 {'notice_id': notice_id, 'row': row, 'first_id': (lst['Data']['Details'][0] or {}).get('NoticeId')})

            member_latest = req(MEMBER, '/Notice/GetLatestNotices?DataLimit=10')['Data']['Details']
            agent_latest = req(AGENT, '/Notice/GetLatestNotices?DataLimit=10')['Data']['Details']
            step('latest_api_member_and_agent_visible',
                 content in [x.get('NoticeContent') for x in member_latest] and content in [x.get('NoticeContent') for x in agent_latest],
                 {'member_top': member_latest[:2], 'agent_top': agent_latest[:2]})

            # 会员端真实浏览器可见性：协议页动态公告、shell 顶部滚动、更多公告弹窗。
            mpage = browser.new_context(viewport={'width': 1400, 'height': 900}).new_page()
            agreement_seen = login_member(mpage, content)
            step('member_agreement_popup_contains_new_notice', agreement_seen, {'content': content})
            mpage.wait_for_timeout(1000)
            mq = mpage.locator('#mq').inner_text() if mpage.locator('#mq').count() else ''
            step('member_shell_marquee_visible', content in mq, {'mq': mq[:300]})
            mpage.locator('#fn_more_notice').click(force=True)
            mpage.wait_for_timeout(800)
            more_txt = mpage.locator('.layui-layer:visible').last.inner_text() if mpage.locator('.layui-layer:visible').count() else ''
            step('member_more_notice_dialog_visible', content in more_txt, {'excerpt': more_txt[:500]})
            close_layers(mpage)

            # 修改：取消会员可见，同时保留一级代理可见，验证受众联动不是简单全量广播。
            page.locator('#notice .fn-edit[data-noticeid="%s"]' % notice_id).first.click(force=True)
            page.wait_for_timeout(900)
            scope = layer_scope(page)
            step('open_edit_dialog_prefilled', scope.locator('textarea[name=NoticeContent]').input_value() == content,
                 {'value': scope.locator('textarea[name=NoticeContent]').input_value()[:200]})
            scope.locator('textarea[name=NoticeContent]').fill(updated)
            member_box = scope.locator('input[name=IsMemberEnabled]')
            if member_box.is_checked():
                member_box.uncheck(force=True)
            scope.locator('input[type=submit]').click(force=True)
            page.wait_for_timeout(1100)
            if page.locator('.layui-layer-btn0').count():
                page.locator('.layui-layer-btn0').last.click(force=True)
                page.wait_for_timeout(900)
            list_text2 = page.locator('#notice').inner_text()
            member_latest2 = req(MEMBER, '/Notice/GetLatestNotices?DataLimit=10')['Data']['Details']
            agent_latest2 = req(AGENT, '/Notice/GetLatestNotices?DataLimit=10')['Data']['Details']
            step('update_submit_reflected_in_agent_list', updated in list_text2, {'excerpt': list_text2[:700]})
            step('member_visibility_removed_agent_retained',
                 updated not in [x.get('NoticeContent') for x in member_latest2] and updated in [x.get('NoticeContent') for x in agent_latest2],
                 {'member': [x.get('NoticeContent') for x in member_latest2[:4]], 'agent': [x.get('NoticeContent') for x in agent_latest2[:4]]})

            # 删除：走浏览器确认框与删除写端点，删除后管理列表和代理最新公告都不再出现。
            page.locator('#notice .fn-remove[data-noticeid="%s"]' % notice_id).first.click(force=True)
            page.wait_for_timeout(500)
            if page.locator('.layui-layer-btn0').count():
                page.locator('.layui-layer-btn0').last.click(force=True)
                page.wait_for_timeout(700)
            if page.locator('.layui-layer-btn0').count():
                page.locator('.layui-layer-btn0').last.click(force=True)
                page.wait_for_timeout(900)
            lst_after = req(AGENT, '/Notice/GetNoticeList')
            agent_latest3 = req(AGENT, '/Notice/GetLatestNotices?DataLimit=10')['Data']['Details']
            step('delete_click_removed', not any(x.get('NoticeId') == notice_id for x in lst_after['Data']['Details']) and updated not in page.locator('#notice').inner_text(),
                 {'notice_id': notice_id, 'count': lst_after['Data']['RecordCount']})
            step('delete_removed_from_agent_latest', updated not in [x.get('NoticeContent') for x in agent_latest3],
                 {'agent': [x.get('NoticeContent') for x in agent_latest3[:4]]})

            required = {
                'open_notice_list_baseline', 'latest_baseline_matches_real_audience_split', 'update_endpoint_baseline_schema', 'authorized_persona_notifyupdate_rendered', 'open_add_dialog_form',
                'create_submit_row_visible', 'create_api_row_and_order', 'latest_api_member_and_agent_visible',
                'member_agreement_popup_contains_new_notice', 'member_shell_marquee_visible', 'member_more_notice_dialog_visible',
                'open_edit_dialog_prefilled', 'update_submit_reflected_in_agent_list', 'member_visibility_removed_agent_retained',
                'delete_click_removed', 'delete_removed_from_agent_latest'
            }
            seen = {x['name'] for x in res['steps']}
            res['missing_steps'] = sorted(required - seen)
            res['passed'] = all(x['passed'] for x in res['steps']) and not errors and not res['missing_steps']
            browser.close()
    except Exception as e:
        res['exception'] = str(e)
        res['passed'] = False
    finally:
        if state0 is not None:
            STATE.write_bytes(state0)
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': res.get('passed'), 'steps': [(x['name'], x['passed']) for x in res.get('steps', [])],
                          'missing': res.get('missing_steps'), 'errors': res.get('errors'), 'exception': res.get('exception')},
                         ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
