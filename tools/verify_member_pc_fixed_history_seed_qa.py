#!/usr/bin/env python3
"""RIZ-1329: click through the committed four-family fixed history seed on member PC."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))

import riz1329_history_fixture as fixed_seed  # noqa: E402


def write_fixed_seed():
    state = fixed_seed.state()
    members = state.get('agent_accounts') or []
    if len(members) != 1:
        raise RuntimeError('fixed seed must contain exactly one member projection')
    members[0].update(ReturnWaterDone=True, OtpDone=True, CustomDone=True, AgreementDone=True)
    return state, fixed_seed.rows()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path,
                        help='existing empty evidence directory')
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_dir() or any(out.iterdir()):
        parser.error('--output must be an existing empty directory')

    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(name) for name in overrides):
        raise RuntimeError('Run without endpoint, state or shared-state overrides')

    import local_sim_harness

    if local_sim_harness.PREEXISTING_URLS.get('member') or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable loopback member sim')

    state, rows = write_fixed_seed()
    local_sim_harness.STATE_PATH.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    local_sim_harness.BETS_PATH.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    fixture_bytes = local_sim_harness.BETS_PATH.read_bytes()

    from playwright.sync_api import sync_playwright
    from verify_member_common_modules_d8_browser import BASE, login
    import verify_member_pc_history_families as history

    history.OUT = out
    origin = urlsplit(BASE)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1':
        raise RuntimeError('Expected a loopback member sim')

    result = {
        'ticket': 'RIZ-1329',
        'scope': 'disposable loopback member sim / Chromium PC / committed synthetic fixed seed',
        'seed_sha256': hashlib.sha256(fixed_seed.canonical().encode()).hexdigest(),
        'fixture_date': fixed_seed.DATE,
        'fixture_rows': [
            {'game': row['GameId'], 'period': row['PeriodNo'], 'bet_id': row['BetId'],
             'bet_money': row['BetMoney']}
            for row in rows
        ],
        'games': {},
        'blocked_bet_attempts': 0,
        'off_origin_attempts': [],
        'page_errors': 0,
        'fixture_bets_unchanged': False,
        'passed': False,
    }

    def guard(route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path.rstrip('/').lower()
        same_origin = (url.scheme, url.netloc) == (origin.scheme, origin.netloc)
        if same_origin and path.endswith('/bet/dobet'):
            result['blocked_bet_attempts'] += 1
            return route.abort()
        if not same_origin:
            result['off_origin_attempts'].append({
                'method': request.method,
                'hostname': url.hostname if url.hostname in ('127.0.0.1', 'localhost') else '<redacted>',
                'path': path if url.hostname in ('127.0.0.1', 'localhost') else '<redacted>',
            })
            return route.abort()
        return route.continue_()

    with sync_playwright() as playwright, playwright.chromium.launch(
        args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
    ) as browser:
        for row in rows:
            gid = row['GameId']
            game_result = result['games'][str(gid)] = {'passed': False}
            with browser.new_context(viewport={'width': 1450, 'height': 930},
                                     service_workers='block') as context:
                context.route('**/*', guard)
                page = context.new_page()
                page.set_default_timeout(8000)
                page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
                try:
                    login(page, account=fixed_seed.ACCOUNT)
                    drill = {'passed': False}
                    history.drill(page, gid, fixed_seed.DATE, row['PeriodNo'], row['BetId'], drill)
                    drill['passed'] = True
                    game_result.update(drill)
                except Exception as exc:
                    game_result['error_type'] = type(exc).__name__
                    game_result['error'] = str(exc).split('\n', 1)[0][:300]

    result['fixture_bets_unchanged'] = local_sim_harness.BETS_PATH.read_bytes() == fixture_bytes
    result['passed'] = (
        all(row.get('passed') for row in result['games'].values())
        and len(result['games']) == 4
        and result['blocked_bet_attempts'] == 0
        and not result['off_origin_attempts']
        and result['page_errors'] == 0
        and result['fixture_bets_unchanged']
    )
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                                    encoding='utf-8')
    print(json.dumps({'out': str(out), 'passed': result['passed'],
                      'games': {key: value.get('passed') for key, value in result['games'].items()}},
                     ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
