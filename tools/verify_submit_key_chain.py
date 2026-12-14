"""Browser → member proxy → private Go/PostgreSQL submission receipt rehearsal."""
import argparse
import hashlib
import http.client
import json
import os
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from riz1330_member_fixture import MEMBER_ID, member_sim, require_isolation

ROOT = Path(__file__).resolve().parents[1]
GAMES = (2001, 2002, 2003)


def go_json(base, path):
    with urllib.request.urlopen(base + path, timeout=3) as response:
        return json.load(response)


def choose_open_game(base):
    deadline = time.time() + 100
    while time.time() < deadline:
        periods = []
        for gid in GAMES:
            try:
                payload = go_json(base, '/api/draw/current?game_id=%d' % gid)['Data']
                periods.append((payload['CloseCd'], gid, payload))
            except Exception:
                pass
        open_periods = [row for row in periods if row[0] > 115 and not row[2]['IsClosed']]
        if open_periods:
            close_cd, gid, payload = max(open_periods)
            print(json.dumps({'game': gid, 'period': payload['PeriodNo'], 'close_cd': close_cd}), flush=True)
            return gid
        time.sleep(1)
    raise RuntimeError('no local game has a long enough open window')


def wait_open_game(base, gid, minimum=95):
    deadline = time.time() + 130
    while time.time() < deadline:
        payload = go_json(base, '/api/draw/current?game_id=%d' % gid)['Data']
        if not payload['IsClosed'] and payload['CloseCd'] >= minimum:
            return payload
        time.sleep(1)
    raise RuntimeError('game %s did not reopen in time' % gid)


def psql_scalar(sql):
    host = os.environ.pop('DAXIN_E2E_PGHOST')
    command = [
        'runuser', '-u', 'postgres', '--', 'psql', '-X', '-q', '-t', '-A',
        '-v', 'ON_ERROR_STOP=1', '-h', host, '-p', '55432', '-d', 'riz1312', '-c', sql,
    ]
    return subprocess.check_output(command, cwd='/tmp', text=True, stderr=subprocess.DEVNULL).strip()


def account_counts():
    row = psql_scalar(
        "SELECT balance::text || '|' || "
        "(SELECT count(*) FROM bets WHERE member_id=991330) || '|' || "
        "(SELECT count(*) FROM balance_logs WHERE member_id=991330 AND change_type='bet') "
        "FROM accounts WHERE member_id=991330"
    )
    balance, orders, debits = row.split('|')
    return float(balance), int(orders), int(debits)


def make_dobet_bridge(go_base, game_id, records):
    target = urllib.parse.urlsplit(go_base)
    dropped = set()

    def bridge(handler, path, query, body):
        key = handler.headers.get('Idempotency-Key', '')
        conn = http.client.HTTPConnection(target.hostname, target.port, timeout=8)
        headers = {
            'Content-Type': handler.headers.get('Content-Type', 'application/x-www-form-urlencoded'),
            'Cookie': handler.headers.get('Cookie', ''),
            'Idempotency-Key': key,
            'X-Game-Id': str(game_id),
        }
        conn.request('POST', '/Bet/DoBet', body=body, headers=headers)
        response = conn.getresponse()
        payload = response.read()
        conn.close()
        records.append({
            'key': key, 'status': response.status, 'payload': payload.decode('utf-8', 'replace'),
            'body': body.decode('utf-8', 'replace'), 'dropped': key not in dropped,
        })
        if key not in dropped:
            # The server transaction has completed, but the member never receives this response.
            dropped.add(key)
            handler.close_connection = True
            try:
                handler.connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            return
        handler.send_response(response.status)
        handler.send_header('Content-Type', response.getheader('Content-Type') or 'application/json')
        handler.send_header('Content-Length', str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)

    return bridge


def close_h5_popups(page):
    for selector in ('.notice .btn_close:visible', '.van-dialog__confirm:visible'):
        try:
            if page.locator(selector).count():
                page.locator(selector).first.click(timeout=800)
        except Exception:
            pass


def prepare_pc(page, frame):
    frame.locator('.item[id]:visible:not(.status-stop):not(.item-historymodel):not(.item-sub)').first.click()
    frame.locator('#betmoney').fill('2')
    frame.locator('#btn_orderconfirm').click()
    button = frame.locator('#order #btn_submit')
    expect(button).to_be_visible()
    return button


