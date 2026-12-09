#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 从 H5 深扫证据生成路由/玩法映射。按导航事件时间窗归属网络请求。
import json,re,sys,urllib.parse,collections,glob,os
from pathlib import Path

def norm(url):
 u=urllib.parse.urlsplit(url)
 return re.sub(r'^/\(S\([^)]*\)\)','',u.path),u.query,u.netloc

def main(base):
 base=Path(base);events=[]
 for l in open(base/'index.jsonl',encoding='utf-8'):
  try:events.append(json.loads(l))
  except:pass
 events.sort(key=lambda x:x.get('ts',0))
 navs=[]
 raw=[x for x in events if x.get('kind') in ('h5_route','h5_playtype','h5_game_open')]
 prev_by_kind={}
 last_ts={}
 for x in raw:
  x=dict(x)
  key=str(x.get('game'))
  x['_start_ts']=last_ts.get(key,x.get('ts',0)-2)
  x['_end_ts']=x.get('ts',0)
  last_ts[key]=x.get('ts',0)
  navs.append(x)
 pages=[]
 for nav in navs:
  if nav['kind']=='h5_game_open':continue
  gid=str(nav.get('game'))
  start=nav.get('_start_ts',nav.get('ts',0)-2);end=nav.get('_end_ts',nav.get('ts',0))
  hits=[]
  for x in events:
   if x.get('kind')!='response' or not (start <= x.get('ts',0) < end):continue
   if x.get('resource_type') not in ('xhr','fetch','document'):continue
   host=x.get('url','').split('/')[2] if '://' in x.get('url','') else ''
   # 游戏接口必须来自对应游戏子域；外壳接口保留 f 域但标明。
   if gid and not host.startswith(gid) and not re.match(r'f\d+\.',host):continue
   p,q,h=norm(x.get('url',''))
   hits.append({'path':p,'query':q,'status':x.get('status'),'bytes':x.get('bytes'),'sha256':x.get('sha256'),'type':x.get('resource_type'),'host':h})
  pages.append({'game_id':gid,'kind':nav['kind'],'route':nav.get('path'),'playtype':nav.get('playtype'),'frame_url':nav.get('frame_url'),'evidence':hits,'source_ts':start})
 # 路由表和玩法表
 games={}
 for fp in glob.glob(str(base/'maps/h5-game*-routes.json')):
  gid=re.search(r'h5-game(\d+)-routes',os.path.basename(fp)).group(1)
  games.setdefault(gid,{})['routes']=json.load(open(fp))
 for fp in glob.glob(str(base/'maps/h5-game*-playtypes.json')):
  gid=re.search(r'h5-game(\d+)-playtypes',os.path.basename(fp)).group(1)
  games.setdefault(gid,{})['playtypes']=json.load(open(fp))
 out={'source':str(base),'games':games,'pages':pages}
 outdir=Path('/opt/workspaces/other-project/docs/daxin-map');outdir.mkdir(exist_ok=True,parents=True)
 (outdir/'member-h5-pages.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
 lines=['# 会员 H5 页面/玩法映射（证据版）','','来源：`%s`。'%base,'','## 游戏结构','']
 for gid in sorted(games,key=int):
  g=games[gid];pts=[p.get('text') for p in g.get('playtypes',[])]
  lines.append('- `%s`：路由 %d 条；玩法：%s'%(gid,len(g.get('routes',[])),'、'.join(pts)))
 lines += ['','## 路由证据摘要','']
 for e in pages:
  if e['kind']!='h5_route':continue
  apis=collections.Counter((h['path'],h['status']) for h in e['evidence'] if h['type'] in ('xhr','fetch'))
  desc='；'.join('%s[%s]x%d'%(p,s,n) for (p,s),n in sorted(apis.items())) or '无 XHR'
  lines.append('- 游戏 `%s` 路由 `%s`：%s'%(e['game_id'],e['route'],desc))
 (outdir/'member-h5-pages.md').write_text('\n'.join(lines),encoding='utf-8')
 print(json.dumps({'pages':len(pages),'games':len(games),'json':str(outdir/'member-h5-pages.json')},ensure_ascii=False))
if __name__=='__main__':main(sys.argv[1])
