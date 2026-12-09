#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 docs/daxin-map/work-tickets-round2.md 拆成独立工单文件，每个文件自动带项目背景+通用纪律(含第一轮教训)开头。

用法：python3 tools/export_work_tickets_round2.py
输出：docs/daxin-map/tickets-round2/<编号>-<语义>.md
"""
import re
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
SRC = ROOT / 'docs/daxin-map/work-tickets-round2.md'
OUT = ROOT / 'docs/daxin-map/tickets-round2'
OUT.mkdir(parents=True, exist_ok=True)

text = SRC.read_text(encoding='utf-8')

# 通用纪律（## 通用纪律 到第一个 \n---\n 之间，含第一轮教训 11-14 条）
disc_match = re.search(r'(## 通用纪律（所有工单必须遵守，不在各工单内重复）\n)(.*?)\n---\n', text, re.S)
assert disc_match, '未找到通用纪律段'
DISCIPLINE = disc_match.group(2).strip()

# 项目背景（第一轮审查结论，作为每单开头）
BG = ('第一轮 53 工单审查（audit-report-20261209.md）：约 28 个完成（A/B/C 组全部、D1/D2、F2主干、F7），'
      '约 25 个未完成。本轮只做的确未完成项 + INFRA 并发污染根治，已完成项不要重复。'
      '测试/共享 state 并发污染是本项目已确认的真实工程问题，所有写 state 的测试/验证器必须用 DAXIN_STATE_FILE 隔离。'
      '全量回归当前基线 52/52。')

HEADER_TMPL = '''# 工单 {tid}：{title}

> 大信三端本地 1:1 仿真项目 · 第二轮可独立执行工单（本文件已含项目背景与通用纪律，单独复制即可执行）。

## 项目背景

{bg}

## 通用纪律（必须遵守）

{discipline}

---

## 所属分组：{group}

{group_note}

---

{body}
'''

# 组标题：## INFRA 组 · xx / ## P0 组 · xx / ## D 组 · xx ...
group_iter = list(re.finditer(r'^## (\w+) 组 · (.+)$', text, re.M))


def slug(s):
    s = s.lower()
    s = re.sub(r'[^a-z0-9一-鿿]+', '-', s)
    s = re.sub(r'-+', '-', s).strip('-')
    return s[:40]


# 批次编排：每批最多 1 个改sim(轨道C) + 最多 1 个真实站(轨道A) + 2~3 个纯本地(轨道B)。
# 轨道C=改sim.py本质串行；轨道A=真实站单会话串行；轨道B=纯本地验证可并发。
BATCH_PLAN = {
    0: {'note': '单独跑，别的工单都别动（它是所有并发隔离的前提）', 'items': [
        ('INFRA1', 'C', '并发污染根治；无依赖，必须第一个单独完成')]},
    1: {'note': 'INFRA1 完成后启动', 'items': [
        ('E1', 'C+A', '改sim登录状态机 + 真实站取证；H5一切业务前提'),
        ('D3', 'B', '会员2001 history；纯本地验证器'),
        ('D4', 'B', '会员2002/2003玩法切片；纯本地')]},
    2: {'note': 'E1取证完成、D3/D4 启动后', 'items': [
        ('F3', 'C', '期号状态机；改sim'),
        ('D5', 'B', '时时彩切片；纯本地'),
        ('D6', 'B', '快乐彩切片；纯本地'),
        ('H1', 'A', '管理端只读取证；真实站名额')]},
    3: {'note': '依赖：F1 需 F3 完成；G4 工具先行', 'items': [
        ('F1', 'C', '三端联动结算；改sim资金核心，依赖 F3'),
        ('D7', 'B', '快三切片；纯本地'),
        ('D8', 'B', '会员通用模块；纯本地'),
        ('G4', 'B', '视觉工具增强；G1~G3 前置')]},
    4: {'note': '依赖：E2 需 E1 完成', 'items': [
        ('F4', 'C+A', '状态语义；改sim + 真实站可逆验证'),
        ('D9', 'B', 'waybet 完整链；纯本地'),
        ('D10', 'B', '会员写操作安全项；纯本地'),
        ('E2', 'B', 'H5 内层路由验收；依赖 E1')]},
    5: {'note': '依赖：F5 在 F4 后；G1 需 G4+B组(已完成)', 'items': [
        ('F5', 'C+A', '信用/现金双模型；改sim + 真实站'),
        ('E3', 'B', 'H5 下注链路；依赖 E1'),
        ('E4', 'B', 'H5 玩法赔率；依赖 E1'),
        ('G1', 'B', '代理端视觉批量配对；依赖 G4')]},
    6: {'note': '依赖：G2 需 D组业务闭合；G3 需 E5（可顺延到 E5 完成后启动）', 'items': [
        ('F6', 'C', '额度权限边界；改sim，依赖 F5'),
        ('E5', 'B', 'H5 手机视觉；依赖 E2'),
        ('G2', 'B', '会员PC视觉配对；依赖 G4+D组'),
        ('G3', 'B', '会员H5视觉配对；依赖 G4+E5')]},
}

# 工单号 -> (批次, 轨道, 批次内说明)
TICKET_BATCH = {}
for bno, bp in BATCH_PLAN.items():
    for tid, track, note in bp['items']:
        TICKET_BATCH[tid] = (bno, track, note)


files = []
for gi, gm in enumerate(group_iter):
    group_letter = gm.group(1)
    group_title = gm.group(2).strip()
    gstart = gm.end()
    gend = group_iter[gi + 1].start() if gi + 1 < len(group_iter) else len(text)
    gtext = text[gstart:gend]
    first_ticket = gtext.find('### ')
    group_note = gtext[:first_ticket].strip() if first_ticket >= 0 else gtext.strip()
    group_note = re.sub(r'^> ?', '', group_note, flags=re.M).strip()

    tickets = list(re.finditer(r'^### 工单 ([^：]+)：(.+)$', gtext, re.M))
    for ti, tm in enumerate(tickets):
        tid = tm.group(1).strip()
        title = tm.group(2).strip()
        tstart = tm.end()
        tend = tickets[ti + 1].start() if ti + 1 < len(tickets) else len(gtext)
        body = gtext[tstart:tend].strip()
        body = re.sub(r'\n---\s*$', '', body).strip()
        group_full = f'{group_letter} 组 · {group_title}'
        fp = OUT / f'{tid}-{slug(title)}.md'
        # 注入批次/轨道标注
        bt = TICKET_BATCH.get(tid)
        if bt:
            bno, track, bnote = bt
            track_desc = {'C': '轨道C（改 shared/sim.py，与同批其他改sim工单互斥，同批最多1个）',
                          'A': '轨道A（真实站取证，真实站单会话串行，同批最多1个）',
                          'B': '轨道B（纯本地验证，可与同批其他工单并发）',
                          'C+A': '轨道C+A（改sim实现 + 真实站取证；占同批改sim与真实站两个名额）'}[track]
            batch_block = (f'> **执行批次：第 {bno} 批** · {track_desc}\n'
                           f'> 批次说明：{bnote}\n'
                           f'> 并发规则：每批最多 1 个改sim(C) + 1 个真实站(A) + 2~3 个纯本地(B)；批次间按依赖串行。详见 `INDEX.md`。\n\n')
        else:
            batch_block = ''
        full_body = batch_block + f'### {title}\n\n{body}'
        fp.write_text(HEADER_TMPL.format(
            tid=tid, title=title, bg=BG, discipline=DISCIPLINE,
            group=group_full, group_note=group_note, body=full_body), encoding='utf-8')
        files.append((fp.name, tid))

# 重写 INDEX.md 为批次视图
name_of = {tid: name for name, tid in files}
idx = ['# 第二轮工单 · 批次执行索引',
       '',
       '> 每个工单文件已含项目背景+通用纪律+批次标注，复制单文件即可执行。',
       '> **并发规则**：每批最多 1 个改sim(轨道C) + 1 个真实站(轨道A) + 2~3 个纯本地(轨道B)；批次内可并发，批次间按依赖串行。',
       '> **不要 24 个全并发**（第一轮就是这么互相踩的）。同一时刻安全并发度 ≈ 3~4。',
       '']
for bno in sorted(BATCH_PLAN):
    bp = BATCH_PLAN[bno]
    idx.append(f'## 第 {bno} 批')
    idx.append(f'*{bp["note"]}*')
    idx.append('')
    for tid, track, note in bp['items']:
        fname = name_of.get(tid, tid)
        idx.append(f'- `{fname}` — 轨道{track}：{note}')
    idx.append('')
idx.append('## 批次间依赖速查')
idx.append('')
idx.append('- INFRA1(批0) → 一切工单的前提')
idx.append('- E1(批1) → E2/E3/E4/E5')
idx.append('- F3(批2) → F1(批3)')
idx.append('- F4(批4) → F5(批5) → F6(批6)')
idx.append('- G4(批3) → G1/G2/G3；G2 另需 D 组闭合；G3 另需 E5')
idx.append('- D 组(批1~4) → G2(批6)')
idx.append('')
(OUT / 'INDEX.md').write_text('\n'.join(idx) + '\n', encoding='utf-8')

print(f'导出 {len(files)} 个第二轮工单文件到 {OUT}，INDEX 已按批次编排')