def prepare_h5(page, frame):
    frame.locator('.bet_group .item:visible:has(.odds:visible)').first.tap()
    page.locator('.footer:visible').get_by_text('投注', exact=True).tap()
    order = frame.locator('.popup-order:visible')
    expect(order).to_be_visible()
    order.locator('tbody input.input-text').first.fill('2')
    return order.locator('input.btn_confirm').first


def diagnose_page(page):
    frames = []
    for fr in page.frames:
        row = {'name': fr.name, 'url': fr.url}
        try:
            row.update({
                'items': fr.locator('.item[id]').count(),
                'visible_items': fr.locator('.item[id]:visible').count(),
                'body': fr.locator('body').inner_text()[:240],
            })
        except Exception as exc:
            row['error'] = type(exc).__name__
        frames.append(row)
    return {
        'url': page.url, 'frames': frames,
        'cookies': sorted(cookie['name'] for cookie in page.context.cookies()),
        'anchors': page.locator('#lottery_list a.item').count(),
    }


def run_browser_case(engine_name, mobile, origin, member_cookie, bridge_cookie, game_id):
    engine_errors = []
    with sync_playwright() as pw:
        engine = pw.chromium if engine_name == 'chromium' else pw.webkit
        with engine.launch() as browser:
            with browser.new_context(is_mobile=mobile, has_touch=mobile, service_workers='block',
                                     viewport={'width': 390, 'height': 844} if mobile else {'width': 1440, 'height': 960}) as ctx:
                ctx.add_cookies([
                    {'name': 'daxin_agent_memberid', 'value': member_cookie, 'url': origin, 'httpOnly': True},
                    {'name': 'daxin_go_session', 'value': bridge_cookie, 'url': origin, 'httpOnly': True},
                ])
                page = ctx.new_page()
                page.on('pageerror', lambda exc: engine_errors.append(type(exc).__name__))
                page.on('console', lambda msg: print('console:%s:%s' % (msg.type, msg.text[:120]), flush=True) if msg.type == 'error' else None)
                page.on('response', lambda res: print('bad-response:%s:%s' % (res.status, res.url[:160]), flush=True) if res.status >= 400 else None)
                page.set_default_timeout(9000)
                frame = page.frame_locator('#ifr_main')
                if mobile:
                    page.goto(origin + '/H5/App/Index?GameId=%d' % game_id, wait_until='domcontentloaded')
                    close_h5_popups(page)
                    expect(frame.locator('.bet_group .item:visible').first).to_be_visible(timeout=15000)
                    prepare = lambda: prepare_h5(page, frame)
                else:
                    page.goto(origin + '/App/Index', wait_until='domcontentloaded')

                    def activate_pc_game():
                        # Wait for the shell's RequireJS click handlers before changing games.
                        try:
                            expect(frame.locator('.item[id]:visible').first).to_be_visible(timeout=15000)
                        except Exception:
                            print('diagnose:' + json.dumps(diagnose_page(page), ensure_ascii=False), flush=True)
                            raise
                        fr = next((item for item in page.frames if item.name == 'ifr_main'), None)
                        if fr and 'GameId=%d' % game_id in fr.url:
                            return
                        selector = '#lottery_list a.item[id="%d"]' % game_id
                        expect(page.locator(selector).first).to_be_visible(timeout=5000)
                        page.locator(selector).first.click(force=True)
                        deadline = time.time() + 12
                        while time.time() < deadline:
                            fr = next((item for item in page.frames if item.name == 'ifr_main'), None)
                            if fr and 'GameId=%d' % game_id in fr.url:
                                break
                            page.wait_for_timeout(250)
                        else:
                            raise AssertionError('game iframe did not switch to %d: %r' % (game_id, [(f.name, f.url) for f in page.frames]))
                        expect(frame.locator('.item[id]:visible').first).to_be_visible(timeout=15000)

                    activate_pc_game()
                    prepare = lambda: prepare_pc(page, frame)

                button = prepare()
                with page.expect_event('requestfailed', predicate=lambda req: '/Bet/DoBet' in req.url):
                    button.click()
                page.reload(wait_until='domcontentloaded')
                if mobile:
                    close_h5_popups(page)
                else:
                    activate_pc_game()
                with page.expect_response(lambda res: '/Bet/DoBet' in res.url):
                    prepare().click()
                assert not engine_errors, engine_errors


