#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实代理账号锁定/解锁取证：只操作测试代理 4330039，先锁定再恢复解锁。"""
import json, os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

OUT=Path('/opt/workspaces/other-project/capture-evidence/agent2-disable-ops-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT)
MID='4330039'; ACCOUNT='dx84985991'
ENDPOINTS=('DisableMember','ResumeDisabledMember')
res={'passed':False,'steps':[]}
def step(n,**kw):res['steps'].append(dict(name=n,**kw));store.emit(kind='lock_step',name=n,**kw)
def secret(key):
 for l in Path('/opt/ops/secrets/daxin.env').read_text(encoding='utf-8').splitlines():
  if l.startswith(key+'='):return l.split('=',1)[1]
 return ''

def tap(ctx):
 fp=store.outdir/'maps'/'write-taps.jsonl';fp.parent.mkdir(exist_ok=True)
 def handler(route):
  req=route.request
  if not any('/Member/'+ep in req.url for ep in ENDPOINTS):route.continue_();return
  recd={'url':req.url,'method':req.method,'post_data':req.post_data or ''}
  try:
   resp=route.fetch();body=resp.body();text=body.decode('utf-8','replace')
   recd.update({'status':resp.status,'response_text':text})
   try:recd['response_json']=json.loads(text)
   except:pass
   open(fp,'a',encoding='utf-8').write(json.dumps(recd,ensure_ascii=False)+'\n')
   route.fulfill(response=resp)
  except Exception as e:
   recd['tap_error']=repr(e);open(fp,'a',encoding='utf-8').write(json.dumps(recd,ensure_ascii=False)+'\n')
   try:route.continue_()
   except:pass
 for ep in ENDPOINTS:ctx.route('**/Member/%s*'%ep,handler)

def read_taps(ep):
 fp=OUT/'maps'/'write-taps.jsonl';rows=[]
 if fp.exists():
  for line in fp.read_text(encoding='utf-8').splitlines():
   try:x=json.loads(line)
   except:continue
   if ep in x.get('url',''):rows.append(x)
 return rows

def fix_frame(page):
 fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
 page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.visibility='visible';f.style.width='1450px';f.style.height='900px';f.setAttribute('width','1450');f.setAttribute('height','900')}}''')
 return fr

def confirm_and_safe(page,fr,label):
    # 确认弹窗可能在 frame 或 shell page；保存证据后用真实鼠标点“确定”。
    page.wait_for_timeout(1200)
    store.save_page(label+'-confirm-frame',fr.content());store.shot(page,label+'-confirm')
    text=''
    for obj in (fr,page):
        try:text += '\n'+obj.locator('body').inner_text()[-1000:]
        except Exception:pass
    step(label+'_confirm_text',text=text[-900:])
    clicked=False
    for obj in (fr,page):
        try:
            loc=obj.locator('.layui-layer-btn a',has_text='确定')
            if loc.count():
                loc.first.click();clicked=True;break
        except Exception:pass
    step(label+'_confirm_click',clicked=clicked)
    # Status=7 后 usesafepassword 是异步 module 渲染；必须轮询可见输入框，不能只等固定时间。
    target=None;visible_index=0
    for _ in range(24):
        for obj in (fr,page):
            try:
                loc=obj.locator('#usesafepassword [name="infos"],[name="infos"]')
                for i in range(loc.count()):
                    if loc.nth(i).is_visible():
                        target=obj;visible_index=i;break
                if target:break
            except Exception:pass
        if target:break
        page.wait_for_timeout(500)
    count=1 if target else 0
    step(label+'_safe_count',count=count)
    if target:
        store.save_page(label+'-safe-dialog',target.content());store.shot(page,label+'-safe')
        target.locator('#usesafepassword [name="infos"],[name="infos"]').nth(visible_index).fill(secret('DAXIN_AGENT_SAFE_PASSWORD'))
        target.locator('#usesafepassword input[type=submit]').first.click()
    page.wait_for_timeout(7000)

def row_state(fr):
 return fr.evaluate('''(mid)=>{const b=document.querySelector(`.btn_isdisabled_member[data-memberid="${mid}"]`);const tr=b?b.closest('tr'):null;return {found:!!b,state:b&&b.getAttribute('data-state'),text:b&&b.innerText,rowText:tr&&tr.innerText.slice(0,700)}}''',MID)

def do_one(page,fr,action):
 # action: lock 或 unlock。先打开状态菜单，再点对应操作。
 sel='.btn_isdisabled_member[data-memberid="%s"]'%MID
 store.save_page(action+'-before-list',fr.content());store.shot(page,action+'-before')
 before=row_state(fr);step(action+'_before',**before)
 opened=fr.evaluate('''(sel)=>{const b=document.querySelector(sel);if(!b)return false;const holder=b.closest('.status-hd');const p=holder&&holder.querySelector(':scope > .fn-status-popup');if(!p)return false;p.click();return true}''',sel)
 page.wait_for_timeout(900)
 store.save_page(action+'-menu-open',fr.content());store.shot(page,action+'-menu')
 step(action+'_menu_opened',opened=opened)
 fr.locator(sel).click()
 confirm_and_safe(page,fr,action)
 page.wait_for_timeout(3000)
 # 列表可能已 reload；等待按钮状态变化或重新出现。
 try:fr.wait_for_selector(sel,timeout=10000)
 except:pass
 after=row_state(fr);step(action+'_after',**after)
 store.save_page(action+'-after-list',fr.content());store.shot(page,action+'-after')
 ep='DisableMember' if action=='disable' else 'ResumeDisabledMember'
 taps=read_taps(ep);step(action+'_responses',count=len(taps),statuses=[x.get('response_json',{}).get('Status') for x in taps],final=(taps[-1].get('response_json') if taps else None))
 return before,after,taps

with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc');logged='/App/Index' in page.url
  step('login',logged=logged)
  if not logged:raise RuntimeError('login failed')
  tap(ctx)
  fr=fix_frame(page)
  fr.evaluate("() => G.util.setHash('#!account.list?MemberLevel=3&parentid=0&status=0&moneytype=0&membertype=0')")
  page.wait_for_timeout(6000)
  b1,a1,t1=do_one(page,fr,'disable')
  ok_disable=bool(t1 and (t1[-1].get('response_json') or {}).get('Status')==1)
  time.sleep(5)
  b2,a2,t2=do_one(page,fr,'enable')
  ok_enable=bool(t2 and (t2[-1].get('response_json') or {}).get('Status')==1)
  res['passed']=bool(ok_disable and ok_enable and a1.get('state')=='false' and a2.get('state')=='true')
  step('final',ok_disable=ok_disable,ok_enable=ok_enable,passed=res['passed'])
 except Exception as e:step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except:pass
(OUT/'lock-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
