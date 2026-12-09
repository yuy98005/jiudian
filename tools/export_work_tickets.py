#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 docs/daxin-map/work-tickets.md 拆成独立工单文件，每个文件自动带项目背景+通用纪律开头。

用法：python3 tools/export_work_tickets.py
输出：docs/daxin-map/tickets/<编号>-<语义>.md
"""
import re
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
SRC = ROOT / 'docs/daxin-map/work-tickets.md'
OUT = ROOT / 'docs/daxin-map/tickets'
OUT.mkdir(parents=True, exist_ok=True)

text = SRC.read_text(encoding='utf-8')

# 全局底数（项目背景，取自文档头部）
bg_match = re.search(r'> 全局底数：(.+)', text)
GLOBAL_BG = bg_match.group(1).strip() if bg_match else ''

# 通用纪律正文（## 通用纪律 到下一个 --- 之间）
disc_match = re.search(r'(## 通用纪律（所有工单必须遵守，不在各工单内重复）\n)(.*?)\n---\n', text, re.S)
assert disc_match, '未找到通用纪律段'
DISCIPLINE = disc_match.group(2).strip()

HEADER_TMPL = '''# 工单 {tid}：{title}

> 大信三端本地 1:1 仿真项目 · 可独立执行工单（本文件已含项目背景与通用纪律，单独复制即可执行）。

## 项目背景（全局底数）

{bg}

## 通用纪律（必须遵守）

{discipline}

---

## 所属分组：{group}

{group_note}

---

{body}
'''

# 切出各组（## X 组 ... ）及组说明
# 组标题形如：## A 组 · 共享数据底座（...）
group_iter = list(re.finditer(r'^## ([A-H]) 组 · (.+)$', text, re.M))


def slug(s):
    s = s.lower()
    s = re.sub(r'[^a-z0-9一-鿿]+', '-', s)
    s = re.sub(r'-+', '-', s).strip('-')
    return s[:40]


# B1~B8 游戏映射（编号 -> (gameId, 玩法说明)）
B_GAMES = {
    'B1': ('2002', '赛车类，monitor/1to5/6to10/liangm/betlist/detail'),
    'B2': ('2003', '赛车类，monitor/1to5/6to10/liangm/betlist/detail'),
    'B3': ('2102', '时时彩，monitor/zongh/betlist/detail'),
    'B4': ('2103', '时时彩，monitor/zongh/betlist/detail'),
    'B5': ('2202', '快乐彩，monitor/first~eighth/other/liangm/betlist/detail'),
    'B6': ('2203', '快乐彩，monitor/first~eighth/other/liangm/betlist/detail'),
    'B7': ('2300', '快三，monitor/betlist/detail'),
    'B8': ('2301', '快三，monitor/betlist/detail'),
}

files = []

for gi, gm in enumerate(group_iter):
    group_letter = gm.group(1)
    group_title = gm.group(2).strip()
    gstart = gm.end()
    gend = group_iter[gi + 1].start() if gi + 1 < len(group_iter) else len(text)
    gtext = text[gstart:gend]
    # 组说明（组标题下的引用块/首段，到第一个 ### 之前）
    first_ticket = gtext.find('### ')
    group_note = gtext[:first_ticket].strip() if first_ticket >= 0 else gtext.strip()
    group_note = re.sub(r'^> ?', '', group_note, flags=re.M).strip()

    # 切出本组内各工单（### 工单 ...）
    tickets = list(re.finditer(r'^### 工单 ([^：]+)：(.+)$', gtext, re.M))
    for ti, tm in enumerate(tickets):
        tid_raw = tm.group(1).strip()   # 可能是 'A1' 或 'B1~B8'
        title = tm.group(2).strip()
        tstart = tm.end()
        tend = tickets[ti + 1].start() if ti + 1 < len(tickets) else len(gtext)
        body = gtext[tstart:tend].strip()
        # 去掉 body 里可能的组尾分隔
        body = re.sub(r'\n---\s*$', '', body).strip()

        group_full = f'{group_letter} 组 · {group_title}'

        if tid_raw == 'B1~B8':
            # 拆成 8 个独立工单
            for tid, (gid, plays) in B_GAMES.items():
                b = body
                # 删除 B 组源文档里所有 '- Bn=...' 游戏映射残留行（可能跨多行）
                b = re.sub(r'^- B\d+=.*$\n?', '', b, flags=re.M)
                one_title = f'代理 {gid} 即时注单纵向切片'
                one_body = (
                    f'- 端/模块：代理端 · {gid} 即时注单（{plays}）\n'
                    + re.sub(r'^- 端/模块：.*$', '', b, flags=re.M).strip()
                )
                one_body = one_body.replace('该游戏', f'{gid}').replace('每个游戏', f'{gid}')
                # 证据目录具体化
                one_body = one_body.replace('agent-monitor-<gameId>', f'agent-monitor-{gid}')
                # 依赖/优先级按是否快乐彩具体化
                is_happy = gid in ('2202', '2203')
                one_body = re.sub(r'^- 优先级：.*$',
                                  '- 优先级：P1' + ('（依赖 A1 正码数据先做）' if is_happy else ''),
                                  one_body, flags=re.M)
                one_body = re.sub(r'^- 依赖：.*$',
                                  '- 依赖：' + ('A1（快乐彩正码数据）' if is_happy else '无'),
                                  one_body, flags=re.M)
                fp = OUT / f'{tid}-agent-{gid}-monitor.md'
                fp.write_text(HEADER_TMPL.format(
                    tid=tid, title=one_title, bg=GLOBAL_BG, discipline=DISCIPLINE,
                    group=group_full, group_note=group_note, body=one_body), encoding='utf-8')
                files.append(fp.name)
        else:
            tid = tid_raw
            fp = OUT / f'{tid}-{slug(title)}.md'
            full_body = f'### {title}\n\n{body}'
            fp.write_text(HEADER_TMPL.format(
                tid=tid, title=title, bg=GLOBAL_BG, discipline=DISCIPLINE,
                group=group_full, group_note=group_note, body=full_body), encoding='utf-8')
            files.append(fp.name)

# 生成索引
idx = ['# 工单索引（独立文件，每个已含背景+通用纪律，复制单文件即可执行）', '']
for name in sorted(files):
    idx.append(f'- `{name}`')
(OUT / 'INDEX.md').write_text('\n'.join(idx) + '\n', encoding='utf-8')

print(f'导出 {len(files)} 个工单文件到 {OUT}')
for name in sorted(files):
    print(' ', name)
