#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F6 低风险权限边界取证：信用账号 Get/DoSaveDraw 参数边界、0 余额会员 RecycleBalance 权限探测。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
from real_f4_status_effects import api_eval,close_all,GAME

OUT=Path('/opt/workspaces/other-project/capture-evidence')/('f6-permission-probe-'+time.strftime('%Y%m%d-%H%M%S'))
ZERO_MEMBER=4330445  # dx06933412：C8 保留 0 额度测试会员，信用模式
HUIYUAN=4327489

def main():
 OUT.mkdir(parents=True,exist_ok=True);store=rec.EvidenceStore(OUT)
 res={'out':str(OUT),'passed':False,'steps':[]}
 with sync_playwright() as p:
  b=c=pg=None
  try:
   b,c,pg=rec.login_flow(p,store,'agent','pc')
   time.sleep(3)
   # 只读确认 0 额度会员余额/资金模式。
   q=api_eval(pg,'GET','/Member/GetMemberList',{'MemberLevel':'11','status':'0','moneytype':'0','membertype':'0','pagesize':'100'})
   store.save_json('member-list-readonly',q)
   row=next((x for x in (((q.get('json') or {}).get('Data') or {}).get('MemberList') or []) if int(x.get('MemberId') or 0)==ZERO_MEMBER),{})
   res['steps'].append({'name':'zero_member_row','row':{k:row.get(k) for k in ['MemberId','Account','MoneyType','BalanceGroupInfo','IsCanSaveDraw']}})
   time.sleep(5)
   gs=api_eval(pg,'GET','/Member/GetSaveDraw',{'memberid':str(ZERO_MEMBER)})
   store.save_json('get-savedraw-credit-zero',gs);res['steps'].append({'name':'get_savedraw_credit_zero','http_status':gs.get('status'),'json':gs.get('json')})
   time.sleep(6)
   # 明确无 SaveToken/金额为 0 的信用账号 DoSaveDraw：只用于权限/参数边界，不产生资金转移。
   payload={'MemberId':str(ZERO_MEMBER),'SaveToken':'','SaveDrawType':'1','AmountList':[{'Amount':'0','BalanceGroup':1}]}
   ds=api_eval(pg,'POST','/Member/DoSaveDraw',None,{'Data':json.dumps(payload,ensure_ascii=False,separators=(',',':'))},True)
   store.save_json('do-savedraw-credit-zero-invalid',{'http_status':ds.get('status'),'json':ds.get('json'),'text':ds.get('text')})
   res['steps'].append({'name':'do_savedraw_credit_zero_invalid','http_status':ds.get('status'),'json':ds.get('json')})
   time.sleep(6)
   # 0 余额信用会员回收：若权限拒绝则取证边界；若意外成功也无资金可移动。
   rb=api_eval(pg,'POST','/Member/RecycleBalance',None,{'Data':json.dumps({'MemberId':ZERO_MEMBER,'BalanceGroup':1},separators=(',',':'))},True)
   store.save_json('recycle-balance-zero-credit',{'http_status':rb.get('status'),'json':rb.get('json'),'text':rb.get('text')})
   res['steps'].append({'name':'recycle_balance_zero_credit','http_status':rb.get('status'),'json':rb.get('json')})
   time.sleep(4)
   q2=api_eval(pg,'GET','/Member/GetMemberList',{'MemberLevel':'11','status':'0','moneytype':'0','membertype':'0','pagesize':'100'})
   store.save_json('member-list-after',q2)
   row2=next((x for x in (((q2.get('json') or {}).get('Data') or {}).get('MemberList') or []) if int(x.get('MemberId') or 0)==ZERO_MEMBER),{})
   res['steps'].append({'name':'zero_member_row_after','row':{k:row2.get(k) for k in ['MemberId','Account','MoneyType','BalanceGroupInfo']}})
   res['passed']=True
  except Exception as e:res['exception']=repr(e)
  finally:
   try:
    if pg is not None:rec.logout(pg,store)
   except Exception:pass
   close_all(c,b)
 res['finished']=time.strftime('%F %T')
 (OUT/'f6-permission-summary.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print('F6_PROBE '+json.dumps({'out':str(OUT),'passed':res.get('passed'),'exception':res.get('exception')},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
