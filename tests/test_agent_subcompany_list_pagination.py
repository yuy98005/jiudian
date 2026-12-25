import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))


class AgentSubCompanyListPaginationTest(unittest.TestCase):
    def _list_data(self, rows, query):
        import sim

        with patch.object(sim, '_subcompany_store', return_value=({}, rows, [])), \
                patch.object(sim, '_state', side_effect=AssertionError('unexpected state access')) as state, \
                patch.object(sim, '_save_json', side_effect=AssertionError('unexpected state write')) as save:
            result = sim.api_subcompany_list(query)
            state.assert_not_called()
            save.assert_not_called()
        return result['Data']

    def test_keyword_filters_before_pagination(self):
        rows = [{'Account': 'qa-north'}, {'Account': 'fixture-other'}, {'Account': 'qa-south'}]
        query = {'keyword': 'qa', 'pageindex': '2', 'pagesize': '1'}

        self.assertEqual(self._list_data(rows, query), {
            'Details': [{'Account': 'qa-south'}],
            'PageIndex': 2,
            'PageSize': 1,
            'RecordCount': 2,
            'PageCount': 2,
        })

    def test_empty_company_list_has_one_page(self):
        query = {'pageindex': '1', 'pagesize': '1'}

        self.assertEqual(self._list_data([], query), {
            'Details': [],
            'PageIndex': 1,
            'PageSize': 1,
            'RecordCount': 0,
            'PageCount': 1,
        })

    def test_keyword_with_no_matches_has_one_page(self):
        rows = [{'Account': 'qa-north'}, {'Account': 'qa-south'}]
        query = {'keyword': 'missing-fixture', 'pageindex': '1', 'pagesize': '1'}

        self.assertEqual(self._list_data(rows, query), {
            'Details': [],
            'PageIndex': 1,
            'PageSize': 1,
            'RecordCount': 0,
            'PageCount': 1,
        })

    def test_page_past_last_preserves_filtered_counts_and_requested_page(self):
        rows = [{'Account': 'qa-north'}, {'Account': 'fixture-other'}, {'Account': 'qa-south'}]
        query = {'keyword': 'qa', 'pageindex': '3', 'pagesize': '1'}

        self.assertEqual(self._list_data(rows, query), {
            'Details': [],
            'PageIndex': 3,
            'PageSize': 1,
            'RecordCount': 2,
            'PageCount': 2,
        })
