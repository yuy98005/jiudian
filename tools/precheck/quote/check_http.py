import sys
sys.path.insert(0, "/")
import guard
guard.require_guard()
import json,os,subprocess,urllib.request as u,urllib.error,sys
from pathlib import Path
from collections import Counter
from decimal import Decimal
import daxin_test_isolation as iso,sim
M=Path(os.environ['M'])
read=lambda f:json.load(open(f))
db=Counter(tuple(map(int,l.split('|'))) for l in open('db.txt'))
catalog=Counter();bp=Counter();go=Counter()
base=read('daxin-server/internal/bet/odds_baseline.json')
for fam in read('docs/data/game-catalog.json')['families'].values():
 for game in fam['games']:
  g=game['id']
  catalog.update((g,i['bet_no'],m['id'],i['setting_group']) for m in fam['bet_markets'] for i in m['items'])
  bp.update((g,int(r['BetNo']),int(r['MarketTypeId'])) for r in read(f'shared/game-blueprints/game{g}_GetBetData.json')['Data']['OddsDatas'])
  go.update((g,r['betNo'],r['marketTypeId']) for r in base[str(g//100-19)])
assert catalog==db and bp==go==Counter(k[:3] for k in catalog.elements()) and len(set(k[:2] for k in bp))==sum(bp.values())==1441
print('catalog=blueprints=baseline=PG 1441 unique (game,bet), PG setting groups matched')
samples=list(map(json.loads,open(M/'browser.jsonl')))
import entry_security as sec,secrets,urllib.parse,datetime
def stamp():return datetime.datetime.now().astimezone().isoformat()
os.environ['DAXIN_SESSION_BRIDGE_SECRET']=secrets.token_hex(32)
rows=sim._agent_account_rows()
row=next(r for r in rows if r['MemberId']==sim._member_account_row('huiyuan1111')['MemberId'])
row.update(HandicapId=2,ParentHandicapIds=[1,2]);sim._agent_account_save(rows)
mid=row['MemberId'];sid=sim.session_create(mid,'member')
sql_init=subprocess.run(['psql','-Xq','-v','ON_ERROR_STOP=1','-c',f'update accounts set member_id={int(mid)}'],check=True)
member='daxin_agent_memberid='+sec.issue_member_session(mid,sid)
bridge='daxin_go_session='+sec.issue_bridge_session(mid,sid,'member',row['Account'])
cookie=member+'; '+bridge
def get(url,c=cookie):
 return json.load(u.urlopen(u.Request(url,headers={'Cookie':c}),timeout=5))['Data']
def items(d):
 return {int(r['BetNo']):(int(r['MarketTypeId']),Decimal(str(r['Odds'])),int(r['IsPaused'])) for r in d}
def sql(s):subprocess.run(['psql','-Xq','-v','ON_ERROR_STOP=1','-c',s],check=True)
print(stamp(),'environment')
targets={2001:200201,2102:100201,2202:400201,2300:1300104}
for g,k in targets.items():sql(f"insert into game_odds_overrides(game_id,bet_no,odds,is_paused) values({g},{k},3.1415,1)")
failed=0
for t in sorted(set(a['ts'] for a in samples if 'controls' in a)):
 with subprocess.Popen(['./probe',str(t)],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True) as p:
  try:
   url=p.stdout.readline().strip();assert url.startswith('http://127.0.0.1:')
   srv,base=iso.start_isolated_server('member',{'DAXIN_GO_QUOTE_BASE':url,'DAXIN_GO_QUOTE_STRICT':'1'})
   try:
    for a in samples:
     if a['ts']!=t or 'controls' not in a:continue
     g,c,h=a['game'],a['closed'],a['layout']
     quote=url+f'/api/bet/quotes?game_id={g}&handicap_id='
     d=get(quote+'1');assert d['HandicapId']==2 and get(quote+'2','')['HandicapId']==1
     q=dict(a['request']['query'],_sim_ts=t,HandicapId=1)
     path=base+'/Bet/GetBetData?'+urllib.parse.urlencode(dict(q,GameId=g))
     x=get(path);assert x['HandicapId']==2
     si=items(x['OddsDatas']);gr=items(d['Rows'])
     expected={k:v for k,v in gr.items() if v[0] in set(map(int,json.loads(q['MarketTypeIds'])))}
     assert set(si)==set(expected)
     k=targets[g];assert expected[k][1:]==(Decimal("3.1415"),1)
     assert all(si[i]==v for i,v in expected.items() if i!=k)
     assert (str(x["PeriodNo"]),x["ActualCloseTime"],x["CloseTime"],bool(x["IsPaused"]))==(d["PeriodNo"],d["CloseCd"],d["DrawCd"],c)
     failed+=int(si!=expected)
     assert items(get(path,member)["OddsDatas"])[k][1]!=Decimal("3.1415")
     print(stamp(),g,h,c,len(si),len(gr),k,si[k][1],expected[k][1],sum(si[i]!=v for i,v in expected.items()),flush=True)
   finally:srv.terminate();srv.wait()
  finally:p.communicate('\n')
print(stamp(),"failures",failed);assert failed==0
