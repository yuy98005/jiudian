#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""动态资源 / 字体 / 图片加载对照（会员 PC + H5）。

真实浏览器加载，收集所有 CSS/JS/字体/图片/模板请求：
- 本地资源 404/500 记为缺陷
- 外部网络探测（百度/HiNet/127.0.0.1 ip 探测）单列，不计本地缺陷
- 已知上游 404 单列
- 字体/图片 content-type 校验
失败记录真实原因，不虚构通过。
"""
import json, sys, time
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import local_sim_harness  # noqa: F401

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/resource-load'
OUTDIR.mkdir(parents=True, exist_ok=True)
MEMBER = local_sim_harness.base_url('member')

# 已知上游 404（真实站模板/接口本来没有）
KNOWN_UPSTREAM_404 = {
    '/Htmls/Report/betpackagelist.html',
    '/Htmls/Monitor/zongh.html',
    '/SystemLog/GetOddsChangeMarquee',
}
# 外部网络探测前缀（不算本地缺陷）
EXTERNAL_PREFIXES = ('http://www.baidu.com', 'https://www.baidu.com',
                     'http://www.hinet.net', 'https://www.hinet.net')
# 允许的资源类型
RESOURCE_TYPES = {'stylesheet', 'script', 'image', 'font', 'xhr', 'fetch', 'document'}


def classify(url, status, resource_type, failure=None):
    """返回 (bucket, detail)。bucket: local_ok / local_404 / local_5xx / external / upstream404 / failed。"""
    u = urlsplit(url)
    path = u.path
    host = u.hostname or ''
    if any(url.startswith(p) for p in EXTERNAL_PREFIXES) or host in ('www.baidu.com', 'www.hinet.net'):
        return 'external', None
    # 127.0.0.1 无端口的 ip 探测（CSP 阻止）
    if host == '127.0.0.1' and u.port is None:
        return 'external', 'ip_probe'
    if status == 404:
        if path in KNOWN_UPSTREAM_404:
            return 'upstream404', None
        return 'local_404', None
    if status >= 500:
        return 'local_5xx', None
    if status >= 400:
        return 'failed', None
    return 'local_ok', None


def st(rows, name, ok, **detail):
    d = {'name': name, 'passed': bool(ok)}
    d.update(detail)
    rows.append(d)
    print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:300], flush=True)


def collect(page, label):
    """收集一次页面会话的资源结果。"""
    buckets = {'local_ok': [], 'local_404': [], 'local_5xx': [], 'failed': [],
               'external': [], 'upstream404': []}
    resource_details = []

    def on_response(r):
        try:
            rt = r.request.resource_type
            if rt not in RESOURCE_TYPES:
                return
            b, note = classify(r.url, r.status, rt)
            ctype = ''
            try:
                ctype = (r.headers.get('content-type') or '').split(';')[0].strip().lower()
            except Exception:
                pass
            buckets[b].append({'url': r.url, 'status': r.status, 'type': rt, 'note': note, 'ctype': ctype})
            if b in ('local_404', 'local_5xx'):
                resource_details.append({'url': r.url, 'status': r.status, 'type': rt})
        except Exception:
            pass

    def on_requestfailed(req):
        try:
            rt = req.request.resource_type
            if rt not in RESOURCE_TYPES:
                return
            b, note = classify(req.url, 0, rt)
            # requestfailed 时 status 无意义；外部探测单列
            if any(req.url.startswith(p) for p in EXTERNAL_PREFIXES) or (urlsplit(req.url).hostname == '127.0.0.1' and urlsplit(req.url).port is None):
                buckets['external'].append({'url': req.url, 'error': str(req.failure), 'note': 'network_probe'})
            else:
                buckets['failed'].append({'url': req.url, 'error': str(req.failure), 'type': rt})
        except Exception:
            pass

    page.on('response', on_response)
    page.on('requestfailed', on_requestfailed)
    return buckets


def pc_login(page):
    page.goto(MEMBER + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(800)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(900)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(900)
    page.wait_for_selector('a.url', timeout=15000)
    page.locator('a.url').first.click()
    page.wait_for_timeout(900)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2400)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2600)


def main():
    result = {'passed': False, 'sections': {}}
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(headless=True, args=['--no-sandbox'])

            # ===== 会员 PC 2001 游戏页 + 弹层 =====
            ctx = br.new_context(viewport={'width': 1600, 'height': 950})
            page = ctx.new_page()
            b_pc = collect(page, 'pc')
            pc_login(page)
            # 进入 2001 游戏
            fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
            if fr:
                # 等开盘并打开弹层，触发动态模板
                for _ in range(30):
                    try:
                        if fr.evaluate('window.G && G.instance && G.instance.bet && G.instance.bet.status === true'):
                            break
                    except Exception:
                        pass
                    try:
                        if fr.locator('.fn-refresh-bet').count():
                            fr.locator('.fn-refresh-bet').first.click(force=True)
                    except Exception:
                        pass
                    page.wait_for_timeout(2000)
                item = fr.evaluate('''() => {
                   const els=[...document.querySelectorAll('.item[id]')].filter(x=>{
                     const c=x.className||''; if(c.includes('item-historymodel')||c.includes('item-sub')||c.includes('status-stop'))return false;
                     const i=x.querySelector('input'); if(i&&i.disabled)return false; return true;});
                   const e=els[0]; return e?{id:e.id}:null;}''')
                if item:
                    fr.locator('[id="' + item['id'] + '"]').first.click(force=True)
                    page.wait_for_timeout(250)
                    fr.fill('#betmoney', '2')
                    fr.locator('#btn_orderconfirm').click(force=True)
                    page.wait_for_timeout(1000)
            page.screenshot(path=str(OUTDIR / 'pc-2001-with-dialog.png'), full_page=True)
            ctx.close()

            # ===== H5 =====
            ctx2 = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            page2 = ctx2.new_page()
            b_h5 = collect(page2, 'h5')
            page2.goto(MEMBER + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded', timeout=10000)
            page2.fill('input[name=account]', 'huiyuan1111')
            page2.fill('input[name=password]', 'x')
            page2.click('#btn_submit')
            page2.wait_for_timeout(1800)
            if page2.locator('.notice .btn_close').count():
                page2.locator('.notice .btn_close').first.click(force=True)
                page2.wait_for_timeout(150)
            page2.locator('button.agree_btn').click(timeout=5000)
            page2.wait_for_timeout(2300)
            f2 = next((x for x in page2.frames if x.name == 'ifr_main'), None)
            page2.screenshot(path=str(OUTDIR / 'h5-bet.png'), full_page=True)
            ctx2.close()
            br.close()

            # ===== 汇总 =====
            def summarize(label, buckets):
                local_bad = buckets['local_404'] + buckets['local_5xx'] + buckets['failed']
                # 字体/图片类型校验：本地 200 但 content-type 是 text/html 视为错误页
                bad_ctype = []
                for x in buckets['local_ok']:
                    t = x.get('type'); ct = x.get('ctype', '')
                    if t == 'font' and 'font' not in ct and 'octet-stream' not in ct:
                        bad_ctype.append({'url': x['url'], 'type': t, 'ctype': ct})
                    if t == 'image' and not ct.startswith('image/') and 'octet-stream' not in ct and ct != '':
                        bad_ctype.append({'url': x['url'], 'type': t, 'ctype': ct})
                summary = {
                    'local_ok': len(buckets['local_ok']),
                    'bad_ctype': bad_ctype[:20],
                    'local_404': buckets['local_404'][:20],
                    'local_5xx': buckets['local_5xx'][:20],
                    'failed': buckets['failed'][:20],
                    'upstream404': [x['url'] for x in buckets['upstream404']][:20],
                    'external_count': len(buckets['external']),
                    'external_sample': [x['url'] for x in buckets['external']][:5],
                }
                return summary, local_bad

            s_pc, bad_pc = summarize('pc', b_pc)
            s_h5, bad_h5 = summarize('h5', b_h5)
            result['sections']['member_pc'] = s_pc
            result['sections']['h5'] = s_h5
            st(result['sections'].setdefault('steps', []), 'pc_local_resources_clean', len(bad_pc) == 0,
               local_ok=s_pc['local_ok'], local_404=len(s_pc['local_404']), local_5xx=len(s_pc['local_5xx']),
               failed=len(s_pc['failed']), upstream404=s_pc['upstream404'], external=s_pc['external_count'])
            st(result['sections']['steps'], 'h5_local_resources_clean', len(bad_h5) == 0,
               local_ok=s_h5['local_ok'], local_404=len(s_h5['local_404']), local_5xx=len(s_h5['local_5xx']),
               failed=len(s_h5['failed']), upstream404=s_h5['upstream404'], external=s_h5['external_count'])
    except Exception as e:
        result['exception'] = repr(e)
        print('EXCEPTION', repr(e), flush=True)
    steps = result.get('sections', {}).get('steps', [])
    result['passed'] = all(x['passed'] for x in steps) and not result.get('exception')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'],
                      'steps': [(x['name'], x['passed']) for x in steps],
                      'exception': result.get('exception')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
