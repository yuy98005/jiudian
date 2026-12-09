#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""type3 快乐彩正码/单码浏览器渲染验收；只访问本地 18083/18084。"""
import json
import time
import urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/type3-betdata-browser'
SHOTS = OUTDIR / 'shots'
OUTDIR.mkdir(parents=True, exist_ok=True)
SHOTS.mkdir(parents=True, exist_ok=True)

GAMES = (2202, 2203)
BALL_LINKS = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth']
LINKS = ['zhengm'] + BALL_LINKS
LINK_MTS = {
    'zhengm': [4201, 4002, 4003, 4006],
    'first': [4011, 4012, 4013, 4016, 4017, 4018, 4019, 4014],
    'second': [4021, 4022, 4023, 4026, 4027, 4028, 4029, 4024],
    'third': [4031, 4032, 4033, 4036, 4037, 4038, 4039, 4034],
    'fourth': [4041, 4042, 4043, 4046, 4047, 4048, 4049, 4044],
    'fifth': [4051, 4052, 4053, 4056, 4057, 4058, 4059],
    'sixth': [4061, 4062, 4063, 4066, 4067, 4068, 4069],
    'seventh': [4071, 4072, 4073, 4076, 4077, 4078, 4079],
    'eighth': [4081, 4082, 4083, 4086, 4087, 4088, 4089],
}
EXPECTED_ROWS = {'zhengm': 26, 'first': 37, 'second': 37, 'third': 37, 'fourth': 37, 'fifth': 35, 'sixth': 35, 'seventh': 35, 'eighth': 35}
AGENT_TAB_INDEX = {'zhengm': 0, 'first': 2, 'second': 3, 'third': 4, 'fourth': 5, 'fifth': 6, 'sixth': 7, 'seventh': 8, 'eighth': 9}


def blueprint_expected_ids(gid, link):
    bp = json.loads((ROOT / ('shared/game-blueprints/game%d_GetBetData.json' % gid)).read_text(encoding='utf-8'))
    rows = bp['Data']['OddsDatas']
    out = []
    for mt in LINK_MTS[link]:
        part = [r for r in rows if int(r['MarketTypeId']) == mt]
        out.extend(str(r['BetNo']) for r in sorted(part, key=lambda x: int(x['BetNo'])))
    return out


def response_payload(response, records):
    url = response.url
    if '/Bet/GetBetData' not in url and '/Monitor/GetPageInit' not in url and '/Monitor/GetPageRefresh' not in url:
        return
    try:
        obj = response.json()
        if '/Bet/GetBetData' in url:
            rows = (obj.get('Data') or {}).get('OddsDatas') or []
        else:
            rows = (((obj.get('Data') or {}).get('MainData') or {}).get('OddsData')) or []
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        link = (q.get('Link') or q.get('link') or ['zhengm'])[0] or 'zhengm'
        records[link] = {
            'url_path': urllib.parse.urlsplit(url).path,
            'rows': len(rows),
            'markettypes': sorted({int(r['MarketTypeId']) for r in rows}),
            'betnos': [int(r['BetNo']) for r in rows],
        }
    except Exception as e:
        records.setdefault('_errors', []).append(repr(e)[:160])


def click_link(page, end, link):
    if end == 'member':
        page.locator('#nav a[name="%s"]' % link).click(timeout=2500)
    else:
        page.locator('.subnav a.item').nth(AGENT_TAB_INDEX[link]).click(timeout=2500)


def dom_ids(page, end):
    if end == 'member':
        return page.locator('#bet .item[id]').evaluate_all('els=>els.map(e=>e.id)')
    return page.locator('tr[name=betno]').evaluate_all('els=>els.map(e=>e.id)')


