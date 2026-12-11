#!/usr/bin/env python3
"""Inventory the shipped agent assets used to scope RIZ-1328 browser coverage."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'daxin-agent/webroot'
FAMILIES = ((2001, 2002, 2003), (2102, 2103), (2202, 2203), (2300, 2301))
MODULE_START = re.compile(rb'define\(["\']([^"\']+)["\']\s*,')
MODULES = ('Account/account', 'Monitor/monitor', 'Report/report')


def digest(content):
    return hashlib.sha256(content).hexdigest()


def fingerprints(bundle):
    matches = list(MODULE_START.finditer(bundle))
    fingerprint = {}
    for i, match in enumerate(matches):
        name = match[1].decode()
        if name in MODULES:
            end = matches[i + 1].start() if i + 1 < len(matches) else len(bundle)
            definition = bundle[match.start():end]
            # Some bundles declare sell-report globals between these two AMD definitions.
            if name == 'Report/report':
                head, separator, _ = definition.partition(b';RTSellReport=')
                if separator:
                    definition = head + b';'
            fingerprint[name] = digest(definition)
    if set(fingerprint) != set(MODULES):
        raise ValueError(f'Missing bundle definitions: {set(MODULES) - fingerprint.keys()}')
    return fingerprint


def main():
    families = []
    for number, games in enumerate(FAMILIES, start=1):
        assets = WEB / f'game-assets/type{number}'
        bundle = (assets / 'Scripts/module.js').read_bytes()
        families.append({
            'game_type': number,
            'games': games,
            'representative': games[0],
            'account_list': digest((assets / 'Htmls/Account/list.html').read_bytes()),
            'monitor_guide': digest((assets / 'Htmls/Monitor/guide-monitor.html').read_bytes()),
            'modules': fingerprints(bundle),
            'sell_report_module_present': b'Report/report.sell' in MODULE_START.findall(bundle),
        })
    groups = {}
    for asset in ('account_list', 'monitor_guide', *MODULES):
        variants = {}
        for family in families:
            sha = family[asset] if asset in family else family['modules'][asset]
            variants.setdefault(sha, []).append(family['game_type'])
        groups[asset] = list(variants.values())
    print(json.dumps({
        'families': families,
        'identical_asset_groups': groups,
        'shell_report': {
            name: digest((WEB / name).read_bytes()) for name in (
                'Scripts/Report/report.js', 'Htmls/Report/list.html',
                'Htmls/Report/member-summary.html', 'Htmls/Report/detail.html')
        },
        'scope': 'Static fingerprints only; verify route, context and interactions in the browser.',
    }, indent=2))


if __name__ == '__main__':
    main()
