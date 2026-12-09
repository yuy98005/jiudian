#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地非空 followbet 视觉证据：创建配置后截图非空列表与编辑表单。

注意：真实站列表为空，无真实非空基线。本证据仅证明本地模板渲染与数据回填，
不构成真实/本地视觉配对。
"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'local-visual' / 'agent-followbet-nonempty-20261209'
OUT.mkdir(parents=True, exist_ok=True)
BASE = 'http://127.0.0.1:18083'
STATE = ROOT / 'shared' / 'state.json'
BETS = ROOT / 'shared' / 'bets.json'


def enc(text):
    key = serialization.load_pem_private_key(open(ROOT / 'shared' / 'local_rsa_private.pem', 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def post(path, data):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(BASE + path, data=body, method='POST')
    return json.loads(urllib.request.urlopen(req, timeout=8).read().decode())


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(300)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1800)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def main():
    backup = {fp: fp.read_bytes() for fp in (STATE, BETS)}
    result = {'steps': [], 'note': '真实站无非空基线，本证据仅为本地模板渲染/回填证明，不构成视觉配对'}
    try:
        payload = {
            'FollowBetSettingId': 0, 'FollowBetName': '非空视觉证据', 'FollowBetTargetIds': [4327489],
            'FollowBetRate': 20, 'GameIds': [2001, 2102], 'FollowBetOrientation': 1,
            'FollowBetMembers': [{'SystemName': '', 'DispatchRate': 100, 'Info': enc('visualbot01,pw123456,safe001')}],
        }
        r = post('/FollowBet/AddFollowBetSetting/', {'Data': json.dumps(payload, ensure_ascii=False)})
        assert r == {'Status': 1, 'Data': ''}, r
        listing = json.loads(urllib.request.urlopen(BASE + '/FollowBet/GetFollowBetList', timeout=8).read().decode())
        fid = listing['Data']['Details'][0]['FollowBetSettingId']
        post('/FollowBet/ChangeStatus/', {'followBetSettingId': str(fid), 'followBetStatus': '1'})

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1650, 'height': 950}).new_page()
            login(page)
            page.evaluate("G.util.setHash('#!followbet.list')")
            page.wait_for_timeout(2600)
            page.screenshot(path=str(OUT / 'followbet-list-nonempty.png'))
            txt = page.locator('#followlist').inner_text() if page.locator('#followlist').count() else ''
            ok1 = '非空视觉证据' in txt and '跟投中' in txt
            result['steps'].append({'name': 'list_nonempty_rendered', 'passed': ok1, 'text': txt[:400]})

            page.evaluate("G.util.setHash('#!followbet.add|edit?followBetSettingId=%d')" % fid)
            page.wait_for_timeout(3200)
            page.screenshot(path=str(OUT / 'followbet-edit-nonempty.png'))
            txt2 = page.locator('#add_followbet').inner_text() if page.locator('#add_followbet').count() else ''
            name_val = page.evaluate("document.querySelector('#FollowBetName') ? document.querySelector('#FollowBetName').value : ''")
            ok2 = '修改跟投' in txt2 and name_val == '非空视觉证据'
            result['steps'].append({'name': 'edit_nonempty_rendered', 'passed': ok2, 'title': txt2.split('\n')[0] if txt2 else '', 'name_value': name_val, 'text': txt2[:400]})

            page.evaluate("G.util.setHash('#!followbet.log?followBetSettingId=%d')" % fid)
            page.wait_for_timeout(2800)
            page.screenshot(path=str(OUT / 'followbet-log-nonempty.png'))
            txt3 = page.locator('#followlog').inner_text() if page.locator('#followlog').count() else ''
            ok3 = '启用跟投' in txt3 or '新增跟投设置' in txt3
            result['steps'].append({'name': 'log_nonempty_rendered', 'passed': ok3, 'text': txt3[:400]})
            browser.close()
        result['passed'] = all(x['passed'] for x in result['steps'])
    except Exception as exc:
        result['passed'] = False
        result['exception'] = str(exc)
    finally:
        for fp, data in backup.items():
            tmp = str(fp) + '.nonempty-restoretmp'
            open(tmp, 'wb').write(data)
            os.replace(tmp, fp)
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'steps': [(x['name'], x['passed']) for x in result['steps']], 'exception': result.get('exception')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
