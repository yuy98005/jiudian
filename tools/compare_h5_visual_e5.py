#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5：配对真实/本地 H5 手机截图并生成遮罩后区域化 diff。"""
import argparse,json,re,sys
from pathlib import Path
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import visual_diff as vd

ROOT=Path('/opt/workspaces/other-project')

def load_rows(fp):
    try:return json.load(open(fp,encoding='utf-8')).get('rows') or []
    except Exception:return []

def shot_key(row):
    shot=row.get('shot') or ''
    return Path(shot).stem if shot else None

def route_from_stem(stem):
    m=re.match(r'game\d+-(.+)$',stem or '')
    route=m.group(1) if m else stem
    return 'wildcard_bet_fallback' if route=='wildcard-bet' else route

def fmt_pct(x):
    return ('%.2f%%'%(100*float(x or 0)))

def top_regions(row,n=3):
    grid=row.get('regional_diff') or []
    grid=sorted(grid,key=lambda x:x.get('diff_pixel_ratio') or 0,reverse=True)
    return ['g%s,%s:%s'%(x['grid_x'],x['grid_y'],fmt_pct(x['diff_pixel_ratio'])) for x in grid[:n]]

def build_md(data):
    lines=['# H5 手机视觉逐路由配对（E5）','']
    s=data['summary']
    lines += [
      '- 真实证据：`%s`' % data['real_dir'],
      '- 本地证据：`%s`' % data['local_dir'],
      '- viewport：430x900；截图均为 viewport 非 full_page，避免动态列表长度改变画布。',
      '- 比较：G4 `visual_diff.compare_images`，应用 `tools/visual_masks_h5_e5.json` 动态噪声遮罩，并输出 4x6 区域化 diff。',
      '',
      '## 汇总','',
      '- 真实路由截图 %d 张，本地 %d 张；成功配对并计算 %d 张。' % (s['real_shots'],s['local_shots'],s['compared']),
      '- 高度相似 %d；有视觉差异 %d；缺真实 %d；缺本地 %d；无法比较 %d。' % (s['similar'],s['visual_difference'],s['missing_real'],s['missing_local'],s['unable_compare']),
      '- 注意：开奖号码、期号、倒计时、余额、注单和历史盈亏是动态业务数据；遮罩后仍可能出现文字级差异。判断是否结构问题应看主体网格和差异图，不以全局比例为唯一结论。','',
      '| 游戏 | 路由 | 状态 | 全局diff | 主要差异网格 | 真实 | 本地 | diff |',
      '|---|---|---|---|---|---|---|---|']
    for row in data['pairs']:
        met=(row.get('metrics') or {})
        lines.append('| %s | %s | %s | %s | %s | `%s` | `%s` | `%s` |' % (
          row.get('game_id'),row.get('route'),row.get('conclusion'),fmt_pct(met.get('diff_pixel_ratio')),
          ' '.join(top_regions(row)),row.get('real_path'),row.get('local_path'),row.get('diff_image') or '—'))
    lines += ['','## 缺失/失败路由','']
    miss=[x for x in data['pairs'] if x.get('status') in ('missing_real','missing_local','unable_compare')]
    if not miss: lines.append('- 无。')
    else:
      for x in miss: lines.append('- game%s/%s：%s；%s'%(x.get('game_id'),x.get('route'),x.get('status'),';'.join(x.get('notes') or [])))
    lines.append('')
    return '\n'.join(lines)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--real',default=str(ROOT/'capture-evidence/h5-visual-real-e5-20261209'))
    ap.add_argument('--local',default=str(ROOT/'capture-evidence/local-visual/h5-e5'))
    ap.add_argument('--out',default=str(ROOT/'capture-evidence/local-visual/h5-e5-diff'))
    ap.add_argument('--json-out',default=str(ROOT/'docs/daxin-map/h5-e5-visual-diff.json'))
    ap.add_argument('--md-out',default=str(ROOT/'docs/daxin-map/h5-e5-visual-diff.md'))
    args=ap.parse_args()
    real_dir=Path(args.real); local_dir=Path(args.local); out=Path(args.out); diff_dir=out/'diffs'
    real_rows=load_rows(real_dir/'result.json'); local_rows=load_rows(local_dir/'result.json')
    real_map={shot_key(x):x for x in real_rows if shot_key(x)}
    local_map={shot_key(x):x for x in local_rows if shot_key(x)}
    keys=sorted(set(real_map)|set(local_map),key=lambda x:(int(re.match(r'game(\d+)-',x).group(1)) if re.match(r'game(\d+)-',x) else 9999,x))
    maskcfg=json.load(open(ROOT/'tools/visual_masks_h5_e5.json',encoding='utf-8'))
    pairs=[]
    for key in keys:
        rr=real_map.get(key); lr=local_map.get(key); route=route_from_stem(key); gid=(rr or lr or {}).get('game_id')
        base={'key':key,'game_id':gid,'route':route,'real_capture_passed':(rr or {}).get('passed'),'local_capture_passed':(lr or {}).get('passed')}
        if not rr or not rr.get('shot'):
            base.update({'status':'missing_real','conclusion':'缺真实截图','notes':['真实 capture 未产出该路由截图']});pairs.append(base);continue
        if not lr or not lr.get('shot'):
            base.update({'status':'missing_local','conclusion':'缺本地截图','notes':['本地 capture 未产出该路由截图']});pairs.append(base);continue
        real_rel=(real_dir/rr['shot']).relative_to(ROOT).as_posix()
        local_rel=(local_dir/lr['shot']).relative_to(ROOT).as_posix()
        target={'id':'h5-e5-'+key,'page_key':'h5-e5-'+route,'end':'member'}
        masks=vd.masks_for_target(maskcfg,target)
        comp=vd.compare_images(ROOT,real_rel,local_rel,diff_dir,target['id'],24,masks=masks)
        comp.update(base); comp['masked_region_count']=len(masks)
        pairs.append(comp)
    summary={
      'real_shots':len(real_map),'local_shots':len(local_map),'pair_candidates':len(keys),
      'compared':sum(1 for x in pairs if x.get('metrics')),
      'similar':sum(1 for x in pairs if x.get('status')=='similar'),
      'visual_difference':sum(1 for x in pairs if x.get('status')=='visual_difference'),
      'missing_real':sum(1 for x in pairs if x.get('status')=='missing_real'),
      'missing_local':sum(1 for x in pairs if x.get('status')=='missing_local'),
      'unable_compare':sum(1 for x in pairs if x.get('status')=='unable_compare'),
    }
    data={'generated_by':'tools/compare_h5_visual_e5.py','real_dir':str(real_dir.relative_to(ROOT)),'local_dir':str(local_dir.relative_to(ROOT)),'mask_config':'tools/visual_masks_h5_e5.json','pairs':pairs,'summary':summary}
    out.mkdir(parents=True,exist_ok=True)
    (out/'result.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    jo=Path(args.json_out); jo.parent.mkdir(parents=True,exist_ok=True); jo.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    mo=Path(args.md_out); mo.write_text(build_md(data),encoding='utf-8')
    print(json.dumps({'summary':summary,'json':str(jo),'md':str(mo),'diff_dir':str(diff_dir)},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
