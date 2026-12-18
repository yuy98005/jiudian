"""Verify the embedded quote index against the same catalog that sim reads."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class QuoteMarketsTest(unittest.TestCase):
    def test_same_version_membership(self):
        catalog = json.loads((ROOT / 'docs/data/game-catalog.json').read_text())
        index = json.loads((ROOT / 'daxin-server/internal/bet/quote_markets.json').read_text())
        expected = {}
        for family in catalog['families'].values():
            for game in family['games']:
                key = str(game['id'])
                self.assertNotIn(key, expected)
                expected[key] = {}
                for market in family['bet_markets']:
                    for item in market['items']:
                        number = str(item['bet_no'])
                        self.assertNotIn(number, expected[key])
                        expected[key][number] = market['id']
        self.assertEqual(index, expected, 'Run python3 tools/build_quote_markets.py')
        self.assertEqual(index['2300']['1302200'], 13021)


if __name__ == '__main__':
    unittest.main()
