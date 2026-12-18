"""Authenticated live reads fail closed without changing legacy quote sources."""
import os
import unittest
from unittest.mock import patch

from daxin_test_isolation import IsolatedSimTestCase
import sim


class MemberQuoteFailureTest(IsolatedSimTestCase):
    def overlay(self, source='go', bridge='test', reply=None):
        data = {'OddsDatas': [dict(BetNo=200201, MarketTypeId=2002, Odds=3, IsPaused=0)]}
        with patch.dict(os.environ, DAXIN_GO_QUOTE_BASE='http://127.0.0.1:1',
                        DAXIN_GO_QUOTE_STRICT='0'), \
                patch.object(sim, '_go_read_source', return_value=source), \
                patch.object(sim, '_member_quotes', return_value=reply,
                             side_effect=OSError if reply is None else None):
            return sim._go_quote_overlay(2001, data, 1, 'fixture', 2, bridge=bridge)

    def test_authoritative_read_error(self):
        for reply in (None, {'Status': 2}, {'Status': 1, 'Data': {'HandicapId': 1}},
                      {'Status': 1, 'Data': {'GameId': 2001, 'HandicapId': 2, 'Rows': []}}):
            data = self.overlay(reply=reply)
            self.assertTrue(data['QuoteUnavailable'])
            self.assertEqual(data['OddsDatas'][0]['Odds'], 0)
            self.assertEqual(data['OddsDatas'][0]['IsPaused'], 1)

    def test_other_sources(self):
        for source, bridge in [('sim', 'test'), (None, 'test'), ('go', None)]:
            with patch('urllib.request.urlopen', side_effect=OSError):
                data = self.overlay(source, bridge)
            self.assertNotIn('QuoteUnavailable', data)
            self.assertEqual(data['OddsDatas'][0]['Odds'], 3)

    def test_confirmed_pause_is_not_a_read_error(self):
        row = dict(BetNo=200201, MarketTypeId=2002, Odds='3.77', IsPaused=1)
        data = self.overlay(reply=dict(Status=1, Data=dict(GameId=2001, HandicapId=2, Rows=[row])))
        self.assertNotIn('QuoteUnavailable', data)
        self.assertEqual(data['OddsDatas'][0]['IsPaused'], 1)


if __name__ == '__main__':
    unittest.main()
