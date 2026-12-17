"""Audit the synthetic operator identity through the admin shell and personal info."""

from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from playwright.sync_api import expect, sync_playwright

import verify_admin_company_notice_fixture as fixture
from verify_admin_2001_interactions import norm_path

ROOT = Path(__file__).resolve().parents[1]


def main():
    assert {name for _, name in socket.if_nameindex()} == {'lo'}
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with TemporaryDirectory(prefix='riz1286-key-') as tmp:
        key_file = Path(tmp) / 'fixture.pem'
        with os.fdopen(os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as out:
            out.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
        return check_identity(key, key_file)


def check_identity(key, key_file):
    account = 'qa1286-closure'
    encrypted = key.public_key().encrypt(f'{account},x'.encode(), padding.PKCS1v15()).hex()
    report = fixture.profile_result('personal-identity')
    report['sources'] = {p: sha256((ROOT / p).read_bytes()).hexdigest()
                         for p in ('daxin-frontend/server.py', 'shared/sim.py')}
    state = {'fixture_account': account, 'credit_reset_day': date.today().strftime('%Y%m%d')}
    child = f"""
import os, secrets
from pathlib import Path
from cryptography.hazmat.primitives import serialization
os.environ["DAXIN_SESSION_BRIDGE_SECRET"] = secrets.token_hex(32)
import server
assert Path(server.__file__).resolve() == Path.cwd() / 'server.py'
assert Path(server.sim.__file__).resolve() == Path.cwd().parent / 'shared/sim.py'
assert server.sim.STATE_ISOLATED
server.sim._RSA_PRIV = serialization.load_pem_private_key(Path({str(key_file)!r}).read_bytes(), password=None)
""" + fixture.CHILD
    seed_save = "sim._save_json(str(state_path), st)\n"
    if child.count(seed_save) != 1:
        raise RuntimeError('admin fixture no longer has one operator seed save')
    child = child.replace(
        seed_save,
        "st['company_operators'] = [dict(row) for row in st['operators']]\n" + seed_save,
        1)
    with patch.multiple(fixture, ROOT=ROOT, CHILD=child), fixture.server_for(state) as (base, state_file), \
            sync_playwright() as pw, pw.chromium.launch(headless=True) as browser, \
            fixture.fixture_page(browser, base, report) as page:
        login = page.request.post(base + '/Member/DoLogin', form={'Info': encrypted})
        report['login_http'] = login.status
        report['login_status'] = login.json()['Status']
        report['bridge_cookie_issued'] = any(
            cookie['name'] == 'daxin_go_session' for cookie in page.context.cookies())
        stored = json.loads(state_file.read_text())
        report['operator_store'] = 'company_operators' if 'company_operators' in stored else 'operators'
        report['operator_login_recorded'] = any(
            row.get('Account') == account and row.get('IsOnline')
            for row in stored.get(report['operator_store']) or [])
        assert login.ok and report['login_status'] == 1
        assert report['bridge_cookie_issued'] and report['operator_login_recorded']

        page.goto(base + '/App/Index', wait_until='domcontentloaded')
        page.wait_for_function("""() => {
            const frame = document.querySelector('#ifr_main')?.contentWindow;
            return frame?.Global?.GameId === 2001 && frame.document.readyState === 'complete';
        }""")
        shell = page.evaluate('() => ({account: Global.Account, level: Global.Level})')
        menu = page.locator('#nav span.item').filter(has=page.locator('a[name="info"]'))
        menu.hover()
        with page.expect_response(lambda r: r.request.method == 'GET' and
                                  norm_path(r.url).removeprefix('/g') == '/Member/GetPersonalSettingInfo') as pending:
            menu.locator('a[name="info"]').click()
        response = pending.value
        payload = response.json()
        assert response.ok and payload['Status'] == 1
        data = payload['Data']
        info = page.frame_locator('#ifr_main').locator('#info')
        expect(info).to_be_visible()
        expect(info).to_contain_text(data['Account'])
        report.update(personal_http=response.status, personal_status=payload['Status'],
                      shell_level=shell['level'], personal_level=data['MemberLevel'],
                      login_matches_shell=account == shell['account'],
                      login_matches_personal=account == data['Account'],
                      shell_matches_personal=shell['account'] == data['Account'],
                      personal_ui_matches_response=True)
        assert not report['page_errors'] and not report['blocked_business_posts']

    report['passed'] = all(report[field] for field in
                           ('login_matches_shell', 'login_matches_personal', 'shell_matches_personal'))
    with Path(sys.argv[1]).open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2)
        output.write('\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
