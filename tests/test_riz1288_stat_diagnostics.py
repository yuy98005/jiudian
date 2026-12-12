import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


spec = importlib.util.spec_from_file_location('stat_driver', Path('tools/verify_riz1288_stat_nonempty.py').resolve())
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class Obj:
    def __init__(self, **values):
        self.__dict__.update(values)


class ObservabilityTests(unittest.TestCase):
    def result(self):
        return {'runtime': {}, 'reads': [], 'steps': {}, 'blocked': {},
                'server_rejections': [], 'page_errors': 0, 'passed': False}

    def test_failure_sanitization_never_marks_success(self):
        result = self.result()
        result['failure'] = {'step': 'default', **driver.sanitized_failure('net::ERR_ABORTED')}
        self.assertEqual(result['failure'], {'step': 'default', 'code': 'net::ERR_ABORTED',
                                             'kind': 'browser_abort'})
        self.assertFalse(result['passed'])
        result = self.result()
        result['failure'] = {'step': 'default', **driver.sanitized_failure('net::ERR_CONNECTION_RESET')}
        self.assertEqual(result['failure']['kind'], 'network_error')
        self.assertFalse(result['passed'])
        result = self.result()
        result['failure'] = {'step': 'default', **driver.sanitized_failure('internal message /With?session=secret')}
        self.assertEqual(result['failure'], {'step': 'default', 'code': None, 'kind': 'unclassified'})
        self.assertNotIn('secret', repr(result))
        self.assertFalse(result['passed'])

    def test_timeline_preserves_http_response_then_failure_and_navigation_order(self):
        result = self.result()
        observer = driver.RequestObservatory('http://127.0.0.1:18080', result)
        frame = Obj(name='ifr_main', url='http://127.0.0.1:18080/App/Index')
        request = Obj(url='http://127.0.0.1:18080/Stat/GetBetData', resource_type='xhr',
                      frame=frame, redirected_from=None, failure='net::ERR_ABORTED')
        observer.navigated(frame)
        observer.request(request)
        observer.response(SimpleNamespace(request=request, status=200,
                                          headers={'content-type': 'application/json'}))
        observer.failed(request)
        observer.navigated(frame)
        rows = result['diagnostic_timeline']
        self.assertEqual([row['event'] for row in rows],
                         ['frame_navigated', 'request', 'response', 'request_failed', 'frame_navigated'])
        failed = rows[3]
        self.assertEqual((failed['request_id'], failed['http'] if 'http' in failed else None),
                         (1, None))
        self.assertEqual(failed['kind'], 'browser_abort')
        self.assertEqual((rows[4]['commits_seen'], rows[4]['latest_document_request_id']), (2, None))
        self.assertEqual([row['elapsed_us'] for row in rows],
                         sorted(row['elapsed_us'] for row in rows))


if __name__ == '__main__':
    unittest.main()
