#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5 真实会员 H5 手机视觉截图：单会话低频登录，真实点击逐路由，结束登出。"""
import argparse,json,time,shutil,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import h5_e5_visual_lib as nav

ROOT=Path('/opt/workspaces/other-project')

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',default=str(ROOT/'capture-evidence/h5-visual-real-e5-20261209'))
    ap.add_argument('--only-game',type=int)
    args=ap.parse_args()
    out=Path(args.out)
    if out.exists(): shutil.rmtree(out)
    store=rec.EvidenceStore(out)
    res={'passed':False,'scope':'real','viewport':{'width':430,'height':900},'rows':[],'errors':[]}
    browser=ctx=page=None; logged=False
    def shoot(name):
        fp,final=store.unique_path('shots',nav.safe(name),'.png')
        nav.viewport_shot(page,fp)
        store.emit(kind='screenshot',name=name,file=str(fp.relative_to(store.outdir)),deduped=(final!=nav.safe(name)))
        return str(fp.relative_to(store.outdir))
    try:
        with sync_playwright() as p:
            browser,ctx,page=rec.login_flow(p,store,'member','h5')
            logged='/H5/App/Index' in page.url
            store.emit(kind='login_state',logged_in=logged,url=page.url)
            if not logged:
                raise RuntimeError('real H5 login did not reach /H5/App/Index; aborting without retry')
            games=[args.only_game] if args.only_game else nav.GAME_IDS
            for gid in games:
                try:
                    rows=nav.capture_game_routes(page,gid,shoot,(lambda kind,**kw: store.emit(kind=kind,**kw)))
                    res['rows'].extend(rows)
                    store.emit(kind='game_done',game_id=gid,count=len(rows),passed=sum(1 for x in rows if x['passed']))
                    # 低频节奏：游戏间稍作停顿，仍保持单会话。
                    page.wait_for_timeout(1200)
                except Exception as e:
                    res['rows'].append({'game_id':gid,'name':'game_fatal','passed':False,'error':repr(e)})
                    store.emit(kind='game_fatal',game_id=gid,error=repr(e))
    except Exception as e:
        res['exception']=repr(e); store.emit(kind='fatal',error=repr(e))
    finally:
        try:
            if logged and page is not None: rec.logout(page,store)
        except Exception: pass
        try:
            if ctx: ctx.close()
            if browser: browser.close()
        except Exception: pass
    total=len(res['rows']); passed=sum(1 for x in res['rows'] if x.get('passed'))
    res['summary']={'total':total,'passed':passed,'failed':total-passed,'responses':store.count}
    res['passed']=total>0 and passed==total and not res.get('exception')
    (out/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    store.emit(kind='done',responses=store.count,passed=res['passed'])
    print(json.dumps({'passed':res['passed'],'summary':res['summary'],'out':str(out),'exception':res.get('exception')},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
