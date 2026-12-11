#!/usr/bin/env python3
"""Verify RIZ-1327 admin game entry clicks on group1, without business writes."""
import json
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

from verify_admin_2001_interactions import game_frame, login
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path, settle


ORIGIN = 'http://127.0.0.1:18182'
# Return to the default game last, so its entry is tested after a real switch.
GAME_TYPES = {2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4, 2001: 1}
BAD_RESOURCES = {'local_missing', 'local_http_error', 'local_mime_mismatch', 'local_request_failed'}


def url_game(url):
    return parse_qs(urlsplit(url).query).get('GameId', [None])[0]


def capture_entry(page, resources, out, gid, game_type):
    resources.phase = f'game-{gid}'
    row = {'game': gid, 'expected_type': game_type}
    item = page.locator(f'#lottery_list a.item[gameid="{gid}"]')
    stage = 'entry'
    try:
        row['entry'] = 'more' if item.locator('xpath=ancestor::div[contains(@class,"link-more")]').count() else 'main'
        if row['entry'] == 'more':
            page.locator('#lottery_list .link-more').hover()
        row['label'] = item.locator('.gamename').inner_text().strip()
        row['menu_game'] = url_game(item.get_attribute('domain'))
        stage = 'click'
        with page.expect_response(lambda r: path(r.url) == '/Company/RedirectToGame'
                                  and url_game(r.url) == str(gid)) as redirect:
            item.click()
        row['redirect_status'] = redirect.value.status
        stage = 'iframe'
        page.wait_for_function(
            """gid => {
                const f = document.getElementById('ifr_main');
                return f?.contentWindow?.document.readyState === 'complete' &&
                    new URL(f.contentWindow.location.href).searchParams.get('GameId') === String(gid);
            }""", arg=gid)
        frame = game_frame(page)
        row['iframe'] = {'path': path(frame.url), 'url_game': url_game(frame.url)}
        row['runtime'] = frame.evaluate(
            '() => ({game: Global?.GameId ?? null, type: Global?.GameType ?? null, level: Global?.Level ?? null})')
        row['selected'] = item.evaluate("el => el.classList.contains('active')")
        row['pending_resources'] = settle(page, resources)
        stage = 'screenshot'
        # Capture only the game entry strip, avoiding account, balance and ticket details.
        filename = f'entry-{gid}.png'
        page.locator('#lottery_list').screenshot(
            path=str(out / filename), animations='disabled',
            mask=[page.locator('#lottery_list .holdmoney')], mask_color='#b3b3b3')
        row['screenshot'] = filename
    except Exception as exc:
        row['error'] = {'stage': stage, 'type': type(exc).__name__}
    return row


def main():
    stamp = datetime.now(timezone.utc)
    out = ROOT / 'capture-evidence/local-verification/admin-game-entries' / stamp.strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    report = {'source': 'group1-local-sim', 'created_at': stamp.isoformat(), 'viewport': PC,
              'checkout': git('rev-parse', 'HEAD'), 'runtime_build_verified': False, 'entries': []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        report['browser'] = browser.version
        page = browser.new_context(viewport=PC, service_workers='block').new_page()
        page.set_default_timeout(8000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        try:
            report['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
            if report['authentication'] == 'dologin-reached-shell':
                for gid, game_type in GAME_TYPES.items():
                    report['entries'].append(capture_entry(page, resources, out, gid, game_type))
        except Exception as exc:
            report['error'] = {'phase': resources.phase, 'type': type(exc).__name__}
        finally:
            browser.close()
        resources.classify_reloads()
        for entry in report['entries']:
            gid = entry['game']
            runtime = entry.get('runtime', {})
            phase = f'game-{gid}'
            entry['resource_issues'] = [r for r in resources.rows if r['phase'] == phase
                                        and r['class'] not in {'local_ok', 'local_reload_recovered'}
                                        and not r['class'].startswith('external_')]
            entry['navigation_ok'] = (entry.get('menu_game') == str(gid)
                                      and 200 <= entry.get('redirect_status', 0) < 400
                                      and entry.get('iframe') == {'path': '/g/App/Index', 'url_game': str(gid)}
                                      and entry.get('selected', False))
            entry['passed'] = ('error' not in entry and entry['navigation_ok']
                               and str(runtime.get('game')) == str(gid)
                               and str(runtime.get('type')) == str(entry['expected_type'])
                               and not entry['pending_resources'] and not resources.page_errors[phase]
                               and not any(r['class'] in BAD_RESOURCES for r in entry['resource_issues']))
        report.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['passed'] = (len(report['entries']) == len(GAME_TYPES) and not report['blocked_writes']
                        and not report['page_errors'] and all(x['passed'] for x in report['entries']))
    (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(out), 'entries': {x['game']: x['passed'] for x in report['entries']}}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
