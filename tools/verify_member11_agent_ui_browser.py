#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# C8 补强：代理端真实浏览器 UI 开直属 Level11 + 退水初始化；只验证本地仿真，不触真实站。
import json,os,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project');sys.path.insert(0,str(ROOT/'shared'))
import sim
OUT=ROOT/'capture-evidence/local-verification/member11-agent-ui-browser';OUT.mkdir(parents=True,exist_ok=True)
AGENT=local_sim_harness.base_url('agent')

def step(res,n,**kw):
    res['steps'].append(dict(name=n,**kw));print('STEP',n,kw,flush=True)
def login(page):
    page.goto(AGENT+'/Member/Login',wait_until='domcontentloaded',timeout=15000)
    page.fill('input[name="account"]','zzkk688888');page.fill('input[name="password"]','x')
    page.locator('#btn_submit,input[type=submit]').first.click();page.wait_for_timeout(3500)
def wait_frame(page):
    for _ in range(30):
        fr=next((f for f in page.frames if f.name=='ifr_main'),None)
        if fr:return fr
        page.wait_for_timeout(400)
    raise RuntimeError('agent game frame missing')
def fill_name(fr,name,val):
    fr.evaluate('''(x)=>{const e=document.querySelector(`[name="${x.name}"]`);if(!e)throw new Error('missing '+x.name);e.value=x.value;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}''',{'name':name,'value':val})
def close_success_alert(fr,page):
    for _ in range(18):
        try:
            hit=fr.evaluate('''()=>{for(const layer of document.querySelectorAll('.layui-layer')){const cs=getComputedStyle(layer);if(cs.display==='none'||cs.visibility==='hidden')continue;if(layer.querySelector('#usesafepassword'))continue;const btn=layer.querySelector('.layui-layer-btn0');if(btn){btn.click();return true}}return false}''')
            if hit:page.wait_for_timeout(900);return True
        except Exception:pass
        page.wait_for_timeout(450)
    return False
def handle_safe(fr,page):
    # 本地仿真演示安全码，不是真实站凭据。
    for _ in range(16):
        try:
            loc=fr.locator('#usesafepassword [name="infos"],[name="infos"]')
            if loc.count():
                loc.first.fill('safe123');fr.locator('#usesafepassword input[type=submit]').first.click()
                page.wait_for_timeout(4200);return True
        except Exception:pass
        page.wait_for_timeout(450)
    return False
def taps_for(taps,name):
    arr=[x for x in taps if name in x.get('url','')]
    return arr,(arr[-1].get('response_json') if arr else None)
