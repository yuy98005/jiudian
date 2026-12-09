#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 profit_report 真实只读取证（C1）。

风控：一次登录、低频等待、只点查询/报表下钻链接，不点任何保存/删除/写操作；
结束正常登出 shell。凭据只从 /opt/ops/secrets/daxin.env 读取。
"""
import argparse
import datetime
import json
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import real_evidence_capture as base

ENDPOINTS = [
    '/ProfitReport/GetInit',
    '/ProfitReport/GetPeriodData',
    '/ProfitReport/GetReportSummary',
    '/ProfitReport/GetLedgerSummary',
    '/ProfitReport/GetReportMemberSummary',
    '/ProfitReport/GetReportBetDetail',
    '/Report/GetContributionSummery',
]


def norm_path(url):
    path = urllib.parse.urlsplit(url).path
    if '/(S(' in path:
        # cookieless session 段可能在任意位置，只保留 /App 或接口本体。
        import re
        path = re.sub(r'^/\(S\([^)]*\)\)', '', path)
    return path


def qs_replace(qs, **updates):
    pairs = urllib.parse.parse_qsl(qs, keep_blank_values=True)
    out = []
    seen = set()
    for k, v in pairs:
        if k in updates:
            v = str(updates[k]); seen.add(k)
        out.append((k, v))
    for k, v in updates.items():
        if k not in seen:
            out.append((k, str(v)))
    return urllib.parse.urlencode(out)


def shell_hash(page):
    try:
        return page.evaluate('() => (window.G && G.util && G.util.getHash) ? G.util.getHash() : decodeURIComponent(location.hash)')
    except Exception:
        return ''


def page_snapshot(page, store, name):
    try:
        html = page.content()
        store.save_page(name, html)
    except Exception:
        pass
    store.shot(page, name)
    try:
        data = page.evaluate('''() => {
          const m = document.querySelector('#main');
          const txt = m ? (m.innerText || '') : document.body.innerText || '';
          const links = [...document.querySelectorAll('#main tbody a')].map(a => ({
            cls: a.className || '', text: (a.innerText || '').trim(),
            param: a.getAttribute('param') || '', recordcount: a.getAttribute('recordcount') || ''
          }));
          return {hash: location.hash, decoded_hash: (window.G && G.util && G.util.getHash) ? G.util.getHash() : decodeURIComponent(location.hash),
                  textlen: txt.length, text: txt.slice(0, 700), links: links,
                  template_error: txt.includes('Template Error')};
        }''')
    except Exception as e:
        data = {'error': repr(e)}
    store.save_json(name + '-state', data)
    return data


def click_first_tbody_link(page, class_part):
    return page.evaluate('''(cls) => {
      const arr = [...document.querySelectorAll('#main tbody a')].filter(a => (a.className || '').includes(cls));
      if (!arr.length) return false;
      arr[0].click();
      return true;
    }''', class_part)


def set_hash_and_wait(page, store, hash_text, name, wait_ms=6500):
    page.evaluate('h => window.G && G.util && G.util.setHash(h)', hash_text)
    page.wait_for_timeout(wait_ms)
    store.emit(kind='nav', name=name, hash=hash_text)
    return page_snapshot(page, store, name)


def drill(page, store, flow_name, class_part, max_steps=5):
    rows = []
    for depth in range(max_steps):
        state = page_snapshot(page, store, '%s-depth%d' % (flow_name, depth))
        rows.append({'depth': depth, 'hash': state.get('decoded_hash') or state.get('hash'),
                     'textlen': state.get('textlen'), 'links': state.get('links', [])[:8]})
        text = state.get('text') or ''
        # detail 已到注单层；继续点会进入玩法明细弹窗，不属于本工单。
        if '注单ID' in text and '下注金额' in text:
            rows[-1]['stop'] = 'bet_detail_reached'
            break
        try:
            clicked = click_first_tbody_link(page, class_part)
        except Exception as e:
            rows[-1]['stop'] = 'click_error:' + repr(e)[:120]
            break
        if not clicked:
            rows[-1]['stop'] = 'no_drill_link'
            break
        store.emit(kind='drill_click', flow=flow_name, depth=depth, class_part=class_part)
        page.wait_for_timeout(6500)
    store.save_json(flow_name + '-drill-summary', rows)
    return rows


def summarize_bodies(outdir):
    outdir = Path(outdir)
    hits = {ep: [] for ep in ENDPOINTS}
    for line in (outdir/'index.jsonl').read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get('kind') != 'response':
            continue
        path = norm_path(rec.get('url') or '')
        for ep in ENDPOINTS:
            if path == ep or path.endswith(ep):
                item = {'url_path': path, 'status': rec.get('status'), 'sha256': rec.get('sha256'),
                        'bytes': rec.get('bytes'), 'method': rec.get('method'), 'phase': rec.get('phase'),
                        'url_query': urllib.parse.urlsplit(rec.get('url') or '').query[:500]}
                fp = outdir / 'bodies' / (rec.get('sha256') or '')
                if fp.exists() and fp.is_file():
                    raw = fp.read_bytes()
                    try:
                        txt = raw.decode('utf-8', errors='replace')
                        obj = json.loads(txt)
                        item['json_status'] = obj.get('Status')
                        data = obj.get('Data')
                        item['data_type'] = type(data).__name__
                        if isinstance(data, dict):
                            item['data_keys'] = sorted(data.keys())[:120]
                            rows = data.get('DataList')
                            if isinstance(rows, list):
                                item['data_list_len'] = len(rows)
                                if rows and isinstance(rows[0], dict):
                                    item['first_row_keys'] = sorted(rows[0].keys())[:160]
                            for key in ('Games', 'Periods'):
                                if isinstance(data.get(key), list):
                                    item[key.lower() + '_len'] = len(data[key])
                        elif isinstance(data, str):
                            item['data_text'] = data[:200]
                    except Exception:
                        item['body_prefix'] = raw[:120].decode('utf-8', errors='replace')
                hits[ep].append(item)
    summary = {'generated_by': 'tools/real_agent_profit_report_capture.py', 'endpoints': hits}
    (outdir/'maps/profit-report-endpoint-summary.json').write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--days', type=int, default=7)
    args = ap.parse_args()
    outdir = Path(args.out)
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    end = datetime.date.today()
    start = end - datetime.timedelta(days=max(1, args.days) - 1)
    store.emit(kind='plan', ticket='C1', module='profit_report', start=str(start), end=str(end), readonly=True)
    result = {'out': str(outdir), 'login': False, 'errors': []}
    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = base.login_flow(p, store, 'agent', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            result['login'] = logged_in
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
            else:
                page.wait_for_timeout(3500)
                # 父报表页：真实 GetInit + 游戏清单/期数辅助接口。
                parent = set_hash_and_wait(page, store, '#!profit_report', 'profit-report-parent')
                # 覆盖默认“今天”为最近 N 天，只提交一次查询。
                page.evaluate('''([start,end]) => {
                  const arr = document.querySelectorAll('#main .datepicker');
                  if (arr[0]) arr[0].value = start;
                  if (arr[1]) arr[1].value = end;
                }''', [str(start), str(end)])
                page.wait_for_timeout(1200)
                page.eval_on_selector('#main input[type="submit"]', 'e => e.click()')
                store.emit(kind='report_query_submit', start=str(start), end=str(end))
                page.wait_for_timeout(8500)
                first = page_snapshot(page, store, 'profit-report-list-total')
                h = first.get('decoded_hash') or ''
                qs = h.split('?', 1)[1] if '?' in h else ''
                if not qs:
                    qs = urllib.parse.urlencode({
                        'startDate': str(start), 'endDate': str(end), 'reportType': '0', 'settleStatus': '1',
                        'start': str(start), 'end': str(end),
                        'gameIds': '2001,2002,2003,2102,2103,2202,2203,2300,2301',
                        'backendIds': '', 'EnabledProfitReportStatus': '0',
                    })
                    store.emit(kind='query_fallback_used', query=qs)
                store.save_json('profit-report-base-query', {'hash': h, 'query': qs})
                # 总账真实下钻：list -> member_summary/detail（有数据时）。
                drill(page, store, 'profit-report-total', 'fn-view-report')
                page.wait_for_timeout(2500)

                # 分类账：初始页 + 点击分类下钻，目标是 larger/detail 的真实路径。
                ledger_qs = qs_replace(qs, reportType='1')
                set_hash_and_wait(page, store, '#!profit_report.ledger?' + ledger_qs, 'profit-report-ledger')
                drill(page, store, 'profit-report-ledger', 'fn-view-ledger')
                page.wait_for_timeout(2500)

                # 我的占成：模板 list-myhold + GetReportSummary(reportType=3)。
                myhold_qs = qs_replace(qs, reportType='3')
                set_hash_and_wait(page, store, '#!profit_report.myhold|list?' + myhold_qs, 'profit-report-myhold')
                drill(page, store, 'profit-report-myhold', 'fn-view-myhold', max_steps=4)
                page.wait_for_timeout(2500)

                # 贡献度：独立 endpoint /Report/GetContributionSummery。
                contribution_qs = qs_replace(qs, reportType='7')
                set_hash_and_wait(page, store, '#!profit_report.contribution?' + contribution_qs, 'profit-report-contribution')
                drill(page, store, 'profit-report-contribution', 'fn-view-contribution', max_steps=3)
        except base.EntryIpLocked as e:
            result['errors'].append('ip_locked:' + str(e))
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
        except Exception as e:
            result['errors'].append(repr(e))
            store.emit(kind='fatal_error', error=repr(e)[:300])
        finally:
            if logged_in and page is not None:
                base.logout(page, store)
            try:
                if ctx: ctx.close()
                if browser: browser.close()
            except Exception:
                pass
    summary = summarize_bodies(outdir)
    result['endpoint_counts'] = {k: len(v) for k, v in summary['endpoints'].items()}
    store.emit(kind='done', responses=store.count, endpoint_counts=result['endpoint_counts'], errors=result['errors'])
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
