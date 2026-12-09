#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理 notice.notice 真实站低速单次只读取证。

只登录、导航到公告列表、读取 DOM/截图/响应体并登出；不点击新增/修改/删除，
不调用任何写端点，不重试登录。凭据只由 real_evidence_capture 从 secret 文件读取。
"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

import real_evidence_capture as base

OUT_DEFAULT = '/opt/workspaces/other-project/capture-evidence/agent-notice-readonly-20261209'


def frame_probe(fr):
    try:
        return fr.evaluate('''() => ({
            hasG: typeof G !== 'undefined',
            hasSetHash: typeof G !== 'undefined' && !!(G.util && G.util.setHash),
            hash: location.hash,
            gameId: (window.Global && Global.GameId) || 0,
            privileges: (window.Global && Global.Privileges) || {},
            textLen: document.body ? document.body.innerText.length : 0
        })''')
    except Exception:
        return None


def close_popups(page):
    for _ in range(3):
        try:
            if not page.locator('.layui-layer:visible').count():
                break
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(timeout=1200)
            page.wait_for_timeout(600)
        except Exception:
            break


def main():
    outdir = Path(OUT_DEFAULT)
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    store.emit(kind='plan', module='notice.notice', readonly=True, writes=False, mode='single_low_speed_capture')
    result = {'passed': False, 'steps': []}
    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = base.login_flow(p, store, 'agent', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            result['steps'].append({'name': 'login', 'passed': logged_in, 'url': page.url})
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
            else:
                page.wait_for_timeout(4500)
                close_popups(page)
                base.frame_dump(page, store, 'agent-notice-shell-open')
                store.shot(page, 'agent-shell-before-notice')

                probes = []
                target = None
                for fr in page.frames:
                    pr = frame_probe(fr)
                    if pr:
                        probes.append({'url': fr.url, 'name': fr.name, **pr})
                        if pr.get('hasSetHash') and target is None:
                            target = fr
                store.save_json('notice-frame-probes', probes)
                result['steps'].append({'name': 'shell_hash_controller_found', 'passed': target is not None,
                                        'frames': [{'name': x.get('name'), 'hasSetHash': x.get('hasSetHash'), 'gameId': x.get('gameId')} for x in probes]})
                if target is None:
                    store.emit(kind='fatal_abort', reason='no_hash_controller')
                else:
                    target.evaluate('() => G.util.setHash("#!notice.notice")')
                    store.emit(kind='step', step='notice_hash_set')
                    # 原站模板 + XHR 低速单次等待；不轮询重试。
                    page.wait_for_timeout(8000)
                    target = next((f for f in page.frames if f == target), target)
                    html = target.content()
                    store.save_page('agent-notice-notice-rendered', html)
                    store.shot(page, 'agent-notice-list-real')
                    summary = target.evaluate('''() => {
                      const root = document.querySelector('#notice') || document.body;
                      const rows=[...document.querySelectorAll('#notice #tbody tr')].map(tr=>({
                        cells:[...tr.querySelectorAll('td')].map(td=>(td.innerText||'').trim()),
                        edit:!!tr.querySelector('.fn-edit'), copy:!!tr.querySelector('.fn-copy'), remove:!!tr.querySelector('.fn-remove')
                      }));
                      return {
                        hash: location.hash,
                        privileges: (window.Global && Global.Privileges) || {},
                        rowCount: rows.length,
                        rows: rows.slice(0,12),
                        addCount: document.querySelectorAll('#notice .fn-add').length,
                        text: (root.innerText||'').slice(0,1800)
                      };
                    }''')
                    store.save_json('notice-page-summary', summary)
                    ok = summary.get('rowCount', 0) >= 1 and '公告详情' in (summary.get('text') or '')
                    result['steps'].append({'name': 'notice_list_rendered', 'passed': ok,
                                            'rowCount': summary.get('rowCount'), 'hash': summary.get('hash'),
                                            'notifyUpdate': (summary.get('privileges') or {}).get('NotifyUpdate'),
                                            'addCount': summary.get('addCount'), 'rows': summary.get('rows')[:3]})
                    result['summary'] = summary
        except base.EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            result['steps'].append({'name': 'entry_not_ip_locked', 'passed': False, 'error': str(e)})
        except Exception as e:
            store.emit(kind='fatal_abort', reason='exception', error=repr(e)[:180])
            result['steps'].append({'name': 'exception_free', 'passed': False, 'error': repr(e)[:180]})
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
    # 汇总真实 Notice 响应，便于后续 builder/test 直接消费。
    responses = []
    for line in (outdir/'index.jsonl').read_text(encoding='utf-8').splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get('kind') == 'response' and '/Notice/' in e.get('url', ''):
            body = None
            sha = e.get('sha256')
            if sha:
                fp = outdir/'bodies'/sha
                if fp.exists():
                    try:
                        body = json.loads(fp.read_text(encoding='utf-8'))
                    except Exception:
                        body = None
            responses.append({'url': e.get('url'), 'status': e.get('status'), 'bytes': e.get('bytes'),
                              'sha256': sha, 'body_json': body})
    summary = {'responses': responses, 'steps': result.get('steps'), 'passed': bool(result.get('steps')) and all(x.get('passed') for x in result['steps'] if x.get('name') != 'exception_free')}
    # 关键要求：必须有 GetNoticeList 200 JSON，且不是安全码 HTML。
    gl = [x for x in responses if '/Notice/GetNoticeList' in (x.get('url') or '')]
    summary['get_notice_list_success'] = bool(gl and gl[-1].get('status') == 200 and isinstance(gl[-1].get('body_json'), dict) and gl[-1]['body_json'].get('Status') == 1)
    summary['passed'] = bool(summary['passed'] and summary['get_notice_list_success'])
    store.save_json('notice-real-summary', summary)
    store.emit(kind='done', responses=store.count, passed=summary['passed'])
    print(json.dumps({'out': str(outdir), 'responses': store.count, 'passed': summary['passed'],
                      'get_notice_list_success': summary['get_notice_list_success'],
                      'steps': [(x.get('name'), x.get('passed')) for x in result.get('steps', [])]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
