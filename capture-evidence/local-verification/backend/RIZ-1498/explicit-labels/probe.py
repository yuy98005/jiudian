"""Run via run.sh from the repository. Only projected limit data goes to stdout."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

interfaces = socket.if_nameindex()
if [name for _, name in interfaces] != ['lo']:
    raise RuntimeError(interfaces)
root = Path(os.environ['HOME'])
state, bets = root / 'state', root / 'bets'
rev = sys.argv[1]


def git(*args):
    return subprocess.check_output(['git', *args])


tree = git('rev-parse', rev + '^{tree}').decode().strip()
if rev.startswith('38d0b713') and tree != '42081743ba2eb665b7bc489d1ce3127c9c379149':
    raise RuntimeError(tree)
for name in ('shared/sim.py', 'shared/sim_isolation.py', 'shared/entry_security.py',
             'shared/systemlog_playtypes.json', 'docs/data/game-catalog.json',
             'daxin-member/mock/data/App/GetPersonalInfo.json',
             'daxin-agent/mock/data/Member/GetMemberQuickLimitWater.json'):
    blob = git('cat-file', 'blob', rev + ':' + name)
    if name.endswith('Info.json') or name.endswith('Water.json'):
        key = 'LimitWaters' if name.endswith('Info.json') else 'LimitWaterSetting'
        blob = json.dumps({'Status': 1, 'Data': {key: json.loads(blob)['Data'][key]}}).encode()
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)

seed = json.loads(Path(__file__).with_name('seed.json').read_text())
state.write_text(json.dumps(seed))
bets.write_text('[]')
os.chdir(root)
sys.path.insert(0, str(root / 'shared'))
import sim

if not sim.STATE_ISOLATED or (Path(sim.STATE_FILE), Path(sim.BETS_FILE)) != (state, bets):
    raise RuntimeError('private paths required')

# Fixed local P11 observations, independent of the live product catalog.
expected = {}
for start, names, maximum, item in [
    (13101, [f'{p}点' for p in range(4, 18)], 2000, 20000),
    (13115, ['三军1/鱼', '三军2/虾', '三军3/葫芦', '三军4/金钱', '三军5/蟹', '三军6/鸡'], 20000, 100000),
    (13123, ['长牌', '短牌'], 5000, 30000),
    (13125, ['总和大', '总和小', '总和单', '总和双'], 50000, 100000),
    (13129, ['全骰', '围骰'], 500, 5000),
]:
    for mid, label in enumerate(names, start):
        expected[mid] = (label, 2, maximum, item)

results = {}
failures = []
for case, member in zip(('A', 'C', 'C_override'), seed['agent_accounts'] + seed['agent_accounts'][1:]):
    if case == 'C_override':
        # Distinct values detect accidental fallback and wrong plate selection.
        member['LimitWaterSettings'] = {'2300': {'LimitWaterSetting': [
            dict(MarketTypeId=i, OneBetMin=7, OneBetMax=i, OneItemMax=i+30000,
                 WaterSetting=[dict(HandicapId=1, WaterRate=0.25),
                               dict(HandicapId=3, WaterRate=1.75)])
            for i in [*range(13101, 13121), *range(13123, 13131)]]}}
        state.write_text(json.dumps(seed))
    response = sim.api_personal_info(2300, {'_local_memberid': [str(member['MemberId'])]})
    data = response['Data']
    rows = data['LimitWaters']
    actual = {k: data.get(k) for k in ('Account', 'GameType', 'HandicapIds', 'HandicapNames', 'LimitWaters')}
    actual['Status'] = response['Status']
    hid, plate = (1, 'A') if case == 'A' else (3, 'C')
    errors = []
    if (response['Status'], data.get('Account'), data.get('GameType'), data.get('HandicapIds'),
        data.get('HandicapNames')) != (1, member['Account'], 4, [hid], plate):
        errors.append('wrong status, member, game or plate')
    racing = [r['MarketTypeId'] for r in rows if 21001 <= int(r['MarketTypeId']) <= 21012
              or any(s in str(r.get('MarketTypeName')) for s in ('冠亚', '龙虎', '1～10两面', '赛车'))]
    if racing:
        errors.append(f'2300 must not show racing markets: {racing}')
    points = sum(sum(r.get('MarketTypeName') == f'{p}点' for r in rows) == 1 for p in range(4, 18))
    if case != 'C_override' and points != 14:
        errors.append(f'4–17点: {points}/14')
    matched = []
    if case != 'A':
        for mid, (name, low, high, cap) in expected.items():
            subset = [r for r in rows if r['MarketTypeId'] == mid]
            rate = 3.85
            if case == 'C_override':
                low, high, cap, rate = 7, mid, mid + 30000, 1.75
            cell = dict(HandicapId=3, MarketTypeId=mid, MarketTypeName='C',
                        ReturnWaterRate=rate, ReturnWaterRateLimit=0)
            if len(subset) != 1:
                continue
            row = subset[0]
            if case == 'C' and (row.get('MarketTypeName'), row.get('MarketTypeSubName')) != (name, ''):
                continue
            if (row.get('OneBetMin'), row.get('OneBetMax'), row.get('OneItemMax'),
                row.get('WaterSettingList')) == (low, high, cap, [cell]):
                matched.append(mid)
        if len(rows) != 28 or len(matched) != 28:
            errors.append(f'expected 28 unique exact rows, mismatches {sorted(expected.keys()-set(matched))}')
    results[case] = dict(raw=actual, rows=len(rows), racing=racing, point_labels=points,
                         exact_ids=matched, exact_point_ids=sum(13101 <= i <= 13114 for i in matched), errors=errors)
    if errors:
        failures.append(case)

if bets.read_text() != '[]':
    raise RuntimeError('bets changed')
print(json.dumps(dict(commit=rev, tree=tree, interfaces=interfaces, isolated=sim.STATE_ISOLATED,
                      sim_sha256=hashlib.sha256(Path(sim.__file__).read_bytes()).hexdigest(),
                      bets_unchanged=True, results=results, failed_cases=failures),
                 ensure_ascii=False, indent=2))
sys.exit(int(bool(failures)))
