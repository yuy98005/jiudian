#!/usr/bin/env python3
"""从代理端真实网络证据生成按游戏拆分的控盘端骨架。"""
import json,re,importlib.util
from pathlib import Path

BASE = Path('/opt/workspaces/other-project')
EVBASE = BASE / 'capture-evidence'
OUT = BASE / 'daxin-agent' / 'webroot' / '_pages' / 'games'
CAPS = [
    'agent-pc-complete2', 'agent-pc-games2002plus', 'agent-game-2102-slow',
    'agent-game-2202-human2', 'agent-game-2202-structure3',
    'agent-2300-structure-b5', 'agent-2300-normal-batch-b3',
    'agent-missing-games-dynamic-b1',
]

spec = importlib.util.spec_from_file_location('agent_build_pages', BASE / 'daxin-agent' / 'build_pages.py')
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)

def collect():
    found = {}
    for cap in CAPS:
        idx = EVBASE / cap / 'index.jsonl'
        if not idx.exists():
            continue
        for line in idx.open(errors='ignore'):
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get('kind') != 'response' or d.get('status') != 200 or not d.get('body_file'):
                continue
            if not re.search(r'/\(S\([^)]+\)\)/App/Index', d.get('url', '')):
                continue
            m = re.match(r'https?://(\d{4})b\d+\.', d.get('url', ''))
            if not m:
                continue
            body = idx.parent / d['body_file']
            if body.exists():
                found[int(m.group(1))] = (body, cap)
    return found

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    found = collect()
    built = set()
    for gid, (body, cap) in sorted(found.items()):
        html = body.read_text(encoding='utf-8', errors='replace')
        html = bp.clean_common(html)
        html = bp.game_frame_extra(html)
        dst = OUT / ('game%d_index.html' % gid)
        dst.write_text(html, encoding='utf-8')
        built.add(gid)
        print('built agent game frame', gid, len(html), 'from', cap)

    # 快线游戏已有直接证据时优先使用直接证据；以下派生只作为证据缺失时的保底。
    # 代理 shell 的 ENABLE_GAMES 已证明它们与同类型代表同 GameType；同类型公开静态
    # 核心 JS/CSS 逐字节一致。2001/2002 双证据进一步证明同类型骨架仅 GameId 与
    # 缓存版本 token 不同。因此这里只做可审计的同类型派生：保留代表骨架字节结构，
    # 唯一语义变更是 Global.GameId。版本 token 仍属代表骨架派生值，待解锁后用直接证据替换。
    derived_sources = {
        2003: 2001,
        2103: 2102,
        2203: 2202,
        2301: 2300,
    }
    for target, source in sorted(derived_sources.items()):
        if target in built or source not in built:
            continue
        src = OUT / ('game%d_index.html' % source)
        html = src.read_text(encoding='utf-8', errors='replace')
        needle = 'GameId: %d,' % source
        global_pos = html.rfind('var Global')
        if global_pos < 0:
            raise RuntimeError('derive source %d missing var Global' % source)
        global_part = html[global_pos:]
        if global_part.count(needle) != 1:
            raise RuntimeError('derive source %d has unexpected Global GameId count: %d' % (source, global_part.count(needle)))
        html = html[:global_pos] + global_part.replace(needle, 'GameId: %d,' % target, 1)
        dst = OUT / ('game%d_index.html' % target)
        dst.write_text(html, encoding='utf-8')
        built.add(target)
        print('derived agent game frame', target, len(html), 'from', source)
    print('total', len(built))

if __name__ == '__main__':
    main()
