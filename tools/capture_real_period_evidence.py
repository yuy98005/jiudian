#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A4 专用：低频只读抓 9 游戏真实期号/周期/封盘证据。

纪律：
- 单会话、逐游戏慢速切换；登录失败/IP 锁定绝不自动重试。
- 只调用 GetLatestDrawResult / GetBetData / GetDrawResults 只读接口，不点任何写操作。
- 凭据只由 real_evidence_capture.login_flow 从 /opt/ops/secrets/daxin.env 读取。
"""
import argparse, datetime, json, sys, time
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))

import real_evidence_capture as rec
from playwright.sync_api import sync_playwright

GAME_IDS = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]

FETCH_READ_ONLY = r'''async (jobs) => {
  const out=[];
  const sleep=(ms)=>new Promise(r=>setTimeout(r,ms));
  const m=location.pathname.match(/^(\/\(S\([^)]+\)\))/);
  const prefix=m?m[1]:'';
  for (const job of jobs) {
    const sep=job.path.indexOf('?')>=0?'&':'?';
    const url=prefix+job.path+sep+'_='+Date.now();
    try {
      const r=await fetch(url,{credentials:'same-origin',headers:{'X-Requested-With':'XMLHttpRequest'}});
      const text=await r.text();
      out.push({key:job.key,status:r.status,bytes:text.length,url:url});
    } catch(e) {
      out.push({key:job.key,status:'ERR',error:String(e),url:url});
    }
    await sleep(1400);
  }
  return out;
}'''


def click_game(page, gid):
    sel = '#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]' % (gid, gid)
    page.eval_on_selector(sel, 'e=>window.jQuery?window.jQuery(e).click():e.click()')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'capture-evidence' / 'a4-period-parameters'))
    ap.add_argument('--date', default=(datetime.date.today() - datetime.timedelta(days=1)).isoformat(),
                    help='要核对完整日期的开奖结果，默认昨天')
    ap.add_argument('--append', action='store_true', default=True)
    args = ap.parse_args()

    outdir = Path(args.out)
    store = rec.EvidenceStore(outdir)
    result = {'date': args.date, 'games': {}, 'started_at': datetime.datetime.now().isoformat(timespec='seconds')}

    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url, purpose='a4_period_readonly')
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
                print('登录失败，已终止且不自动重试', flush=True)
                return 2

            page.wait_for_timeout(3500)
            for pos, gid in enumerate(GAME_IDS, 1):
                print('A4 只读抓取游戏 %s (%s/9)' % (gid, pos), flush=True)
                item = {'game_id': gid, 'started_at': datetime.datetime.now().isoformat(timespec='seconds')}
                result['games'][str(gid)] = item
                try:
                    click_game(page, gid)
                    fr = rec.wait_game_frame(page, gid, timeout_ms=22000)
                    item['frame_found'] = bool(fr)
                    item['frame_url'] = fr.url if fr else None
                    store.emit(kind='game_open', game=gid, frame_url=item['frame_url'], purpose='a4_period_readonly')
                    if not fr:
                        item['error'] = 'game frame not found'
                        continue
                    # 等游戏自己的 GetBetData/GetLatestDrawResult 首轮请求先落证据，再补两条慢速只读 fetch。
                    page.wait_for_timeout(2600)
                    jobs = [
                        {'key': 'GetLatestDrawResult', 'path': '/App/GetLatestDrawResult?Ajax=1'},
                        {'key': 'GetBetData', 'path': '/Bet/GetBetData'},
                        {'key': 'GetDrawResults-%s' % args.date, 'path': '/App/GetDrawResults?date=%s&periodno=' % args.date},
                    ]
                    rows = fr.evaluate(FETCH_READ_ONLY, jobs)
                    item['fetches'] = rows
                    store.emit(kind='a4_fetch_batch', game=gid, result=rows)
                    # 游戏会话创建/切换很容易被原站风控误判，保持低速。
                    page.wait_for_timeout(4200)
                except Exception as e:
                    item['error'] = repr(e)[:240]
                    store.emit(kind='game_error', game=gid, error=repr(e)[:240], purpose='a4_period_readonly')
                    page.wait_for_timeout(2500)

            result['finished_at'] = datetime.datetime.now().isoformat(timespec='seconds')
            store.save_json('a4-period-fetch-status', result)
        except rec.EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            print('入口 IP 已锁定，已终止且不自动重试', flush=True)
            return 3
        finally:
            if logged_in and page is not None:
                rec.logout(page, store)
            try:
                if ctx: ctx.close()
                if browser: browser.close()
            except Exception:
                pass
    store.emit(kind='done', purpose='a4_period_readonly')
    print(json.dumps({'out': str(outdir), 'games': len(result['games'])}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
