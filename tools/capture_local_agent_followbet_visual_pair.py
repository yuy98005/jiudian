#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地代理端 followbet 视觉配对截图：与真实基线同 viewport、同路由、同空数据上下文。"""
import json
import os
import re
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'local-visual' / 'agent-followbet-20261209'
OUT.mkdir(parents=True, exist_ok=True)
BASE = 'http://127.0.0.1:18083'
STATE = ROOT / 'shared' / 'state.json'


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(300)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1800)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def api_key(url):
    path = urllib.parse.urlsplit(url).path
    return re.sub(r'^/\(S\([^)]+\)\)', '', path)


def main():
    state0 = STATE.read_bytes()
    # 与真实当前证据对齐：列表/日志均为空。只临时隐藏配置，退出后恢复，不删除其它共享状态。
    try:
        st = json.loads(state0.decode('utf-8'))
        st['agent_followbets'] = []
        st['agent_followbet_logs'] = []
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')

        api_seen = {}
        result = {'steps': [], 'shots': {}, 'api': {}, 'errors': []}

        def step(name, ok, extra=None):
            result['steps'].append({'name': name, 'passed': bool(ok), 'detail': extra})
            print(name, 'OK' if ok else 'FAIL', extra or '', flush=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1650, 'height': 950}, device_scale_factor=1).new_page()
            page.on('pageerror', lambda e: result['errors'].append(str(e)))

            def on_response(resp):
                if '/FollowBet/' not in resp.url:
                    return
                try:
                    text = resp.text()
                except Exception as exc:
                    text = '<body read failed: %s>' % exc
                api_seen[api_key(resp.url)] = {'status': resp.status, 'url': resp.url, 'body': text}

            page.on('response', on_response)
            login(page)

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

            try:
                if page.locator('#nav .item[name="跟投"] a').count():
                    page.locator('#nav .item[name="跟投"] a').first.click(timeout=5000)
                else:
                    page.evaluate("G.util.setHash('#!followbet.list')")
                page.wait_for_timeout(2600)
                ok, info = capture('followbet-list', '#followlist')
                info['row_count'] = page.locator('#followlist #tbody tr').count() if page.locator('#followlist').count() else 0
                step('shot_followbet_list', ok, info)

                page.locator('#followlist .fn-add').first.click(force=True)
                page.wait_for_timeout(2400)
                ok, info = capture('followbet-add-edit-form', '#add_followbet')
                info['title'] = page.locator('#add_followbet form').inner_text().split('\n')[0] if page.locator('#add_followbet').count() else ''
                step('shot_followbet_add_form', ok, info)

                page.locator('#add_followbet .fn-list').first.click(force=True)
                page.wait_for_timeout(1200)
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
                    page.wait_for_timeout(500)

                page.evaluate("G.util.setHash('#!followbet.log?followBetSettingId=0')")
                page.wait_for_timeout(2200)
                ok, info = capture('followbet-log', '#followlog')
                info['row_count'] = page.locator('#followlog #tbody tr').count() if page.locator('#followlog').count() else 0
                step('shot_followbet_log', ok, info)
            except Exception as exc:
                result['exception'] = str(exc)
            browser.close()

        for key, item in sorted(api_seen.items()):
            safe = re.sub(r'[^A-Za-z0-9_.-]+', '_', key.strip('/').replace('/', '_')) or 'root'
            fp = OUT / ('api-%s.json' % safe)
            fp.write_text(item.get('body') or '', encoding='utf-8')
            result['api'][key] = {'status': item.get('status'), 'file': fp.name, 'bytes': len(item.get('body') or '')}
        result['passed'] = all(x['passed'] for x in result['steps']) and not result['errors'] and 'exception' not in result
        (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': result['passed'], 'steps': result['steps'], 'errors': result['errors'], 'exception': result.get('exception')}, ensure_ascii=False, indent=2))
    finally:
        tmp = str(STATE) + '.visual-restoretmp'
        with open(tmp, 'wb') as f:
            f.write(state0)
        os.replace(tmp, STATE)


if __name__ == '__main__':
    main()
