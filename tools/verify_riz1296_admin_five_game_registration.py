#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1296 管理端五游戏登记：入口、名称、玩法、期号、返回。

只读隔离仿真：local_sim_harness 起独立管理端 sim（随机端口、隔离 state/bets），
不使用 group1 共享 18182，也不访问真实站。仅点击游戏菜单和只读读取 DOM。
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

import local_sim_harness
from verify_admin_2001_interactions import game_frame, login

ROOT = Path(__file__).resolve().parents[1]
BASE = local_sim_harness.base_url('admin')
GAMES = [(2001, 1), (2002, 1), (2003, 1), (2102, 2), (2103, 2)]
EXPECTED_NAVS = {1: ['冠亚和', '两面盘', '1-5', '6-10'], 2: ['整合']}


def url_game(url):
    try:
        return parse_qs(urlsplit(url).query).get('GameId', [None])[0]
    except Exception:
        return None


def read_state(page, gid):
    fr = game_frame(page)
    if not fr:
        return {'error': 'ifr_main missing'}
    return fr.evaluate("""() => {
      const txt = el => el ? (el.innerText || '').trim() : '';
      const navs = [...document.querySelectorAll('.subnav a.item')].map(a => ({
        text: txt(a).split('\\n')[0].trim(),
        on: a.classList.contains('on')
      }));
      return {
        url: location.href,
        runtime_game: (typeof Global !== 'undefined' && Global.GameId) ?? null,
        runtime_type: (typeof Global !== 'undefined' && Global.GameType) ?? null,
        period: txt(document.getElementById('PeriodId')),
        navs: navs,
        row_count: document.querySelectorAll('tr[name=betno]').length,
        body_len: (document.body ? document.body.innerText.length : 0),
        template_error: (document.body ? document.body.innerText.includes('Template Error') : false)
      };
    }""")


def click_game(page, gid):
    item = page.locator(f'#lottery_list a.item[gameid="{gid}"]').first
    if not item.count():
        return {'clicked': False, 'error': 'menu item missing'}
    inside_more = item.locator('xpath=ancestor::div[contains(@class,"link-more")]').count() > 0
    if inside_more:
        page.locator('#lottery_list .link-more').hover()
        page.wait_for_timeout(400)
    label = item.locator('.gamename').inner_text().strip()
    item.click()
    page.wait_for_function(
        """gid => {
            const f = document.getElementById('ifr_main');
            return f?.contentWindow?.document.readyState === 'complete' &&
                new URL(f.contentWindow.location.href).searchParams.get('GameId') === String(gid);
        }""", arg=gid, timeout=9000)
    try:
        page.wait_for_function(
            """gid => {
                const f = document.getElementById('ifr_main');
                const d = f?.contentWindow?.document;
                if (!d) return false;
                const p = d.getElementById('PeriodId');
                return !!(p && (p.innerText || '').trim()) && d.querySelectorAll('tr[name=betno]').length > 0;
            }""", arg=gid, timeout=6000)
        reclicked = False
    except Exception:
        reclicked = False
        try:
            page.locator('text=即时注单').first.click(timeout=3000)
            page.wait_for_function(
                """gid => {
                    const f = document.getElementById('ifr_main');
                    const d = f?.contentWindow?.document;
                    if (!d) return false;
                    const p = d.getElementById('PeriodId');
                    return !!(p && (p.innerText || '').trim()) && d.querySelectorAll('tr[name=betno]').length > 0;
                }""", arg=gid, timeout=9000)
            reclicked = True
        except Exception:
            pass
    page.wait_for_timeout(300)
    return {'clicked': True, 'label': label, 'entry': 'more' if inside_more else 'main',
            'reclicked_monitor': reclicked}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--outdir', default=str(ROOT / 'capture-evidence/local-verification/riz1296-admin'))
    args = parser.parse_args(argv)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    report = {
        'scope': 'RIZ-1296 管理端五游戏登记（只读隔离仿真）',
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'base': BASE,
        'games': [],
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1650, 'height': 950}).new_page()
        page.set_default_timeout(9000)
        page_errors = []
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        report['browser'] = browser.version
        auth = login(page, BASE, allow_fallback=False)
        report['authentication'] = auth.get('authentication_status')
        if report['authentication'] == 'dologin-reached-shell':
            try:
                page.locator('text=即时注单').first.click(timeout=3000)
                page.wait_for_timeout(1800)
                report['monitor_menu_clicked'] = True
            except Exception:
                report['monitor_menu_clicked'] = False
            for gid, gtype in GAMES:
                row = {'game': gid, 'expected_type': gtype}
                try:
                    row.update(click_game(page, gid))
                    st = read_state(page, gid)
                    row['state'] = st
                    navs = [n['text'] for n in st.get('navs') or []]
                    period = st.get('period') or ''
                    checks = {
                        'clicked': bool(row.get('clicked')),
                        'label_ok': bool(row.get('label')) and '英国' in (row.get('label') or ''),
                        'iframe_game_ok': url_game(st.get('url')) == str(gid),
                        'runtime_game_ok': str(st.get('runtime_game')) == str(gid),
                        'runtime_type_ok': st.get('runtime_type') == gtype,
                        'period_present': bool(period) and period.isdigit(),
                        'nav_labels_ok': navs == EXPECTED_NAVS[gtype],
                        'rendered_ok': st.get('row_count', 0) > 0 and st.get('body_len', 0) > 400,
                        'template_ok': not st.get('template_error'),
                    }
                    row['checks'] = checks
                    row['failed_checks'] = sorted(k for k, v in checks.items() if not v)
                    row['passed'] = not row['failed_checks'] and not page_errors
                    shot = outdir / ('admin-%s.png' % gid)
                    page.screenshot(path=str(shot))
                    row['screenshot'] = str(shot)
                except Exception as exc:
                    row['error'] = '%s: %s' % (type(exc).__name__, exc)
                    row['passed'] = False
                report['games'].append(row)

            back = {'step': 'return-to-2001'}
            try:
                back.update(click_game(page, 2001))
                st = read_state(page, 2001)
                back['state'] = st
                back['passed'] = bool(back.get('clicked')) and str(st.get('runtime_game')) == '2001' \
                    and st.get('row_count', 0) > 0 and not st.get('template_error')
            except Exception as exc:
                back['error'] = '%s: %s' % (type(exc).__name__, exc)
                back['passed'] = False
            report['return'] = back
        report['page_errors'] = page_errors
        browser.close()
    report['passed'] = bool(
        report.get('authentication') == 'dologin-reached-shell'
        and len(report['games']) == len(GAMES)
        and all(x.get('passed') for x in report['games'])
        and report.get('return', {}).get('passed')
        and not report['page_errors']
    )
    (outdir / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({
        'passed': report['passed'],
        'games': [{k: g.get(k) for k in ('game', 'label', 'passed', 'failed_checks', 'error')} for g in report['games']],
        'return': report.get('return', {}).get('passed'),
        'evidence': str(outdir / 'result.json'),
    }, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