def make_pair_images():
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return []
    made = []
    for end in ('member', 'agent'):
        imgs = []
        for gid in GAMES:
            fp = SHOTS / ('%s-%s-zhengm.png' % (end, gid))
            if not fp.exists():
                continue
            im = Image.open(fp).convert('RGB')
            width = 760
            height = int(im.height * width / im.width)
            im = im.resize((width, height))
            imgs.append((gid, im))
        if len(imgs) != 2:
            continue
        label_h = 34
        h = max(im.height for _, im in imgs) + label_h
        canvas = Image.new('RGB', (imgs[0][1].width + imgs[1][1].width + 18, h + 12), 'white')
        draw = ImageDraw.Draw(canvas)
        x = 0
        for gid, im in imgs:
            draw.text((x + 8, 8), '%s %s zhengm' % (end, gid), fill='black')
            canvas.paste(im, (x, label_h))
            x += im.width + 18
        out = OUTDIR / ('%s-zhengm-2202-2203-pair.png' % end)
        canvas.save(out)
        made.append(out.name)
    return made


def verify_end(end, base):
    cases = []
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        for gid in GAMES:
            page = browser.new_context(viewport={'width': 1650, 'height': 950}).new_page()
            page.on('pageerror', lambda e: errors.append('%s/%s: %s' % (end, gid, e)))
            network = {}
            page.on('response', lambda r: response_payload(r, network))
            start_hash = '#!zhengm' if end == 'member' else '#!monitor'
            page.goto(base + '/g/App/Index?GameId=%s%s' % (gid, start_hash), wait_until='domcontentloaded', timeout=12000)
            page.wait_for_timeout(2800)
            for link in LINKS:
                if link != 'zhengm':
                    click_link(page, end, link)
                    page.wait_for_timeout(1350)
                ids = dom_ids(page, end)
                expected_ids = blueprint_expected_ids(gid, link)
                net = network.get(link) or {}
                expected_mts = sorted(LINK_MTS[link])
                shot_name = None
                if link in ('zhengm', 'first', 'eighth'):
                    shot_name = '%s-%s-%s.png' % (end, gid, link)
                    page.screenshot(path=str(SHOTS / shot_name), full_page=True)
                row = {
                    'end': end,
                    'game': gid,
                    'link': link,
                    'expected_rows': EXPECTED_ROWS[link],
                    'dom_count': len(ids),
                    'dom_ids_head': ids[:8],
                    'dom_ids_tail': ids[-8:],
                    'dom_order_ok': ids == expected_ids,
                    'network_rows': net.get('rows'),
                    'network_markettypes': net.get('markettypes'),
                    'network_markettype_ok': net.get('markettypes') == expected_mts,
                    'network_rows_ok': net.get('rows') == EXPECTED_ROWS[link],
                    'hash': page.evaluate('location.hash'),
                    'screenshot': ('shots/' + shot_name) if shot_name else None,
                }
                row['passed'] = bool(row['dom_count'] == row['expected_rows'] and row['dom_order_ok'] and row['network_rows_ok'] and row['network_markettype_ok'])
                cases.append(row)
            page.close()
        browser.close()
    return cases, errors


def main():
    all_cases = []
    all_errors = []
    for end, base in (('member', local_sim_harness.base_url('member')), ('agent', local_sim_harness.base_url('agent'))):
        cases, errors = verify_end(end, base)
        all_cases.extend(cases)
        all_errors.extend(errors)
    pair_images = make_pair_images()
    result = {
        'passed': all(x['passed'] for x in all_cases) and not all_errors,
        'cases': all_cases,
        'errors': all_errors,
        'pair_images': pair_images,
        'assertions': {
            'case_count': len(all_cases),
            'zhengm_cases': sum(1 for x in all_cases if x['link'] == 'zhengm'),
            'ball_cases': sum(1 for x in all_cases if x['link'] != 'zhengm'),
        },
    }
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    summary = {}
    for x in all_cases:
        key = '%s-%s' % (x['end'], x['game'])
        summary.setdefault(key, {})[x['link']] = {'rows': x['dom_count'], 'passed': x['passed']}
    print(json.dumps({'passed': result['passed'], 'summary': summary, 'errors': all_errors[:5], 'pair_images': pair_images}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
