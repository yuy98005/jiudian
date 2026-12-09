#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨端 HTTP 验证：代理创建/启用跟投 → 会员下注 → 自动生成联动跟投注单。"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
AGENT = local_sim_harness.base_url('agent')
MEMBER = local_sim_harness.base_url('member')
OUT = ROOT / 'capture-evidence' / 'local-verification' / 'agent-followbet-bet-linkage.json'
STATE = local_sim_harness.STATE_PATH
BETS = local_sim_harness.BETS_PATH


def enc(text):
    key = serialization.load_pem_private_key(open(ROOT / 'shared' / 'local_rsa_private.pem', 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def request(base, path, data=None, game_id=2001):
    body = None
    headers = {'Referer': '%s/g/App/Index?GameId=%s' % (base, game_id)}
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    req = urllib.request.Request(base + path, data=body, headers=headers, method='POST' if data is not None else 'GET')
    raw = urllib.request.urlopen(req, timeout=10).read()
    return json.loads(raw.decode())


def step(rows, name, ok, detail=None):
    rows.append({'name': name, 'passed': bool(ok), 'detail': detail})
    print(name, 'OK' if ok else 'FAIL', detail or '', flush=True)


def main():
    backup = {fp: fp.read_bytes() for fp in (STATE, BETS)}
    steps = []
    try:
        payload = {
            'FollowBetSettingId': 0, 'FollowBetName': '联动验证跟投', 'FollowBetTargetIds': [4327489],
            'FollowBetRate': 20, 'GameIds': [2001], 'FollowBetOrientation': 1,
            'FollowBetMembers': [{'SystemName': '', 'DispatchRate': 100, 'Info': enc('linkbot001,pw123456,safe001')}],
        }
        created = request(AGENT, '/FollowBet/AddFollowBetSetting/', {'Data': json.dumps(payload, ensure_ascii=False)})
        step(steps, 'agent_create_setting', created == {'Status': 1, 'Data': ''}, created)
        listing = request(AGENT, '/FollowBet/GetFollowBetList')
        row = next((x for x in listing['Data']['Details'] if x.get('FollowBetName') == '联动验证跟投'), None)
        fid = row and row.get('FollowBetSettingId')
        step(steps, 'agent_setting_listed', bool(fid), {'id': fid})
        enabled = request(AGENT, '/FollowBet/ChangeStatus/', {'followBetSettingId': str(fid), 'followBetStatus': '1'})
        step(steps, 'agent_enable_setting', enabled == {'Status': 1, 'Data': '操作成功'}, enabled)

        bet_data = request(MEMBER, '/Bet/GetBetData')
        odds_rows = bet_data['Data']['OddsDatas']
        odds_row = next((x for x in odds_rows if int(x.get('BetNo') or 0) == 201201 and not int(x.get('IsPaused') or 0)), None) or next(x for x in odds_rows if not int(x.get('IsPaused') or 0))
        period = bet_data['Data']['PeriodNo']
        before_ids = {x.get('BetId') for x in json.loads(BETS.read_text())}
        item = {'BetNo': odds_row['BetNo'], 'Odds': odds_row['Odds'], 'BetMoney': 100}
        bet_resp = request(MEMBER, '/Bet/DoBet/', {'betParams': json.dumps({'BetItems': [item], 'PeriodNo': period}, ensure_ascii=False)})
        bet_item = bet_resp['Data']['BetItems'][0]
        step(steps, 'member_source_bet_accepted', bet_resp.get('Status') == 1 and bet_item.get('Status') == 1, bet_item)
        bets = json.loads(BETS.read_text())
        new_rows = [x for x in bets if x.get('BetId') not in before_ids]
        source = next((x for x in new_rows if not x.get('IsFollowBet') and x.get('Account') == 'huiyuan111'), None)
        copies = [x for x in new_rows if x.get('IsFollowBet')]
        copy_row = copies[0] if copies else None
        step(steps, 'followbet_copy_created', bool(source and copy_row), {'source': source, 'copy': copy_row})
        if source and copy_row:
            step(steps, 'copy_linkage_fields', copy_row.get('SourceBetId') == source.get('BetId') and copy_row.get('FollowBetSettingId') == fid and copy_row.get('Account') == 'linkbot001', copy_row)
            step(steps, 'copy_amount_ratio', copy_row.get('BetMoney') == round(float(source.get('BetMoney') or 0) * 0.2, 2), {'source_money': source.get('BetMoney'), 'copy_money': copy_row.get('BetMoney')})
            st = json.loads(STATE.read_text())
            ledger = (st.get('agent_followbet_member_accounts') or {}).get('linkbot001') or {}
            step(steps, 'copy_member_balance_deducted', ledger.get('Balance') == round(100000 - float(copy_row.get('TotalBetMoney') or copy_row.get('BetMoney') or 0), 2), ledger)
        logs = request(AGENT, '/FollowBet/GetFollowBetLog?followBetSettingId=%s&GameId=2001' % fid)
        hit = any(x.get('SourceBetId') == (source or {}).get('BetId') for x in logs['Data']['DataList'])
        step(steps, 'followbet_game_log_written', hit, logs['Data']['DataList'][:2])
    except Exception as exc:
        step(steps, 'exception', False, str(exc))
    finally:
        for fp, data in backup.items():
            tmp = str(fp) + '.linkage-restoretmp'
            open(tmp, 'wb').write(data)
            os.replace(tmp, fp)
    result = {'passed': all(x['passed'] for x in steps), 'steps': steps,
              'inference_note': '金额缩放、copy 账号账本、反跟映射为本地推断；真实非空写/联动尚无证据。'}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
