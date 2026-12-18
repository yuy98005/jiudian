import os,json,sys,hashlib,threading,secrets,re,tempfile,importlib.util,subprocess
from urllib.parse import urlsplit
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
o=Path(sys.argv[1]);o.mkdir(parents=True)
root=Path('.').resolve()
def dump(n,d): (o/(n+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=1))
tmp=tempfile.TemporaryDirectory()
s,b=[Path(tmp.name)/k for k in ['state','bets']]
os.environ.update(DAXIN_STATE_FILE=str(s),DAXIN_BETS_FILE=str(b),DAXIN_ISOLATE_STATE='1',DAXIN_GO_CONFIG_SYNC='0',DAXIN_GO_READ_SOURCE='0',DAXIN_SESSION_BRIDGE_SECRET=secrets.token_hex(32))
import socket
assert socket.if_nameindex()==[(1,'lo')]
seed=json.loads(Path(__file__).with_name('page-seed.json').read_text())
if sys.argv[2]=='override':
 seed['agent_accounts'][2]['LimitWaterSettings']['2300']=dict(LimitWaterSetting=[dict(MarketTypeId=i,OneBetMin=7,OneBetMax=i,OneItemMax=i+30000,WaterSetting=[dict(HandicapId=1,WaterRate=.25),dict(HandicapId=3,WaterRate=1.75)]) for i in [*range(13101,13121),*range(13123,13131)]])
dump('seed',seed);s.write_text(json.dumps(seed));b.write_text('[]')
spec=importlib.util.spec_from_file_location('test',root/'daxin-member/server.py')
sv=importlib.util.module_from_spec(spec);spec.loader.exec_module(sv)
sim=sv.sim
assert sim.STATE_ISOLATED and Path(sim.STATE_FILE)==s and Path(sim.BETS_FILE)==b
cookies=[sv.entry_security.issue_member_session(m,sim.session_create(m,'member')) for m in [981491,981492]]
def hashes():
 st=json.loads(s.read_text())
 return {k:hashlib.sha256(v).hexdigest() for k,v in dict(state=s.read_bytes(),bets=b.read_bytes(),config=json.dumps({k:st[k] for k in seed},sort_keys=True).encode()).items()}
assert hashes()['config']==hashlib.sha256(json.dumps(seed,sort_keys=True).encode()).hexdigest()
before=hashes()
other={}
for mid in [981491,981492]:
 for gid in [2001,2002,2003,2102,2103,2202,2203,2301]:
  res=sim.api_personal_info(gid,{'_local_memberid':[str(mid)]})
  assert res['Status']==1 and res['Data']['Account']=='qa'+str(mid)
  other[str(mid)+'-'+str(gid)]={k:res['Data'][k] for k in ['Account','GameType','HandicapIds','HandicapNames','LimitWaters','MemberQuickSelectList']}
dump('other',other)
initial=json.loads(s.read_text())
class H(sv.Handler):
 def log_message(self,*args):pass
srv=ThreadingHTTPServer(('127.0.0.1',0),H)
origin='http://127.0.0.1:'+str(srv.server_port)
threading.Thread(target=srv.serve_forever,daemon=True).start()
net=[]
def guard(route):
 r=route.request;u=urlsplit(r.url);p=re.sub(r'^/\(S\([^)]+\)\)','',u.path)
 ok=r.url.startswith(origin+'/') and r.method=='GET' and 'dobet' not in p.lower() and (re.search(r'\.(js|css|html|ico|png|jpg|gif|svg|webp|woff2?|ttf|mp3|json)$',p) or re.fullmatch(r'(/g|/H5)?/(Member/MemberInfo|Company/RedirectToGame/|Notice/(GetLatestNotices|GetUpdateData)|App/(Status|Index|GetPersonalInfo|GetStatus|GetLatestDrawResult)|Bet/GetBetData)',p))
 if not ok:print('deny',r.method,p)
 if not ok or r.resource_type in ('xhr','fetch','document'):net.append([tag,r.method,p,bool(ok)])
 route.continue_() if ok else route.abort()
