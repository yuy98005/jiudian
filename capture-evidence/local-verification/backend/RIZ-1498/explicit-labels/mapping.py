import json
from pathlib import Path

def load(path):
    return json.loads(Path(path).read_text())

families = load('docs/data/game-catalog.json')['families']
assert [key for key,f in families.items() for g in f['games'] if g['id']==2300] == ['k3']
k = families['k3']
types = load('shared/systemlog_playtypes.json')['types']['4']
assert [t['PlayTypeName'] for t in types if t['PlayTypeId']==13001] == ['点数']
market, = [m for m in k['bet_markets'] if m['id']==13001]
assert market['name']=='点数' and len(market['items'])==14
for n in range(4,18):
    mid = 13101+n-4
    assert not any(t['PlayTypeId']==mid for t in types)
    refs = [(m['id'],i['bet_no']) for m in k['bet_markets'] for i in m['items'] if i['setting_group']==mid]
    assert refs==[(13001,1300100+n)]
    assert [g['name'] for g in k['setting_groups'] if g['id']==mid]==[f'{n}点']
    assert [g['id'] for g in k['setting_groups'] if g['name']==f'{n}点']==[mid]
    print(*refs[0],mid,f'{n}点')
