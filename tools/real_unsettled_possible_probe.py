#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实站单次取证：未结算报表 MemberResultMoneyPossible 契约。

流程：授权树 QA 会员在 2001 当前开放期最低额下注 2 元；立即用授权代理
只读查询同一期 settleStatus=0 的 GetReportBetDetail。输出不含密码。
必须显式传 --yes-real-bet，避免误执行真实写操作。
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_evidence_capture as rec  # noqa: E402

API = r'''async ({method,path,params,data}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const q='?'+new URLSearchParams(Object.assign({_:Date.now()},params||{}));
 const opt={method,headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'};
 if(data){opt.body=new URLSearchParams(data).toString();opt.headers['Content-Type']='application/x-www-form-urlencoded; charset=UTF-8'}
 const r=await fetch(sid+path+(method==='GET'?q:''),opt); const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status,json:j,text:t.slice(0,500)};}'''
GET = r'''async ({path,params}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
 const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status,json:j,text:t.slice(0,500)};}'''
MTS = json.dumps(['2001', '2002', '2003', '2011', '2012', '2013', '2014'], separators=(',', ':'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--yes-real-bet', action='store_true')
    parser.add_argument('--member', choices=('huiyuan', 'member2'), default='huiyuan')
    args = parser.parse_args()
    if not args.yes_real_bet:
        raise SystemExit('refusing real bet without --yes-real-bet')
    sec = rec.load_secrets()
    if args.member == 'member2':
        member_account = sec['DAXIN_TEST_MEMBER2_CUSTOM_ACCOUNT']
        member_password = sec['DAXIN_TEST_MEMBER2_CUSTOM_PASSWORD']
        member_id = int(sec['DAXIN_TEST_MEMBER2_MEMBER_ID'])
    else:
        member_account = None
        member_password = None
        member_id = 4327489
    stamp = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
    out = Path('/opt/workspaces/other-project/capture-evidence') / ('real-unsettled-possible-' + stamp)
    out.mkdir(parents=True, exist_ok=True)
    store = rec.EvidenceStore(out)
    day = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d')
    res = {'member_id': member_id, 'steps': [], 'passed': False}

    def step(name, **kw):
        item = dict(name=name, **kw)
        res['steps'].append(item)
        print(name, json.dumps(kw, ensure_ascii=False)[:900], flush=True)

    with sync_playwright() as p:
        member_browser = agent_browser = None
        member_page = agent_page = None
        try:
            member_browser, _mctx, member_page = rec.login_flow(
                p, store, 'member', 'pc', account_override=member_account, password_override=member_password)
            frame = rec.wait_game_frame(member_page, 2001, timeout_ms=20000)
            if not frame:
                raise RuntimeError('member game frame missing')
            bet_data = None
            for _ in range(24):
                bet_data = frame.evaluate(API, {
                    'method': 'GET', 'path': '/Bet/GetBetData',
                    'params': {'link': 'liangm', 'Link': 'liangm', 'MarketTypeIds': MTS},
                })
                data = (bet_data.get('json') or {}).get('Data') or {}
                if data.get('PeriodNo') and float(data.get('ActualCloseTime') or 0) > 75 and not data.get('IsPaused'):
                    break
                step('wait_open', period=data.get('PeriodNo'), actual_close=data.get('ActualCloseTime'), paused=data.get('IsPaused'))
                time.sleep(10)
            data = (bet_data.get('json') or {}).get('Data') or {}
            store.save_json('member-betdata-before', bet_data)
            odds = {str(x.get('BetNo')): x.get('Odds') for x in data.get('OddsDatas') or []}
            if not data.get('PeriodNo') or float(data.get('ActualCloseTime') or 0) <= 60 or data.get('IsPaused'):
                raise RuntimeError('no safely open period; no bet submitted')
            if '201201' not in odds:
                raise RuntimeError('201201 odds missing; no bet submitted')
            item = {'BetNo': '201201', 'Odds': str(odds['201201']), 'BetMoney': 2}
            step('before_bet', period=data.get('PeriodNo'), actual_close=data.get('ActualCloseTime'), item=item)
            bet_params = {'BetItems': [item], 'PeriodNo': str(data.get('PeriodNo'))}
            dobet = frame.evaluate(API, {
                'method': 'POST', 'path': '/Bet/DoBet/',
                'data': {'betParams': json.dumps(bet_params, ensure_ascii=False, separators=(',', ':'))},
            })
            store.save_json('member-dobet-response', dobet)
            body = dobet.get('json') or {}
            rows = ((body.get('Data') or {}).get('BetItems') or []) if isinstance(body.get('Data'), dict) else []
            step('dobet', status=body.get('Status'), rows=[{k: x.get(k) for k in ('BetId', 'BetNo', 'Odds', 'BetMoney', 'Status', 'FailReason')} for x in rows])
            ok_rows = [x for x in rows if int(x.get('Status') or 0) == 1 and x.get('BetId')]
            if body.get('Status') != 1 or not ok_rows:
                raise RuntimeError('dobet not accepted; skipping report probe')
            bet_id = ok_rows[0].get('BetId')
            res['bet'] = {'period': str(data.get('PeriodNo')), 'bet_id': bet_id, 'bet_money': 2, 'bet_no': 201201, 'odds': odds['201201']}
            try:
                rec.logout(member_page, store)
                step('member_logout', ok=True)
            except Exception as exc:
                step('member_logout', ok=False, error=repr(exc)[:120])
            try:
                member_browser.close()
                member_browser = None
            except Exception:
                pass
            time.sleep(3)

            agent_browser, _actx, agent_page = rec.login_flow(p, store, 'agent', 'pc')
            params = {
                'startDate': day, 'endDate': day, 'periodNo': str(data.get('PeriodNo')),
                'reportType': '0', 'settleStatus': '0', 'start': day, 'end': day, 'gameIds': '2001',
                'IsTradingBackendFieldsVisible': 'false', 'IsEnabledOddsRecudeFieldsVisible': 'false',
                'pageindex': '1', 'pagesize': '100', 'parentid': str(member_id), 'childtype': '5', 'childlevel': '11',
            }
            detail = agent_page.evaluate(GET, {'path': '/Report/GetReportBetDetail', 'params': params})
            store.save_json('agent-unsettled-bet-detail', {'params': params, 'resp': detail})
            rows = (((detail or {}).get('json') or {}).get('Data') or {}).get('DataList') or []
            target = next((x for x in rows if str(x.get('BetId')) == str(bet_id)), None)
            step('report_detail', row_count=len(rows), target={k: target.get(k) for k in (
                'BetId', 'PeriodNo', 'BetMoney', 'Odds', 'MemberProfitMoney', 'MemberResultMoneyPossible',
                'MemberWaterMoney', 'MemberWaterRate', 'SettleStatus', 'ResultStatus')} if target else None)
            res['report_target'] = target
            res['passed'] = bool(target)
            try:
                rec.logout(agent_page, store)
                step('agent_logout', ok=True)
            except Exception as exc:
                step('agent_logout', ok=False, error=repr(exc)[:120])
        except Exception as exc:
            step('exception', error=repr(exc)[:500])
        finally:
            for browser in (member_browser, agent_browser):
                try:
                    if browser:
                        browser.close()
                except Exception:
                    pass
    store.save_json('result', res)
    print('PASSED', res.get('passed'), 'OUT', out, flush=True)
    return 0 if res.get('passed') else 1


if __name__ == '__main__':
    sys.exit(main())