def test(tag):
 h=tag[0]=='H';i=int(tag[2]);l=int(tag[1])
 ctx=browser.new_context(viewport=dict(width=390,height=844) if h else dict(width=1920,height=1250),has_touch=h,is_mobile=h,service_workers='block')
 ctx.route('**/*',guard);ctx.add_cookies([dict(name='daxin_agent_memberid',value=cookies[i],url=origin)])
 p=ctx.new_page();p.set_default_timeout(12000)
 try:
  p.goto(origin+('/H5' if h else '')+'/App/Index',wait_until='domcontentloaded')
  f=p.frame_locator('#ifr_main');menu=f.locator('.ico_menu:visible')
  if h:
   menu.tap();p.get_by_text('盘面切换',exact=True).tap();p.locator('#app.Layout_2').wait_for();p.touchscreen.tap(380,240);p.wait_for_timeout(500)
   f.locator('.header:visible').get_by_text('英国赛车',exact=True).tap()
   p.locator('.game_items').get_by_text('英国快三',exact=True).tap()
  else:
   p.locator('a[id="2300"]').click()
  p.wait_for_function("document.querySelector('#ifr_main').contentWindow.Global?.GameId == 2300")
  if h and l==1:
   menu.tap();p.get_by_text('盘面切换',exact=True).tap();p.locator('#app.Layout_1').wait_for();p.touchscreen.tap(380,240)
  if h:p.locator('#app.Layout_'+str(l)).wait_for()
  if not h:f.locator('#PeriodId').wait_for()
  for kind in ['info']:
   key=tag+kind
   with p.expect_response(lambda r:urlsplit(r.url).path.endswith('/App/GetPersonalInfo')) as resp:
    if h:
     menu.tap();p.get_by_text('快选配置' if kind=='quick' else '个人资讯',exact=True).tap()
    else:p.locator('#nav a[href="#!info"]').click()
   r=resp.value;d=r.json();a=d['Data']
   print(key,re.sub(r'/\(S\([^)]+\)\)','/(S(redacted))',r.url.replace(origin,'')),len(a['LimitWaters']),len(a['MemberQuickSelectList']))
   out=dict(method=r.request.method,path=re.sub(r'/\(S\([^)]+\)\)','/(S(redacted))',r.url.replace(origin,'')),status=r.status,Status=d['Status'],**{k:a[k] for k in ['GameType','Account','HandicapIds','HandicapNames','LimitWaters','MemberQuickSelectList']})
   dump(key,out);p.wait_for_timeout(650)
   out.update(game=f.locator('body').evaluate('e=>e.ownerDocument.defaultView.Global.GameId'),layout=p.locator('#app').get_attribute('class') if h else 'PC',body=f.locator('body').inner_text().split('个人资讯')[-1] if kind=='info' else '')
   out['options']=f.locator('.quickselect .item:visible' if h else 'input[name=quickselect]:visible').evaluate_all("""es=>es.map(e=>e.tagName=='INPUT'?[e.value,e.parentElement.innerText.trim(),e.checked]:[e.innerText.trim(),e.classList.contains('selected')])""")
   out['rows']=f.locator('.bdd .item:has(.val):visible' if h else 'tr.fn-change-value:visible').evaluate_all("""es=>es.map(e=>e.cells?Array.from(e.cells,c=>c.innerText.trim()):Array.from(e.querySelectorAll('.t,.val'),c=>c.innerText.trim()))""")
   dump(key,out);print(out['game'],len(out['options']),len(out['rows']))
   p.screenshot(path=str(o.parents[2]/'screens'/(o.parent.name+'-'+o.name+'-'+key+'.png')))
   if h:
    f.locator('.quickselect .item' if kind=='quick' else '.bdd .item:has(.val)').last.scroll_into_view_if_needed()
    p.wait_for_timeout(260);p.screenshot(path=str(o.parents[2]/'screens'/(o.parent.name+'-'+o.name+'-'+key+'-end.png')))
 except Exception as e:
  print(str(e)[:380]);p.screenshot(path=str(o.parents[2]/'screens'/(o.parent.name+'-'+o.name+'-'+tag+'fail.png')));(o/(tag+'.txt')).write_text(str(e))
  raise
 finally:ctx.close()
with sync_playwright() as pw,pw.chromium.launch() as browser:
 for tag in sys.argv[3:]:test(tag)
srv.shutdown();dump('network',net);dump('hash',dict(before=before,after=hashes(),interfaces=subprocess.getoutput('ip -br link')))
end=json.loads(s.read_text())
dump('delta',dict(changed=[k for k in end if end[k]!=initial.get(k)],accounts=[len(initial['agent_accounts']),len(end['agent_accounts'])],sessionKeys=list({k for sid,r in end['member_sessions'].items() for k in r if r[k]!=initial['member_sessions'].get(sid,{}).get(k)})))
print([k for k in end if end[k]!=initial.get(k)])
for a,z in zip(initial['agent_accounts'],end['agent_accounts']):print([k for k in set(a)|set(z) if a.get(k)!=z.get(k)])

assert before['config']==hashes()['config'] and b.read_text()=='[]'
