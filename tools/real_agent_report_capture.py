#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理 shell 报表 report 真实只读取证。

范围严格限制在普通业务报表：
- 顶部“报表”真实点击 -> 查询总账 -> 沿列表/会员/日期链路下钻到 report.detail；
- 用同一查询参数低频探测 reportType=11 的 report.discount / report.discount_detail；
- 不点击保存/删除/下注/提交类写操作，不扫描敏感配置模块；失败不重试。
"""
import argparse
import json
import re
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import real_evidence_capture as base

REPORT_ENDPOINTS = (
    '/Report/GetReportLimitDays',
    '/Report/GetCompanyGames',
    '/Report/GetPeriodData',
    '/Report/GetReportSummary',
    '/Report/GetReportMemberSummary',
    '/Report/GetReportBetDetail',
    '/Report/GetReportDiscountSummary',
    '/Report/GetReportDiscountMemberSummary',
    '/Report/GetReportDiscountBetDetail',
)
WRITE_RE = re.compile(r'(Update|Create|Delete|Save|Add|DoBet|FastOpen|Close|Set)', re.I)


def click_report_nav(page, store):
    navs = page.eval_on_selector_all(
        '#nav a',
        "as => as.map((a,idx)=>({idx,text:(a.innerText||'').trim(),href:a.getAttribute('href')||'',name:a.getAttribute('name')||''}))",
    )
    store.save_json('report-shell-nav', navs)
    hit = None
    for n in navs:
        if n.get('text') == '报表' or n.get('name') == 'report' or n.get('href') == '#!report':
            hit = n
            break
    if not hit:
        raise RuntimeError('report nav not found')
    page.eval_on_selector_all(
        '#nav a',
        '(as,idx)=>{const e=as[idx];if(window.jQuery)window.jQuery(e).click();else e.click()}',
        hit['idx'],
    )
    page.wait_for_timeout(6500)
    store.emit(kind='report_nav_clicked', nav=hit, url=page.url)
    store.save_page('report-home-rendered', page.content())
    store.shot(page, 'report-home')


def submit_report_query(page, store):
    count = page.locator('#report input[type="submit"]').count()
    store.emit(kind='report_query_submit_count', count=count)
    if not count:
        raise RuntimeError('report submit button not found')
    page.eval_on_selector(
        '#report input[type="submit"]',
        'e=>window.jQuery?window.jQuery(e).click():e.click()',
    )
    page.wait_for_timeout(8500)
    store.save_page('report-summary-rendered', page.content())
    store.shot(page, 'report-summary')
    h = page.evaluate('location.hash')
    store.emit(kind='report_query_done', hash=h, url=page.url)
    return h


def visible_report_links(page):
    try:
        return page.eval_on_selector_all(
            'tbody a.fn-view-report',
            "as => as.map((a,idx)=>({idx,text:(a.innerText||'').trim(),param:a.getAttribute('param')||'',recordcount:a.getAttribute('recordcount')||'',cls:a.className||''}))",
        )
    except Exception:
        return []


def link_score(link):
    rc = link.get('recordcount') or ''
    if not rc:
        try:
            p = json.loads(link.get('param') or '{}')
            rc = str(p.get('RecordCount') or '')
        except Exception:
            rc = ''
    try:
        n = int(float(rc))
    except Exception:
        n = 0
    # 有注数优先；否则仍取第一行，因为空/零行也能证明层级 schema。
    return (1 if n > 0 else 0, n)


def drill_to_detail(page, store, prefix, detail_marker):
    chain = []
    seen = set()
    for depth in range(1, 8):
        h = page.evaluate('location.hash')
        chain.append({'depth': depth - 1, 'hash': h, 'links': visible_report_links(page)})
        store.emit(kind=prefix + '_drill_state', depth=depth - 1, hash=h)
        if detail_marker in h:
            store.save_page(prefix + '-detail-rendered', page.content())
            store.shot(page, prefix + '-detail')
            return {'reached': True, 'chain': chain, 'hash': h}
        if h in seen:
            chain.append({'depth': depth, 'error': 'hash_loop', 'hash': h})
            break
        seen.add(h)
        links = visible_report_links(page)
        if not links:
            chain.append({'depth': depth, 'error': 'no_drill_link', 'hash': h})
            break
        choice = sorted(links, key=link_score, reverse=True)[0]
        store.emit(kind=prefix + '_drill_click', depth=depth, choice=choice, hash_before=h)
        page.eval_on_selector_all(
            'tbody a.fn-view-report',
            '(as,idx)=>{const e=as[idx];if(window.jQuery)window.jQuery(e).click();else e.click()}',
            choice['idx'],
        )
        page.wait_for_timeout(7000)
        store.save_page('%s-drill-%d-rendered' % (prefix, depth), page.content())
    h = page.evaluate('location.hash')
    chain.append({'depth': 'final', 'hash': h, 'reached': detail_marker in h})
    store.save_page(prefix + '-final-rendered', page.content())
    store.shot(page, prefix + '-final')
    return {'reached': detail_marker in h, 'chain': chain, 'hash': h}


def query_from_summary_hash(summary_hash):
    hs = urllib.parse.unquote(summary_hash or '')
    if '?' not in hs:
        return ''
    q = hs.split('?', 1)[1]
    # location.hash 有时会把 ?/& 百分号编码；统一解码后再重组，避免双重编码。
    q = urllib.parse.unquote(q)
    parts = urllib.parse.parse_qsl(q, keep_blank_values=True)
    out = []
    has_type = False
    for k, v in parts:
        if k == 'reportType':
            v = '11'
            has_type = True
        out.append((k, v))
    if not has_type:
        out.append(('reportType', '11'))
    return urllib.parse.urlencode(out)


def open_discount(page, store, summary_hash):
    query = query_from_summary_hash(summary_hash)
    if not query:
        return {'opened': False, 'error': 'summary_hash_has_no_query', 'summary_hash': summary_hash}
    target = '#!report.discount?' + query
    store.emit(kind='report_discount_open', target=target)
    page.evaluate('h => window.G && G.util && G.util.setHash(h)', target)
    page.wait_for_timeout(8000)
    store.save_page('report-discount-rendered', page.content())
    store.shot(page, 'report-discount')
    return {'opened': True, 'target': target, 'hash': page.evaluate('location.hash')}


def endpoint_key(url):
    path = urllib.parse.urlsplit(url).path
    path = re.sub(r'^/\(S\([^)]*\)\)', '', path)
    for ep in REPORT_ENDPOINTS:
        if path == ep:
            return ep
    return None


def summarize_responses(store):
    found = {}
    write_noise = []
    idx = store.outdir / 'index.jsonl'
    if idx.exists():
        for line in idx.read_text(encoding='utf-8', errors='ignore').splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            url = rec.get('url') or ''
            if rec.get('kind') == 'response' and WRITE_RE.search(url):
                write_noise.append({'url': url, 'status': rec.get('status')})
            if rec.get('kind') != 'response':
                continue
            ep = endpoint_key(url)
            if not ep:
                continue
            item = dict(rec)
            body = None
            bf = rec.get('body_file')
            if bf:
                fp = store.outdir / bf
                if fp.exists():
                    raw = fp.read_bytes()
                    try:
                        body = json.loads(raw.decode('utf-8-sig'))
                    except Exception:
                        body = None
                    item['body_json'] = body
            found.setdefault(ep, []).append(item)
    summary = {
        'endpoint_counts': {ep: len(rows) for ep, rows in sorted(found.items())},
        'endpoints': found,
        'write_noise_count': len(write_noise),
        'write_noise': write_noise[:20],
    }
    store.save_json('report-response-summary', summary)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    outdir = Path(args.out)
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    result = {'passed': False, 'steps': [], 'write_operation_expected': False}
    store.emit(kind='plan', module='agent.report.c2', readonly=True, endpoints=list(REPORT_ENDPOINTS))
    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = base.login_flow(p, store, 'agent', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            result['steps'].append({'name': 'login', 'logged_in': logged_in, 'url': page.url})
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
            else:
                page.wait_for_timeout(3000)
                click_report_nav(page, store)
                summary_hash = submit_report_query(page, store)
                result['summary_hash'] = summary_hash
                result['steps'].append({'name': 'summary_query', 'hash': summary_hash})
                detail = drill_to_detail(page, store, 'report', 'report.detail')
                result['normal_detail'] = detail
                # 回到汇总查询结果后，用相同 filter 探测退水报表；这仍是 GET 只读报表请求。
                try:
                    page.evaluate('h => window.G && G.util.setHash(h)', summary_hash)
                    page.wait_for_timeout(4500)
                except Exception:
                    pass
                discount_open = open_discount(page, store, summary_hash)
                result['discount_open'] = discount_open
                discount_detail = drill_to_detail(page, store, 'discount', 'report.discount_detail')
                result['discount_detail'] = discount_detail
        except base.EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            result['fatal_abort'] = 'ip_locked'
        except (base.EntrySubmitFailed, base.LoginAborted) as e:
            store.emit(kind='fatal_abort', reason=e.state, error=str(e))
            result['fatal_abort'] = e.state
        except Exception as e:
            store.emit(kind='fatal_abort', reason='exception', error=repr(e)[:240])
            result['fatal_abort'] = repr(e)
        finally:
            if logged_in and page is not None and not store.session.get('logged_out'):
                base.logout(page, store)
            try:
                if ctx:
                    ctx.close()
                if browser:
                    browser.close()
            except Exception:
                pass
    response_summary = summarize_responses(store)
    result['response_summary'] = {
        'endpoint_counts': response_summary.get('endpoint_counts'),
        'write_noise_count': response_summary.get('write_noise_count'),
    }
    normal_ok = bool((result.get('normal_detail') or {}).get('reached'))
    discount_ep = '/Report/GetReportDiscountSummary'
    detail_eps = '/Report/GetReportBetDetail'
    discount_detail_ep = '/Report/GetReportDiscountBetDetail'
    result['passed'] = bool(response_summary.get('endpoints', {}).get('/Report/GetReportSummary'))
    result['normal_detail_reached'] = normal_ok
    result['discount_endpoints_seen'] = {
        'summary': discount_ep in response_summary.get('endpoints', {}),
        'detail': discount_detail_ep in response_summary.get('endpoints', {}),
        'normal_detail': detail_eps in response_summary.get('endpoints', {}),
    }
    (outdir / 'capture-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    store.emit(kind='done', responses=store.count, passed=result['passed'])
    printable = dict(result)
    printable.pop('response_summary', None)
    print(json.dumps({'out': str(outdir), 'responses': store.count, 'result': printable}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
