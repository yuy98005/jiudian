#!/usr/bin/env python3
"""RIZ-1293/RIZ-1321: verify PC game ordering in disposable member sim."""

import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_member_common_modules_d8_browser import BASE, local_sim_harness, login, sim


OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-pc-1293'


def nav_order(page):
    links = page.locator('#lottery_list .item[domain]')
    # Include games reachable via the collapsed More menu.
    return [int(value) for value in links.evaluate_all(
        """links => links.filter(link => getComputedStyle(link).display !== 'none'
           && !link.closest('[hidden], .hide')).map(link => link.id)""")]


def open_settings(page):
    page.locator('.fn-game-sort:visible').click()
    form = page.locator('#game_sort:visible')
    expect(form.locator('.games-cb').first).to_be_visible()
    return form


def read_settings(form):
    return form.locator('.games-cb').evaluate_all(
        "items => items.map(el => [Number(el.getAttribute('Gameid')), el.checked])")


def submit_and_reload(page, replies, endpoint, action):
    replies.pop(endpoint, None)
    def matches(response):
        return (urlsplit(response.url).path.rstrip('/').endswith(endpoint)
                and response.request.method == 'POST')

    with page.expect_navigation(wait_until='domcontentloaded'):
        with page.expect_response(matches) as pending:
            action()
        response = pending.value
        assert response.ok
        payload = replies[endpoint]
        assert payload['Status'] == 1, f'{endpoint} rejected: {payload.get("Data")}'
    expect(page.locator('#lottery_list .item[domain]').first).to_be_attached()
    return parse_qs(response.request.post_data or '')


def matches_preferences(page, rows):
    settings = read_settings(open_settings(page))
    return settings == rows and nav_order(page) == [gid for gid, shown in rows if shown]


def reload_shell(page):
    page.reload(wait_until='domcontentloaded')
    expect(page.locator('#lottery_list .item[domain]').first).to_be_attached()


