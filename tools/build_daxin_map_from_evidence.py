#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 capture-evidence 生成页面映射。所有条目必须能追溯到真实响应证据。"""
import json,re,sys,urllib.parse,collections
from pathlib import Path

def normpath(url):
 u=urllib.parse.urlsplit(url)
 p=re.sub(r'^/\(S\([^)]*\)\)','',u.path)
 return p,u.query

def load_index(base):
 out=[]
 for line in open(base/'index.jsonl',encoding='utf-8'):
  try:out.append(json.loads(line))
  except:pass
 return out

def evidence_for(idx,path,gid=None,api=False,param=None):
 hits=[]
 want=urllib.parse.parse_qs(urllib.parse.urlencode(param or {},doseq=True),keep_blank_values=True) if isinstance(param,dict) else {}
 for x in idx:
  if x.get('kind')!='response':continue
  url=x.get('url','');u=urllib.parse.urlsplit(url)
  # 游戏证据必须来自对应游戏子域，禁止跨游戏错配。
  if gid and not u.netloc.startswith(str(gid)):continue
  p,q=normpath(url)
  if not (p==path or (path.startswith('/') and p.endswith(path))):continue
  if api and isinstance(param,dict):
   got=urllib.parse.parse_qs(u.query,keep_blank_values=True)
   ok=True
   for k,v in param.items():
    # Link/gameid 等关键参数必须一致；MarketTypeIds 可能大小写/编码差异，按解码后的首值比。
    if k not in got or not got[k] or str(got[k][0])!=str(v):ok=False;break
   if not ok:continue
  hits.append({'url':url,'status':x.get('status'),'bytes':x.get('bytes'),'sha256':x.get('sha256'),'type':x.get('resource_type'),'content_type':x.get('content_type')})
 return hits[-5:]

def main(evidence_dir,end_name='member',platform='pc'):
 base=Path(evidence_dir);idx=load_index(base)
 game_maps=sorted((base/'maps').glob('%s-game*-gmap.json'%platform))
 pages=[];groups=collections.defaultdict(list)
 for fp in game_maps:
  gid=re.search(r'game(\d+)-gmap',fp.name).group(1)
  gm=json.load(open(fp,encoding='utf-8'))
  for key,v in sorted(gm.items()):
   html=v.get('html');api=v.get('json')
   # 去掉真实会话段，模板路径归一化
   if html: html=re.sub(r'^/\(S\([^)]*\)\)','',html)
   ent={'end':end_name,'platform':platform,'game_id':gid,'key':key,'template':html,'api':api,'param':v.get('param'),
        'template_evidence':evidence_for(idx,html,gid=gid) if html else [],
        'api_evidence':evidence_for(idx,api,gid=gid,api=True,param=v.get('param')) if api else [],
        'evidence_file':'capture-evidence/%s-%s/maps/%s'%(end_name,platform,fp.name)}
   cat=key.split('.')[0]
   if key in ('liangm','1to10','1to5','6to10','guany','zhengm','zhengh','lianm','zongh','ball'):cat='bet'
   ent['category']=cat
   pages.append(ent);groups[cat].append(ent)
 outdir=Path('/opt/workspaces/other-project/docs/daxin-map');outdir.mkdir(parents=True,exist_ok=True)
 out=outdir/('%s-%s-pages.json'%(end_name,platform))
 out.write_text(json.dumps({'source':str(base),'generated_from':'tools/build_daxin_map_from_evidence.py','pages':pages},ensure_ascii=False,indent=2),encoding='utf-8')
 # markdown 摘要
 lines=['# %s %s 页面映射（证据版）'% (end_name,platform),'','来源：`%s`。条目由真实 `G.map` 与网络响应索引生成。'%base,'']
 for cat in sorted(groups):
  lines += ['## '+cat,'']
  for e in groups[cat]:
   te=e['template_evidence'];ae=e['api_evidence']
   st=te[-1]['status'] if te else '未见'; ast=ae[-1]['status'] if ae else '-'
   lines.append('- 游戏 `%s` key `%s`：模板 `%s`（证据 %s），接口 `%s`（证据 %s），参数 `%s`'%(e['game_id'],e['key'],e['template'],st,e['api'],ast,json.dumps(e['param'],ensure_ascii=False) if e['param'] else ''))
  lines.append('')
 md=outdir/('%s-%s-pages.md'%(end_name,platform));md.write_text('\n'.join(lines),encoding='utf-8')
 print(json.dumps({'json':str(out),'md':str(md),'pages':len(pages),'games':len(game_maps)},ensure_ascii=False))
if __name__=='__main__':main(sys.argv[1],*(sys.argv[2:] or []))
