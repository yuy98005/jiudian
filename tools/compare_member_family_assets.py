#!/usr/bin/env python3
"""RIZ-1335: inventory member PC/H5 assets and verify their local HTTP bytes."""

import hashlib
import json
import re
import urllib.request
from pathlib import Path

import local_sim_harness


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'daxin-member/webroot'
FAMILIES = ('racing', 'ssc', 'keno', 'k3')
PC_CORE = ('Scripts/app.js', 'Scripts/module.js', 'Styles/default.css')
PC_HISTORY = tuple(f'Htmls/History/{name}.html' for name in ('history', 'date', 'period', 'detail'))
H5_HISTORY = ('WeekStat', 'WeekStatDate', 'WeekStatDetail')


def digest(content):
    return hashlib.sha256(content).hexdigest()


def declared_assets(shell, pattern):
    text = (WEB / shell).read_text(encoding='utf-8')
    return re.findall(r'(?:src|href)="(' + pattern + r')(?:\?[^"]*)?"', text)


def run():
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    base = local_sim_harness.base_url('member')
    catalog = json.loads((ROOT / 'docs/data/game-catalog.json').read_text())['families']
    assets = {}
    games = {}
    groups = {}

    def file_digest(rel):
        if rel not in assets:
            assets[rel] = digest((WEB / rel).read_bytes())
            groups.setdefault(assets[rel], []).append(rel)
        return assets[rel]

    def http_bytes(route, referer):
        req = urllib.request.Request(base + route, headers={'Referer': base + referer})
        with urllib.request.urlopen(req, timeout=8) as response:
            return response.read()

    def verify(route, path, referer):
        assert digest(http_bytes(route, referer)) == file_digest(path), (route, path, referer)
        return {'request_path': route, 'file': path, 'http_bytes_match': True}

    common = {}
    for platform, shell, pattern in (
        ('pc', '_pages/index.html', r'/(?:Scripts|Styles)/[^"?]+'),
        ('h5', '_pages/h5/index.html', r'/_h5_assets/common/[^"?]+'),
    ):
        common[platform] = {'file': shell, 'sha256': file_digest(shell), 'declared_assets': [
            verify(route, route.lstrip('/'), '/H5/App/Index' if platform == 'h5' else '/App/Index')
            for route in declared_assets(shell, pattern) if (WEB / route.lstrip('/')).is_file()
        ]}

    for number, family in enumerate(FAMILIES, start=1):
        typed = f'game-assets/type{number}'
        h5_bundle = f'_h5_assets/type{number}/Scripts/bundle.js'
        for game in catalog[family]['games']:
            gid = game['id']
            pc, h5 = f'_pages/games/game{gid}_index.html', f'_pages/h5/game{gid}.html'
            pc_url = f'/g/App/Index?GameId={gid}'
            h5_url = f'/Company/RedirectToGame/?GameId={gid}&device=1'
            for shell in (pc, h5):
                text = (WEB / shell).read_text(encoding='utf-8')
                assert re.search(fr'\bGameId:\s*{gid},', text), shell
                assert re.search(fr'\bGameType:\s*{number},', text), shell
            file_digest(pc)
            pc_routes = list(PC_CORE + PC_HISTORY)
            pc_routes.extend(str(p.relative_to(WEB / typed))
                             for p in sorted((WEB / typed / 'Htmls/Bet').glob('*.html')))
            pc_assets = [verify('/g/' + path, f'{typed}/{path}', pc_url) for path in pc_routes]
            h5_assets = [verify(route, route.lstrip('/'), h5_url) for route in
                         declared_assets(h5, r'/_h5_assets/type\d+/[^"?]+')]
            assert h5_bundle in {item['file'] for item in h5_assets}, h5
            bundle = (WEB / h5_bundle).read_bytes()
            components = [name for name in ('Bet', *H5_HISTORY, 'DoubleDragons', 'QuickSelect')
                          if f'Scripts/Components/{name}.vue'.encode() in bundle]
            assert set(('Bet', *H5_HISTORY)) <= set(components), h5_bundle
            games[gid] = {
                'family': family, 'game_type': number, 'game_parameters': game,
                'pc': {'shell': pc, 'shell_http_bytes_match': 'not probed (requires a session)',
                       'assets': pc_assets},
                'h5': {'shell': h5, 'shell_http_bytes_match': 'not probed (requires a session)',
                       'assets': h5_assets, 'components': components},
            }
            file_digest(h5)

    return {'scope': 'Shipped local files and HTTP assets, not browser interaction or real-site parity',
            'common_shells': common, 'games': games, 'sha256_by_file': assets,
            'different_paths_same_bytes': [files for files in groups.values() if len(files) > 1]}


if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False, indent=2))
