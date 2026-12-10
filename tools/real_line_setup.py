#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多级测试线配置（授权树内真实写）：一级 zzkk688888 → agent2(二级) → 测试会员。
1) agent2：（额度暂不动，一级无可分配额度）线总占成 50、一级在各游戏占成 20；退水不改
2) 会员：agent2 在各游戏占成 50
3) 会员退水：C 盘(HandicapId=3)，2001 退水 3.0（满水 3.865）
每步走真实页面表单 + 安全码；提交后回读核对，失败即停。不输出任何凭据。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
SEC=rec.load_secrets()
OUT=Path('/opt/workspaces/other-project/capture-evidence')/('line-setup-'+time.strftime('%Y%m%d-%H%M%S'))
A2=int(SEC.get('DAXIN_TEST_AGENT2_MEMBER_ID') or 4330039); M=int(SEC.get('DAXIN_TEST_HIER_MEMBER_ID') or 4330789)
GET=r'''async ({path,params}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
 const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return j;}'''
SETV='''(a)=>{const els=[...document.querySelectorAll(a.sel)].filter(e=>!a.vis||e.offsetWidth||e.offsetHeight); if(!els.length) throw new Error('no '+a.sel); for(const e of els){e.value=a.v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true})); e.dispatchEvent(new Event('blur',{bubbles:true}))} return els.length}'''
HOOK="""()=>{window.__posts=[];if(!window.__ph){window.__ph=1;const old=G.post;G.post=function(o){try{window.__posts.push({url:o.url,data:String(o.data&&o.data.Data||'').replace(/"Info":"[^"]*"/,'"Info":"<r>"'),hasInfoS:!!(o.data&&o.data.InfoS)})}catch(e){};return old.apply(this,arguments)}}}"""
res={'steps':[],'passed':False}
def step(n,**k): res['steps'].append(dict(name=n,**k)); print(n,json.dumps(k,ensure_ascii=False)[:600],flush=True)

def submit(pg,fr,root,store,label):
    fr.evaluate(HOOK)
    fr.evaluate('(r)=>{const root=document.querySelector(r)||document;const b=root.querySelector(".fn-submit")||[...root.querySelectorAll("input[type=submit]")].find(x=>(x.value||"").includes("保存"));if(!b)throw new Error("no submit");(window.jQuery?window.jQuery(b).click():b.click())}',root)
    pg.wait_for_timeout(3500)
    tgt=None
    for obj in (pg,fr):
        try:
            if obj.locator('#usesafepassword [name="infos"]').count(): tgt=obj;break
        except Exception: pass
    if tgt:
        tgt.locator('#usesafepassword [name="infos"]').first.fill(SEC['DAXIN_AGENT_SAFE_PASSWORD'])
        tgt.locator('#usesafepassword input[type=submit]').first.click(); pg.wait_for_timeout(7000)
    else: pg.wait_for_timeout(3000)
    store.shot(pg,label+'-after')
    msgs=[]
    for obj in (pg,fr):
        try: msgs+=obj.evaluate('()=>[...document.querySelectorAll(".layui-layer-content,.layui-layer-dialog")].map(e=>e.innerText.trim()).filter(Boolean)')
        except Exception: pass
    posts=fr.evaluate('()=>window.__posts||[]')
    store.save_json(label+'-posts',posts)
    return {'safe':bool(tgt),'msgs':msgs[:4],'posts':[p['url'] for p in posts]}