def check(page, other, replies, result, out, new_page=None):
    login(page)
    baseline_nav = nav_order(page)
    form = open_settings(page)
    baseline = read_settings(form)
    assert len(baseline) >= 2 and baseline[:2] == [[2001, True], [2002, True]]
    assert [2301, True] in baseline and 2301 in baseline_nav

    def edit(form):
        form.locator('.game-item-div').nth(1).locator('.fn-moveup').click()
        form.locator('.games-cb[Gameid="2301"]').uncheck()
        rows = read_settings(form)
        assert rows[0] == [2002, True] and [2301, False] in rows
        return rows

    desired = edit(form)
    form.locator('.fn-close').click()
    expect(form).to_have_count(0)
    form = open_settings(page)
    result['cancel_preserves_defaults'] = (read_settings(form) == baseline
                                           and nav_order(page) == baseline_nav)
    assert edit(form) == desired
    fields = submit_and_reload(page, replies, '/Games/SetMemberGameSort',
                               lambda: form.locator('input[type=submit]').click())
    submitted = sorted(json.loads(fields['GameSort'][0]), key=lambda item: int(item['Sort']))
    assert [[int(item['GameId']), bool(int(item['IsDisplay']))]
            for item in submitted] == desired

    result['expected'] = desired
    result['expected_nav'] = [game for game, shown in desired if shown]
    result['after_save_nav'] = nav_order(page)
    form = open_settings(page)
    result['after_save_settings'] = read_settings(form)
    page.screenshot(path=str(out / 'pc-sort-after-save.png'))
    result['save_readback'] = (result['after_save_settings'] == desired
                               and result['after_save_nav'] == result['expected_nav'])

    login(other, 'pcsortqa2')
    result['other_member_defaults_after_first_save'] = matches_preferences(other, baseline)
    other_form = other.locator('#game_sort:visible')
    other_form.locator('.game-item-div').last.locator('.fn-moveup').click()
    other_desired = read_settings(other_form)
    assert other_desired[-2:] == [baseline[-1], baseline[-2]]
    submit_and_reload(other, replies, '/Games/SetMemberGameSort',
                      lambda: other_form.locator('input[type=submit]').click())
    result['other_member_save_readback'] = matches_preferences(other, other_desired)
    result['other_member_overflow_order'] = other.locator('.link-more .item[domain]').evaluate_all(
        'items => items.map(item => Number(item.id))') == [other_desired[-1][0]]
    reload_shell(page)
    result['first_member_persists_after_other_save'] = matches_preferences(page, desired)
    form = page.locator('#game_sort:visible')
    form.locator('.fn-reset').click()
    warning = page.locator('.layui-layer-dialog:visible').filter(has_text='确定要重置')
    expect(warning).to_be_visible()
    submit_and_reload(page, replies, '/Games/UnMemberGameSort',
                      lambda: warning.locator('.layui-layer-btn0').click())
    result['reset_matches_defaults'] = matches_preferences(page, baseline)
    reload_shell(other)
    result['other_member_persists_after_first_reset'] = matches_preferences(other, other_desired)
    if new_page:
        cold_a, cold_b = new_page(), new_page()
        login(cold_a)
        result['cold_login_defaults_after_reset'] = matches_preferences(cold_a, baseline)
        login(cold_b, 'pcsortqa2')
        result['cold_login_keeps_other_preference'] = matches_preferences(cold_b, other_desired)
    result['passed'] = all(result[key] for key in (
        'cancel_preserves_defaults', 'save_readback', 'other_member_defaults_after_first_save',
        'other_member_save_readback', 'other_member_overflow_order',
        'first_member_persists_after_other_save', 'reset_matches_defaults',
        'other_member_persists_after_first_reset',
    )) and (not new_page or (result['cold_login_defaults_after_reset']
                             and result['cold_login_keeps_other_preference']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUT)
    out = parser.parse_args().output_dir
    if local_sim_harness.PREEXISTING_URLS.get('member') or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Run against a disposable local member instance')
    if Path(sim.STATE_FILE).parent != Path(local_sim_harness.ISOLATION_DIR):
        raise RuntimeError('Expected a disposable member state file')
    rows = sim._agent_account_rows()
    demo = sim._agent_account_by_login('huiyuan1111')
    assert demo and not sim._agent_account_by_login('pcsortqa2')
    rows.append(dict(demo, MemberId=max(row['MemberId'] for row in rows) + 1,
                     Account='pcsortqa2', CustomAccount='pcsortqa2', PasswordHash=''))
    sim._agent_account_save(rows)
    out.mkdir(parents=True, exist_ok=True)
    result = {'source': 'disposable local member sim', 'passed': False,
              'blocked_off_origin': [], 'blocked_unrelated_writes': [], 'local_speed_probes': 0}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        replies = {}

        def capture_sort_reply(route):
            endpoint = '/' + urlsplit(route.request.url).path.split('/Games/', 1)[1].rstrip('/')
            # Capture the real response before the browser reload discards its body.
            response = route.fetch(max_redirects=0)
            replies['/Games' + endpoint] = response.json()
            route.fulfill(response=response)

        def local_only(route):
            request = route.request
            url = urlsplit(request.url)
            if not request.url.startswith(BASE + '/'):
                result['blocked_off_origin'].append({
                    'host': url.hostname, 'resource_type': request.resource_type,
                    'navigation': request.is_navigation_request(),
                })
                route.abort()
            elif url.path.rstrip('/').endswith(('/Bet/DoBet', '/Member/ChangePassword')):
                result['blocked_unrelated_writes'].append(request.method)
                route.abort()
            else:
                if url.path == '/NetTest2/Test':
                    result['local_speed_probes'] += 1
                route.continue_()

        def new_page():
            page = browser.new_page(viewport={'width': 1450, 'height': 930})
            page.set_default_timeout(8000)
            page.route('**/*', local_only)
            page.route(lambda url: url.startswith(BASE + '/') and urlsplit(url).path.rstrip('/')
                       .endswith(('/Games/SetMemberGameSort', '/Games/UnMemberGameSort')),
                       capture_sort_reply)
            return page

        try:
            check(new_page(), new_page(), replies, result, out, new_page)
        except Exception as exc:
            result['error'] = str(exc).split('\n', 1)[0] or type(exc).__name__
        result['functional_pass'] = result['passed']
        result['passed'] = (result['functional_pass'] and result['local_speed_probes'] > 0
                            and not result['blocked_off_origin']
                            and not result['blocked_unrelated_writes'])
    (out / 'pc-sort-readback.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
