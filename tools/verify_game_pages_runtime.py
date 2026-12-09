#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐路由打开指定游戏的 G.map 页面，保存运行时证据。只读导航，不提交表单。

分类口径：
- api_only：真实 G.map html=null，不是页面，不能裸开；
- context_required：必须带业务上下文参数/从列表点击进入，裸开只作参考，不能据此判失败；
- upstream404_expected：真实站模板或接口本来就是 404，本地复刻 404 不算缺陷；
- passed/failed：可直接打开页面的硬运行时结果。
"""
import json,re,sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project')

CONTEXT_REQUIRED={
 'member':{'history.date','history.detail','history.period'},
 'agent':{'account.account_basic','account.account_returnwater'},
}
# 已在真实站多游戏证据中确认：调赔跑马灯接口上游就是 404。
GLOBAL_UPSTREAM_404_APIS={'/SystemLog/GetOddsChangeMarquee'}
GLOBAL_UPSTREAM_404_TEMPLATES={'/Htmls/Report/betpackagelist.html','/Htmls/Monitor/zongh.html'}

# 真实接口明确返回业务错误、前端因此不进入目标路由的页面。
# 例：2102/2103 guoguan 真实 /Bet/GetBetData 返回 Status:2 获取号码赔率错误。
UPSTREAM_BUSINESS_ERROR_ROUTES={
 'member':{'guoguan':('2102','2103')},
 'agent':{
  # type3/type4 真实证据均为 Status:2；前端不渲染目标页属上游业务行为。
  'setting.oddsdrop':('2202','2203','2300','2301'),
  'setting.oddsreduce':('2202','2203','2300','2301'),
  'setting.other':('2202','2203','2300','2301'),
  'setting.odds':('2202','2203','2300','2301'),
  'setting.betlimit':('2202','2203','2300','2301'),
  'stat.detail':('2202','2203','2300','2301'),
  'setting.basic':('2001','2002','2003','2102','2103','2202','2203','2300','2301'),
  # 快速调赔真实证据全游戏均为权限错误；type3 文案不同但行为相同。
  'monitor.tiaopei':('2001','2002','2003','2102','2103','2202','2203','2300','2301'),
 },
}

# 模板片段/容器页：在 G.map 中存在，但不是可独立进入的业务路由。
FRAGMENT_ONLY={
 'agent':{'setting.blank':'系统设置内部空白/容器模板；真实路由会回落到具体设置页'},
}

# 这些项在真实前端里不是独立 hash 页面，而是 monitor 行内按钮构造的 dialog。
# 裸开 hash 没有 betNo/handicapId 等上下文，不能作为页面失败证据。
DIALOG_ONLY={
 'agent':{
  'monitor.detail':'行内 .fn-view-detail 打开注单列表 dialog；已另做真实点击验证',
  'monitor.sellbet':'行内 .fn-sell 打开后台补货 dialog；当前真实账号 IsAllowSell=false，入口不可用',
  'monitor.companysellbet':'真实模板中公司补货入口被 HTML 注释，当前 UI 无入口；不能伪造',
 },
}

def login(page,base):
 page.goto(base+'/');page.fill('input[name=SafeCode]','x');page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]');page.wait_for_timeout(500)
 page.click('.fn-line-type[name="0"]');page.wait_for_timeout(250)
 if page.locator('.fn-device-type').count():page.click('.fn-device-type[name="0"]');page.wait_for_timeout(350)
 page.locator('a.url').first.click();page.wait_for_timeout(600)
 page.fill('input[name=account]',('huiyuan1111' if ':18084' in base else 'zzkk688888'));page.fill('input[name=password]','x');page.click('#btn_submit');page.wait_for_timeout(2800)
 for _ in range(4):
  if not page.locator('.layui-layer').count():break
  btn=page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
  if btn.count():btn.click(force=True)
  page.wait_for_timeout(250)
 if page.locator('.fn-agree').count():page.locator('.fn-agree').first.click(force=True);page.wait_for_timeout(2400)

def slug(s):return re.sub(r'[^A-Za-z0-9_.-]+','_',s)

def evidence_status(row,kind):
 vals=[]
 for x in row.get('real_%s_evidence'%kind,[]):vals.append(int(x.get('status') or 0))
 return vals

def norm_path(url):
 p=urlsplit(url).path
 # 去掉 ASP.NET cookieless session 段，便于和 API 路径比对。
 p=re.sub(r'^/\(S\([^)]+\)\)','',p)
 return p

def known_placeholder_404(row):
    lt=row.get('local_template') or {}
    if lt.get('state')!='placeholder' or lt.get('bytes')!=934:
        return False
    tpl=row.get('template') or ''
    if not tpl:
        return False
    log=ROOT/'daxin-agent'/'capture'/'grab3'/'grab.log'
    try:
        if ('tpl 404 934 '+tpl) in log.read_text(encoding='utf-8',errors='ignore'):
            return True
    except Exception:
        pass
    return False


def is_expected_upstream_404(row,url,status):
 if int(status)!=404:return False
 p=norm_path(url)
 tpl=row.get('template') or ''
 api=(row.get('api') or '').split('?')[0].rstrip('/')
 if tpl and 404 in evidence_status(row,'template') and p.endswith(tpl):return True
 if tpl and known_placeholder_404(row) and p.endswith(tpl):return True
 if tpl and any(tpl.endswith(x) or x in tpl for x in GLOBAL_UPSTREAM_404_TEMPLATES) and p.endswith(tpl):return True
 if api and 404 in evidence_status(row,'api') and p.endswith(api):return True
 if api and any(api.endswith(x) or x in api for x in GLOBAL_UPSTREAM_404_APIS) and p.endswith(api):return True
 return False

def frame(page):
 return next((f for f in page.frames if f.name=='ifr_main'),None)

def main_iframe_state(page):
 try:
  return page.evaluate('''()=>{let x=document.querySelector('iframe[name=ifr_main]');if(!x)return null;let r=x.getBoundingClientRect(),cs=getComputedStyle(x);return {display:cs.display,w:r.width,h:r.height}}''')
 except Exception:
  return None


def ensure_main_visible(page,end):
 # 代理 shell 初次登录后 ifr_main 是 display:none；必须按真实用户路径先点顶部业务菜单。
 # 会员 shell 默认主 iframe 已可见。直接操作隐藏 iframe 会让点击坐标失效并产生假 bug。
 if end!='agent':return
 st=main_iframe_state(page)
 if st and st.get('display')!='none' and st.get('w',0)>100:
  return
 for text in ('即时注单','账户管理'):
  try:
   page.locator('text=%s' % text).first.click(timeout=1800)
   page.wait_for_timeout(1800)
   st=main_iframe_state(page)
   if st and st.get('display')!='none' and st.get('w',0)>100:
    return
  except Exception:
   pass


def close_visible_layers(page, fr=None):
    """关闭上一路由遗留的 layer，避免污染下一路由截图。"""
    for ctx in (page, fr):
        if not ctx:
            continue
        try:
            ctx.evaluate("""()=>{document.querySelectorAll('.layui-layer .layui-layer-close').forEach(x=>x.click())}""")
        except Exception:
            pass


def visible_layers(page, fr=None):
    out = []
    for scope, ctx in (('page', page), ('game_frame', fr)):
        if not ctx:
            continue
        try:
            rows = ctx.evaluate("""()=>[...document.querySelectorAll('.layui-layer')].filter(x=>{let s=getComputedStyle(x);return s.display!=='none'&&s.visibility!=='hidden'}).map(x=>({text:(x.innerText||'').slice(0,300),cls:x.className||''}))""")
            for row in rows or []:
                row['scope'] = scope
                out.append(row)
        except Exception:
            pass
    return out


def reload_game_frame(page,gid,end):
 fr=frame(page)
 if not fr:raise RuntimeError('ifr_main missing')
 fr.evaluate('(gid)=>{location.href="/g/App/Index?GameId="+gid}',gid)
 page.wait_for_timeout(250)
 fr=frame(page)
 if fr:
  try:
   fr.wait_for_load_state('load',timeout=6000)
  except Exception:
   pass
 page.wait_for_timeout(900)
 ensure_main_visible(page,end)
 fr=frame(page)
 if not fr:raise RuntimeError('ifr_main missing after reload')
 try:
  fr.wait_for_function('document.readyState==="complete"',timeout=5000)
 except Exception:
  pass
 return fr

def main(gid=2001):
 inv=json.load(open(ROOT/'docs/daxin-map/alignment-inventory.json'))
 outdir=ROOT/'capture-evidence/local-verification/page-audit'
 result={}
 with sync_playwright() as p:
  for end,base in [('member',local_sim_harness.base_url('member')),('agent',local_sim_harness.base_url('agent'))]:
   rows=[r for r in inv['pages'] if r['end']==end and r.get('game_id')==str(gid)]
   rows=sorted(rows,key=lambda r:r['key'])
   b=p.chromium.launch(headless=True,args=['--no-sandbox'])
   page=b.new_context(viewport={'width':1650,'height':950},ignore_https_errors=True).new_page()
   logs={'pageerror':[],'console':[],'bad':[]}
   page.on('pageerror',lambda e:logs['pageerror'].append({'message':str(e),'stack':getattr(e,'stack','')}))
   page.on('console',lambda m:logs['console'].append({'type':m.type,'text':m.text,'location':m.location}))
   page.on('response',lambda r:logs['bad'].append({'status':r.status,'url':r.url}) if r.status>=400 else None)
   login(page,base)
   ensure_main_visible(page,end)
   arr=[]
   for row in rows:
    key=row['key'];logs['pageerror'].clear();logs['console'].clear();logs['bad'].clear()
    shotdir=outdir/end/str(gid)/slug(key);shotdir.mkdir(parents=True,exist_ok=True)
    state={'key':key,'label':row['label'],'template':row['template'],'api':row['api']}
    if not row.get('template'):
     state.update({'classification':'api_only','note':'真实 G.map html=null；这是数据/编辑接口路由，不是可裸开页面'})
     arr.append(state);(shotdir/'runtime.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
     continue
    if key in DIALOG_ONLY.get(end,set()):
     state.update({'classification':'dialog_only','note':DIALOG_ONLY[end][key]})
     arr.append(state);(shotdir/'runtime.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
     continue
    if key in FRAGMENT_ONLY.get(end,set()):
     state.update({'classification':'fragment_only','note':FRAGMENT_ONLY[end][key]})
     arr.append(state);(shotdir/'runtime.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
     continue
    try:
     close_visible_layers(page, frame(page))
     fr=reload_game_frame(page,gid,end)
     fr.evaluate('(k)=>{if(window.G&&G.util&&G.util.setHash)G.util.setHash("#!"+k);else location.hash="#!"+k}',key)
     page.wait_for_timeout(1500)
     fr=frame(page)
     state.update({
      'url':fr.url if fr else '',
      'hash':fr.evaluate('location.hash') if fr else '',
      'textlen':fr.evaluate('document.body?document.body.innerText.length:0') if fr else 0,
      'text':fr.evaluate('document.body?document.body.innerText.slice(0,220):""') if fr else '',
      'template_error':fr.evaluate('document.body?document.body.innerText.includes("Template Error"):false') if fr else True,
      'visible_layers':visible_layers(page,fr),
     })
    except Exception as e:
     state['error']=str(e)
    pe=[];ce=[];bad=[];expected_bad=[]
    for e in logs['pageerror']:
     msg=e.get('message','')
     if 'ERR_NAME_NOT_RESOLVED' not in msg:pe.append(msg)
    for x in logs['bad']:
     if is_expected_upstream_404(row,x['url'],x['status']):expected_bad.append(x)
     else:bad.append(x)
    expected_bad_paths=[norm_path(x['url']) for x in expected_bad]
    for e in logs['console']:
     loc=(e.get('location') or {}).get('url','')
     locp=norm_path(loc) if loc else ''
     text=e.get('text','')
     # 上游真实 404 资源载入失败不属于本地硬错误；外网测速噪音也不算。
     expected_hit=any(lp and lp in locp or locp.endswith(lp) for lp in expected_bad_paths)
     if e['type']=='error' and not expected_hit and not any(x in loc for x in ('hinet.net','baidu.com')):ce.append(e)
    state['pageerrors']=pe;state['console_errors']=ce;state['bad']=bad;state['expected_upstream404']=expected_bad
    hard=bool(pe or ce or bad or state.get('template_error') or state.get('error'))
    upstream_only=bool(expected_bad) and not bad and not pe and not ce and not state.get('template_error') and not state.get('error')
    contextual=key in CONTEXT_REQUIRED.get(end,set())
    if key in UPSTREAM_BUSINESS_ERROR_ROUTES.get(end,{}) and str(gid) in UPSTREAM_BUSINESS_ERROR_ROUTES[end][key]:
     state['classification']='upstream_business_error_expected'
     state['note']='真实接口返回 Status:2 获取号码赔率错误；前端不进入目标页属上游行为'
    elif upstream_only:
     state['classification']='upstream404_expected'
    elif contextual:
     state['classification']='context_required'
     state['bare_open_hard_error']=hard
    else:
     if hard:
      state['classification']='failed'
     elif not state.get('hash') and not state.get('textlen'):
      state['classification']='inconclusive_blank_frame'
      state['note']='frame 读取为空，可能是导航竞态/帧重建；不能算通过'
     else:
      state['classification']='passed'
    try:page.screenshot(path=str(shotdir/'page.png'),full_page=True,timeout=4000)
    except Exception:pass
    (shotdir/'runtime.json').write_text(json.dumps(state,ensure_ascii=False,indent=2),encoding='utf-8')
    arr.append(state)
   result[end]=arr
   b.close()
 out=ROOT/('docs/daxin-map/page-runtime-audit-game%d.json' % gid)
 out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({end:[{'key':x['key'],'class':x.get('classification'),'textlen':x.get('textlen'),'errors':len(x.get('pageerrors',[]))+len(x.get('console_errors',[])),'bad':len(x.get('bad',[])),'tplerr':x.get('template_error')} for x in arr] for end,arr in result.items()},ensure_ascii=False,indent=2))
if __name__=='__main__':main(int(sys.argv[1]) if len(sys.argv)>1 else 2001)
