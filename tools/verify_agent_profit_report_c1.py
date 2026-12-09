#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C1 profit_report 8 子页本地业务验收：种注单后按真实 hash 路由渲染并核对数值。"""
import json, re, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); sys.path.insert(0,str(ROOT/'shared'))
import sim
BASE=local_sim_harness.base_url('agent')
OUT=ROOT/'capture-evidence/local-verification/agent-profit-report-c1'; OUT.mkdir(parents=True,exist_ok=True)

def login(page):
    page.goto(BASE+'/',wait_until='domcontentloaded',timeout=10000)
    page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(400)
    page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(250)
    if page.locator('.fn-device-type').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(250)
    page.locator('a.url').first.click(); page.wait_for_timeout(650)
    page.fill('input[name=account]','zzkk688888'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(2500)
    for _ in range(4):
        btn=page.locator('.layui-layer:visible .layui-layer-btn0,.layui-layer:visible .layui-layer-close').first
        if not btn.count(): break
        btn.click(force=True); page.wait_for_timeout(250)
    if page.locator('.fn-agree').count(): page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(1000)

def seed():
    today=time.strftime('%Y-%m-%d'); now=today+' 10:00:00'
    st=sim._state(); st.setdefault('finance',{})['report_hold_rate']=0.2; st['finance']['report_member_water_rate']=0.5; sim._save_json(sim.STATE_FILE,st)
    base={'GameId':2001,'GameName':'英国赛车','EventName':'英国赛车','PeriodNo':'20261209001','BetNo':'203401','BetNoFullName':'第三名 龙','BetNoName':'第三名 龙','Odds':2.0,'Account':'c1verifymember','BetStatus':1,'IsCancel':False,'IsPrint':False,'FailReason':'','ChildItem':[],'SettleStatus':1,'SettleTime':now}
    rows=[dict(base,BetId=992201,BetMoney=20.0,BetTime=now,ResultMoney=40.0,ResultStatus='赢',MemberProfitMoney=20.0),dict(base,BetId=992202,BetMoney=10.0,BetTime=now,ResultMoney=0.0,ResultStatus='输',MemberProfitMoney=-10.0)]
    sim._save_json(sim.BETS_FILE,rows)
    return today

def main():
    backups={fp:open(fp,'rb').read() for fp in (sim.STATE_FILE,sim.BETS_FILE)}
    res={'passed':False,'pages':{},'errors':[]}
    try:
        today=seed(); qs=urllib.parse.urlencode({'startDate':today,'endDate':today,'reportType':'0','settleStatus':'1','start':today,'end':today,'gameIds':'2001','backendIds':'','EnabledProfitReportStatus':'0'})
        api=sim.api_profit_report_summary(dict(urllib.parse.parse_qsl(qs)))['Data']; row=api['DataList'][0]; pid=row['ChildId']
        routes=[
          ('profit_report','#!profit_report'),('list','#!profit_report.list?'+qs),
          ('ledger','#!profit_report.ledger?'+qs.replace('reportType=0','reportType=1')),
          ('larger','#!profit_report.larger|ledger?'+qs.replace('reportType=0','reportType=2')+'&ledgerlargerid=1'),
          ('myhold','#!profit_report.myhold|list?'+qs.replace('reportType=0','reportType=3')),
          ('member_summary','#!profit_report.member_summary?'+qs+'&parentid=%s&childtype=6'%pid),
          ('detail','#!profit_report.detail?'+qs+'&parentid=%s&childtype=6'%pid),
          ('contribution','#!profit_report.contribution?'+qs.replace('reportType=0','reportType=7'))]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True); page=browser.new_page(viewport={'width':1400,'height':950})
            login(page)
            for name,h in routes:
                page.evaluate('h=>G.util.setHash(h)',h); page.wait_for_timeout(2300)
                txt=page.locator('#main').inner_text(timeout=5000); page.screenshot(path=str(OUT/(name+'.png')),full_page=True)
                ok='Template Error' not in txt and len(txt)>20
                if name not in ('profit_report','contribution'):
                    ok=ok and ('30' in txt or '30.00' in txt) and ('10' in txt or '10.00' in txt)
                if name=='contribution': ok=ok and 'c1verifymember' in txt
                res['pages'][name]={'ok':ok,'textlen':len(txt),'sample':txt[:220]}
                if not ok: res['errors'].append(name)
            browser.close()
        res['passed']=not res['errors']
    except Exception as e:
        res['errors'].append(repr(e))
    finally:
        for fp,data in backups.items(): open(fp,'wb').write(data)
    (OUT/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(res,ensure_ascii=False))
    return 0 if res['passed'] else 1
if __name__=='__main__': raise SystemExit(main())
