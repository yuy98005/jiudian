#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DX-Q02 / RIZ-1279：group2 代理 PC 2001 交互对照取证（dxqa02）。

覆盖：shell 角色身份、账户树层级/筛选/回退、安全码两段式弹层、即时注单
A/B 盘口切换、行内注单详情打开/关闭。除登录态外，业务写操作只改 group2，
脚本 finally 恢复 state/bets 原字节；密码只从 secrets 文件读取且不输出。
"""
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
GROUP2 = Path('/opt/ops/qa-env/group2')
STATE_FILE = GROUP2 / 'state.json'
BETS_FILE = GROUP2 / 'bets.json'
os.environ['DAXIN_STATE_FILE'] = str(STATE_FILE)
os.environ['DAXIN_BETS_FILE'] = str(BETS_FILE)
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402

BASE = 'http://127.0.0.1:18283'
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-2001-q02-interactions'
SECRET_FILE = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
SAFE_CODE_FOR_TEST = 'QaSafe123'
SEED_IDS = {9330201, 9330202, 9330211, 9330212}


def secret(key):
    for line in SECRET_FILE.read_text(encoding='utf-8').splitlines():
        if line.startswith(key + '='):
            return line.split('=', 1)[1].strip()
    return ''


def safe_name(s):
    return ''.join(c if c.isalnum() or c in '_.-' else '_' for c in str(s))[:120] or 'x'


class Evidence:
    def __init__(self, outdir):
        self.outdir = Path(outdir)
        if self.outdir.exists():
            import shutil
            shutil.rmtree(self.outdir)
        (self.outdir / 'pages').mkdir(parents=True, exist_ok=True)
        (self.outdir / 'shots').mkdir(parents=True, exist_ok=True)
        (self.outdir / 'maps').mkdir(parents=True, exist_ok=True)

    def save_json(self, name, obj):
        fp = self.outdir / 'maps' / (safe_name(name) + '.json')
        fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        return str(fp.relative_to(self.outdir))

    def save_html(self, name, html):
        fp = self.outdir / 'pages' / (safe_name(name) + '.html')
        fp.write_text(html or '', encoding='utf-8', errors='replace')
        return str(fp.relative_to(self.outdir))

    def shot(self, page, name):
        fp = self.outdir / 'shots' / (safe_name(name) + '.png')
        page.screenshot(path=str(fp), full_page=True)
        return str(fp.relative_to(self.outdir))


def step(result, name, **kw):
    row = {'step': name, 'ts': time.strftime('%Y-%m-%d %H:%M:%S')}
    row.update(kw)
    result.setdefault('steps', []).append(row)
    printable = {k: v for k, v in kw.items() if k not in ('bodyText', 'html')}
    print('STEP', name, json.dumps(printable, ensure_ascii=False)[:1300], flush=True)


def clean_url(url):
    try:
        u = urllib.parse.urlsplit(url)
        path = u.path
        if '/(S(' in path:
            sid = path.split('/(S(', 1)[1].split(')', 1)[0]
            path = path.replace('/(S(' + sid + '))', '/(S(x))')
        # cache-buster 对对照无意义，去掉；保留业务 query。
        qs = urllib.parse.parse_qsl(u.query, keep_blank_values=True)
        qs = [(k, v) for k, v in qs if k != '_']
        query = urllib.parse.urlencode(qs)
        return path + (('?' + query) if query else '')
    except Exception:
        return url


def api_recorder(page, events):
    wanted = (
        '/Member/GetLowerMemberCount', '/Member/GetMemberList',
        '/Monitor/GetPageInit', '/Monitor/GetPageRefresh', '/Monitor/GetBetList',
        '/Member/UpdateMemberSetting', '/Member/SetSafeCode', '/Member/PauseMember', '/Member/ResumePausedMember',
    )

    def on_response(r):
        if not any(x in r.url for x in wanted):
            return
        row = {'url': clean_url(r.url), 'status': r.status, 'ts': time.strftime('%H:%M:%S')}
        try:
            data = r.json()
            row['response_status'] = data.get('Status')
            row['data_text'] = data.get('Data') if isinstance(data.get('Data'), str) else None
            d = data.get('Data')
            if isinstance(d, dict):
                summary = {
                    'Level': d.get('Level'), 'IsReadOnly': d.get('IsReadOnly'),
                    'IsUseQuickOdds': d.get('IsUseQuickOdds'), 'IsAllowSell': d.get('IsAllowSell'),
                    'HandicapIds': d.get('HandicapIds'), 'ProxyList': d.get('ProxyList'),
                    'CurrentMemberLevel': d.get('CurrentMemberLevel'),
                    'RecordCount': d.get('RecordCount'),
                    'BetListCount': len(d.get('BetList') or []),
                    'MemberListCount': len(d.get('MemberList') or []),
                    'TotalBetMoney': d.get('TotalBetMoney'),
                }
                if isinstance(d.get('SearchModel'), dict):
                    summary['SearchModel'] = d.get('SearchModel')
                if isinstance(d.get('MemberCountList'), list):
                    summary['MemberCountList'] = d.get('MemberCountList')
                if isinstance(d.get('MemberList'), list):
                    summary['MemberAccounts'] = [x.get('Account') for x in d.get('MemberList')[:12] if isinstance(x, dict)]
                odds = ((d.get('MainData') or {}).get('OddsData') or [])[:6]
                if odds:
                    summary['OddsFirst'] = odds
                bets = (d.get('BetList') or [])[:6]
                if bets:
                    summary['BetRows'] = [{
                        'BetId': x.get('BetId'), 'HandicapName': x.get('HandicapName'),
                        'BetNoFullName': x.get('BetNoFullName'), 'MemberAccount': x.get('MemberAccount'),
                        'BetMoney': x.get('BetMoney'), 'Odds': x.get('Odds'),
                        'Lv2Account': x.get('Lv2Account'), 'Lv3Account': x.get('Lv3Account'),
                    } for x in bets if isinstance(x, dict)]
                row['data_summary'] = summary
        except Exception as e:
            row['json_error'] = repr(e)[:160]
        events.append(row)
    page.on('response', on_response)


def login(page):
    page.goto(BASE + '/', wait_until='domcontentloaded', timeout=10000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(800)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
    page.wait_for_timeout(1000)
    if 'Member/Login' not in page.url and page.locator('a.url').count():
        page.locator('a.url').first.click()
    page.wait_for_selector('input[name=account]', timeout=10000)
    page.fill('input[name=account]', 'dxqa02')
    page.fill('input[name=password]', secret('DAXIN_TEST_DXQA02_PASSWORD'))
    page.locator('#btn_submit,input[type=submit]').first.evaluate('e=>e.click()')
    page.wait_for_timeout(4500)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def frame_main(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def visible_layer(scope):
    count = scope.locator('.layui-layer').count()
    for i in range(count):
        lay = scope.locator('.layui-layer').nth(i)
        try:
            if lay.is_visible():
                return lay
        except Exception:
            pass
    return None


def find_visible_layer(scope, needle):
    count = scope.locator('.layui-layer').count()
    for i in range(count):
        lay = scope.locator('.layui-layer').nth(i)
        try:
            if lay.is_visible() and needle in (lay.inner_text() or ''):
                return lay
        except Exception:
            pass
    return None


def modal_snapshot(page, fr):
    return {
        'shell': layer_summary(page),
        'frame': layer_summary(fr) if fr else [],
    }


def layer_summary(scope):
    return scope.evaluate('''()=>[...document.querySelectorAll('.layui-layer')].map(x=>({visible:!!(x.offsetWidth||x.offsetHeight||x.getClientRects().length),text:(x.innerText||'').trim().slice(0,2500),cls:x.className,inputs:[...x.querySelectorAll('input')].map(e=>({name:e.name,type:e.type,value:e.value,placeholder:e.placeholder}))}))''')


def shell_summary(page):
    navs = page.eval_on_selector_all('#nav a', """as=>as.map(a=>({text:(a.innerText||'').trim(),name:a.getAttribute('name')||'',href:a.getAttribute('href')||'',visible:!!(a.offsetWidth||a.offsetHeight)}))""")
    return {
        'url': page.url,
        'global': page.evaluate('()=>({Level:window.Global&&Global.Level,Account:window.Global&&Global.Account,MainAccount:window.Global&&Global.MainAccount,UseSafePassword:window.Global&&Global.UseSafePassword,IsSubAccount:window.Global&&Global.IsSubAccount})'),
        'navs': navs,
        'body_start': page.locator('body').inner_text()[:1400],
    }


def account_summary(fr):
    if not fr:
        return {'error': 'ifr_main missing'}
    return fr.evaluate('''()=>{
      const txt=e=>(e&&e.innerText||'').trim().replace(/\s+/g,' ');
      const form=document.querySelector('form');
      const fv={};
      if(form) [...form.elements].forEach(e=>{if(e.name) fv[e.name]=e.value});
      const rows=[...document.querySelectorAll('#tbody > tr')].map(tr=>{
        const cells=[...tr.children].map(txt);
        return {text:txt(tr).slice(0,500),cells:cells.slice(0,24),account:cells[2]||'',name:cells[1]||'',inputs:[...tr.querySelectorAll('input')].map(x=>({name:x.name||'',type:x.type||'',cls:x.className||'',value:x.value||''})),operations:[...tr.querySelectorAll('td.listop a')].map(a=>({text:txt(a),cls:a.className,href:a.getAttribute('href')||''}))};
      });
      return {
        hash: location.hash,
        moduleCount: document.querySelectorAll('[name=module][id=account]').length,
        activeLevelText: txt(document.querySelector('#member_level .item.active')),
        levelItems: [...document.querySelectorAll('#member_level .item')].map(x=>({text:txt(x),cls:x.className,href:(x.querySelector('a')||{}).getAttribute?(x.querySelector('a').getAttribute('href')||''):''})),
        formValues: fv,
        directRowCount: rows.length,
        dataRowCount: rows.filter(r=>!r.text.includes('暂无数据')).length,
        rows: rows.slice(0,15),
        bodyText: document.body.innerText.slice(0,2800),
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
      const firstOdds=[...document.querySelectorAll('tr[name=betno] .Odds')].slice(0,8).map(e=>({tag:e.tagName,cls:e.className,type:e.type||'',disabled:!!e.disabled,readOnly:!!e.readOnly,text:txt(e),value:e.value||''}));
      const firstSell=[...document.querySelectorAll('tr[name=betno] .fn-sell')].slice(0,5).map(e=>({tag:e.tagName,cls:e.className,text:txt(e),visible:vis(e)}));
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
          oddsElementCount:document.querySelectorAll('tr[name=betno] .Odds').length,
        },
        firstOdds,
        firstSell,
        rowCount: rows.length,
        firstRows: rows.slice(0,10).map(tr=>({id:tr.id,marketType:tr.getAttribute('marketType'),text:txt(tr).slice(0,320),odds:txt(tr.querySelector('.Odds')),total:txt(tr.querySelector('.TotalMoney')),hold:txt(tr.querySelector('.HoldMoney')),detailCount:tr.querySelectorAll('.fn-view-detail').length})),
        navOn: [...document.querySelectorAll('.subnav a.item')].map((a,i)=>({i,on:a.classList.contains('on'),text:txt(a).split(' ')[0],sum:txt(a.querySelector('.summoney'))})),
        bodyText: document.body.innerText.slice(0,3200),
      }
    }''')


def next_period_no(period_no, cfg):
    """按仿真周期规则求下一期；跨日时回到次日第 1 期。"""
    day = time.strptime(str(period_no)[:8], '%Y%m%d')
    day_start = time.mktime(day[:3] + (0, 0, 0, 0, 0, -1))
    idx = int(str(period_no)[8:])
    digits = len(str(period_no)) - 8
    per_day = max(1, int(86400 // int(cfg['PeriodSeconds'])))
    if idx < per_day:
        return ('%s%0' + str(digits) + 'd') % (str(period_no)[:8], idx + 1)
    nxt = time.localtime(day_start + 86400)
    return ('%s%0' + str(digits) + 'd') % (time.strftime('%Y%m%d', nxt), 1)


def seed_current_bets():
    # 账户/安全码交互要几十秒；同时种当前期和下一期，跨期后详情仍有非空样本。
    info = sim.period_info(game_id=2001)
    cfg = sim.game_config(2001)
    period = str(info['period_no'])
    periods = [period, next_period_no(period, cfg)]
    bets = json.loads(BETS_FILE.read_text(encoding='utf-8'))
    bets = [x for x in bets if x.get('BetId') not in SEED_IDS]
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    rows = []
    for pidx, pno in enumerate(periods):
        common = {
            'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车', 'PeriodNo': pno,
            'BetTime': now, 'BetStatus': 1, 'IsCancel': False, 'IsPrint': False,
            'FailReason': '', 'ChildItem': [], 'ResultMoney': 0.0, 'SettleStatus': 0,
            'ResultStatus': '未结算', 'MemberProfitMoney': 0.0,
            'Account': 'hyqa02', 'OperatorAccount': 'hyqa02',
            'Lv2Account': 'zzkk688888', 'Lv3Account': 'dxqa02',
            'HandicapId': 1, 'HandicapName': 'A', 'MemberReturnWaterRate': 0.865,
        }
        base_id = 9330200 + pidx * 10
        rows.extend([
            dict(common, BetId=base_id + 1, BetNo='201201', BetNoFullName='冠军 大', BetNoName='冠军 大', Odds=1.9827, BetMoney=13.0, TotalBetMoney=13.0),
            dict(common, BetId=base_id + 2, BetNo='201202', BetNoFullName='冠军 小', BetNoName='冠军 小', Odds=1.9827, BetMoney=7.0, TotalBetMoney=7.0),
        ])
    bets.extend(rows)
    BETS_FILE.write_text(json.dumps(bets, ensure_ascii=False, indent=2), encoding='utf-8')
    return period, rows


def save_frame_page(ev, name, fr):
    if fr:
        try:
            return ev.save_html(name, fr.content())
        except Exception as e:
            return 'save-error:' + repr(e)
    return 'missing-frame'


def main():
    ev = Evidence(OUTDIR)
    result = {
        'script': 'tools/verify_agent_q02_interactions_2001.py', 'base': BASE, 'account': 'dxqa02',
        'environment': 'group2', 'game_id': 2001, 'restores_group2_state': True,
        'steps': [], 'api_events': [], 'alignment_findings': [], 'passed': False,
    }
    state_backup = STATE_FILE.read_bytes()
    bets_backup = BETS_FILE.read_bytes()
    period, seeds = seed_current_bets()
    result['seed_period'] = period
    result['seed_rows'] = [{k: x[k] for k in ('BetId', 'BetNo', 'BetNoFullName', 'Account', 'BetMoney', 'HandicapName')} for x in seeds]
    browser = ctx = page = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1500, 'height': 950})
            page = ctx.new_page()
            api_recorder(page, result['api_events'])
            login(page)
            step(result, 'login', url=page.url, logged='/App/Index' in page.url)
            if '/App/Index' not in page.url:
                raise RuntimeError('login did not reach /App/Index')

            ss = shell_summary(page)
            ev.save_json('shell-summary', ss)
            ev.save_html('shell-initial', page.content())
            ev.shot(page, 'shell-initial')
            step(result, 'shell_identity', globalInfo=ss.get('global'), nav_texts=[x.get('text') for x in ss.get('navs') or []], bodyStart=ss.get('body_start')[:500])
            result['alignment_findings'].append({
                'id': 'shell-persona', 'observed': ss.get('global'),
                'observed_navs': [x.get('text') for x in ss.get('navs') or []],
                'note': '与真实二级代理 zk 对照时核对 Level/账号/菜单；本项只记录本地观察。',
            })

            # A05 账户树：先核对初始层级，再做同级搜索和会员层搜索。
            page.locator('#nav a[name="account.list"]').first.click(timeout=8000)
            page.wait_for_timeout(2800)
            fr = frame_main(page)
            a0 = account_summary(fr)
            ev.save_json('account-initial-summary', a0)
            save_frame_page(ev, 'account-initial-frame', fr)
            ev.shot(page, 'account-initial')
            step(result, 'account_initial', hash=a0.get('hash'), activeLevelText=a0.get('activeLevelText'), formValues=a0.get('formValues'), directRowCount=a0.get('directRowCount'), dataRowCount=a0.get('dataRowCount'), accounts=[r.get('account') for r in a0.get('rows') or []])
            result['alignment_findings'].append({
                'id': 'account-initial-level', 'observed_member_level': (a0.get('formValues') or {}).get('MemberLevel'),
                'observed_active': a0.get('activeLevelText'), 'accounts': [r.get('account') for r in a0.get('rows') or []],
                'note': '二级代理 Level=3 的真实站初始层级应为 MemberLevel=4/三级代理空态；本项记录本地观察。',
            })

            if fr and fr.locator('input[name=account]').count():
                before = len(result['api_events'])
                fr.locator('input[name=account]').first.fill('dxqa02')
                fr.locator('input[type=submit]').first.click()
                page.wait_for_timeout(2000)
                fr = frame_main(page)
                af = account_summary(fr)
                ev.save_json('account-filter-dxqa02-summary', af)
                save_frame_page(ev, 'account-filter-dxqa02-frame', fr)
                ev.shot(page, 'account-filter-dxqa02')
                step(result, 'account_filter_dxqa02', hash=af.get('hash'), formValues=af.get('formValues'), accounts=[r.get('account') for r in af.get('rows') or []], apiEvents=result['api_events'][before:])

            fr = frame_main(page)
            if fr and fr.locator('#member_level a', has_text='会员').count():
                before = len(result['api_events'])
                fr.locator('#member_level a', has_text='会员').first.click()
                page.wait_for_timeout(2200)
                fr = frame_main(page)
                am = account_summary(fr)
                ev.save_json('account-member-level-summary', am)
                save_frame_page(ev, 'account-member-level-frame', fr)
                ev.shot(page, 'account-member-level')
                step(result, 'account_member_level', hash=am.get('hash'), formValues=am.get('formValues'), accounts=[r.get('account') for r in am.get('rows') or []], apiEvents=result['api_events'][before:])

                # 与真实只读基线同输入的空结果筛选探针；随后再恢复 hyqa02 正样本继续修改链。
                before = len(result['api_events'])
                fr.locator('input[name=account]').first.fill('zz_no_such_readonly_probe')
                fr.locator('input[type=submit]').first.click()
                page.wait_for_timeout(2000)
                fr = frame_main(page)
                anh = account_summary(fr)
                ev.save_json('account-filter-no-hit-summary', anh)
                save_frame_page(ev, 'account-filter-no-hit-frame', fr)
                ev.shot(page, 'account-filter-no-hit')
                step(result, 'account_filter_no_hit', hash=anh.get('hash'), formValues=anh.get('formValues'), accounts=[r.get('account') for r in anh.get('rows') or []], rowTexts=[r.get('text') for r in (anh.get('rows') or [])[:3]], apiEvents=result['api_events'][before:])

                before = len(result['api_events'])
                fr.locator('input[name=account]').first.fill('hyqa02')
                fr.locator('input[type=submit]').first.click()
                page.wait_for_timeout(2000)
                fr = frame_main(page)
                aq = account_summary(fr)
                ev.save_json('account-filter-hyqa02-summary', aq)
                save_frame_page(ev, 'account-filter-hyqa02-frame', fr)
                ev.shot(page, 'account-filter-hyqa02')
                step(result, 'account_filter_hyqa02', hash=aq.get('hash'), formValues=aq.get('formValues'), accounts=[r.get('account') for r in aq.get('rows') or []], apiEvents=result['api_events'][before:])

                # A06 安全码两段式：从筛选后的 hyqa02 行进入修改，做一次性本地写，完成后恢复 state。
                row = fr.locator('#tbody > tr', has_text='hyqa02')
                if row.count():
                    row.first.locator('a', has_text='修改').first.click()
                    page.wait_for_timeout(2800)
                    fr = frame_main(page)
                    edit0 = {
                        'hash': fr.evaluate('location.hash') if fr else '',
                        'moduleCount': fr.locator('#account_basic').count() if fr else 0,
                        'bodyText': fr.locator('body').inner_text()[:1800] if fr else '',
                    }
                    ev.save_json('account-edit-initial-summary', edit0)
                    save_frame_page(ev, 'account-edit-initial-frame', fr)
                    ev.shot(page, 'account-edit-initial')
                    step(result, 'account_edit_open', **{k: v for k, v in edit0.items() if k != 'bodyText'})

                    if fr and fr.locator('input[name=NextDayAmount]').count():
                        fr.locator('input[name=NextDayAmount]').first.fill('0')
                    if fr and fr.locator('input[name=Nickname]').count():
                        fr.locator('input[name=Nickname]').first.fill('QA会员-H5前端-对照')
                    before = len(result['api_events'])
                    fr.locator('.fn-submit').first.click()
                    page.wait_for_timeout(2200)
                    fr = frame_main(page)
                    layinfo = layer_summary(fr) if fr else []
                    ev.save_json('safe-code-setup-modal-summary', layinfo)
                    save_frame_page(ev, 'safe-code-setup-frame', fr)
                    ev.shot(page, 'safe-code-setup-modal')
                    step(result, 'safe_code_setup_modal', layers=layinfo, apiEvents=result['api_events'][before:])

                    lay = visible_layer(fr) if fr else None
                    if not lay:
                        raise RuntimeError('safe code setup modal did not appear')
                    before = len(result['api_events'])
                    lay.locator('input[name=infos]').fill(SAFE_CODE_FOR_TEST)
                    lay.locator('input[type=submit]').click()
                    page.wait_for_timeout(3200)
                    fr = frame_main(page)
                    verifyinfo = layer_summary(fr) if fr else []
                    ev.save_json('safe-code-verify-modal-summary', verifyinfo)
                    save_frame_page(ev, 'safe-code-verify-frame', fr)
                    ev.shot(page, 'safe-code-verify-modal')
                    step(result, 'safe_code_verify_modal', layers=verifyinfo, apiEvents=result['api_events'][before:])

                    lay = visible_layer(fr) if fr else None
                    if not lay or '安全设置密码' not in lay.inner_text():
                        raise RuntimeError('safe code verification modal did not appear')
                    before = len(result['api_events'])
                    lay.locator('input[name=infos]').fill(SAFE_CODE_FOR_TEST)
                    lay.locator('input[type=submit]').click()
                    page.wait_for_timeout(3400)
                    fr = frame_main(page)
                    successinfo = layer_summary(fr) if fr else []
                    ev.save_json('safe-code-save-success-summary', successinfo)
                    save_frame_page(ev, 'safe-code-save-success-frame', fr)
                    ev.shot(page, 'safe-code-save-success')
                    step(result, 'safe_code_save_success', layers=successinfo, apiEvents=result['api_events'][before:])
                    seq = []
                    for e in result['api_events']:
                        if '/Member/UpdateMemberSetting' in e.get('url', '') or '/Member/SetSafeCode' in e.get('url', ''):
                            seq.append({'url': e.get('url'), 'status': e.get('response_status')})
                    result['safe_code_api_sequence'] = seq
                    result['alignment_findings'].append({
                        'id': 'safe-code-two-stage', 'apiSequence': seq,
                        'passed': bool(any('/Member/UpdateMemberSetting' in x['url'] and x['status'] == 8 for x in seq) and any('/Member/SetSafeCode' in x['url'] and x['status'] == 1 for x in seq) and (seq[-1].get('status') == 1 if seq else False)),
                        'note': '交互链路：UpdateMemberSetting=8 → 设置安全码 → 验证安全码 → 保存成功；密码值不进证据。',
                    })

                    # 关闭“保存成功”，验证返回账户列表及筛选上下文。
                    fr = frame_main(page)
                    if fr and fr.locator('.layui-layer:visible .layui-layer-btn0').count():
                        fr.locator('.layui-layer:visible .layui-layer-btn0').first.click()
                        page.wait_for_timeout(1800)
                    fr = frame_main(page)
                    back = account_summary(fr)
                    ev.save_json('account-after-save-return-summary', back)
                    save_frame_page(ev, 'account-after-save-return-frame', fr)
                    ev.shot(page, 'account-after-save-return')
                    step(result, 'account_after_save_return', hash=back.get('hash'), formValues=back.get('formValues'), accounts=[r.get('account') for r in back.get('rows') or []])
                else:
                    step(result, 'safe_code_skipped', reason='hyqa02 row missing')

            # A06 权限敏感行菜单：状态弹层打开/关闭、确认取消、安全码取消/错误/成功。
            # 该段紧接上面的 hyqa02 筛选结果执行；写入只落 group2，finally 恢复。
            fr = frame_main(page)
            row = fr.locator('#tbody > tr', has_text='hyqa02') if fr else None
            if fr and row and row.count() and row.first.locator('.fn-status-popup').count():
                before = len(result['api_events'])
                row.first.locator('.fn-status-popup').first.click()
                page.wait_for_timeout(600)
                pop = fr.evaluate("()=>{\n                  const row=[...document.querySelectorAll('#tbody > tr')].find(x=>(x.innerText||'').includes('hyqa02'));\n                  const bd=row&&row.querySelector('.status-bd');\n                  const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);\n                  return {buttonCount:row?row.querySelectorAll('.fn-status-popup').length:0,popupVisible:vis(bd),popupText:(bd&&bd.innerText||'').trim(),actions:bd?[...bd.querySelectorAll('a')].map(a=>({text:(a.innerText||'').trim(),cls:a.className,memberid:a.getAttribute('data-memberid'),state:a.getAttribute('data-state')})):[]};\n                }")
                ev.save_json('status-popup-open-summary', pop)
                save_frame_page(ev, 'status-popup-open-frame', fr)
                ev.shot(page, 'status-popup-open')
                step(result, 'status_popup_open', **pop)
                row = fr.locator('#tbody > tr', has_text='hyqa02')
                row.first.locator('.status-bd-close').first.click()
                page.wait_for_timeout(500)
                closed = fr.evaluate("()=>{\n                  const row=[...document.querySelectorAll('#tbody > tr')].find(x=>(x.innerText||'').includes('hyqa02'));\n                  const bd=row&&row.querySelector('.status-bd');\n                  const vis=e=>!!e&&!!(e.offsetWidth||e.offsetHeight||e.getClientRects().length);\n                  return {popupVisible:vis(bd),hash:location.hash};\n                }")
                ev.save_json('status-popup-closed-summary', closed)
                ev.shot(page, 'status-popup-closed')
                step(result, 'status_popup_close', **closed)

                def trigger_pause_confirm(tag):
                    r = fr.locator('#tbody > tr', has_text='hyqa02')
                    r.first.locator('.fn-status-popup').first.click()
                    page.wait_for_timeout(350)
                    r.first.locator('.btn_ispaused_member').first.click()
                    page.wait_for_timeout(900)
                    snap = modal_snapshot(page, fr)
                    ev.save_json(tag + '-summary', snap)
                    save_frame_page(ev, tag + '-frame', fr)
                    ev.shot(page, tag)
                    return snap

                # 确认层取消：不能发出 PauseMember 写请求。
                before_cancel = len(result['api_events'])
                snap = trigger_pause_confirm('status-confirm-cancel')
                lay = find_visible_layer(page, '确定') or find_visible_layer(fr, '确定')
                if lay and lay.locator('.layui-layer-btn1').count():
                    lay.locator('.layui-layer-btn1').first.click()
                    page.wait_for_timeout(700)
                cancel_events = result['api_events'][before_cancel:]
                step(result, 'status_confirm_cancel', layers=snap, pauseRequests=[x for x in cancel_events if '/Member/PauseMember' in x.get('url', '')])

                # 第一次确认：dxqa02 已在前面的编辑流程设置安全码，先拿到 Status=7 并打开验证层；取消验证不写。
                before_first = len(result['api_events'])
                snap = trigger_pause_confirm('status-confirm-first')
                lay = find_visible_layer(page, '停押') or find_visible_layer(fr, '停押')
                if lay and lay.locator('.layui-layer-btn0').count():
                    lay.locator('.layui-layer-btn0').first.click()
                    page.wait_for_timeout(1800)
                snap = modal_snapshot(page, fr)
                ev.save_json('status-safe-verify-first-summary', snap)
                ev.shot(page, 'status-safe-verify-first')
                first_events = result['api_events'][before_first:]
                step(result, 'status_safe_verify_open', layers=snap, apiEvents=first_events)
                verify = find_visible_layer(page, '安全设置密码') or find_visible_layer(fr, '安全设置密码')
                if verify and verify.locator('.btn-cancel').count():
                    before_cancel_verify = len(result['api_events'])
                    verify.locator('.btn-cancel').first.click()
                    page.wait_for_timeout(700)
                    snap = modal_snapshot(page, fr)
                    ev.save_json('status-safe-verify-cancel-summary', snap)
                    ev.shot(page, 'status-safe-verify-cancel')
                    step(result, 'status_safe_verify_cancel', layers=snap, apiEvents=result['api_events'][before_cancel_verify:])

                # 错误安全码：Global.UseSafePassword 已打开，确认后直接进验证层；错误码应返回 Status=2 且不写入。
                before_wrong = len(result['api_events'])
                snap = trigger_pause_confirm('status-confirm-wrong')
                lay = find_visible_layer(page, '停押') or find_visible_layer(fr, '停押')
                if lay and lay.locator('.layui-layer-btn0').count():
                    lay.locator('.layui-layer-btn0').first.click()
                    page.wait_for_timeout(900)
                verify = find_visible_layer(page, '安全设置密码') or find_visible_layer(fr, '安全设置密码')
                if verify:
                    verify.locator('input[name=infos]').fill('WrongSafe123')
                    verify.locator('input[type=submit]').click()
                    page.wait_for_timeout(1800)
                snap = modal_snapshot(page, fr)
                ev.save_json('status-safe-wrong-result-summary', snap)
                save_frame_page(ev, 'status-safe-wrong-result-frame', fr)
                ev.shot(page, 'status-safe-wrong-result')
                wrong_events = result['api_events'][before_wrong:]
                step(result, 'status_safe_wrong', layers=snap, apiEvents=wrong_events)
                errlay = find_visible_layer(page, '安全设置密码错误') or find_visible_layer(fr, '安全设置密码错误')
                if errlay and errlay.locator('.layui-layer-btn0').count():
                    errlay.locator('.layui-layer-btn0').first.click()
                    page.wait_for_timeout(600)

                # 正确安全码：停押成功并回读列表状态。
                before_good = len(result['api_events'])
                snap = trigger_pause_confirm('status-confirm-good')
                lay = find_visible_layer(page, '停押') or find_visible_layer(fr, '停押')
                if lay and lay.locator('.layui-layer-btn0').count():
                    lay.locator('.layui-layer-btn0').first.click()
                    page.wait_for_timeout(900)
                verify = find_visible_layer(page, '安全设置密码') or find_visible_layer(fr, '安全设置密码')
                if verify:
                    verify.locator('input[name=infos]').fill(SAFE_CODE_FOR_TEST)
                    verify.locator('input[type=submit]').click()
                    page.wait_for_timeout(3000)
                fr = frame_main(page)
                rowstate = account_summary(fr)
                snap = modal_snapshot(page, fr)
                ev.save_json('status-safe-good-result-summary', {'modal': snap, 'account': rowstate})
                save_frame_page(ev, 'status-safe-good-result-frame', fr)
                ev.shot(page, 'status-safe-good-result')
                good_events = result['api_events'][before_good:]
                step(result, 'status_safe_success', accountRows=(rowstate.get('rows') or [])[:4], apiEvents=good_events)
                # 原筛选是“启用”；停押成功后切到“全部”回读，确认行对象仍在且状态变为停押。
                fr = frame_main(page)
                if fr and fr.locator('select[name=status]').count():
                    fr.locator('select[name=status]').first.select_option('0')
                    page.wait_for_timeout(2000)
                    fr = frame_main(page)
                    allstate = account_summary(fr)
                    ev.save_json('status-after-pause-all-filter-summary', allstate)
                    save_frame_page(ev, 'status-after-pause-all-filter-frame', fr)
                    ev.shot(page, 'status-after-pause-all-filter')
                    step(result, 'status_after_pause_all_filter', hash=allstate.get('hash'), formValues=allstate.get('formValues'), rows=(allstate.get('rows') or [])[:4])
                result['status_safe_api_sequence'] = [{
                    'url': x.get('url'), 'status': x.get('response_status'), 'data': x.get('data_text')
                } for x in result['api_events'] if '/Member/PauseMember' in x.get('url', '')]
                result['alignment_findings'].append({
                    'id': 'status-safe-code-permission-chain', 'apiSequence': result['status_safe_api_sequence'],
                    'note': '本地权限敏感行操作链：状态弹层→确认→Status=7/验证安全码；取消不写、错误拒绝、正确后停押成功。真实只读账号无下线，暂无可配对真实非空样本。',
                })
            else:
                step(result, 'status_popup_skipped', reason='hyqa02 status button missing')

            # A02/A03 即时注单：角色控件、A/B 盘口切换、非空详情和关闭回退。
            page.locator('#nav a[name="monitor"]').first.click(timeout=8000)
            page.wait_for_timeout(3600)
            fr = frame_main(page)
            m0 = monitor_summary(fr)
            ev.save_json('monitor-initial-summary', m0)
            save_frame_page(ev, 'monitor-initial-frame', fr)
            ev.shot(page, 'monitor-initial')
            step(result, 'monitor_initial', globalInfo=m0.get('global'), handicap=m0.get('handicapSelect'), controls=m0.get('controls'), rowCount=m0.get('rowCount'), firstRows=(m0.get('firstRows') or [])[:5])
            result['alignment_findings'].append({
                'id': 'monitor-persona-controls', 'observed_global': m0.get('global'), 'observed_controls': m0.get('controls'),
                'firstOdds': m0.get('firstOdds'), 'firstSell': m0.get('firstSell'),
                'note': '真实二级代理 Level=3/IsAllowAutoReduceOdds=0 时无实时滚单、快速调赔、行列调赔和停开按钮；本项记录本地观察。',
            })

            options = ((m0.get('handicapSelect') or {}).get('options') or [])
            current = (m0.get('handicapSelect') or {}).get('value')
            alt = next((o for o in options if str(o.get('value')) != str(current)), None)
            if fr and alt:
                before = len(result['api_events'])
                fr.locator('select[name=handicapId]').first.select_option(str(alt['value']))
                page.wait_for_timeout(2100)
                fr = frame_main(page)
                mb = monitor_summary(fr)
                ev.save_json('monitor-handicap-%s-summary' % alt['value'], mb)
                save_frame_page(ev, 'monitor-handicap-%s-frame' % alt['value'], fr)
                ev.shot(page, 'monitor-handicap-%s' % alt['value'])
                before_rows = (m0.get('firstRows') or [])[:8]
                after_rows = (mb.get('firstRows') or [])[:8]
                odds_changed = any(a.get('id') == b.get('id') and a.get('odds') != b.get('odds') for a, b in zip(before_rows, after_rows))
                step(result, 'handicap_switch_out', fromValue=current, toValue=alt.get('value'), oddsChanged=odds_changed, apiEvents=result['api_events'][before:], beforeRows=before_rows, afterRows=after_rows)
                result['alignment_findings'].append({
                    'id': 'handicap-switch-odds', 'from': current, 'to': alt.get('value'), 'oddsChanged': odds_changed,
                    'apiEvents': result['api_events'][before:], 'note': '真实同账号 A→B 后同 BetNo 赔率变化；本项记录本地观察。',
                })
                before = len(result['api_events'])
                fr.locator('select[name=handicapId]').first.select_option(str(current))
                page.wait_for_timeout(2100)
                fr = frame_main(page)
                ma = monitor_summary(fr)
                ev.save_json('monitor-handicap-back-summary', ma)
                ev.shot(page, 'monitor-handicap-back')
                step(result, 'handicap_switch_back', toValue=current, apiEvents=result['api_events'][before:], firstRows=(ma.get('firstRows') or [])[:8])
            else:
                step(result, 'handicap_switch_skipped', reason='no alternate option', options=options)

            # 切到“两面盘”让种子注单行可见，再打开行内详情。
            fr = frame_main(page)
            if fr and fr.locator('.subnav a.item').count() > 1:
                fr.locator('.subnav a.item').nth(1).click()
                page.wait_for_timeout(2400)
                fr = frame_main(page)
                ml = monitor_summary(fr)
                ev.save_json('monitor-liangm-summary', ml)
                save_frame_page(ev, 'monitor-liangm-frame', fr)
                ev.shot(page, 'monitor-liangm')
                step(result, 'monitor_liangm_tab', hash=ml.get('hash'), navOn=ml.get('navOn'), rowCount=ml.get('rowCount'), firstRows=(ml.get('firstRows') or [])[:6])

            fr = frame_main(page)
            if fr and fr.locator('tr[id="201201"] .fn-view-detail').count():
                before = len(result['api_events'])
                fr.locator('tr[id="201201"] .fn-view-detail').first.click()
                page.wait_for_timeout(2200)
                fr = frame_main(page)
                detail = {
                    'layers': layer_summary(fr) if fr else [],
                    'bodyTail': fr.locator('body').inner_text()[-2200:] if fr else '',
                }
                ev.save_json('monitor-detail-open-summary', detail)
                save_frame_page(ev, 'monitor-detail-open-frame', fr)
                ev.shot(page, 'monitor-detail-open')
                step(result, 'monitor_detail_open', layers=detail.get('layers'), apiEvents=result['api_events'][before:])
                detail_text = json.dumps(detail.get('layers'), ensure_ascii=False)
                result['alignment_findings'].append({
                    'id': 'monitor-detail-seeded-row', 'contains_hyqa02': 'hyqa02' in detail_text,
                    'contains_seed_betid': ('9330201' in detail_text or '9330211' in detail_text), 'contains_foreign_old_member': 'huiyuan111' in detail_text,
                    'note': '非空详情应只包含当前期/当前 BetNo 且归属当前代理树的注单；本项记录本地观察。',
                })
                if fr and fr.locator('.layui-layer:visible .layui-layer-close, .layui-layer:visible .layui-layer-close1').count():
                    fr.locator('.layui-layer:visible .layui-layer-close, .layui-layer:visible .layui-layer-close1').first.click()
                    page.wait_for_timeout(900)
                fr = frame_main(page)
                closed = fr.evaluate('''()=>({visibleLayers:[...document.querySelectorAll('.layui-layer')].filter(x=>!!(x.offsetWidth||x.offsetHeight||x.getClientRects().length)).length,hash:location.hash,period:(document.getElementById('PeriodId')||{}).innerText||''})''') if fr else {}
                ev.save_json('monitor-detail-closed-summary', closed)
                ev.shot(page, 'monitor-detail-closed')
                step(result, 'monitor_detail_close', **closed)
            else:
                step(result, 'monitor_detail_skipped', reason='seed row 201201 detail action missing')

            result['passed'] = True
    except Exception as e:
        result['exception'] = repr(e)
        step(result, 'exception', error=repr(e))
    finally:
        try:
            STATE_FILE.write_bytes(state_backup)
            BETS_FILE.write_bytes(bets_backup)
            result['restored'] = True
        except Exception as e:
            result['restored'] = False
            result['restore_error'] = repr(e)
        for obj in (ctx, browser):
            try:
                if obj:
                    obj.close()
            except Exception:
                pass
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('RESULT', json.dumps({'passed': result.get('passed'), 'out': str(OUTDIR), 'exception': result.get('exception'), 'restored': result.get('restored')}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
