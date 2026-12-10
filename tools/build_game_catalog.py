#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从本地真实证据生成九游戏目录 docs/data/game-catalog.json（种子数据，供 Go 导入与黄金测试）。
输入（本地 capture-evidence，不入 git）：管理端四族完整水位表、会员 A 盘 GetBetData、会员个人资讯（玩法组名称/限额）、期号参数。"""
import json,glob,re,collections
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project'); EV=ROOT/'capture-evidence'
FULL=json.load(open(EV/'admin-browse-20261210/odds-full-4families.json'))
S9=json.load(open(EV/'admin-browse-20261210/settings-9games-20261210.json'))
FAM={'racing':{'name':'赛车','rep':'2001','games':{2001:'英国赛车',2002:'英国极速赛车',2003:'英国飞艇'}},
     'ssc':{'name':'时时彩','rep':'2102','games':{2102:'英国时时彩',2103:'英国极速时时彩'}},
     'keno':{'name':'快乐彩','rep':'2202','games':{2202:'英国快乐彩',2203:'英国极速快乐彩'}},
     'k3':{'name':'快三','rep':'2300','games':{2300:'英国快三',2301:'英国极速快三'}}}
PERIOD={2001:(180,70,27,15,90,3),2002:(75,-15,16,15,40,4),2003:(300,190,75,50,120,3),2102:(180,10,27,15,90,3),2103:(75,-45,16,15,40,4),
        2202:(180,10,35,15,90,3),2203:(75,-45,22,15,40,4),2300:(180,10,35,15,90,3),2301:(75,-45,22,15,40,4)}
def group_names(g):
    for ix in glob.glob(str(EV/'**/index.jsonl'),recursive=True):
        base=ix[:-11]
        for line in open(ix,errors='ignore'):
            try:x=json.loads(line)
            except:continue
            if '/App/GetPersonalInfo' in x.get('url','') and x.get('body_file') and re.search(r'//%sf'%g,x['url']):
                try:d=json.load(open(base+x['body_file']))
                except:continue
                if d.get('Status')==1:
                    return {w['MarketTypeId']:(w['MarketTypeName']+(' '+w['MarketTypeSubName'] if w.get('MarketTypeSubName') else '')) for w in d['Data']['LimitWaters']}
    return {}
def bet_items(g):
    items=collections.defaultdict(dict)
    for ix in glob.glob(str(EV/'**/index.jsonl'),recursive=True):
        if '/line-' in ix: continue
        base=ix[:-11]
        for line in open(ix,errors='ignore'):
            try:x=json.loads(line)
            except:continue
            u=x.get('url','')
            if '/Bet/GetBetData' not in u or not x.get('body_file') or not re.search(r'//%sf'%g,u): continue
            try:d=json.load(open(base+x['body_file']))
            except:continue
            if d.get('Status')!=1: continue
            for o in d['Data'].get('OddsDatas') or []: items[int(o.get('MarketTypeId'))][int(o['BetNo'])]=o['Odds']
    return items
# 赔率相同无法区分时按玩法语义指定（两面 vs 龙虎、和、大/小/单/双 各自分组）
def resolve(fam,mt,mtname,bn,odds,cands):
    if len(cands)==1: return cands[0]
    if fam=='racing':
        if mtname.endswith('龙虎'): return 21003
        if mtname.endswith('大小') or mtname.endswith('单双'):
            if mt in (2002,2003): return {(2002,2.1982):21004,(2002,1.7817):21005,(2003,1.7817):21006,(2003,2.1982):21007}[(mt,odds)]
            return 21002
    if fam=='ssc':
        if mtname.endswith('龙虎和'): return 11003 if odds<5 else 11004
        return 11002
    if fam=='keno':
        if mt in (4002,4003,4006):
            return {4002:{0:41004,1:41005},4003:{0:41006,1:41007},4006:{0:41008,1:41009}}[mt][bn%2==0]
        if mtname.endswith('龙虎'): return 41013
        return 41003
    if fam=='k3':
        if mt==13001: return 13101+((bn%100)-4) if 4<=bn%100<=17 else None
        if mt==13002: return {1:13125,2:13126}.get(bn%100)
        if mt==13003: return {1:13127,2:13128}.get(bn%100)
        if mt==13021: return 13114+((bn//100)%10) if 1<=(bn//100)%10<=6 else None
    return None
out={'source':'大信真实站 2026-12-10（管理端水位设置、会员 A 盘赔率、会员个人资讯、期号参数）','formula':'盘口赔率 = a_odds + gap[盘口]；默认 gap = −(满水 − A盘满水)% × max_odds，但必须按表逐格取','families':{}}
for fk,f in FAM.items():
    g=f['rep']; F=FULL[g]; names=group_names(g); pt=dict(F['playTypes'])
    lim=dict(F['limit']); bl={r['MarketTypeId']:r for r in F['betlimit']}
    groups={}
    for mt,h,odds,gap,water,maxo,bmax in F['rate']:
        gr=groups.setdefault(mt,{'id':mt,'name':names.get(mt,''),'a_odds':None,'max_odds':lim.get(mt),'one_bet_min':bl[mt]['OneBetMin'],'one_bet_max':bl[mt]['OneBetMax'],'one_item_max':bl[mt]['OneItemMax'],'handicaps':{}})
        if h==1: gr['a_odds']=odds
        gr['handicaps']['ABCDEFGHI'[h-1]]={'gap':gap,'full_water':water,'odds':round(odds+gap,6)}
    items=bet_items(g); markets=[]; unresolved=[]
    for mt in sorted(items):
        mname=pt.get(mt,''); rows=[]
        for bn,o in sorted(items[mt].items()):
            cands=[k for k,v in groups.items() if abs(v['a_odds']-o)<1e-9]
            sg=resolve(fk,mt,mname,bn,o,cands)
            if sg is None or (cands and sg not in cands): unresolved.append([mt,bn,o,cands,sg])
            rows.append({'bet_no':bn,'a_odds':o,'setting_group':sg})
        markets.append({'id':mt,'name':mname,'items':rows})
    games=[{'id':gid,'name':n,'period_seconds':PERIOD[gid][0],'open_phase':PERIOD[gid][1],'close_seconds':PERIOD[gid][2],'close_seconds_min':PERIOD[gid][3],'close_seconds_max':PERIOD[gid][4],'period_digits':PERIOD[gid][5],
            'close_seconds_admin':S9.get(f'{gid}_settings',{}).get('basic',{}).get('PeriodCloseSeconds',PERIOD[gid][2])} for gid,n in f['games'].items()]
    out['families'][fk]={'name':f['name'],'games':games,'setting_groups':[groups[k] for k in sorted(groups)],'bet_markets':markets,'unresolved':unresolved,
        'counts':{'setting_groups':len(groups),'bet_markets':len(markets),'bet_items':sum(len(m['items']) for m in markets)}}
p=ROOT/'docs/data/game-catalog.json'; p.parent.mkdir(parents=True,exist_ok=True)
json.dump(out,open(p,'w'),ensure_ascii=False,indent=1)
for fk,v in out['families'].items(): print(fk,v['counts'],'unresolved',len(v['unresolved']),v['unresolved'][:4])
