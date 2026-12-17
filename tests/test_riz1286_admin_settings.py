import importlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


SHARED = Path(__file__).resolve().parents[1] / 'shared'
AUTO_REDUCE = '/SettingOddsReduce/GetSettingOddsAutoReduce'
EXTRA = '/SettingExtra/GetExtraSetting'


class Admin2001SettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        state = Path(tmp.name) / 'state.json'
        bets = Path(tmp.name) / 'bets.json'
        state.write_text('{}')
        bets.write_text('[]')
        with patch.dict('os.environ', {'DAXIN_STATE_FILE': str(state), 'DAXIN_BETS_FILE': str(bets)}), \
                patch.object(sys, 'path', [str(SHARED), *sys.path]), patch.dict(sys.modules):
            sys.modules.pop('sim', None)
            cls.sim = importlib.import_module('sim')

    def read(self, path, query=None, body=None, game_id=2001, end='admin'):
        with patch.object(self.sim, '_state', side_effect=AssertionError('unexpected state read')), \
                patch.object(self.sim, '_save_json', side_effect=AssertionError('unexpected state write')):
            return self.sim.handle(path, query or {}, body or {}, game_id=game_id, end=end)

    def test_company_selector_and_ordered_two_sided_rows(self):
        result = self.read('/g' + AUTO_REDUCE + '/')
        self.assertIsNotNone(result)
        self.assertEqual(result['Status'], 1)
        data = result['Data']
        company, agent = data['SubCompanys']
        self.assertNotEqual(company['MemberId'], agent['MemberId'])
        self.assertEqual(data['SubCompanyId'], company['MemberId'])
        self.assertEqual(self.read(AUTO_REDUCE, body={'SubCompanyId': [str(agent['MemberId'])]})
                         ['Data']['SubCompanyId'], agent['MemberId'])
        self.assertEqual(self.read(AUTO_REDUCE, query={'SubCompanyId': ['unknown']})
                         ['Data']['SubCompanyId'], company['MemberId'])
        group, = data['TypeDatas']
        self.assertEqual(group['TypeId'], 1)
        self.assertEqual(group['StatusRate'], {'SettingStatus': 0, 'RelativeDropMultiple': 0})
        self.assertEqual([row['NumOfPeriod'] for row in group['Details']], list(range(1, 26)))
        self.assertTrue(all((row['TypeId'], row['MissOutOddsReduce'], row['RepeatOddsReduce']) == (1, 0, 0)
                            for row in group['Details']))

    def test_misc_settings_display_values(self):
        self.assertEqual(self.read(EXTRA), {
            'Status': 1,
            'Data': {'CompanyReportQueryLimitDays': 45, 'MiddleReportQueryLimitDays': 30,
                     'MemberLockForNonLoginDays': 15, 'IsUseSafePassword': False},
        })

    def test_other_games_and_roles_keep_existing_fallback(self):
        for path in (AUTO_REDUCE, EXTRA):
            with self.subTest(path=path):
                self.assertIsNone(self.read(path, game_id=2002))
                self.assertIsNone(self.read(path, query={'GameId': ['2202']}))
                self.assertIsNone(self.read(path, end='agent'))
                self.assertIsNone(self.read(path, end='member'))


if __name__ == '__main__':
    unittest.main()
