#!/usr/bin/env python3
"""从代理端真实网络证据重建游戏类型静态资源。

只使用 agent capture 中游戏子域的 200 响应；不复制会员/管理端资源。
同一类型同一路径若出现 hash 冲突会报错，避免静默混用版本。
"""
import json,urllib.parse,collections,hashlib,shutil
from pathlib import Path

BASE = Path('/opt/workspaces/other-project')
EVBASE = BASE / 'capture-evidence'
OUT = BASE / 'daxin-agent' / 'webroot' / 'game-assets'
CAPS = [
    'agent-pc', 'agent-pc-full', 'agent-pc-complete2', 'agent-pc-games2002plus',
    'agent-game-2102-slow', 'agent-game-2202-human2', 'agent-game-2202-structure3',
    'agent-exp-securityinfo', 'agent-exp-setting-basic2', 'agent-exp-setting-betlimit',
    'agent-exp-setting-odds', 'agent-exp-setting-oddsdrop2', 'agent-static-css-images',
    'agent-2202-oddsdrop-b4', 'agent-2202-oddsreduce-b5', 'agent-2202-oddsreduce2-b6',
    'agent-2202-other-b1', 'agent-2202-sell-b3', 'agent-2202-stat-b4',
    'agent-2300-structure-b5', 'agent-2300-normal-b6', 'agent-2300-normal-batch-b3',
    'agent-2300-securityInfo-line3', 'agent-2300-setting_basic-line4', 'agent-2300-static-public-b3',
    'agent-2300-betlimit-headless-b1', 'agent-2300-sensitive-headless-b1',
    'agent-2300-oddsreduce2-route-b1', 'agent-2300-other-sell-route-b1',
    'agent-2301-static-public-b3', 'agent-2003-static-public-b3', 'agent-2103-static-public-b3', 'agent-2203-static-public-b3',
]
GAME_TYPES = {
    2001: 'type1', 2002: 'type1', 2003: 'type1',
    2102: 'type2', 2103: 'type2',
    2202: 'type3', 2203: 'type3',
    2300: 'type4', 2301: 'type4',
}

def game_type(host):
    gid = host.split('.')[0][:4]
    if not gid.isdigit():
        return None
    return GAME_TYPES.get(int(gid))

def normalized_body(fp, path):
    """返回用于构建的字节。

    匿名公开静态链路的 Htmls 模板常带 UTF-8 BOM；已验证 2300 登录态响应不含 BOM，
    且剥掉 BOM 后逐字节一致。游戏模板属于登录态 iframe 资源，因此构建时剥掉一层 BOM；
    原始 capture 文件不修改。
    """
    data = Path(fp).read_bytes()
    if path.startswith('/Htmls/') and data.startswith(b'\xef\xbb\xbf'):
        return data[3:]
    return data


def collect():
    items = collections.defaultdict(list)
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
            u = urllib.parse.urlsplit(d.get('url', ''))
            typ = game_type(u.netloc)
            if not typ or not u.netloc.endswith('.zjs7769535andapple.com'):
                continue
            if not u.path.startswith(('/Scripts/', '/Styles/', '/Images/', '/Htmls/')):
                continue
            body = idx.parent / d['body_file']
            if body.exists():
                items[(typ, u.path)].append((body, u.netloc, cap))
    return items

def main():
    items = collect()
    conflicts = []
    manifest = []
    counts = collections.Counter()
    for (typ, path), rows in sorted(items.items()):
        hashes = {hashlib.sha256(normalized_body(r[0], path)).hexdigest() for r in rows}
        if len(hashes) > 1:
            conflicts.append((typ, path, rows))
            continue
        body, host, cap = sorted(rows, key=lambda r: (r[2], r[1]))[-1]
        dst = OUT / typ / path.lstrip('/')
        dst.parent.mkdir(parents=True, exist_ok=True)
        data = normalized_body(body, path)
        dst.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        counts[typ] += 1
        manifest.append({
            'type': typ, 'path': path, 'sha256': sha, 'bytes': len(data),
            'source_capture': cap, 'source_host': host,
        })
    if conflicts:
        for typ, path, rows in conflicts:
            print('CONFLICT', typ, path, [(r[1], r[2], hashlib.sha256(normalized_body(r[0], path)).hexdigest()[:12]) for r in rows])
        raise SystemExit(2)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('agent game assets built', dict(counts), 'total', sum(counts.values()))

if __name__ == '__main__':
    main()
