#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1498 H5 隔离核对：代理端限额/退水配置在会员 H5 个人资讯回读。

使用 disposable sim（临时端口 + 临时 state）；不访问共享服务与真实站。
第二轮写盘顺序改为 C/A/B（返修项①），核对 H5 首个退水格仍取 A 盘而非列表首项。
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

import local_sim_harness
from verify_h5_e2e4 import BASE, login

sys.path.insert(0, str(local_sim_harness.ROOT / 'shared'))
import sim  # noqa: E402

out = Path(sys.argv[1]).resolve()
limits = (7, 123, 234)
rates = (0.5, 1.25, 1.5, 0.5, 1.25, 1.5, 0.5, 1.25, 1.5)
reversed_waters = [{'HandicapId': 3, 'WaterRate': 1.75},
                   {'HandicapId': 1, 'WaterRate': 0.55},
                   {'HandicapId': 2, 'WaterRate': 1.15}]

row = sim._member_account_row('huiyuan1111')
assert row, 'missing seeded member'
mid, parent = int(row['MemberId']), int(row.get('ParentId') or 0)


def write_config(waters):
    payload = {'MemberId': mid, 'GameId': 2001, 'LimitWaterSetting': [{
        'MarketTypeId': 21002, 'OneBetMin': limits[0], 'OneBetMax': limits[1], 'OneItemMax': limits[2],
        'WaterSetting': waters}]}
    query = {'_local_memberid': parent, 'GameId': 2001, 'MemberId': mid}
    write = sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)
    assert write['Status'] == 1, write
    return write


def read_h5(browser, shot):
    with browser.new_context(viewport={'width': 320, 'height': 620}, is_mobile=True, has_touch=True) as context:
        context.route('**/*', lambda route: route.continue_()
                      if route.request.url.startswith(BASE + '/')
                      and '/Bet/DoBet' not in route.request.url else route.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        login(page)
        frame = page.frame_locator('#ifr_main')
        menu = frame.locator('.ico_menu:visible')
        with page.expect_response(lambda r: r.url.endswith('/App/GetPersonalInfo')) as pending:
            menu.tap()
            page.get_by_text('个人资讯', exact=True).tap()
        api = pending.value.json()
        assert api['Status'] == 1
        data = api['Data']
        limit_row = next(x for x in data['LimitWaters'] if int(x['MarketTypeId']) == 21002)
        expect(frame.locator('body')).to_contain_text(str(limits[1]))
        text = frame.locator('body').inner_text()
        page.screenshot(path=str(out.with_name(shot)), animations='disabled')
        return {
            'handicap_ids': data['HandicapIds'], 'handicap_names': data['HandicapNames'],
            'api_limits': [limit_row[k] for k in ('OneBetMin', 'OneBetMax', 'OneItemMax')],
            'api_water': [[w['HandicapId'], w['ReturnWaterRate']] for w in limit_row['WaterSettingList']],
            'page_text_excerpt': text[:2000],
            'page_shows_limits': all(str(v) in text for v in limits),
            # H5 限制表每玩法只显示一格退水（本轮实测只渲染首个盘口值）；多盘口列未验。
            'page_shows_first_water': str(limit_row['WaterSettingList'][0]['ReturnWaterRate']) in text,
            'page_shows_all_waters': all(str(w['ReturnWaterRate']) in text
                                         for w in limit_row['WaterSettingList']),
        }


result = {'member_id': mid, 'agent_write': write_config([{'HandicapId': i, 'WaterRate': rate}
                                                         for i, rate in enumerate(rates, 1)]),
          'limits': list(limits)}
with sync_playwright() as playwright, playwright.chromium.launch() as browser:
    normal = read_h5(browser, 'h5-2001-info-1498.png')
    assert normal['api_limits'] == list(limits), normal
    assert normal['api_water'] == [[i, r] for i, r in enumerate(rates, 1)], normal
    result.update(normal)

    result['reversed_write'] = write_config(reversed_waters)
    reversed_order = read_h5(browser, 'h5-2001-info-1498-reversed.png')
    assert reversed_order['handicap_ids'] == [1, 2, 3] and reversed_order['handicap_names'] == 'A,B,C', reversed_order
    assert reversed_order['api_water'] == [[1, 0.55], [2, 1.15], [3, 1.75]], reversed_order
    assert reversed_order['page_shows_first_water'], reversed_order
    result['reversed_order'] = reversed_order
out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({k: result[k] for k in ('member_id', 'handicap_ids', 'api_limits', 'api_water',
                                         'page_shows_limits', 'page_shows_first_water',
                                         'page_shows_all_waters', 'reversed_order')},
                 ensure_ascii=False))
