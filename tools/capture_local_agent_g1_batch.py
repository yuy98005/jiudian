#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G1 批次 1：代理端 shell + 9 游戏本地基线批量截图（1650x950）。

关键口径（2026-12-09 复查）：
- 代理游戏 iframe 无 hash 初始空白不是本地渲染缺陷；真实证据 `agent-open-frame2-ifr_main`
  也是同一空 `#main`。代理端 `G.InitHash` 取自游戏页 `#nav li:eq(1) a`，而游戏页 header
  初始为空，必须经 shell 业务菜单（如“即时注单”）注入 `#!monitor` 后才加载数据。
- `Company/RedirectToGame` 的 `p` 是协议标记（http=1/https=2），不是“首页参数”。
- 因此本 harness 不再用 `ifr_main.goto()` 裸深链，全程走真实用户路径：
  登录 shell → 点击“即时注单”建立 monitor 上下文 → 点击游戏菜单切换 9 游戏。
"""
import argparse
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import verify_agent_game_switch_business as flow  # noqa: E402

DEFAULT_OUT = ROOT / 'capture-evidence/local-visual/agent-pc-g1'
GAMES = flow.GAME_IDS


def compact_state(st):
    keys = (
        'url', 'global_gid', 'global_gtype', 'row_count', 'period', 'hash',
        'body_len', 'main_children', 'active_nav_index', 'active_module',
        'template_error', 'unknown_count', 'foreign_markettypes',
    )
    out = {k: st.get(k) for k in keys if k in st}
    out['navs'] = st.get('navs') or []
    return out


def initial_probe(fr):
    if not fr:
        return {'frame': False}
    try:
        return fr.evaluate('''() => ({
            frame: true,
            url: location.href,
            hash: location.hash,
            text_len: (document.body.innerText || '').length,
            main_children: document.getElementById('main') ? document.getElementById('main').children.length : null,
            main_html_len: document.getElementById('main') ? document.getElementById('main').innerHTML.length : null,
            betno_rows: document.querySelectorAll('tr[name=betno]').length,
            period: (document.getElementById('PeriodId') || {}).innerText || '',
            init_hash: window.G ? G.InitHash : null,
            header_instance: !!(window.G && G.instance && G.instance.header)
        })''')
    except Exception as exc:
        return {'frame': True, 'error': repr(exc)}


def run(outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    res = {
        'meta': {
            'generated_at': flow.now_iso(),
            'base': flow.BASE,
            'viewport': {'width': 1650, 'height': 950},
            'path': 'login shell -> click 即时注单 -> click each game menu',
            'note': '无 hash 初始空白为真实代理端行为；p 是协议标记，不是首页参数。',
        },
        'bootstrap': {},
        'shell': None,
        'games': {},
    }
    page_errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1650, 'height': 950}, device_scale_factor=1).new_page()
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        try:
            flow.login(page)
            page.wait_for_timeout(800)
            page.screenshot(path=str(outdir / 'agent-open.png'), full_page=False)
            res['shell'] = {'url': page.url, 'title': page.title()}

            res['bootstrap']['initial_iframe'] = initial_probe(flow.frame(page))
            res['bootstrap']['monitor_menu_clicked'] = flow.open_monitor(page)
            st, wait_error, timed_out = flow.wait_game_state(page, '2001')
            res['bootstrap']['monitor_ready'] = not timed_out and st.get('row_count', 0) > 0
            res['bootstrap']['monitor_state'] = compact_state(st)
            if wait_error:
                res['bootstrap']['monitor_wait_error'] = wait_error

            for gid in GAMES:
                del page_errors[:]
                start_ts = time.time()
                clicked, click_error = flow.click_game(page, gid)
                st, wait_error, timed_out = flow.wait_game_state(page, gid)
                end_ts = time.time()
                try:
                    shell = flow.shell_state(page, gid)
                except Exception as exc:
                    shell = {'probe_error': str(exc)}
                checks = flow.assess_business_state(st, gid, shell, start_ts, end_ts, expect_default=True)
                decoded_hash = flow.decoded_hash(st.get('hash'))
                # 首次从 shell 点击“即时注单”时真实 hash 是 #!monitor；跨游戏切换后才带 subCompanyId。
                checks['hash_module_only'] = decoded_hash in ('#!monitor', '#!monitor?subCompanyId=0')
                checks['clicked'] = bool(clicked)
                checks['wait_ready'] = not timed_out
                checks['no_pageerror'] = not page_errors
                passed = all(checks.values())

                shot = outdir / ('agent-game%s-open.png' % gid)
                page.screenshot(path=str(shot), full_page=False)
                row = {
                    'passed': passed,
                    'clicked': clicked,
                    'click_error': click_error,
                    'wait_error': wait_error,
                    'wait_timeout': timed_out,
                    'frames': len(page.frames),
                    'frame_url': st.get('url'),
                    'decoded_hash': decoded_hash,
                    'betno_rows': st.get('row_count', 0),
                    'period': st.get('period') or '',
                    'game_ok': str(st.get('global_gid') or st.get('gid')) == str(gid),
                    'state': compact_state(st),
                    'shell': shell,
                    'checks': checks,
                    'failed_checks': flow.first_failure_keys(checks),
                    'pageerrors': list(page_errors),
                    'screenshot': shot.name,
                }
                res['games'][gid] = row
                print(gid, 'PASS' if passed else 'FAIL', 'rows=%s' % row['betno_rows'], 'period=%s' % row['period'], 'failed=%s' % ','.join(row['failed_checks']), flush=True)
        finally:
            try:
                browser.close()
            except Exception:
                pass

    total = len(res['games'])
    passed = sum(1 for x in res['games'].values() if x.get('passed'))
    res['summary'] = {
        'total': total,
        'passed': passed,
        'failed': total - passed,
        'all_games_rendered': passed == total,
    }
    res['passed'] = bool(res['bootstrap'].get('monitor_ready') and passed == total)
    (outdir / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': res['passed'], 'summary': res['summary'], 'out': str(outdir)}, ensure_ascii=False, indent=2))
    return 0 if res['passed'] else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)
    return run(Path(args.out))


if __name__ == '__main__':
    sys.exit(main())
