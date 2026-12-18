#!/usr/bin/env python3
"""Build the Go read-only membership index from the RIZ-1496 catalog."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'daxin-server/internal/bet/quote_markets.json'


def projection(catalog):
    games = {}
    for family in catalog['families'].values():
        markets = {}
        for market in family['bet_markets']:
            for item in market['items']:
                number = int(item['bet_no'])
                if number in markets:
                    raise ValueError(f'duplicate bet number {number}')
                markets[number] = int(market['id'])
        for game in family['games']:
            gid = int(game['id'])
            if gid in games:
                raise ValueError(f'duplicate game {gid}')
            games[gid] = markets
    return games


if __name__ == '__main__':
    catalog = json.loads((ROOT / 'docs/data/game-catalog.json').read_text())
    OUTPUT.write_text(json.dumps(projection(catalog), sort_keys=True, separators=(',', ':')) + '\n')
