#!/usr/bin/env python3
import json,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'docs/daxin-map'
GAME_TYPES={2001:1,2002:1,2003:1,2102:2,2103:2,2202:3,2203:3,2300:4,2301:4}
def main():
 from precheck_guard import require_guard
 require_guard()
 gaps=json.loads((OUT/'gap-register.json').read_text(encoding='utf-8'))['rows']
 wm=json.loads((OUT/'write-endpoint-matrix.json').read_text(encoding='utf-8'))
 pages=[]
 for r in gaps:
  if r.get('end')!='agent': continue
  gid=int(r['game_id']) if r.get('game_id') else None
  pages.append({'id':r['id'],'scope':'game' if gid else 'shell','game_id':gid,'game_type':GAME_TYPES.get(gid),'key':r['key'],'label':r['label'],'surface':r['key'].split('.')[0],'primary':r['primary'],'schema_class':r['schema_class'],'browser_state':r['browser_state'],'visual':r['visual'],'write_verification':r.get('write_verification'),'flags':r.get('flags') or []})
 endpoints=[]
 for r in wm['rows']:
  if r.get('end')=='agent' and r.get('is_write_frontend_call'):
   endpoints.append({'endpoint':r['endpoint'],'status':r['verification_status'],'evidence':r.get('verification_evidence') or [],'call_sites':r.get('call_sites') or []})
 by_game={}
 for gid in GAME_TYPES:
  rs=[r for r in pages if r['game_id']==gid]
  by_game[str(gid)]={'game_type':GAME_TYPES[gid],'pages':len(rs),'real_success':sum(r['schema_class']=='real_success' for r in rs),'browser_business_passed':sum(r['browser_state']=='passed' for r in rs),'visual_missing':sum('visual_missing' in r['flags'] for r in rs),'browser_not_business_validated':sum('browser_not_business_validated' in r['flags'] for r in rs)}
 summary={'page_rows':len(pages),'shell_pages':sum(r['scope']=='shell' for r in pages),'game_pages':sum(r['scope']=='game' for r in pages),'write_endpoints':len(endpoints),'write_local_verified':sum(r['status']=='local_write_flow_verified' for r in endpoints),'write_real_and_local_verified':sum(r['status']=='real_and_local_write_flow_verified' for r in endpoints),'write_permission_boundary':sum(r['status']=='permission_boundary_verified' for r in endpoints),'write_unverified':sum(r['status'] not in ('local_write_flow_verified','real_and_local_write_flow_verified','permission_boundary_verified') for r in endpoints),'by_game':by_game}
 out={'generated_by':'tools/build_agent_function_matrix.py','note':'代理全功能矩阵：shell 与 9 游戏分别建账；页面、写端点、浏览器、schema、视觉是不同维度，不相互冒充。新开户需按真实平台设置自定义账号。','summary':summary,'pages':pages,'write_endpoints':endpoints}
 (OUT/'agent-function-matrix.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 L=['# 代理全功能矩阵','','生成：`tools/build_agent_function_matrix.py`','','> shell 与 9 个游戏分别建账；游戏/玩法页面不能互相代表。API、写操作、浏览器和视觉是不同验收维度。新开户必须按真实平台流程设置自定义账号。','','## 总览','',f"- 页面项：{summary['page_rows']}（shell {summary['shell_pages']} + 游戏内 {summary['game_pages']}）",f"- 写端点：{summary['write_endpoints']}（本地闭环 {summary['write_local_verified']}，真实+本地 {summary['write_real_and_local_verified']}，权限边界 {summary['write_permission_boundary']}，待闭环 {summary['write_unverified']}）",'','## 游戏 × 页面覆盖','','| 游戏 | 类型 | 页面项 | 真实成功 schema | 浏览器业务通过 | 视觉缺口 | 浏览器业务缺口 |','|---|---:|---:|---:|---:|---:|---:|']
 for gid,row in by_game.items(): L.append(f"| {gid} | {row['game_type']} | {row['pages']} | {row['real_success']} | {row['browser_business_passed']} | {row['visual_missing']} | {row['browser_not_business_validated']} |")
 L+=['','## Shell 功能（60 项）','','| 功能 | 页面 | 主状态 | schema | 浏览器 | 写操作 |','|---|---|---|---|---|---|']
 for r in pages:
  if r['scope']=='shell': L.append(f"| `{r['key']}` | {r['label']} | `{r['primary']}` | `{r['schema_class']}` | `{r['browser_state']}` | `{r.get('write_verification') or '-'}` |")
 L+=['','## 待闭环写端点','']
 for r in endpoints:
  if r['status'] not in ('local_write_flow_verified','real_and_local_write_flow_verified','permission_boundary_verified'): L.append(f"- `{r['endpoint']}`")
 L+=['','## 使用规则','','- 每个游戏、每个玩法页单独验收；同类型资产相同不代表动态数据、业务行为或视觉已验证。','- `real_success` 只表示已有真实成功响应证据，不表示本地所有写操作已取证。','- 真实开户/开代理必须补原始账号、自定义账号、详情回读和登录别名证据。','- 视觉必须真实站与本地同路由、同玩法、同状态配对，不能用游戏打开图代替子页面。','']
 (OUT/'agent-function-matrix.md').write_text('\n'.join(L),encoding='utf-8')
 print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__': main()
