#!/usr/bin/env python3
"""Private synthetic browser fixture helpers for the RIZ-1328 probes."""
import hashlib
import json
import os
import tempfile
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL_PASSWORD = 'x'


def endpoint(url, path):
    return urllib.parse.urlsplit(url).path.lower().rstrip('/').endswith(path.lower())


def response_after(page, path, action, *, method='GET', query=None):
    def matches(response):
        params = urllib.parse.parse_qs(urllib.parse.urlsplit(response.url).query)
        return (endpoint(response.url, path) and response.request.method == method
                and (query is None or all(params.get(k) == [v] for k, v in query.items())))

    with page.expect_response(matches, timeout=10000) as wait:
        action()
    return wait.value


def login(page, base, account, password=LOCAL_PASSWORD, *, wait_for_game=True):
    """One-shot local fixture login; intentionally has no host-secret fallback."""
    page.goto(base, wait_until='domcontentloaded')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.locator('.fn-line-type[name="0"]').click()
    device = page.locator('.fn-device-type[name="0"]')
    if device.is_visible():
        device.click()
    page.locator('a.url:visible').first.click()
    page.fill('input[name=account]', account)
    page.fill('input[name=password]', password)
    page.locator('#btn_submit,input[type=submit]').first.click()
    page.locator('#nav').wait_for()
    prompt = page.locator('.layui-layer:visible .layui-layer-btn0').first
    if prompt.is_visible():
        prompt.click()
    if not wait_for_game:
        return
    page.wait_for_function("""() => {
      const frame = document.querySelector('#ifr_main');
      const win = frame?.contentWindow;
      return !!document.querySelector('#lottery_list .item.active[SessionID]')
        && win?.location.pathname === '/g/App/Index' && !!win.G?.hashFn?.oddslog
        && !!window.G?.instance?.header;
    }""", timeout=10000)


def password_hash(password=LOCAL_PASSWORD):
    return hashlib.sha256(('daxin-local:' + password).encode('utf-8')).hexdigest()


def account_row(member_id, level, parent_id, parent_level, account, *,
                custom_account='', nickname='QA synthetic', amount=0, balance=0,
                total_hold_rate=0, safe_code=False):
    now = '2026-12-13 00:00:00'
    return {
        'MemberId': member_id, 'ParentId': parent_id, 'ParentLevel': parent_level,
        'MoneyType': 1, 'Account': account, 'CustomAccount': custom_account,
        'IsCustomAccount': bool(custom_account), 'Nickname': nickname, 'AccountMemo': '',
        'MemberLevel': level, 'Amount': amount, 'Balance': balance,
        'TotalHoldRate': total_hold_rate, 'IsDisabled': False, 'IsPaused': False,
        'IsLocked': False, 'IsOnline': False, 'IsBindingIp': False, 'IsBindingOtp': False,
        'IsSafeCode': safe_code, 'IsCanDelete': False, 'IsCanSaveDraw': False,
        'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True,
        'AgreementDone': True, 'PasswordHash': password_hash(),
        'CreatedTime': now, 'UpdatedTime': now,
    }


def root_row():
    return account_row(4327465, 2, 0, 1, 'zzk688', custom_account='zzkk688888',
                       nickname='QA synthetic root', amount=500, total_hold_rate=90,
                       safe_code=True)


def synthetic_accounts(kind):
    if kind == 'account-context':
        return [
            root_row(),
            account_row(4328796, 3, 4327465, 2, 'dxqa02', nickname='QA synthetic agent'),
            account_row(4328908, 11, 4328796, 3, 'hyqa02', nickname='QA synthetic member',
                        amount=100000, balance=98500),
        ]
    if kind == 'report-back':
        return [
            root_row(),
            account_row(4327489, 11, 4327465, 2, 'huiyuan111',
                        custom_account='huiyuan1111', nickname='QA synthetic member',
                        amount=100000, balance=98500),
        ]
    raise ValueError('unknown RIZ-1328 fixture kind: %r' % kind)


def write_state(path, kind):
    state = {
        'open': True,
        'paused': False,
        'balance': 98500.0,
        'credit': 100000.0,
        'adjust': {},
        'agent_accounts': synthetic_accounts(kind),
        'operators': [],
        'operator_seed_version': 'c4-real-operators-20261209',
        'member_manage_logs': [],
        'agent_system_notice_log_view_enabled': False,
        'binding_ips': [],
    }
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
    path.chmod(0o600)
    return path


def private_tempdir(prefix):
    base = ROOT / '.devin'
    base.mkdir(exist_ok=True)
    return tempfile.TemporaryDirectory(prefix=prefix, dir=base)


def activate(tmp, kind):
    state = Path(tmp) / 'state.json'
    bets = Path(tmp) / 'bets.json'
    write_state(state, kind)
    bets.write_text('[]\n')
    bets.chmod(0o600)
    os.environ.update(
        DX_OWNER_WORKSPACE=str(ROOT),
        DAXIN_STATE_FILE=str(state),
        DAXIN_BETS_FILE=str(bets),
        DAXIN_STATE_ISOLATION_DIR=str(tmp),
        DAXIN_ISOLATE_STATE='1',
        DAXIN_GO_CONTROL_SYNC='0',
        DAXIN_GO_ODDS_SYNC='0',
        DAXIN_SIM_EPHEMERAL_FIXTURE='1',
    )
    for name in ('DAXIN_AGENT_LOCAL', 'DAXIN_MEMBER_LOCAL', 'DAXIN_ADMIN_LOCAL', 'DAXIN_FRONTEND_LOCAL'):
        os.environ.pop(name, None)
    accounts = [
        {key: row[key] for key in ('MemberId', 'MemberLevel', 'ParentId', 'ParentLevel', 'Account')}
        for row in synthetic_accounts(kind)
    ]
    return {'state_file': str(state), 'bets_file': str(bets), 'isolation_dir': str(tmp),
            'fixture': kind, 'accounts': accounts}
