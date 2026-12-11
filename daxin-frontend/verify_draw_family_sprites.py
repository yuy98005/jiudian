#!/usr/bin/env python3
"""RIZ-1338: verify visible numbers, decoded sprites and offsets in group1."""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry
from verify_admin_2001_stat_result_oddslog import select_date
from verify_visual_resources_2001 import PC, Resources, path


FAMILIES = (
    (2102, 2, 5, ('ssc',)),
    (2202, 3, 8, ('klsf',)),
    (2300, 4, 3, ('k3', 'sb')),
)
SIBLING_GAMES = (
    (2103, 2, 5, ('ssc',)),
    (2203, 3, 8, ('klsf',)),
    (2301, 4, 3, ('k3', 'sb')),
)
RANGES = {'ssc': range(10), 'klsf': range(1, 21), 'k3': range(1, 7), 'sb': range(1, 7)}


def expected_position(sprite, number):
    if sprite == 'ssc':
        return f'{-27 * (number // 5)}px {-27 * (number % 5)}px'
    return f'0px {-27 * (number - 1)}px'


def check_sprite(row, sprite, numbers):
    samples = row.locator(f'.ball-{sprite}').evaluate_all(r'''async elements => {
        const images = new Map();
        const samples = elements.map(el => {
            const style = getComputedStyle(el);
            const box = el.getBoundingClientRect();
            const digit = [...el.classList].find(c => /^ball-\d+$/.test(c));
            const url = /^url\("([^"]+)"\)$/.exec(style.backgroundImage)?.[1];
            const asset = url && new URL(url, location.href);
            const local = asset?.origin === location.origin ? asset.pathname : null;
            if (local && !images.has(local)) {
                const img = new Image();
                img.src = asset.href;
                images.set(local, Promise.race([
                    img.decode().then(() => true, () => false),
                    new Promise(resolve => setTimeout(() => resolve(false), 2000)),
                ]));
            }
            return {number: digit ? Number(digit.slice(5)) : null, asset: local,
                position: style.backgroundPosition, size: style.backgroundSize,
                visible: Boolean(box.width && box.height && box.top < innerHeight &&
                    box.bottom > 0 && box.left < parent.innerWidth && box.right > 0 &&
                    style.visibility === 'visible')};
        });
        await Promise.all(samples.map(async sample => {
            sample.decoded = Boolean(await images.get(sample.asset));
        }));
        return samples;
    }''')
    if not any(sample['visible'] for sample in samples):
        return {'status': 'no_visible_balls', 'samples': samples}
    expected_asset = f'/g/Images/Default/ball-{sprite}.png'
    matches = (len(samples) == len(numbers) and all(
        number in RANGES[sprite] and sample['number'] == number
        and sample['asset'] == expected_asset and sample['decoded'] and sample['visible']
        and sample['size'] == 'auto' and sample['position'] == expected_position(sprite, number)
        for sample, number in zip(samples, numbers)))
    return {'status': 'passed' if matches else 'failed', 'samples': samples}


def capture_family(page, resources, out, gid, game_type, count, sprites):
    entry = capture_entry(page, resources, out, gid, game_type)
    runtime = entry.get('runtime', {})
    if entry.get('error') or runtime.get('game') != gid or runtime.get('type') != game_type:
        return {'game': gid, 'passed': False, 'entry': entry}
    page.locator('#nav a[name="stat"]').click()
    game_frame(page).wait_for_function("decodeURIComponent(location.hash).startsWith('#!stat')")
    def is_results(response):
        return path(response.url) == '/DrawResult/GetResultList' and response.request.method == 'GET'

    with page.expect_response(is_results):
        page.locator('#nav a[name="result"]').click()
    frame = game_frame(page)
    field = frame.locator('#result input[name=Date]')
    frame.wait_for_function(
        r"() => /^\d{4}-\d{2}-\d{2}$/.test(document.querySelector('#result [name=Date]')?.value || '')")
    # The current day can have no settled periods shortly after midnight.
    history = (date.fromisoformat(field.input_value()) - timedelta(days=1)).isoformat()
    select_date(frame, '#result input[name=Date]', history)
    with page.expect_response(is_results) as result:
        frame.locator('#result input[type=submit]').click()
    response = result.value
    payload = response.json()
    details = payload['Data']['Details']
    if not details:
        return {'game': gid, 'passed': False, 'status': 'no_data'}
    numbers = [details[0][f'Ball{i}'] for i in range(1, count + 1)]
    row = frame.locator('#result .bd tbody tr').first
    row.locator('td').first.get_by_text(str(details[0]['PeriodNo']), exact=True).wait_for()
    for sprite in sprites:
        frame.wait_for_function("""sprite => {
            const el = document.querySelector('#result .ball-' + sprite);
            return el && getComputedStyle(el).backgroundImage !== 'none';
        }""", arg=sprite)
    positive = {sprite: check_sprite(row, sprite, numbers) for sprite in sprites}
    asset_http = {
        sprite: sorted({event['status'] for event in resources.rows
                        if event['path'] == f'/g/Images/Default/ball-{sprite}.png'
                        and 'status' in event})
        for sprite in sprites
    }
    row.screenshot(path=str(out / f'row-{gid}.png'))
    # Break only the CSS offset: the same HTTP image still decodes.
    ball = row.locator(f'.ball-{sprites[0]}').first
    ball.evaluate("el => el.style.backgroundPosition = '1px 1px'")
    wrong = check_sprite(row, sprites[0], numbers)
    frame.locator('#result input[name=PeriodNo]').fill('999999999999')
    frame.locator('#result input[type=submit]').click()
    row.get_by_text('暂无数据!', exact=True).wait_for()
    empty = check_sprite(row, sprites[0], [])
    passed = (response.status == 200 and payload['Status'] == 1
              and all(200 in statuses for statuses in asset_http.values())
              and all(item['status'] == 'passed' for item in positive.values())
              and wrong['status'] == 'failed' and all(s['decoded'] for s in wrong['samples'])
              and empty['status'] == 'no_visible_balls')
    return {'game': gid, 'date': history, 'passed': passed, 'numbers': numbers, 'http': response.status,
            'asset_http': asset_http, 'positive': positive, 'wrong_offset': wrong, 'empty': empty}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    parser.add_argument('--siblings', action='store_true',
                        help='Check 2103, 2203 and 2301 instead of the representative games')
    args = parser.parse_args()
    games = SIBLING_GAMES if args.siblings else FAMILIES
    args.out.mkdir()
    with slot_lease(1), sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport=PC, service_workers='block')
        page.set_default_timeout(10000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        auth = login(page, ORIGIN, allow_fallback=False)['authentication_status']
        rows = []
        if auth == 'dologin-reached-shell':
            for family in games:
                try:
                    rows.append(capture_family(page, resources, args.out, *family))
                except Exception as exc:
                    rows.append({'game': family[0], 'passed': False, 'error': type(exc).__name__})
        browser.close()
    passed = (len(rows) == len(games) and all(row['passed'] for row in rows)
              and not resources.blocked and not resources.page_errors)
    report = {'passed': passed, 'authentication': auth, 'families': rows,
              'blocked_writes': len(resources.blocked), 'page_errors': dict(resources.page_errors)}
    (args.out / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': passed, 'out': str(args.out)}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
