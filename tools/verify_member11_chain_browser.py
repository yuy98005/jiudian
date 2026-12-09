#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C8 本地浏览器全链：Level11 初始化 -> 会员下注 -> 上级代理即时注单可见。"""
import json,os,sys,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project');sys.path.insert(0,str(ROOT/'shared'))
import sim
OUT=ROOT/'capture-evidence/local-verification/member11-chain-browser';OUT.mkdir(parents=True,exist_ok=True)
MEMBER=local_sim_harness.base_url('member');AGENT=local_sim_harness.base_url('agent')
def enc(text):
 key=serialization.load_pem_private_key(open(os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(),password=None).public_key()
 return key.encrypt(text.encode(),padding.PKCS1v15()).hex().upper()
def dp(o):return {'Data':json.dumps(o,ensure_ascii=False)}
def step(res,n,**kw):res['steps'].append(dict(name=n,**kw));print('STEP',n,kw,flush=True)
def login(page,base,acct,pw):
 page.goto(base+'/Member/Login',wait_until='domcontentloaded',timeout=15000);page.fill('input[name="account"]',acct);page.fill('input[name="password"]',pw);page.locator('#btn_submit,input[type=submit]').first.click();page.wait_for_timeout(3000)
def main():
 state0=open(sim.STATE_FILE,'rb').read();bets0=open(sim.BETS_FILE,'rb').read()
 suffix=str(int(time.time()))[-6:];acct='bm'+suffix;oldpw='pw'+suffix;custom='bc'+suffix;newpw='np'+suffix
 res={'passed':False,'steps':[],'account':acct,'custom_account':custom}
 try:
  payload={'Info':enc(acct+','+oldpw),'ParentId':'4327465','MemberLevel':'11','Nickname':'C8浏览器验收','MoneyType':'1','BalanceGroupSetting':[{'BalanceGroup':'1','ParentHoldRateQuick':'0','ProfitLimitRate':'0','Amount':'100','IsNextDayAmountEnabled':False,'NextDayAmount':'0'}],'CompetitionSetting':[],'GameSetting':[{'GameId':2001,'WaterMode':'1'}],'IsMultipleBet':True,'HoldSetting':[{'GameId':gid,'HoldRate':'0'} for gid in sim.GAME_CONFIGS]}
  r=sim.api_agent_create_member(dp(payload));assert r['Status']==1,r;mid=int(r['Data']);step(res,'created_level11',member_id=mid)
  rw={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[{'MarketTypeId':21001,'OneBetMin':'2','OneBetMax':'50000','OneItemMax':'300000','WaterSetting':[{'HandicapId':str(h),'MarketTypeId':'21001','WaterRate':'0.865'} for h in range(1,10)]}], 'EarnWaterHandicap':[], 'SyncLimitWaterGameIds':[]}
  assert sim.api_agent_update_member_limit_water(dp(rw))['Status']==1;step(res,'returnwater_done')
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True,args=['--no-sandbox']);ctx=browser.new_context(viewport={'width':1500,'height':950});page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   login(page,MEMBER,acct,oldpw);page.wait_for_url('**/Member/BindOtp*',timeout=12000);step(res,'member_bindotp',url=page.url)
   page.screenshot(path=str(OUT/'member-bindotp.png'),full_page=True)
   page.locator('#giveup').click();page.wait_for_timeout(900);page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click();page.wait_for_timeout(900);page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click();page.wait_for_url('**/Member/GetAgreement*',timeout=12000);step(res,'member_agreement',url=page.url)
   page.screenshot(path=str(OUT/'member-agreement.png'),full_page=True)
   # 协议页会先弹公告，真实用户需先关闭公告遮罩再点“同意”。
   if page.locator('.layui-layer:visible').count():
    page.locator('.layui-layer:visible .layui-layer-btn0,.layui-layer:visible .layui-layer-close').first.click(force=True);page.wait_for_timeout(600)
   page.locator('.fn-agree').first.click(force=True);page.wait_for_url('**/Member/ChangeCustomAccount*',timeout=12000);step(res,'member_custom_page',url=page.url)
   page.screenshot(path=str(OUT/'member-custom.png'),full_page=True)
   for sel,val in [('#custom_account',custom),('#old_password',oldpw),('#new_pwd',newpw),('#confirm_password',newpw)]:page.locator(sel).fill(val)
   page.locator('#btn_submit').click();page.wait_for_url('**/App/Index*',timeout=12000);page.wait_for_timeout(3000);step(res,'member_app_after_custom',url=page.url)
   # 自定义账号+新密码必须能独立重新登录；下注使用这个重登会话，而不是继承首次初始化会话。
   ctxr=browser.new_context(viewport={'width':1500,'height':950});page=ctxr.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
   login(page,MEMBER,custom,newpw);step(res,'member_custom_relogin_first_url',url=page.url)
   if 'GetAgreement' in page.url:
    if page.locator('.layui-layer:visible').count():
     page.locator('.layui-layer:visible .layui-layer-btn0,.layui-layer:visible .layui-layer-close').first.click(force=True);page.wait_for_timeout(600)
    page.locator('.fn-agree').first.click(force=True);page.wait_for_timeout(2500)
   page.wait_for_url('**/App/Index*',timeout=12000);page.wait_for_timeout(2600);step(res,'member_custom_relogin_app',url=page.url)
   # 会员端真实浏览器下注 1 元。
   fr=None
   for _ in range(20):
    fr=next((f for f in page.frames if f.name=='ifr_main'),None)
    if fr:break
    page.wait_for_timeout(500)
   if not fr:raise RuntimeError('game frame missing')
   opened=False;item=None
   for _ in range(24):
    try:
     item=fr.evaluate('''()=>{const el=[...document.querySelectorAll('.item')].find(x=>!x.className.includes('status-stop')&&!x.querySelector('input')?.disabled);if(!el)return null;return {id:el.id,odds:el.querySelector('.status1')?.innerText.trim()}}''')
     if item and fr.evaluate('window.G&&G.instance&&G.instance.bet&&G.instance.bet.status===true'):opened=True;break
    except Exception:pass
    page.wait_for_timeout(1800)
   step(res,'bet_open_item',opened=opened,item=item)
   if not(opened and item):raise RuntimeError('no open bet item')
   before=sim._agent_account_find(mid)['Balance']
   fr.locator('[id="'+item['id']+'"]').first.click(force=True);page.wait_for_timeout(300);fr.fill('#betmoney','1');fr.locator('#btn_orderconfirm').click(force=True);page.wait_for_timeout(1000);fr.locator('#order #btn_submit').click(force=True);page.wait_for_timeout(1800)
   row=sim._agent_account_find(mid);bets=[b for b in sim._bets() if int(b.get('MemberId') or 0)==mid]
   step(res,'member_browser_bet',count=len(bets),balance_before=before,balance_after=row['Balance'],lv2=(bets[0].get('Lv2Account') if bets else None))
   if len(bets)!=1 or row['Balance']!=before-1:raise RuntimeError('bet mutation mismatch')
   betno=str(bets[0]['BetNo'])
   page.screenshot(path=str(OUT/'member-after-bet.png'),full_page=True)
   # 上级代理浏览器登录并调即时注单接口，验证层级归属可见。
   ctx2=browser.new_context(viewport={'width':1500,'height':950});ap=ctx2.new_page();login(ap,AGENT,'zzkk688888','x');ap.wait_for_timeout(3500)
   data=ap.evaluate('''async(betNo)=>{const r=await fetch('/Monitor/GetBetList?betNo='+encodeURIComponent(betNo)+'&pageIndex=1&pageSize=20',{headers:{'X-Requested-With':'XMLHttpRequest'}});return r.json()}''',betno)
   rows=(data.get('Data') or {}).get('BetList') or []
   step(res,'agent_monitor_bet_visible',count=len(rows),row=rows[0] if rows else None)
   if not rows or rows[0].get('MemberAccount')!=acct or rows[0].get('Lv2Account')!='zzkk688888':raise RuntimeError('agent monitor hierarchy mismatch')
   ap.screenshot(path=str(OUT/'agent-monitor.png'),full_page=True)
   res['passed']=not errors;res['errors']=errors
   browser.close()
 except Exception as e:
  step(res,'exception',error=repr(e));res['exception']=repr(e)
 finally:
  open(sim.STATE_FILE+'.restoretmp','wb').write(state0);os.replace(sim.STATE_FILE+'.restoretmp',sim.STATE_FILE)
  open(sim.BETS_FILE+'.restoretmp','wb').write(bets0);os.replace(sim.BETS_FILE+'.restoretmp',sim.BETS_FILE)
 (OUT/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res.get('passed'),'steps':[(x['name'],x.get('error','')) for x in res['steps']]},ensure_ascii=False,indent=2))
 if not res.get('passed'):raise SystemExit(1)
if __name__=='__main__':main()