def main():
    state0=open(sim.STATE_FILE,'rb').read();bets0=open(sim.BETS_FILE,'rb').read()
    suffix=str(int(time.time()))[-6:];acct='bu'+suffix;pw='pw'+suffix
    res={'passed':False,'steps':[],'account':acct}
    try:
        # 本地 fixture：真实上级应有可用额度；当前共享演示主号常被其它工单压到 0。
        # 先补足本地父级余额，验证结束仍由 finally 恢复原 state。
        parent=sim._agent_account_find(4327465)
        parent['Amount']=max(int(parent.get('Amount') or 0),1000)
        parent['Balance']=max(int(parent.get('Balance') or 0),1000)
        sim._agent_account_replace(parent)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            ctx=browser.new_context(viewport={'width':1500,'height':950});taps=[]
            def on_response(resp):
                if 'CreateMember' not in resp.url and 'UpdateMemberLimitWater' not in resp.url:return
                it={'url':resp.url,'status':resp.status,'post_data':resp.request.post_data}
                try:it['response_json']=resp.json()
                except Exception as e:it['response_error']=repr(e)
                taps.append(it)
            ctx.on('response',on_response)
            page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            login(page);step(res,'login',url=page.url)
            fr=wait_frame(page)
            fr.evaluate("() => G.util.setHash('#!account.list?MemberLevel=11')");page.wait_for_timeout(4300)
            page.screenshot(path=str(OUT/'agent-member11-list.png'),full_page=True)
            fr.evaluate('''()=>{const e=document.querySelector('.fn-add-member');if(!e)throw new Error('missing add member');e.click()}''');page.wait_for_timeout(4300)
            shell=page.main_frame;cnt=shell.locator('#select_parent select[name=MemberLevel]').count()
            step(res,'parent_selector',count=cnt)
            if cnt:
                shell.locator('#select_parent select[name=MemberLevel]').select_option('2');page.wait_for_timeout(3600)
                rows=shell.evaluate('''()=>[...document.querySelectorAll('#select_parent #tbody tr')].map(tr=>({text:tr.innerText,links:[...tr.querySelectorAll('a.fn-addsub')].map(a=>({text:a.innerText,name:a.getAttribute('name')}))}))''')
                (OUT/'parent-level2-rows.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
                picked=shell.evaluate('''()=>{const as=[...document.querySelectorAll('#select_parent .fn-addsub')].filter(a=>a.innerText.includes('直属会员'));if(!as.length)return null;const a=as[0],n=a.getAttribute('name');a.click();return n}''')
                step(res,'parent_picked',link=picked);page.wait_for_timeout(5600)
            h=fr.evaluate('location.hash')
            if 'account.account_basic' not in h:
                raise RuntimeError('member form not opened: '+h)
            step(res,'member_form_open',hash=h)
            page.screenshot(path=str(OUT/'agent-member11-form.png'),full_page=True)
            for name,val in [('Account',acct),('Nickname','C8UI验收'),('LoginPwd',pw),('AgainLoginPwd',pw),('Amount','100')]:fill_name(fr,name,val)
            fields=fr.evaluate('''()=>[...document.querySelectorAll('form input,form select,form textarea')].filter(e=>e.name).map(e=>({name:e.name,type:e.type,value:e.type==='password'?'<redacted>':e.value,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
            (OUT/'before-create-fields.json').write_text(json.dumps(fields,ensure_ascii=False,indent=2),encoding='utf-8')
            fr.locator('.fn-submit').first.click()
            step(res,'create_safe_dialog',seen=handle_safe(fr,page))
            close_success_alert(fr,page)
            for _ in range(18):
                if 'account.account_returnwater' in fr.evaluate('location.hash'):break
                close_success_alert(fr,page);page.wait_for_timeout(500)
            arr,create_final=taps_for(taps,'CreateMember')
            step(res,'create_response',count=len(arr),statuses=[(x.get('response_json') or {}).get('Status') for x in arr],final=create_final,hash=fr.evaluate('location.hash'))
            if not(create_final and create_final.get('Status')==1 and str(create_final.get('Data') or '').isdigit()):raise RuntimeError('UI CreateMember success not confirmed')
            mid=int(create_final['Data']);step(res,'created_level11_ui',member_id=mid)
            page.screenshot(path=str(OUT/'agent-member11-returnwater.png'),full_page=True)
            fr.locator('#account_returnwater input[type=submit][value*="保存"],input[type=submit][value*="保存"]').first.click()
            step(res,'returnwater_safe_dialog',seen=handle_safe(fr,page))
            close_success_alert(fr,page)
            rw,rw_final=taps_for(taps,'UpdateMemberLimitWater')
            step(res,'returnwater_response',count=len(rw),statuses=[(x.get('response_json') or {}).get('Status') for x in rw],final=rw_final)
            if not(rw_final and rw_final.get('Status')==1):raise RuntimeError('UI UpdateMemberLimitWater success not confirmed')
            row=sim._agent_account_find(mid)
            step(res,'state_verified',row={k:row.get(k) for k in ['MemberId','Account','MemberLevel','ParentId','ParentLevel','Amount','Balance','ReturnWaterDone','IsCanDelete']})
            ok=row and row.get('ParentId')==4327465 and row.get('ParentLevel')==2 and row.get('MemberLevel')==11 and row.get('Balance')==100 and row.get('ReturnWaterDone') is True
            if not ok:raise RuntimeError('state mismatch')
            (OUT/'write-taps.json').write_text(json.dumps(taps,ensure_ascii=False,indent=2),encoding='utf-8')
            res['passed']=not errors;res['errors']=errors;res['member_id']=mid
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
