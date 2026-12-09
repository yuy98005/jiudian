#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 setting.* 单模块真实只读取证。

风控口径：一次登录只扫一个敏感设置模块；不重试、不点保存/提交；
每个游戏之间默认冷却 25 秒，结束只登出 shell。产物供 B9 回写 mock。
"""
import argparse
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

import real_evidence_capture as base

GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
MODULE_ENDPOINTS = {
    'setting.basic': '/SettingBasic/GetBasicSetting',
    'setting.betlimit': '/SettingBetLimit/GetSetting',
    'setting.odds': '/SettingOddsWater/GetSettingOdds',
    'setting.oddsdrop': '/SettingOddsReduce/GetSettingOddsAutoReduce',
    'setting.oddsreduce': '/SettingOddsReduce/GetSettingOddsReduce',
    'setting.oddsreduce2': '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
    'setting.other': '/SettingExtra/GetExtraSetting',
    'setting.sell': '/SettingSell/GetSettingSellData',
}


def shell_games(page):
    try:
        games = page.eval_on_selector_all(
            '#lottery_list .item[domain]',
            "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))",
        )
    except Exception:
        games = []
    out = {}
    for g in games:
        try:
            gid = int(g.get('id'))
        except Exception:
            continue
        out[gid] = g
    return out


def click_game(page, gid):
    selector = '#lottery_list .item[domain][gameid="%d"],#lottery_list .item[domain][id="%d"]' % (gid, gid)
    page.eval_on_selector(selector, 'e=>window.jQuery?window.jQuery(e).click():e.click()')


def auth_or_lock_visible(fr):
    try:
        text = fr.evaluate('() => document.body ? document.body.innerText : ""')
    except Exception:
        return ''
    for word in ('账号已经被锁定', '账号已被锁定', '账号已退出', '重新登录', '信息过期'):
        if word in text:
            return word
    return ''


def capture(page, store, module, games, delay, settle):
    page.wait_for_timeout(3500)
    base.frame_dump(page, store, 'agent-open')
    available = shell_games(page)
    store.save_json('agent-shell-games', sorted(available))
    results = []
    for pos, gid in enumerate(games, 1):
        gid = int(gid)
        row = {'game_id': gid, 'module': module, 'endpoint': MODULE_ENDPOINTS[module], 'steps': []}
        results.append(row)
        store.emit(kind='setting_game_start', game=gid, module=module, position=pos, total=len(games))
        print('setting 单模块取证', module, '游戏', gid, '(%d/%d)' % (pos, len(games)), flush=True)
        fr = base.find_game_frame(page, gid)
        if not fr:
            if gid not in available:
                row['error'] = 'game_not_in_shell'
                store.emit(kind='setting_game_error', game=gid, module=module, error=row['error'])
                continue
            try:
                click_game(page, gid)
                row['steps'].append('clicked_game')
            except Exception as e:
                row['error'] = 'game_click_error:' + repr(e)[:120]
                store.emit(kind='setting_game_error', game=gid, module=module, error=row['error'])
                continue
            fr = base.wait_game_frame(page, gid, timeout_ms=22000)
        else:
            row['steps'].append('game_frame_already_active')
        if not fr:
            row['error'] = 'game_frame_not_found'
            store.emit(kind='setting_game_error', game=gid, module=module, error=row['error'])
            continue
        row['frame_url'] = fr.url
        page.wait_for_timeout(settle * 1000)
        try:
            fr = base.wait_game_frame(page, gid, timeout_ms=6000) or fr
            fr.evaluate('k => window.G && G.util && G.util.setHash("#!"+k)', module)
            row['steps'].append('hash_set')
        except Exception as e:
            row['error'] = 'hash_error:' + repr(e)[:120]
            store.emit(kind='setting_game_error', game=gid, module=module, error=row['error'])
            continue
        # 原站模板+XHR 通常 1-2 秒内返回；这里只做一次慢速等待，不轮询重试。
        page.wait_for_timeout(7000)
        try:
            fr = base.wait_game_frame(page, gid, timeout_ms=5000) or fr
            html = fr.content()
            store.save_page('agent-game%d-%s-rendered' % (gid, module.replace('.', '_')), html)
            row['rendered_bytes'] = len(html.encode('utf-8'))
            lock = auth_or_lock_visible(fr)
            if lock:
                row['auth_or_lock_visible'] = lock
        except Exception as e:
            row['error'] = 'render_read_error:' + repr(e)[:120]
        row['hash'] = ''
        try:
            row['hash'] = fr.evaluate('location.hash')
        except Exception:
            pass
        store.emit(kind='setting_game_done', game=gid, module=module, hash=row.get('hash'), error=row.get('error'), auth_or_lock_visible=row.get('auth_or_lock_visible'))
        if row.get('auth_or_lock_visible'):
            store.emit(kind='setting_abort_auth_noise', game=gid, text=row['auth_or_lock_visible'])
            print('检测到登录/锁定噪音，停止本模块后续游戏，不重试', flush=True)
            break
        if pos < len(games):
            print('游戏间冷却 %d 秒' % delay, flush=True)
            page.wait_for_timeout(delay * 1000)
    store.save_json('setting-capture-results', results)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--module', required=True, choices=sorted(MODULE_ENDPOINTS))
    ap.add_argument('--games', default=','.join(str(x) for x in GAMES), help='逗号分隔游戏 ID；默认 9 游戏')
    ap.add_argument('--out', required=True)
    ap.add_argument('--delay', type=int, default=25, help='游戏间冷却秒数，默认 25')
    ap.add_argument('--settle', type=int, default=3, help='游戏 frame 稳定等待秒数，默认 3')
    args = ap.parse_args()
    games = [int(x) for x in args.games.split(',') if x.strip()]
    outdir = Path(args.out)
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    store.emit(kind='plan', module=args.module, endpoint=MODULE_ENDPOINTS[args.module], games=games, delay=args.delay, settle=args.settle)
    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = base.login_flow(p, store, 'agent', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
                print('登录失败，已终止，不重试', flush=True)
            else:
                capture(page, store, args.module, games, args.delay, args.settle)
        except base.EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            print('入口 IP 已锁定，已终止，不重试', flush=True)
        finally:
            if logged_in and page is not None:
                base.logout(page, store)
            try:
                if ctx:
                    ctx.close()
                if browser:
                    browser.close()
            except Exception:
                pass
    store.emit(kind='done', responses=store.count)
    print(json.dumps({'out': str(outdir), 'responses': store.count}, ensure_ascii=False))


if __name__ == '__main__':
    main()
