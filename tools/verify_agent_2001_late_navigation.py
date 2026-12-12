#!/usr/bin/env python3
"""RIZ-1283: account -> stat -> account while the 2001 frame finishes loading."""
import hashlib
import json
import secrets
import socket
import subprocess
import tempfile
from contextlib import suppress
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from verify_agent_2102_module_timing import (
    ACCOUNT_FILTER, HANDICAP, PRIMER, ROOT, TIMEOUT_MS, sim_server,
)
from verify_agent_u05_control_profit_settings_2001 import endpoint, login

OUT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1283'
HOLD = '/__probe_2001_load'
SLOW_FRAME = f"""
if (window !== window.top && location.pathname === '/g/App/Index'
    && new URLSearchParams(location.search).get('nav') === 'account.list') {{
  document.addEventListener('DOMContentLoaded', () => {{
    const image = new Image();
    image.hidden = true;
    image.src = '{HOLD}';
    document.body.appendChild(image);
  }}, {{once: true}});
}}
"""


def verify(page, base, password, result):
    pending_load = []
    page.add_init_script(PRIMER + SLOW_FRAME)

    def route_local(route):
        request = route.request
        url = urlsplit(request.url)
        if not request.url.startswith(base + '/'):
            route.abort()
        elif endpoint(request.url, '/Bet/DoBet') or (
            request.method not in ('GET', 'HEAD') and not any(
                endpoint(request.url, path) for path in ('/App/TestSpeed', '/Member/DoLogin')
            )
        ):
            result['blocked_business_writes'] += 1
            route.abort()
        elif url.path == '/g/App/Index' and not parse_qs(url.query).get('nav'):
            # Withhold the automatic bootstrap so the first menu uses the fallback URL.
            route.abort()
        elif url.path == HOLD:
            pending_load.append(route)
        else:
            route.continue_()

    page.route('**/*', route_local)
    login(page, base, 'qa_timing_agent', password, wait_for_game=False)
    main = page.frame(name='ifr_main')
    assert main is not None

    def snapshot():
        return page.evaluate("""() => {
          const probe = window.__timingProbe;
          const view = probe.sample();
          return {...view,
            loaded: probe.loadedFrames.includes(view.frame_generation),
            active_menus: [...document.querySelectorAll('#nav a.active')]
              .map(a => a.name).filter(name => name === 'stat' || name === 'account.list'),
            active_games: [...document.querySelectorAll('#lottery_list a.item.active')]
              .map(a => Number(a.getAttribute('gameid'))),
          };
        }""")

    frame = page.frame_locator('#ifr_main')

    def step(name, target, path, expected_view, *, click=True):
        row = {'step': name}
        result['steps'].append(row)
        if click:
            def matches(request):
                return (request.method == 'GET' and request.frame == main
                        and endpoint(request.url, path))

            with page.expect_request_finished(matches, timeout=TIMEOUT_MS) as event:
                page.locator(f'#nav a[name="{target}"]').click()
            request = event.value
            response = request.response()
            row['request'] = {'endpoint': path, 'method': request.method, 'finished': True,
                              'http': response.status, 'status': response.json().get('Status')}
            assert row['request']['http'] == 200 and row['request']['status'] == 1

        in_account = target == 'account.list'
        expect(frame.locator(ACCOUNT_FILTER if in_account else HANDICAP)).to_be_visible(timeout=TIMEOUT_MS)
        expect(frame.locator(HANDICAP if in_account else ACCOUNT_FILTER)).to_be_hidden(timeout=TIMEOUT_MS)
        row['view'] = view = snapshot()
        assert view['active_menus'] == [target] and view['active_games'] == [2001]
        assert view['game'] == 2001 and view['level'] == 3 and view['route'] == f'#!{target}'
        assert view[expected_view] and not view['iframe_load_callback']
        row['passed'] = True
        return view

    try:
        account = step('open-account-before-frame-load', 'account.list', '/Member/GetMemberList', 'account_visible')
        result['preconditions'] = {
            'load_asset_held': bool(pending_load),
            'account_fallback': parse_qs(urlsplit(main.url).query).get('nav') == ['account.list'],
        }
        assert all(result['preconditions'].values()) and not account['loaded']
        stat = step('switch-to-stat-before-frame-load', 'stat', '/Stat/GetBetData', 'selector_visible')
        assert stat['frame_generation'] == account['frame_generation'] and not stat['loaded']
    finally:
        for route in pending_load:
            with suppress(Error):
                route.fulfill(status=204)
    page.wait_for_function("""() => {
      const probe = window.__timingProbe;
      return probe.loadedFrames.includes(probe.sample().frame_generation);
    }""", timeout=TIMEOUT_MS)
    settled = step('stat-after-frame-load', 'stat', None, 'selector_visible', click=False)
    assert settled['loaded'] and settled['frame_generation'] == stat['frame_generation']

    returned = step('return-to-account', 'account.list', '/Member/GetMemberList', 'account_visible')
    assert returned['loaded'] and returned['frame_generation'] == settled['frame_generation']
    assert not result['blocked_business_writes']


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('loopback-only network namespace required')
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='agent-2001-late-navigation-', dir=OUT))
    result = {'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'shell_sha256': hashlib.sha256((ROOT / 'daxin-agent/webroot/_pages/index.html').read_bytes()).hexdigest(),
              'steps': [], 'blocked_business_writes': 0, 'passed': False}
    password = secrets.token_hex(8)
    with tempfile.TemporaryDirectory(prefix='daxin-agent-2001-') as tmp, sim_server(Path(tmp), password) as base:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1560, 'height': 950}, service_workers='block')
            page.set_default_timeout(TIMEOUT_MS)
            try:
                verify(page, base, password, result)
                result['passed'] = True
            except (AssertionError, Error) as exc:
                result['error_type'] = type(exc).__name__
            finally:
                browser.close()
    result_path = out / 'result.json'
    result_path.write_text(json.dumps(result, indent=2) + '\n')
    print(result_path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
