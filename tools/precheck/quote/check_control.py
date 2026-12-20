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
a=next(a for a in samples if 'controls' in a and a['game']==2001 and not a['closed'] and not a['layout'])
q=dict(a['request']['query'],_sim_ts=a['ts'],GameId=2001,HandicapId=9)
state=sim._state();state['paused_markets']={'2001':{'2002':True}};sim._save_json(sim.STATE_FILE,state)
with subprocess.Popen(['./probe',str(a['ts'])],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True) as p:
 try:
  url=p.stdout.readline().strip();assert url.startswith('http://127.0.0.1:')
  quote=url+'/api/bet/quotes?game_id=2001'
  for enabled in [True,False]:
   srv,base=iso.start_isolated_server('member',{'DAXIN_GO_QUOTE_BASE':url,'DAXIN_GO_QUOTE_STRICT':'1','DAXIN_GO_READ_GAMES':'2001' if enabled else '2202'})
   try:
    path=base+'/g/Bet/GetBetData?'+urllib.parse.urlencode(q)
    def page():return items(get(path)['OddsDatas'])
    orig=page()
    if enabled:
     assert orig[200201]==(2002,Decimal('2.1501'),1)
     for plate,price in [(1,"2.1982"),(2,"2.1501")]:
      sql(f"update accounts set handicap_id={plate}")
      row.update(HandicapId=plate);sim._agent_account_save(rows)
      current=get(path); actual=items(current["OddsDatas"])[200201][1]
      print("same session",plate,current["HandicapId"],actual,flush=True)
      assert current["HandicapId"]==plate and actual==Decimal(price)
     sql('update odds_matrix set a_odds=a_odds+0.0001 where game_id=2001 and handicap_id=2 and setting_market_id=(select setting_market_id from bet_item_setting_map where game_id=2001 and bet_no=200201)')
     assert page()[200201]==(2002,Decimal('2.1502'),1)
     assert items(get(quote,'')['Rows'])[200201][1]==Decimal('2.1982')
     sql('update bet_item_setting_map set bet_market_id=99102 where game_id=2001 and bet_no=200201')
     assert items(get(quote)['Rows'])[200201][0]==page()[200201][0]==2002
     print(stamp(),'B 2.1501 -> 2.1502 A 2.1982, local pause kept. PG bet_market_id=99102 Go+sim still 2002')
     sql('insert into game_odds_overrides(game_id,bet_no,odds) values(2001,200201,3.1415)')
     assert page()[200201]==(2002,Decimal('3.1415'),1)
     assert get(path+'&Link=liangm')['HandicapId']==2
     sql('update accounts set handicap_id=1')
     assert page()[200201]==orig[200201]
     sql('update accounts set handicap_id=2')
     print(stamp(),'override 3.1415, changed account A vs sim B rejected')
    else:
     assert orig[200201][1]==Decimal('2.1501')
     print(stamp(),'game not allowed, no overlay')
   finally:srv.terminate();srv.wait()
 finally:p.communicate('\n')
