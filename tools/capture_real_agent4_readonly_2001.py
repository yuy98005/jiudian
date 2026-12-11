#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实站代理 PC 2001 只读对照：zk41665422/二级代理。

只执行登录、菜单导航、账户筛选输入、即时注单盘口切换、行内详情打开/关闭和登出；
不点保存/提交/停用/开户/退水等写操作。凭据只从 secrets 文件读取，不打印、不落明文。
"""
import json
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import real_evidence_capture as rec  # noqa: E402

OUTROOT = ROOT / 'capture-evidence'
SECRET_FILE = Path('/opt/ops/secrets/daxin.env')


def secret(key):
    for line in SECRET_FILE.read_text(encoding='utf-8').splitlines():
        if line.startswith(key + '='):
            return line.split('=', 1)[1].strip()
    return ''


def clean_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        path = u.path
        # 证据只需要接口与 query；cookieless 会话 token 不复制到汇总。
        path = path.replace('/(S(' + urllib.parse.unquote(path.split('/(S(', 1)[1].split(')', 1)[0]) + '))', '/(S(x))') if '/(S(' in path else path
        return path + (('?' + u.query) if u.query else '')
    except Exception:
        return url


def step(store, result, name, **kw):
    row = {'step': name, 'ts': time.strftime('%Y-%m-%d %H:%M:%S')}
    row.update(kw)
    result.setdefault('steps', []).append(row)
    store.emit(kind='step', **row)
    print('STEP', name, json.dumps({k: v for k, v in kw.items() if k not in ('text', 'body_text')}, ensure_ascii=False)[:1200], flush=True)


def frame_main(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def shell_summary(page):
    navs = page.eval_on_selector_all('#nav a', """as=>as.map(a=>({text:(a.innerText||'').trim(),name:a.getAttribute('name')||'',href:a.getAttribute('href')||'',visible:!!(a.offsetWidth||a.offsetHeight)}))""")
    return {
        'url': page.url,
        'global': page.evaluate('()=>({Level:window.Global&&Global.Level,Account:window.Global&&Global.Account,MainAccount:window.Global&&Global.MainAccount,UseSafePassword:window.Global&&Global.UseSafePassword,IsSubAccount:window.Global&&Global.IsSubAccount})'),
        'navs': navs,
        'user_line': page.evaluate('''()=>{const els=[...document.querySelectorAll('body *')].filter(e=>e.children.length<3&&(e.innerText||'').includes('退出')); return (els[0]&&els[0].innerText||'').trim().slice(0,200)}'''),
        'body_start': page.locator('body').inner_text()[:1200],
    }


def account_summary(fr):
    if not fr:
        return {'error': 'ifr_main missing'}
    return fr.evaluate('''()=>{
      const txt=e=>(e&&e.innerText||'').trim().replace(/\s+/g,' ');
      const form=document.querySelector('form');
      const fv={};
      if(form) [...form.elements].forEach(e=>{if(e.name) fv[e.name]=e.value});
      const rows=[...document.querySelectorAll('#tbody tr')].filter(tr=>tr.querySelector('td')).map(tr=>{
        const tds=[...tr.querySelectorAll('td')].map(txt);
        return {text:txt(tr).slice(0,500),cells:tds.slice(0,20),html:tr.innerHTML.slice(0,1200)};
      });
      return {
        hash: location.hash,
        moduleCount: document.querySelectorAll('[name=module][id=account]').length,
        title: txt(document.querySelector('#account .t-1 thead td, .t-1 thead td')),
        activeLevelText: txt(document.querySelector('#member_level .item.active')),
        levelItems: [...document.querySelectorAll('#member_level .item')].map(x=>({text:txt(x),cls:x.className,href:(x.querySelector('a')||{}).href||''})),
        formValues: fv,
        rowCount: rows.length,
        rows: rows.slice(0,12),
        bodyText: document.body.innerText.slice(0,2500),
      }
    }''')


def monitor_summary(fr):
    if not fr:
        return {'error': 'game frame missing'}
    return fr.evaluate('''()=>{
      const vis=e=>!!e && !!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);
      const txt=e=>(e&&e.innerText||'').trim().replace(/\s+/g,' ');
      const opts=s=>s?[...s.options].map(o=>({value:o.value,text:(o.text||'').trim(),selected:o.selected})):[];
      const rows=[...document.querySelectorAll('tr[name=betno]')];
      return {
        href: location.href,
        hash: location.hash,
        global: {GameId:window.Global&&Global.GameId,GameType:window.Global&&Global.GameType,Level:window.Global&&Global.Level,IsAllowAutoReduceOdds:window.Global&&Global.IsAllowAutoReduceOdds,IsAllowSell:window.Global&&Global.IsAllowSell,IsIndividualOdds:window.Global&&Global.IsIndividualOdds,UseSafePassword:window.Global&&Global.UseSafePassword},
        period: txt(document.getElementById('PeriodId')),
        todayProfit: txt(document.getElementById('TodayProfit')),
        handicapSelect: {count:document.querySelectorAll('select[name=handicapId]').length,value:(document.querySelector('select[name=handicapId]')||{}).value||'',options:opts(document.querySelector('select[name=handicapId]'))},
        subCompanySelect: {count:document.querySelectorAll('select[name=subCompanyId]').length,value:(document.querySelector('select[name=subCompanyId]')||{}).value||'',options:opts(document.querySelector('select[name=subCompanyId]'))},
        controls: {
          fnBetlistCount:document.querySelectorAll('.fn-betlist').length,
          fnBetlistVisible:[...document.querySelectorAll('.fn-betlist')].filter(vis).length,
          fnTiaopeiCount:document.querySelectorAll('.fn-tiaopei').length,
          fnTiaopeiVisible:[...document.querySelectorAll('.fn-tiaopei')].filter(vis).length,
          fnFulloddsCount:document.querySelectorAll('.fn-fullodds').length,
          fnFulloddsVisible:[...document.querySelectorAll('.fn-fullodds')].filter(vis).length,
          fnItemoddsCount:document.querySelectorAll('.fn-itemodds').length,
          fnItemoddsVisible:[...document.querySelectorAll('.fn-itemodds')].filter(vis).length,
          fnStatusCount:document.querySelectorAll('.fn-status').length,
          fnStatusVisible:[...document.querySelectorAll('.fn-status')].filter(vis).length,
          fnSellCount:document.querySelectorAll('.fn-sell').length,
          fnSellVisible:[...document.querySelectorAll('.fn-sell')].filter(vis).length,
          oddsClickableCount:document.querySelectorAll('tr[name=betno] .Odds').length,
        },
        rowCount: rows.length,
        firstRows: rows.slice(0,8).map(tr=>({id:tr.id,marketType:tr.getAttribute('marketType'),text:txt(tr).slice(0,300),odds:txt(tr.querySelector('.Odds')),total:txt(tr.querySelector('.TotalMoney')),hold:txt(tr.querySelector('.HoldMoney')),detailCount:tr.querySelectorAll('.fn-view-detail').length})),
        bodyText: document.body.innerText.slice(0,3000),
      }
    }''')


def api_recorder(page, events):
    def on_response(r):
        if not any(x in r.url for x in ('/Monitor/GetPageInit', '/Monitor/GetPageRefresh', '/Monitor/GetBetList', '/Member/GetLowerMember', '/Member/GetMemberList')):
            return
        row = {'url': clean_url(r.url), 'status': r.status, 'ts': time.strftime('%H:%M:%S')}
        try:
            data = r.json()
            row['response_status'] = data.get('Status')
            d = data.get('Data')
            if isinstance(d, dict):
                row['data_summary'] = {
                    'Level': d.get('Level'), 'IsReadOnly': d.get('IsReadOnly'),
                    'IsUseQuickOdds': d.get('IsUseQuickOdds'), 'IsAllowSell': d.get('IsAllowSell'),
                    'HandicapIds': d.get('HandicapIds'), 'ProxyList': d.get('ProxyList'),
                    'CurrentMemberLevel': d.get('CurrentMemberLevel'),
                    'RecordCount': d.get('RecordCount'),
                    'BetListCount': len(d.get('BetList') or []),
                    'MemberListCount': len(d.get('MemberList') or []),
                    'OddsFirst': (((d.get('MainData') or {}).get('OddsData') or [])[:5]),
                }
                if isinstance(d.get('SearchModel'), dict):
                    row['data_summary']['SearchModel'] = d.get('SearchModel')
                if isinstance(d.get('MemberCountList'), list):
                    row['data_summary']['MemberCountList'] = d.get('MemberCountList')
        except Exception as e:
            row['json_error'] = repr(e)[:160]
        events.append(row)
    page.on('response', on_response)


def close_all(ctx, browser):
    for obj in (ctx, browser):
        try:
            if obj:
                obj.close()
        except Exception:
            pass


def main():
    stamp = time.strftime('%Y%m%d-%H%M%S')
    out = OUTROOT / ('real-agent4-2001-readonly-' + stamp)
    store = rec.EvidenceStore(out)
    result = {'passed': False, 'readonly': True, 'game_id': 2001, 'steps': [], 'api_events': []}
    acct = secret('DAXIN_TEST_AGENT4_CUSTOM_ACCOUNT')
    pw = secret('DAXIN_TEST_AGENT4_CUSTOM_PASSWORD')
    if not acct or not pw:
        raise RuntimeError('missing agent4 custom credential keys')
    browser = ctx = page = None
    logged = False
    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'agent', 'pc', account_override=acct, password_override=pw)
            logged = '/App/Index' in page.url
            api_recorder(page, result['api_events'])
            step(store, result, 'login', logged=logged, url=page.url)
            if not logged:
                raise RuntimeError('login did not reach /App/Index')
            page.wait_for_timeout(2200)
            ss = shell_summary(page)
            store.save_json('shell-summary', ss)
            store.save_page('shell-initial', page.content())
            store.shot(page, 'shell-initial')
            step(store, result, 'shell_identity', level=(ss.get('global') or {}).get('Level'), account=(ss.get('global') or {}).get('Account'), nav_texts=[x.get('text') for x in ss.get('navs') or []])

            # A05 账户管理：真实点击顶部菜单；只做筛选输入/查询，不做任何保存。
            page.locator('#nav a[name="account.list"]').first.click(timeout=8000)
            page.wait_for_timeout(3200)
            fr = frame_main(page)
            acct0 = account_summary(fr)
            store.save_json('account-initial-summary', acct0)
            if fr:
                store.save_page('account-initial-frame', fr.content())
            store.shot(page, 'account-initial')
            step(store, result, 'account_initial', hash=acct0.get('hash'), activeLevelText=acct0.get('activeLevelText'), formValues=acct0.get('formValues'), rowCount=acct0.get('rowCount'))

            if fr and fr.locator('input[name=account]').count():
                before = len(result['api_events'])
                fr.locator('input[name=account]').first.fill('zz_no_such_readonly_probe')
                fr.locator('input[type=submit],input.btn_submit,.fn-submit').first.click(timeout=5000)
                page.wait_for_timeout(2200)
                acct_filter = account_summary(fr)
                store.save_json('account-filter-empty-summary', acct_filter)
                store.save_page('account-filter-empty-frame', fr.content())
                store.shot(page, 'account-filter-empty')
                step(store, result, 'account_filter_empty_probe', hash=acct_filter.get('hash'), formValues=acct_filter.get('formValues'), rowCount=acct_filter.get('rowCount'), apiEvents=result['api_events'][before:])
            else:
                step(store, result, 'account_filter_skipped', reason='account input not visible')

            # A02/A03 即时注单：真实点击菜单，切 A→B→A 盘口，打开/关闭行内注单详情。
            page.locator('#nav a[name="monitor"]').first.click(timeout=8000)
            page.wait_for_timeout(3800)
            fr = rec.wait_game_frame(page, 2001, timeout_ms=12000) or frame_main(page)
            mon0 = monitor_summary(fr)
            store.save_json('monitor-initial-summary', mon0)
            if fr:
                store.save_page('monitor-initial-frame', fr.content())
            store.shot(page, 'monitor-initial')
            step(store, result, 'monitor_initial', globalInfo=mon0.get('global'), handicap=mon0.get('handicapSelect'), controls=mon0.get('controls'), rowCount=mon0.get('rowCount'))

            options = ((mon0.get('handicapSelect') or {}).get('options') or [])
            current = (mon0.get('handicapSelect') or {}).get('value')
            alt = next((o for o in options if str(o.get('value')) != str(current)), None)
            if fr and alt:
                before = len(result['api_events'])
                fr.locator('select[name=handicapId]').first.select_option(str(alt['value']))
                page.wait_for_timeout(2300)
                mon_alt = monitor_summary(fr)
                store.save_json('monitor-handicap-%s-summary' % alt['value'], mon_alt)
                store.shot(page, 'monitor-handicap-%s' % alt['value'])
                step(store, result, 'handicap_switch_out', fromValue=current, toValue=alt.get('value'), apiEvents=result['api_events'][before:], firstRows=mon_alt.get('firstRows'))
                before = len(result['api_events'])
                fr.locator('select[name=handicapId]').first.select_option(str(current))
                page.wait_for_timeout(2300)
                mon_back = monitor_summary(fr)
                store.save_json('monitor-handicap-back-summary', mon_back)
                store.shot(page, 'monitor-handicap-back')
                step(store, result, 'handicap_switch_back', toValue=current, apiEvents=result['api_events'][before:], firstRows=mon_back.get('firstRows'))
            else:
                step(store, result, 'handicap_switch_skipped', reason='no alternate handicap option', options=options, current=current)

            if fr and fr.locator('.fn-view-detail').count():
                before = len(result['api_events'])
                fr.locator('.fn-view-detail').first.click(timeout=6000)
                page.wait_for_timeout(2400)
                detail = fr.evaluate('''()=>({layers:[...document.querySelectorAll('.layui-layer')].map(x=>({visible:!!(x.offsetWidth||x.offsetHeight||x.getClientRects().length),text:(x.innerText||'').trim().slice(0,2500),cls:x.className})),bodyTail:document.body.innerText.slice(-2000)})''')
                store.save_json('monitor-detail-open-summary', detail)
                store.shot(page, 'monitor-detail-open')
                step(store, result, 'monitor_detail_open', layers=detail.get('layers'), apiEvents=result['api_events'][before:])
                try:
                    fr.locator('.layui-layer:visible .layui-layer-close, .layui-layer:visible .layui-layer-close1').first.click(timeout=4000)
                    page.wait_for_timeout(900)
                except Exception:
                    pass
                closed = fr.evaluate('''()=>({visibleLayers:[...document.querySelectorAll('.layui-layer')].filter(x=>!!(x.offsetWidth||x.offsetHeight||x.getClientRects().length)).length,hash:location.hash})''')
                store.save_json('monitor-detail-closed-summary', closed)
                store.shot(page, 'monitor-detail-closed')
                step(store, result, 'monitor_detail_close', **closed)
            else:
                step(store, result, 'monitor_detail_skipped', reason='fn-view-detail missing')

            result['passed'] = True
    except Exception as e:
        result['exception'] = repr(e)
        step(store, result, 'exception', error=repr(e))
    finally:
        if logged and page is not None:
            rec.logout(page, store)
        close_all(ctx, browser)
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('RESULT', json.dumps({'passed': result.get('passed'), 'out': str(out), 'exception': result.get('exception')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
