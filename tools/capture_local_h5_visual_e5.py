#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5 本地会员 H5 手机视觉截图：430x900 viewport，真实点击逐路由。"""
import argparse,json,sys,time,shutil,os
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import local_sim_harness
import verify_h5_e2e4 as v
import h5_e5_visual_lib as nav
import seed_h5_visual_from_real as seedreal

ROOT=Path('/opt/workspaces/other-project')

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',default=str(ROOT/'capture-evidence/local-visual/h5-e5'))
    ap.add_argument('--only-game',type=int)
    ap.add_argument('--seed-real',action='store_true',help='用真实站 E5 取证数据种子化（时间冻结/开奖/注单/快选/余额）')
    args=ap.parse_args()
    out=Path(args.out)
    if out.exists(): shutil.rmtree(out)
    (out/'shots').mkdir(parents=True,exist_ok=True)
    hook=None
    if args.seed_real:
        info=seedreal.seed(local_sim_harness.STATE_FILE,local_sim_harness.BETS_FILE)
        print('seed-real',json.dumps(info,ensure_ascii=False))
        st=json.load(open(local_sim_harness.STATE_FILE,encoding='utf-8'))
        rfreeze=st.get('time_freeze_by_game_route') or {}
        def hook(gid):
            # wildcard 真实截图时刻晚于 bet（遍历末尾），需切到该时刻的封盘态再截。
            ts=rfreeze.get('%s:wildcard'%gid)
            if not ts: return
            cur=json.load(open(local_sim_harness.STATE_FILE,encoding='utf-8'))
            cur.setdefault('time_freeze_by_game',{})[str(gid)]=float(ts)
            # 原子写：server 每请求都读 state，直接 truncate 写会被并发读到半截 JSON 并回退默认态。
            tmp=local_sim_harness.STATE_FILE+'.hook.%d.tmp'%os.getpid()
            with open(tmp,'w',encoding='utf-8') as f: json.dump(cur,f,ensure_ascii=False,indent=1)
            os.replace(tmp,local_sim_harness.STATE_FILE)
    else:
        v.seed_bets()
    res={'passed':False,'scope':'local','viewport':{'width':430,'height':900},'rows':[],'errors':[]}
    manifest=open(out/'manifest.jsonl','w',encoding='utf-8')
    def log(kind,**kw):
        kw['kind']=kind; kw['ts']=round(time.time(),3); manifest.write(json.dumps(kw,ensure_ascii=False)+'\n'); manifest.flush()
    def shoot_factory():
        def shoot(name):
            fp=out/'shots'/(nav.safe(name)+'.png')
            nav.viewport_shot(cur_page,fp)
            rel=str(fp.relative_to(out))
            log('screenshot',name=name,file=rel)
            return rel
        return shoot
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
        ctx=browser.new_context(viewport={'width':430,'height':900},is_mobile=True,has_touch=True)
        global cur_page
        cur_page=ctx.new_page()
        page=cur_page
        page.on('pageerror',lambda e:(res['errors'].append(str(e)),log('pageerror',error=str(e))))
        try:
            # 复用 E2 的本地 H5 登录流程；账号/密码是本地演示初始化链，不涉及真实凭据。
            v.BASE=local_sim_harness.base_url('member')
            page.goto(v.BASE+'/H5/Member/Login?Token=x&device=1',wait_until='domcontentloaded',timeout=10000)
            page.fill('input[name=account]','huiyuan1111'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(1800)
            if page.locator('.notice .btn_close').count(): page.locator('.notice .btn_close').first.click(force=True); page.wait_for_timeout(150)
            page.locator('button.agree_btn').click(timeout=5000); page.wait_for_timeout(2300)
            log('login',url=page.url)
            games=[args.only_game] if args.only_game else nav.GAME_IDS
            shoot=shoot_factory()
            for gid in games:
                try:
                    rows=nav.capture_game_routes(page,gid,shoot,log,before_wildcard=hook)
                    res['rows'].extend(rows)
                    log('game_done',game_id=gid,count=len(rows),passed=sum(1 for x in rows if x['passed']))
                except Exception as e:
                    res['rows'].append({'game_id':gid,'name':'game_fatal','passed':False,'error':repr(e)})
                    log('game_fatal',game_id=gid,error=repr(e))
            try: page.screenshot(path=str(out/'final.png'),full_page=False)
            except Exception: pass
        except Exception as e:
            res['exception']=repr(e); log('fatal',error=repr(e))
        finally:
            try: ctx.close(); browser.close()
            except Exception: pass
    manifest.close()
    total=len(res['rows']); passed=sum(1 for x in res['rows'] if x.get('passed'))
    res['summary']={'total':total,'passed':passed,'failed':total-passed,'pageerrors':len(res['errors'])}
    res['passed']=total>0 and passed==total and not res['errors'] and not res.get('exception')
    (out/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':res['passed'],'summary':res['summary'],'out':str(out),'exception':res.get('exception')},ensure_ascii=False,indent=2))

cur_page=None
if __name__=='__main__':main()
