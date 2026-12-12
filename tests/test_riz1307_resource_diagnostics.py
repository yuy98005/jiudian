"""Offline checks for iframe resource diagnostics; no browser or server."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


DRIVER = Path(__file__).resolve().parents[1] / 'tools/verify_riz1307_admin_monitor_detail_resources.py'
spec = importlib.util.spec_from_file_location('riz1307_driver', DRIVER)
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
ORIGIN = 'http://127.0.0.1:34567'


class EventObject:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class ResourceDiagnosticsTest(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.report = {}
        self.resources = driver.Resources(self.page, ORIGIN, self.report)
        self.callbacks = dict(call.args for call in self.page.on.call_args_list)
        self.frame = EventObject(name='ifr_main', url=ORIGIN + '/g/App/Index?GameId=2001')

    def request(self, target, kind, previous=None, failure=None):
        request = EventObject(url=ORIGIN + target, resource_type=kind, frame=self.frame,
                              redirected_from=previous, failure=failure)
        self.callbacks['request'](request)
        return request

    def response(self, request, status, mime):
        self.callbacks['response'](SimpleNamespace(request=request, url=request.url, status=status,
                                                   headers={'content-type': mime}))

    def test_navigation_abort_and_success_at_same_path_remain_separate(self):
        self.callbacks['framenavigated'](self.frame)
        old = self.request('/Scripts/slow.js', 'script', failure='net::ERR_ABORTED')
        self.response(old, 200, 'application/javascript')
        self.resources.phase = 'game_entry'
        nav = self.request('/(S(synthetic-session))/Company/RedirectToGame?GameId=2300', 'document')
        self.response(nav, 302, 'text/html')
        self.callbacks['requestfinished'](nav)
        self.request('/g/App/Index?GameId=2300', 'document', previous=nav)
        self.callbacks['requestfailed'](old)
        self.frame.url = ORIGIN + '/g/App/Index?GameId=2300&token=not-for-evidence'
        self.callbacks['framenavigated'](self.frame)
        retry = self.request('/Scripts/slow.js', 'script')
        self.response(retry, 200, 'application/javascript')
        self.callbacks['requestfinished'](retry)

        events = self.report['iframe_timeline']
        aborted = next(event for event in events if event['event'] == 'request_failed')
        self.assertEqual((aborted['request_id'], aborted['latest_document_request_id'],
                          aborted['commits_seen']), (1, 3, 1))
        replacement = next(event for event in events if event.get('redirected_from_id') == 2)
        self.assertEqual((replacement['request_id'], replacement['game_id']), (3, 2300))
        self.assertEqual([event['http'] for event in events if event['event'] == 'response'],
                         [200, 302, 200])
        self.assertEqual([event['commits_seen'] for event in events
                          if event['event'] == 'frame_navigated'], [1, 2])
        self.assertEqual([event['elapsed_us'] for event in events],
                         sorted(event['elapsed_us'] for event in events))
        rows = [event for event in self.report['iframe_resources']
                if event['path'] == '/Scripts/slow.js']
        self.assertEqual([(row['request_id'], row['classification']) for row in rows],
                         [(1, 'local_ok'), (1, 'local_request_failed'), (4, 'local_ok')])
        self.assertEqual(rows[1]['failure_kind'], 'browser_abort')
        self.assertNotIn('synthetic-session', repr(self.report))
        self.assertNotIn('not-for-evidence', repr(self.report))

    def test_network_error_and_unknown_reason_never_become_success(self):
        for failure, code, kind in (
                ('net::ERR_CONNECTION_RESET', 'net::ERR_CONNECTION_RESET', 'network_error'),
                ('unknown failure with private URL', None, 'unclassified')):
            with self.subTest(kind=kind):
                request = self.request('/Styles/local.css', 'stylesheet', failure=failure)
                self.callbacks['requestfailed'](request)
                row = self.report['iframe_resources'][-1]
                self.assertEqual((row['classification'], row['failure_code'], row['failure_kind']),
                                 ('local_request_failed', code, kind))
                self.assertNotIn(request, self.resources.pending)
        self.assertNotIn('private URL', repr(self.report))


if __name__ == '__main__':
    unittest.main()
