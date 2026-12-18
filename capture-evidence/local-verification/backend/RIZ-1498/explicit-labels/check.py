from pathlib import Path
import json
m=Path('machine')
read=lambda p:json.loads(p.read_text())
expected={}
exec(Path('probe.py').read_text().split('# Fixed local')[1].split('expected = {}')[1].split('results = {}')[0])
def check(d,k,rev):
 a=k=='A'; x=k=='C_override'; hid=1 if a else 3; plate='A' if a else 'C'
 assert [d[z] for z in ('Status','Account','GameType','HandicapIds','HandicapNames')]==[1,'qa98149'+('1' if a else '2'),4,[hid],plate]
 rows=d['LimitWaters']
 ids=[r['MarketTypeId'] for r in rows]
 assert sorted(ids)==list(expected)
 for r in rows:
  i=r['MarketTypeId']; n,l,h,c=expected[i]
  if x:l,h,c=7,i,i+30000
  assert [r[z] for z in ('OneBetMin','OneBetMax','OneItemMax')]==[l,h,c]
  assert r['WaterSettingList']==[dict(MarketTypeId=i,MarketTypeName=plate,HandicapId=hid,ReturnWaterRate=1.75 if x else .85 if a else 3.85,ReturnWaterRateLimit=0)]
  label = n if not x or (rev=='after' and 13101<=i<=13114) else str(i)
  assert r['MarketTypeSubName']=='' and r['MarketTypeName']==label
 return '28 exact / 14 point IDs / '+('0/14 Chinese points RED' if x and rev=='before' else '14/14 Chinese points')

before = read(Path('before.json'))['results']
after = read(Path('after.json'))['results']
for k in ('A','C','C_override'):
 old = before[k]['raw']
 if k=='C_override':
  for i,r in enumerate(old['LimitWaters'][:14]):
   assert r['MarketTypeId']==13101+i and r['MarketTypeName']==str(13101+i)
   r['MarketTypeName']=f'{4+i}点'
 assert old==after[k]['raw']
print('Only 14 explicit MarketTypeName changes across all probe raw fields')
for rev in ('before','after'):
 d=read(Path(rev+'.json'))
 assert d['failed_cases']==[]
 for k,v in d['results'].items():print(rev,'function',k,check(v['raw'],k,rev))
 for mode,tags in [('original','P10 P11 H10 H11 H20 H21'),('override','H11 H21 P11')]:
  folder=m/rev/mode
  other=read(folder/'other.json')
  assert len(other)==16 and other==read(m/'before/original/other.json')
  for mid in [981491,981492]:
   r=next(r for r in other[str(mid)+'-2001']['LimitWaters'] if r['MarketTypeId']==21002)
   assert [r['OneBetMin'],r['OneBetMax'],r['OneItemMax'],r['WaterSettingList'][0]['ReturnWaterRate']]==([13,357,469,.55] if mid==981491 else [14,358,470,1.75])
  for t in tags.split():
   u=read(folder/(t+'info.json')); h=t.startswith('H')
   k='C_override' if mode=='override' else ('A' if t.endswith('0') else 'C')
   assert u['method']=='GET' and u['status']==200 and int(u['game'])==2300 and u['layout']==('Layout_'+t[1] if h else 'PC')
   assert ('盘口：\n'+k[0] if h else '退水'+k[0]+' %') in u['body']
   result=check(u,k,rev)
   assert u['LimitWaters']==d['results'][k]['raw']['LimitWaters']
   if rev=='after':
    prev=read(m/'before'/mode/(t+'info.json'))
    assert all(u[field]==prev[field] for field in u if field not in ('path','body','rows','LimitWaters'))
   assert len(u['LimitWaters'])==len(u['rows'])
   for r,y in zip(u['LimitWaters'],u['rows']):
    n,s=r['MarketTypeName'],r['MarketTypeSubName']
    names=[n+(' ('+s+')' if s else '')] if h else ([n] if not s or s=='大' else [])+[s]
    assert y==names+[str(r[z]) for z in ('OneBetMin','OneBetMax','OneItemMax')]+[str(r['WaterSettingList'][0]['ReturnWaterRate'])],(t,y,n,s)
   print(rev,t,k,result,'DOM matches')
  hashes=read(folder/'hash.json')
  assert all(hashes['before'][z]==hashes['after'][z] for z in ['bets','config'])
  assert read(folder/'delta.json')['changed']==['member_sessions']
  net=read(folder/'network.json')
  assert all(a[1]=='GET' and a[3] for a in net)
  assert sum(a[2]=='/App/GetPersonalInfo' for a in net)==len(tags.split())
  print(mode,len(net),'network records, config and bets unchanged, 16 comparison reads equal')
