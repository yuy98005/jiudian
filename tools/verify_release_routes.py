#!/usr/bin/env python3
"""Check the installed loopback release routes without credentials or business writes."""

import http.client
import json


def request(port, host, path, method):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request(method, path, headers={'Host': host})
        response = conn.getresponse()
        try:
            payload = json.loads(response.read())
        except ValueError:
            payload = None
        return response.status, payload
    finally:
        conn.close()


def main():
    member_host = '2103.hq888888.cc'
    prefix = '/(S(release-check))'
    cases = [
        ('unknown_host', 18081, 'not-a-release-host.invalid', '/', 'GET', 421, None),
        ('unlisted_write', 18081, member_host, '/Member/ChangePassword', 'POST', 501, 2),
        ('unlisted_prefixed_write', 18081, member_host, prefix + '/g/Member/ChangePassword', 'POST', 501, 2),
        ('no_general_api_proxy', 18081, member_host, '/api/draw/current', 'GET', 501, 2),
        ('h5_index_is_read_only', 18081, member_host, '/H5/App/Index', 'POST', 403, None),
        ('dobet_requires_session', 18081, member_host, '/Bet/DoBet', 'POST', 401, 0),
        ('prefixed_dobet_requires_session', 18081, member_host, prefix + '/Bet/DoBet/', 'POST', 401, 0),
        ('prefixed_agent_report_requires_session', 80, 'gate-agent.hq888888.cc',
         prefix + '/Report/GetReportLimitDays', 'GET', 401, 0),
        ('prefixed_admin_report_requires_session', 80, 'gate-manage.hq888888.cc',
         prefix + '/Report/GetReportLimitDays', 'GET', 401, 0),
    ]
    for end in ('agent', 'admin', 'manage'):
        host = end + '.hq888888.cc'
        cases.extend([
            (end + '_release_report_requires_session', 18081, host, '/Report/GetReportLimitDays', 'GET', 401, 0),
            (end + '_release_prefixed_profit_requires_session', 18081, host,
             prefix + '/ProfitReport/GetInit', 'GET', 401, 0),
            (end + '_release_report_is_read_only', 18081, host, '/Report/GetReportLimitDays', 'POST', 403, None),
            (end + '_release_blocks_funds', 18081, host, '/Member/DoSaveDraw', 'POST', 501, 2),
            (end + '_release_blocks_prefixed_config', 18081, host,
             prefix + '/g/Monitor/UpdateOdds', 'POST', 501, 2),
            (end + '_release_blocks_unknown_report', 18081, host, '/Report/NotImplemented', 'GET', 501, 2),
        ])
    results = []
    for name, port, host, path, method, expected_http, expected_status in cases:
        try:
            http, payload = request(port, host, path, method)
            status = payload.get('Status') if isinstance(payload, dict) else None
            results.append({
                'case': name, 'http': http, 'status': status, 'expected_http': expected_http,
                'expected_status': expected_status,
                'passed': http == expected_http and (expected_status is None or status == expected_status),
            })
        except (OSError, http.client.HTTPException) as exc:
            results.append({'case': name, 'error': type(exc).__name__, 'passed': False})
    passed = all(row['passed'] for row in results)
    print(json.dumps({'passed': passed, 'checks': results}, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