def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT)
    with sync_playwright() as p:
        b=c=pg=None
        try:
            b,c,pg=rec.login_flow(p,store,'agent','pc')
            fr=rec.wait_game_frame(pg,2001,timeout_ms=18000)
            pg.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.width='1450px';f.style.height='1200px'}}''')
            # ---- 1) agent2 基本资料
            fr.evaluate('(h)=>G.util.setHash(h)',f'#!account.account_basic?MemberLevel=3&memberid={A2}&parent_level=2&gameid=2001&type=edit'); pg.wait_for_timeout(6500)
            for sel,v in [('#account_basic input[name="TotalHoldRate"]','50'),('#account_basic input[name="ParentHoldRateQuick"]','20'),('#account_basic input.HoldRate','20')]:
                fr.evaluate(SETV,{'sel':sel,'v':v,'vis':False})
            r=submit(pg,fr,'#account_basic',store,'agent2-basic'); step('agent2_basic_submit',**r)
            time.sleep(4)
            s=fr.evaluate(GET,{'path':'/Member/GetMemberSetting','params':{'MemberLevel':'3','memberid':str(A2),'parent_level':'2','gameid':'2001','type':'edit'}})
            store.save_json('agent2-setting-after',s); bg=(s or {}).get('Data',{}).get('BalanceGroupSetting',[{}])[0]
            hs=[(h['GameId'],h['HoldRate']) for h in (s or {}).get('Data',{}).get('HoldSetting') or []]
            step('agent2_readback',Amount=bg.get('Amount'),TotalHoldRate=bg.get('TotalHoldRate'),HoldSetting=hs)
            if not (bg.get('TotalHoldRate')==50 and all(x[1]==20 for x in hs)): raise RuntimeError('agent2 readback mismatch')
            time.sleep(6)
            # ---- 2) 会员基本资料
            fr.evaluate('(h)=>G.util.setHash(h)',f'#!account.account_basic?MemberLevel=11&memberid={M}&parent_level=3&gameid=2001&type=edit'); pg.wait_for_timeout(6500)
            for sel,v in [('#account_basic input[name="ParentHoldRateQuick"]','50'),('#account_basic input.HoldRate','50')]:
                fr.evaluate(SETV,{'sel':sel,'v':v,'vis':False})
            r=submit(pg,fr,'#account_basic',store,'member-basic'); step('member_basic_submit',**r)
            time.sleep(4)
            s=fr.evaluate(GET,{'path':'/Member/GetMemberSetting','params':{'MemberLevel':'11','memberid':str(M),'parent_level':'3','gameid':'2001','type':'edit'}})
            store.save_json('member-setting-after',s); bg=(s or {}).get('Data',{}).get('BalanceGroupSetting',[{}])[0]
            hs=[(h['GameId'],h['HoldRate']) for h in (s or {}).get('Data',{}).get('HoldSetting') or []]
            step('member_readback',Amount=bg.get('Amount'),Balance=bg.get('Balance'),HoldSetting=hs)
            if not all(x[1]==50 for x in hs): raise RuntimeError('member readback mismatch')
            time.sleep(6)
            # ---- 3) 会员退水：C 盘 + 2001 退水 3.0
            fr.evaluate('(h)=>G.util.setHash(h)',f'#!account.account_returnwater?memberid={M}&MemberLevel=11&parent_level=3&gameid=2001'); pg.wait_for_timeout(6500)
            fr.evaluate('()=>{const r=document.querySelector(\'#account_returnwater input[name="HandicapIds_1"][value="3"]\');if(!r)throw new Error("no handicap radio");r.checked=true;r.dispatchEvent(new Event("click",{bubbles:true}));r.dispatchEvent(new Event("change",{bubbles:true}));if(window.jQuery)jQuery(r).trigger("click").trigger("change")}')
            pg.wait_for_timeout(1500)
            n=fr.evaluate(SETV,{'sel':'#account_returnwater input.returnwaterrate','v':'3','vis':True}); step('water_inputs_visible',count=n)
            store.shot(pg,'member-water-before-submit')
            r=submit(pg,fr,'#account_returnwater',store,'member-water'); step('member_water_submit',**r)
            time.sleep(4)
            w=fr.evaluate(GET,{'path':'/Member/GetMemberQuickLimitWater','params':{'memberid':str(M),'MemberLevel':'11','parent_level':'3','gameid':'2001'}})
            store.save_json('member-water-after',w); D=(w or {}).get('Data',{})
            hids=(D.get('EarnWaterHandicap') or [{}])[0].get('HandicapIds')
            c3=[[x['ReturnWaterRate'] for x in m['WaterSettingList'] if x['HandicapId']==3] for m in D.get('LimitWaterSetting',[])]
            step('member_water_readback',HandicapIds=hids,C_water_per_market=c3)
            res['passed']= hids==[3] and all(v==[3] for v in c3)
        except Exception as e: step('exception',error=repr(e))
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('setup-result',res); print('PASSED',res['passed'],'OUT',OUT)
if __name__=='__main__': main()
