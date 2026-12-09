#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端 GetBetData 逐玩法只读补证。

只登录一次、只打开指定游戏、只导航 `/Bet/GetBetData` 下注玩法模块；
不点击保存/下注/删除等写操作。凭据由 real_evidence_capture 从 600 权限 secret 文件读取。
"""
import argparse, json, re, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

import real_evidence_capture as base


def response_game_id(url):
    host = urllib.parse.urlsplit(url).hostname or ''
    m = re.match(r'(\d{4})f\d+\.', host)
    return int(m.group(1)) if m else None


def collect_bet_data(store, games):
    """从证据 index.jsonl 汇总每游戏/每玩法最佳 GetBetData 响应。"""
    out = {int(g): {} for g in games}
    idx = store.outdir / 'index.jsonl'
    if not idx.exists():
        return out
    for line in idx.read_text(encoding='utf-8').splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get('kind') != 'response' or '/Bet/GetBetData' not in rec.get('url', ''):
            continue
        gid = response_game_id(rec.get('url', ''))
        if gid not in out or rec.get('status') != 200 or not rec.get('sha256'):
            continue
        u = urllib.parse.urlsplit(rec['url'])
        qs = urllib.parse.parse_qs(u.query)
        link = (qs.get('Link') or qs.get('link') or ['?'])[0]
        try:
            market_type_ids = [int(x) for x in json.loads((qs.get('MarketTypeIds') or ['[]'])[0])]
        except Exception:
            market_type_ids = []
        body_fp = store.outdir / rec.get('body_file', '')
        try:
            body = json.loads(body_fp.read_bytes().decode('utf-8-sig'))
        except Exception:
            continue
        data = body.get('Data') if isinstance(body, dict) else None
        rows = data.get('OddsDatas') if isinstance(data, dict) else None
        item = {
            'status': rec.get('status'),
            'bytes': rec.get('bytes'),
            'sha256': rec.get('sha256'),
            'body_file': rec.get('body_file'),
            'link': link,
            'market_type_ids': market_type_ids,
            'row_count': len(rows) if isinstance(rows, list) else 0,
            'market_types': sorted({int(r.get('MarketTypeId', 0)) for r in rows}) if isinstance(rows, list) else [],
            'betnos': sorted(int(r.get('BetNo', 0)) for r in rows) if isinstance(rows, list) else [],
            'data_error': data if not isinstance(rows, list) else None,
        }
        old = out[gid].get(link)
        if old is None or (item['row_count'], item.get('bytes') or 0) > (old['row_count'], old.get('bytes') or 0):
            out[gid][link] = item
    return out


def find_main_game_frame(page, gid, timeout_ms=22000):
    """找主游戏 iframe，而不是同样带 Global.GameId 的开奖结果子 iframe。"""
    deadline = time.time() + timeout_ms / 1000.0
    fallback = None
    while time.time() < deadline:
        for fr in page.frames:
            try:
                v = fr.evaluate('() => (window.Global && Global.GameId) || 0')
                if str(v) != str(gid):
                    continue
                if urllib.parse.urlsplit(fr.url).path.endswith('/App/Index'):
                    return fr
                fallback = fallback or fr
            except Exception:
                pass
        page.wait_for_timeout(400)
    return fallback


def capture_games(store, page, games, settle_ms):
    summary = {'games': {}, 'errors': []}
    for gid in games:
        gid = int(gid)
        print('开始 GetBetData 补证游戏', gid, flush=True)
        try:
            page.eval_on_selector(
                '#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]' % (gid, gid),
                'e=>window.jQuery?window.jQuery(e).click():e.click()'
            )
        except Exception as e:
            summary['errors'].append({'game': gid, 'where': 'click_game', 'error': repr(e)[:180]})
            continue
        fr = find_main_game_frame(page, gid, timeout_ms=22000)
        if not fr:
            summary['errors'].append({'game': gid, 'where': 'wait_game_frame', 'error': 'not found'})
            continue
        page.wait_for_timeout(settle_ms)
        try:
            gm = fr.evaluate(base.flatten_gmap())
        except Exception as e:
            gm = {}
            summary['errors'].append({'game': gid, 'where': 'read_gmap', 'error': repr(e)[:180]})
        bet_keys = sorted(k for k, v in gm.items() if isinstance(v, dict) and v.get('json') == '/Bet/GetBetData')
        summary['games'][str(gid)] = {'bet_keys': bet_keys, 'gmap_count': len(gm)}
        store.save_json('getbetdata-game%s-gmap' % gid, gm)
        for key in bet_keys:
            try:
                fr = find_main_game_frame(page, gid, timeout_ms=6000) or fr
                fr.evaluate('h => { if (window.G && G.util && G.util.setHash) G.util.setHash(h); else location.hash=h }', '#!' + key)
                page.wait_for_timeout(settle_ms)
                store.emit(kind='getbetdata_nav', game=gid, link=key, frame_url=fr.url)
            except Exception as e:
                summary['errors'].append({'game': gid, 'where': 'nav', 'link': key, 'error': repr(e)[:180]})
            time.sleep(0.8)
        print('完成 GetBetData 补证游戏', gid, '玩法', len(bet_keys), flush=True)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--games', required=True, help='逗号分隔游戏 ID，例如 2301 或 2300,2301')
    ap.add_argument('--out', required=True)
    ap.add_argument('--settle-ms', type=int, default=2600)
    args = ap.parse_args()
    games = [int(x) for x in re.split(r'[,\s]+', args.games.strip()) if x]
    outdir = Path(args.out)
    if outdir.exists() and any(outdir.iterdir()):
        raise SystemExit('输出目录已存在且非空，为避免覆盖证据请换目录：%s' % outdir)
    store = base.EvidenceStore(outdir)
    logged_in = False
    browser = ctx = page = None
    with sync_playwright() as p:
        try:
            browser, ctx, page = base.login_flow(p, store, 'member', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
                print('登录失败，已终止，不重试', flush=True)
            else:
                nav_summary = capture_games(store, page, games, args.settle_ms)
                store.save_json('getbetdata-navigation-summary', nav_summary)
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
    parsed = collect_bet_data(store, games)
    store.save_json('getbetdata-parsed-summary', parsed)
    store.emit(kind='done', responses=store.count)
    print(json.dumps({'out': str(outdir), 'responses': store.count, 'games': {str(g): sorted(parsed.get(g, {})) for g in games}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
