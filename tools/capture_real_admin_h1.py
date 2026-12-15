#!/usr/bin/env python3
"""H1 read-only browser harness. Archive only projected, non-identifying evidence."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

import h1_admin_visual_lib as h1lib
import real_evidence_capture as rec

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {key: route for key, route, _ in h1lib.BATCH1_ROUTES}
SESSION_PREFIX = re.compile(r'^(/\(S\([A-Za-z0-9_-]+\)\))(?=/)', re.I)
AUTH_PATHS = {
    '/member/login': 'login',
    '/member/getloginnonce': 'login_nonce',
    '/member/dologin': 'login_submit',
    '/member/getagreement': 'agreement',
    '/member/acceptagreement': 'agreement_accept',
    '/member/logout': 'logout',
    '/app/index': 'shell',
}
MUTATION = re.compile(
    r'^(?:accept|agree|update|create|delete|save|add|set|dobet|fastopen|close|dosave|'
    r'edit|remove|enable|disable|submit|confirm|cancel|reset)', re.I
)


def origin(url):
    parsed = urlsplit(url)
    return parsed.scheme, parsed.hostname, parsed.port or {'https': 443, 'http': 80}.get(parsed.scheme)


def split_path(url):
    path = unquote(urlsplit(url).path).replace('\\', '/')
    prefix = SESSION_PREFIX.match(path)
    if prefix:
        path = path[prefix.end():]
    return prefix[0] if prefix else '', path.rstrip('/').lower()


def session_state(url):
    return AUTH_PATHS.get(split_path(url)[1], 'other')


def record_response(response, evidence):
    # Never serialize URLs, headers, body bytes, browser errors, DOM text or pixels.
    evidence['responses'].append({
        'endpoint': session_state(response.url),
        'method': response.request.method if response.request.method in ('GET', 'HEAD', 'POST') else 'OTHER',
        'status': response.status,
    })


def run_session(browser, login_url, account, password, capture, timeout_ms=12000):
    """Run a single login and an approved read-only capture callback on a fresh context."""
    result = {'passed': False, 'state': 'login', 'logout': 'not_needed',
              'blocked_requests': 0, 'responses': [], 'rows': []}
    trusted_origin = origin(login_url)
    start = urlsplit(login_url)
    base = f'{start.scheme}://{start.netloc}'
    prefix = split_path(login_url)[0]
    submitted = False
    agreement_seen = False
    reached_shell = False
    login_lost = False

    with browser.new_context(user_agent=rec.UA_PC, viewport=h1lib.VIEWPORT,
                             service_workers='block', accept_downloads=False) as context:
        page = context.new_page()
        page.set_default_timeout(timeout_ms)

        def observe_navigation(frame):
            nonlocal prefix, agreement_seen, reached_shell, login_lost
            if origin(frame.url) == trusted_origin:
                candidate, path = split_path(frame.url)
                state = AUTH_PATHS.get(path)
                agreement_seen |= state == 'agreement'
                if frame != page.main_frame:
                    return
                if candidate and state in ('login', 'shell', 'agreement'):
                    prefix = candidate
                login_lost |= reached_shell and state == 'login'
                reached_shell |= state == 'shell'

        def guard(route):
            nonlocal submitted, prefix
            request = route.request
            candidate, path = split_path(request.url)
            state = AUTH_PATHS.get(path)
            allowed = False
            if origin(request.url) == trusted_origin:
                if state == 'login_submit':
                    allowed = not submitted and not agreement_seen and not reached_shell and request.method == 'POST'
                    if allowed:
                        submitted = True
                        prefix = candidate or prefix
                elif state == 'login_nonce':
                    allowed = not submitted and not agreement_seen and not reached_shell and request.method in ('GET', 'POST')
                elif state not in ('agreement_accept', 'logout') and not MUTATION.match(path.rsplit('/', 1)[-1]):
                    allowed = request.method in ('GET', 'HEAD') and not agreement_seen and not login_lost
            if not allowed:
                result['blocked_requests'] += 1
                route.abort()
            else:
                route.continue_()

        page.on('framenavigated', observe_navigation)
        context.on('response', lambda response: record_response(response, result))
        context.route('**/*', guard)
        try:
            page.goto(login_url, wait_until='domcontentloaded')
            if origin(page.url) != trusted_origin or session_state(page.url) != 'login':
                result['state'] = 'unexpected_login_page'
                return result
            page.locator('input[name="account"]').fill(account)
            page.locator('input[name="password"]').fill(password)
            page.locator('#btn_submit').click()
            page.wait_for_url(
                lambda url: origin(url) == trusted_origin and session_state(url) in ('agreement', 'shell'),
                wait_until='domcontentloaded',
            )
            if not agreement_seen:
                result['state'] = 'capture'
                length = capture(page)
                if type(length) is not int:
                    raise ValueError('capture must return a numeric DOM observation')
                result['rows'] = [{'main_text_len': length, 'passed': length > 30}]
                result['state'] = 'complete' if length > 30 else 'capture_incomplete'
        except Exception:
            result['state'] = 'capture_failed' if reached_shell else 'login_failed'
        finally:
            if agreement_seen:
                result['state'] = 'agreement_required'
            elif login_lost:
                result['state'] = 'session_lost'
            # Login may have succeeded server-side even if navigation or capture failed.
            if submitted or reached_shell or agreement_seen:
                try:
                    response = context.request.post(base + prefix + '/Member/Logout',
                                                    timeout=timeout_ms, max_redirects=0)
                    result['logout'] = 'http_ok' if response.ok else 'http_failed'
                except Exception:
                    result['logout'] = 'request_failed'
            result['passed'] = result['state'] == 'complete' and result['logout'] == 'http_ok'
    return result


def capture_route(page, key):
    h1lib.nav_hash(page, ROUTES[key])
    if session_state(page.url) != 'shell':
        return -1
    return page.locator('#main').evaluate('(main) => main.innerText.length')


def write_result(out, result):
    text = json.dumps(result, ensure_ascii=False, indent=2)
    (out / 'result.json').write_text(text + '\n', encoding='utf-8')
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path, help='New directory; existing evidence is never replaced')
    parser.add_argument('--route', required=True, choices=ROUTES, help='One explicitly approved H1 shell route')
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)

    try:
        sec = rec.load_secrets()
        login_url = sec['DAXIN_ADMIN_LOGIN_URL']
        password = sec['DAXIN_ADMIN_PASSWORD']
        entry = urlsplit(login_url)
        if entry.scheme != 'https' or not entry.hostname or entry.username or entry.password or session_state(login_url) != 'login':
            raise ValueError('invalid login configuration')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                result = run_session(browser, login_url, 'cat66666', password,
                                     lambda page: capture_route(page, args.route))
            finally:
                browser.close()
    except Exception:
        result = {'passed': False, 'state': 'setup_failed'}
    result['route'] = args.route
    print(write_result(args.out, result))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
