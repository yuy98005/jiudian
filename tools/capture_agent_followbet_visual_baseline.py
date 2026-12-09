#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实代理端 followbet 只读视觉基线。

纪律：单会话、低频、只点击菜单/新增/返回类只读导航，不提交任何表单；
抓完登出，失败不自动重试。凭据只从 /opt/ops/secrets/daxin.env 读取。
"""
import json
import re
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'agent-followbet-visual-20261209'
OUT.mkdir(parents=True, exist_ok=True)
ENTRY = 'https://hhg5589.net'


def load_env():
    env = {}
    for line in open('/opt/ops/secrets/daxin.env', encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


ENV = load_env()
SAFE = ENV.get('DAXIN_ENTRY_CODE')
ACCOUNT = ENV.get('DAXIN_AGENT_USERNAME') or 'zzkk688888'
PASSWORD = ENV.get('DAXIN_AGENT_PASSWORD')
assert SAFE and PASSWORD, 'missing daxin agent credentials'

result = {'steps': [], 'shots': {}, 'api': {}, 'edit_available': None}


def step(name, ok, extra=None):
    row = {'name': name, 'passed': bool(ok), 'detail': extra}
    result['steps'].append(row)
    print(name, 'OK' if ok else 'FAIL', extra or '', flush=True)


def api_key(url):
    path = urllib.parse.urlsplit(url).path
    path = re.sub(r'^/\(S\([^)]+\)\)', '', path)
    return path


def main():
    api_seen = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        mobile = browser.new_context(
            user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',
            ignore_https_errors=True)
        pg = mobile.new_page()
        pg.goto(ENTRY, wait_until='domcontentloaded', timeout=30000)
        pg.locator('input[name="SafeCode"]').fill(SAFE)
        pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
        time.sleep(3)
        with pg.expect_navigation(wait_until='domcontentloaded', timeout=30000):
            pg.locator('input[type="submit"]').click()
        pg.wait_for_timeout(1200)
        data = pg.evaluate('() => ({token: window.token, urls: window.urls})')
        hosts = data['urls'].get('1') or list(data['urls'].values())[0]
        host = hosts[1] if len(hosts) > 1 else hosts[0]
        login_url = 'https://%s/Member/Login?Token=%s&device=0' % (host, urllib.parse.quote(data['token']))
        pg.close()
        mobile.close()
        step('entry_token', bool(data['token']))
        time.sleep(4)

        desktop = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0.0.0 Safari/537.36',
            viewport={'width': 1650, 'height': 950}, ignore_https_errors=True)
        page = desktop.new_page()

        def on_response(resp):
            if '/FollowBet/' not in resp.url:
                return
            key = api_key(resp.url)
            try:
                text = resp.text()
            except Exception as exc:
                text = '<body read failed: %s>' % exc
            api_seen[key] = {'status': resp.status, 'url': resp.url, 'body': text}

        page.on('response', on_response)
        page.goto(login_url, wait_until='domcontentloaded', timeout=30000)
        page.locator('input[name="account"]').fill(ACCOUNT)
        page.locator('input[name="password"]').fill(PASSWORD)
        time.sleep(2)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(3500)
        for _ in range(4):
            if page.locator('.fn-agree').count():
                page.locator('.fn-agree').first.click(force=True)
                page.wait_for_timeout(2000)
            if not page.locator('.layui-layer:visible').count():
                break
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
            page.wait_for_timeout(800)
        step('login', page.locator('#lottery_list').count() > 0 or page.locator('#nav').count() > 0)
        time.sleep(3)

        def shell_info(selector):
            return page.evaluate('''(selector) => ({
                hash: location.hash,
                moduleCount: document.querySelectorAll(selector).length,
                text: document.querySelector(selector) ? document.querySelector(selector).innerText.slice(0, 500) : '',
                mainVisible: !!(document.getElementById('main') && !document.getElementById('main').classList.contains('hide')),
                iframeHidden: !!(document.getElementById('ifr_main') && document.getElementById('ifr_main').classList.contains('hide'))
            })''', selector)

        def capture(name, selector):
            fp = OUT / ('%s.png' % name)
            page.screenshot(path=str(fp), full_page=False)
            (OUT / ('%s.html' % name)).write_text(page.evaluate('document.documentElement.outerHTML'), encoding='utf-8')
            info = shell_info(selector)
            info['screenshot'] = fp.name
            result['shots'][name] = info
            return fp.exists() and info.get('moduleCount', 0) > 0, info

        # 1. 跟投列表：只读菜单导航。
        try:
            if page.locator('#nav .item[name="跟投"] a').count():
                page.locator('#nav .item[name="跟投"] a').first.click(timeout=5000)
            else:
                page.evaluate("G.util.setHash('#!followbet.list')")
            page.wait_for_timeout(4200)
            ok, info = capture('followbet-list', '#followlist')
            rows = page.locator('#followlist #tbody tr').count() if page.locator('#followlist').count() else 0
            edit_links = page.locator('#followlist #tbody a[href*="followbet.add|edit?followBetSettingId="]').count() if page.locator('#followlist').count() else 0
            info['row_count'] = rows
            info['edit_link_count'] = edit_links
            result['edit_available'] = edit_links > 0
            step('shot_followbet_list', ok, info)
        except Exception as e:
            step('shot_followbet_list', False, str(e)[:240])
        time.sleep(4)

        # 2. 新增/编辑共用表单。优先从列表真实点击“新增”，只打开表单不提交。
        try:
            if page.locator('#followlist .fn-add').count():
                page.locator('#followlist .fn-add').first.click(force=True)
            else:
                page.evaluate("G.util.setHash('#!followbet.add|edit?followBetSettingId=0')")
            page.wait_for_timeout(4200)
            ok, info = capture('followbet-add-edit-form', '#add_followbet')
            info['title'] = page.locator('#add_followbet form').inner_text().split('\n')[0] if page.locator('#add_followbet').count() else ''
            step('shot_followbet_add_form', ok, info)
        except Exception as e:
            step('shot_followbet_add_form', False, str(e)[:240])
        time.sleep(4)

        # 3. 账号选择弹窗是新增表单核心视觉；只打开弹窗，不勾选、不确认。
        try:
            if page.locator('#add_followbet .fn-list').count():
                page.locator('#add_followbet .fn-list').first.click(force=True)
                page.wait_for_timeout(2200)
                fp = OUT / 'followbet-target-dialog.png'
                page.screenshot(path=str(fp), full_page=False)
                info = {
                    'hash': page.evaluate('location.hash'),
                    'dialog_count': page.locator('.layui-layer:visible').count(),
                    'text': page.locator('.layui-layer:visible').first.inner_text()[:500] if page.locator('.layui-layer:visible').count() else '',
                    'screenshot': fp.name,
                }
                result['shots']['followbet-target-dialog'] = info
                step('shot_followbet_target_dialog', fp.exists() and info['dialog_count'] > 0, info)
                if page.locator('.layui-layer:visible .layui-layer-close').count():
                    page.locator('.layui-layer:visible .layui-layer-close').first.click(force=True)
                    page.wait_for_timeout(700)
            else:
                step('shot_followbet_target_dialog', False, 'target selector button missing')
        except Exception as e:
            step('shot_followbet_target_dialog', False, str(e)[:240])
        time.sleep(3)

        # 4. 若真实列表已有配置，打开第一条修改做只读截图；没有则明确记录不可取证。
        if result.get('edit_available'):
            try:
                page.evaluate("G.util.setHash('#!followbet.list')")
                page.wait_for_timeout(2600)
                page.locator('#followlist a[href*="followbet.add|edit?followBetSettingId="]').first.click(force=True)
                page.wait_for_timeout(3600)
                ok, info = capture('followbet-edit-existing', '#add_followbet')
                info['title'] = page.locator('#add_followbet form').inner_text().split('\n')[0] if page.locator('#add_followbet').count() else ''
                step('shot_followbet_edit_existing', ok and '修改跟投' in info.get('title', ''), info)
            except Exception as e:
                step('shot_followbet_edit_existing', False, str(e)[:240])
            time.sleep(3)
        else:
            step('shot_followbet_edit_existing', True, '真实列表为空，未取得既有配置编辑页；新增/编辑共用模板仅以 id=0 表单配对')

        # 5. 跟投日志。空配置时 id=0 仍能展示查询页/空表；只读。
        try:
            page.evaluate("G.util.setHash('#!followbet.log?followBetSettingId=0')")
            page.wait_for_timeout(3600)
            ok, info = capture('followbet-log', '#followlog')
            info['row_count'] = page.locator('#followlog #tbody tr').count() if page.locator('#followlog').count() else 0
            step('shot_followbet_log', ok, info)
        except Exception as e:
            step('shot_followbet_log', False, str(e)[:240])
        time.sleep(2)

        try:
            page.evaluate('''() => { const b=document.querySelector('#btn_logout'); if (b) b.click(); }''')
            page.wait_for_timeout(1200)
            if page.locator('.layui-layer:visible .layui-layer-btn0').count():
                page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
            page.wait_for_timeout(1800)
            step('logout', True)
        except Exception as e:
            step('logout', False, str(e)[:160])
        browser.close()

    for key, item in sorted(api_seen.items()):
        safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', key.strip('/').replace('/', '_')) or 'root'
        fp = OUT / ('api-%s.json' % safe)
        fp.write_text(item.get('body') or '', encoding='utf-8')
        result['api'][key] = {'status': item.get('status'), 'file': fp.name, 'bytes': len(item.get('body') or '')}
    result['passed'] = all(x['passed'] for x in result['steps'] if x['name'] not in ('logout', 'shot_followbet_edit_existing'))
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'steps': result['steps'], 'api': result['api']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
