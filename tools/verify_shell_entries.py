#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐个点击本地 shell 入口，记录 shell 主文档 + iframe + 弹层 + 网络 + 截图。只导航，不提交表单。"""
import json, re
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project')
LOCAL=json.load(open(ROOT/'docs/daxin-map/local-entry-tree.json'))
OUT=ROOT/'docs/daxin-map/entry-verification.json'
SHOTS=ROOT/'capture-evidence/local-verification/entry'
SHOTS.mkdir(parents=True,exist_ok=True)

def login(page, base):
    page.goto(base+'/'); page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(600)
    page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(300)
    if page.locator('.fn-device-type').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(400)
    page.locator('a.url').first.click(); page.wait_for_timeout(700)
    page.fill('input[name=account]',('huiyuan1111' if ':18084' in base else 'zzkk688888')); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(3000)
    for _ in range(4):
        if not page.locator('.layui-layer').count(): break
        btn=page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count(): btn.click(force=True)
        page.wait_for_timeout(300)
    if page.locator('.fn-agree').count(): page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(2600)

def snapshot(page):
    d={'page_url':page.url,'hash':page.evaluate('location.hash'),'title':page.title(),
       'main_textlen':page.evaluate('document.body ? document.body.innerText.length : 0'),
       'main_text':page.evaluate('document.body ? document.body.innerText.slice(0,260) : ""'),
       'layers':page.evaluate('''() => [...document.querySelectorAll('.layui-layer')].filter(x=>x.offsetParent!==null).map(x=>(x.innerText||'').slice(0,220))'''),
       'frames':{}}
    for f in page.frames:
        if f.name in ('ifr_main','ifr_result'):
            try:
                d['frames'][f.name]={'url':f.url,'textlen':f.evaluate('document.body ? document.body.innerText.length : 0'),'text':f.evaluate('document.body ? document.body.innerText.slice(0,200) : ""')}
            except Exception as e: d['frames'][f.name]={'error':str(e)}
    return d

def click_text(page, text):
    loc=page.locator('a').filter(has_text=text)
    if not loc.count(): return False
    try: loc.first.click(force=True,timeout=2500)
    except Exception:
        page.evaluate('''(t)=>{let a=[...document.querySelectorAll('a')].find(x=>(x.innerText||'').trim().replace(/\\s+/g,' ').startsWith(t)); if(a)a.click();}''', text)
    return True

def slug(s):
    return re.sub(r'[^A-Za-z0-9_.-]+','_',s)[:60]

with sync_playwright() as p:
    allout={}
    for end,base in [('member',local_sim_harness.base_url('member')),('agent',local_sim_harness.base_url('agent'))]:
        b=p.chromium.launch(headless=True,args=['--no-sandbox'])
        page=b.new_context(viewport={'width':1650,'height':950},ignore_https_errors=True).new_page()
        logs={'pageerror':[],'console':[],'bad':[]}
        page.on('pageerror',lambda e:logs['pageerror'].append({'message':str(e),'stack':getattr(e,'stack','')}))
        page.on('console',lambda m:logs['console'].append({'type':m.type,'text':m.text,'location':m.location}))
        page.on('response',lambda r:logs['bad'].append({'status':r.status,'url':r.url}) if r.status>=400 else None)
        login(page,base)
        items=[]
        game_texts={g['text'] for g in LOCAL[end]['games']}
        nav=[a for a in LOCAL[end]['shell'] if a['text'] not in game_texts and a['text'] not in ('设置','在线客服','更多','【规则及条例】','退出','英国福彩网')]
        for idx,a in enumerate(nav):
            before=snapshot(page)
            logs['pageerror'].clear(); logs['console'].clear(); logs['bad'].clear()
            ok=click_text(page,a['text'])
            page.wait_for_timeout(2000)
            after=snapshot(page)
            shot=SHOTS/end/('%02d-%s.png'%(idx,slug(a['text'])))
            shot.parent.mkdir(parents=True,exist_ok=True)
            try: page.screenshot(path=str(shot),full_page=True,timeout=4000)
            except Exception: pass
            items.append({'text':a['text'],'href':a['href'],'visible':a['visible'],'clicked':ok,
                          'before':before,'after':after,'pageerrors':list(logs['pageerror']),
                          'console_errors':[x for x in logs['console'] if x['type']=='error'],
                          'bad':list(logs['bad']),'shot':str(shot.relative_to(ROOT))})
            # 不自动关弹层，保留证据；若弹层挡住后续点击则重新加载
            try:
                if page.locator('.layui-layer:visible').count():
                    page.keyboard.press('Escape'); page.wait_for_timeout(300)
            except Exception: pass
        allout[end]={'nav':items,'final_logs':logs}
        b.close()
    OUT.write_text(json.dumps(allout,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:{'nav':len(v['nav']),'failed':[x['text'] for x in v['nav'] if x['pageerrors'] or x['console_errors'] or x['bad']]} for k,v in allout.items()},ensure_ascii=False,indent=2))
