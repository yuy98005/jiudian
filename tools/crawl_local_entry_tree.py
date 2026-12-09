#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""浏览器抓本地会员/代理 shell 与游戏 iframe 的可点击入口。只导航，不提交写操作。"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map/local-entry-tree.json'

def login(page, base):
    page.goto(base + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(600)
    page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(300)
    if page.locator('.fn-device-type').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(400)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', ('huiyuan1111' if ':18084' in base else 'zzkk688888'))
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(3000)
    for _ in range(4):
        if not page.locator('.layui-layer').count():
            break
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(300)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2600)

def anchors(frame):
    return frame.evaluate('''() => [...document.querySelectorAll('a')].map(a => ({
        text: (a.innerText || a.textContent || '').trim().replace(/\\s+/g,' '),
        href: a.getAttribute('href') || '',
        id: a.id || '',
        cls: a.className || '',
        target: a.getAttribute('target') || '',
        domain: a.getAttribute('domain') || '',
        visible: !!(a.offsetWidth || a.offsetHeight || a.getClientRects().length)
    })).filter(x => x.text || x.id || x.domain)''')

def collect(p, end, base):
    b = p.chromium.launch(headless=True, args=['--no-sandbox'])
    page = b.new_context(viewport={'width': 1650, 'height': 950}, ignore_https_errors=True).new_page()
    login(page, base)
    out = {'end': end, 'base': base, 'shell': anchors(page.main_frame), 'games': [], 'frames': []}
    # shell 游戏入口
    out['games'] = page.evaluate('''() => [...document.querySelectorAll('#lottery_list a.item')].map(a => ({
        id: a.id || '', text: (a.innerText || '').trim().replace(/\\s+/g,' '), cls: a.className || '',
        domain: a.getAttribute('domain') || '', visible: !!(a.offsetWidth || a.offsetHeight || a.getClientRects().length)
    }))''')
    # 逐个游戏切换，记录 iframe 入口
    for g in out['games']:
        gid = g['id']
        if not gid:
            continue
        try:
            page.locator('#lottery_list a.item[id="%s"]' % gid).first.click()
            page.wait_for_timeout(1800)
            frames = [f for f in page.frames if f.name in ('ifr_main', 'ifr_result')]
            entry = {'game_id': gid, 'frames': {}}
            for f in frames:
                try:
                    entry['frames'][f.name] = {
                        'url': f.url,
                        'anchors': anchors(f)[:120],
                    }
                except Exception:
                    pass
            out['frames'].append(entry)
        except Exception as e:
            out['frames'].append({'game_id': gid, 'error': str(e)})
    b.close()
    return out

with sync_playwright() as p:
    data = {
        'member': collect(p, 'member', 'http://127.0.0.1:18084'),
        'agent': collect(p, 'agent', 'http://127.0.0.1:18083'),
    }
OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({
    'out': str(OUT),
    'member_shell': len(data['member']['shell']),
    'member_games': len(data['member']['games']),
    'agent_shell': len(data['agent']['shell']),
    'agent_games': len(data['agent']['games']),
}, ensure_ascii=False, indent=2))