def main():
    parser = argparse.ArgumentParser()
    require_isolation(parser)
    args = parser.parse_args()
    go_base = os.environ.get('DAXIN_E2E_GO_BASE', '').rstrip('/')
    state_file = os.environ.get('DAXIN_E2E_STATE_FILE', '')
    secret = os.environ.get('DAXIN_E2E_BRIDGE_SECRET', '')
    if not (go_base and state_file and secret):
        raise SystemExit('requires DAXIN_E2E_GO_BASE, DAXIN_E2E_STATE_FILE and DAXIN_E2E_BRIDGE_SECRET')
    game_id = choose_open_game(go_base)
    records = []
    bridge = make_dobet_bridge(go_base, game_id, records)
    before = account_counts()
    # The fixture's member-cookie signer reads this same secret; set it before server import.
    os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = secret
    with member_sim(ROOT, state_path=state_file, dobet_bridge=bridge) as (origin, member_cookie, audit):
        import entry_security
        sid = member_cookie.split('.')[2]
        bridge_cookie = entry_security.issue_bridge_session(MEMBER_ID, sid, 'member', 'riz1330fixture')
        if not bridge_cookie:
            raise RuntimeError('bridge cookie unavailable')
        import sim
        state_snapshot = sim.state_snapshot()
        preflight = {
            'cookie_member': entry_security.validate_member_session(member_cookie),
            'session_active': sim.session_active(sid, MEMBER_ID),
            'session_rows': len((state_snapshot.get('member_sessions') or {})),
            'account_row': bool(sim.session_account_row(MEMBER_ID, 'member', snapshot=state_snapshot)),
            'state_file_matches': str(sim.STATE_FILE) == state_file,
        }
        print('auth-preflight:' + json.dumps(preflight, sort_keys=True), flush=True)
        if not all((preflight['cookie_member'] == MEMBER_ID, preflight['session_active'], preflight['account_row'], preflight['state_file_matches'])):
            raise RuntimeError('member fixture auth preflight failed')
        # Use a second open window when the first layout consumed too much of the period.
        try:
            run_browser_case('chromium', False, origin, member_cookie, bridge_cookie, game_id)
            wait_open_game(go_base, game_id)
            run_browser_case('webkit', True, origin, member_cookie, bridge_cookie, game_id)
        except Exception:
            compact = [{
                'key': row['key'][:8], 'dropped': row['dropped'], 'status': row['status'],
                'body_sha256': hashlib.sha256(row['body'].encode()).hexdigest()[:12],
                'body': urllib.parse.unquote_plus(row['body'])[:700],
                'payload': row['payload'][:120],
            } for row in records]
            print('record-debug:' + json.dumps(compact, ensure_ascii=False), flush=True)
            raise
    assert not audit['server_denials'], audit

    compact = [{
        'key': row['key'][:8], 'dropped': row['dropped'], 'status': row['status'],
        'body_sha256': hashlib.sha256(row['body'].encode()).hexdigest()[:12],
        'body': urllib.parse.unquote_plus(row['body'])[:700],
        'payload': row['payload'][:240],
    } for row in records]
    print('record-summary:' + json.dumps(compact, ensure_ascii=False), flush=True)

    # Two independent page confirmations: each dropped first response and retried once after reload.
    assert len(records) == 4, records
    first, second = records[:2], records[2:]
    for pair in first, second:
        initial, retry = pair
        assert initial['dropped'] and not retry['dropped']
        assert initial['key'] and initial['key'] == retry['key']
        assert initial['body'] == retry['body']
        assert initial['status'] == retry['status'] == 200
        assert initial['payload'] == retry['payload']
        result = json.loads(retry['payload'])
        assert result['Status'] == 1 and result['Data']['BetItems'][0]['BetId'], result
    after = account_counts()
    # Two distinct confirmations (distinct keys) × one accepted bet each, amount 2.
    expected = (before[0] - 4, before[1] + 2, before[2] + 2)
    assert after == expected, {'before': before, 'after': after, 'expected': expected}
    print(json.dumps({
        'game': game_id, 'responses': len(records), 'same_receipt_pairs': 2,
        'balance_before': before[0], 'balance_after': after[0],
        'orders_added': after[1] - before[1], 'debits_added': after[2] - before[2],
        'server_denials': audit['server_denials'],
    }), flush=True)


if __name__ == '__main__':
    main()
