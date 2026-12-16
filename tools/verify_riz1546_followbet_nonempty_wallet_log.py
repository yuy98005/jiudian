#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1546 隔离验收：代理跟投非空列表、钱包、详情取消、启停与日志筛选分页。

不访问真实站。宾果彩未启用时不把快乐彩当宾果彩，MarkSixTw 记为未验。
高频彩钱包按隔离夹具中的对象额度/余额与投注会员额度/余额/盈亏核对。
日志组筛选依赖列表链接上的 followBetSettingId。
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1546/verify-agent-followbet-nonempty-wallet-log-isolated'
SHARED_STATE = ROOT / 'shared/state.json'
SHARED_BETS = ROOT / 'shared/bets.json'
# 个人工作区不带 gitignore 的共享状态。指纹仍核对主仓共享文件，只读复制进临时隔离目录。
MAIN_SHARED_STATE = Path('/opt/workspaces/other-project/shared/state.json')
MAIN_SHARED_BETS = Path('/opt/workspaces/other-project/shared/bets.json')
GROUP = '钱包日志组'
OTHER = '旁路日志组'
CANCEL_NAME = '取消探针名'
UNSAVED_NAME = '未保存改名'
TARGET_CREDIT = 81234
TARGET_BALANCE = 74567
MEMBER_CREDIT = 62345
MEMBER_BALANCE = 51234
MEMBER_PROFIT = -321
MEMBER_ACCOUNT = 'walletbot01'


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def enc(text):
    key = serialization.load_pem_private_key(
        (ROOT / 'shared/local_rsa_private.pem').read_bytes(), password=None,
    ).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()


def thousands(value):
    text = str(int(value))
    sign = ''
    if text.startswith('-'):
        sign, text = '-', text[1:]
    parts = []
    while text:
        parts.append(text[-3:])
        text = text[:-3]
    return sign + ','.join(reversed(parts))


class IsolatedFollowbet:
    """跟投接口需登录。夹具读写走隔离 state 上的 sim，与隔离 agent 进程同一文件。"""

    def __init__(self, sim_module):
        self.sim = sim_module

    def rows(self):
        return self.sim.api_followbet_list()['Data']['Details']

    def create(self, name):
        payload = {
            'FollowBetSettingId': 0,
            'FollowBetName': name,
            'FollowBetTargetIds': [4327489],
            'FollowBetRate': 20,
            'GameIds': [2001],
            'FollowBetOrientation': 1,
            'FollowBetMembers': [{
                'SystemName': '',
                'DispatchRate': 100,
                'Info': enc('%s,pw123456,safe001' % MEMBER_ACCOUNT),
            }],
        }
        result = self.sim.api_followbet_save(
            {'Data': [json.dumps(payload, ensure_ascii=False)]}, create=True,
        )
        if result.get('Status') != 1:
            raise RuntimeError('create failed: %s' % result.get('Data'))
        return next(row for row in self.rows() if row.get('FollowBetName') == name)

    def logs(self, fid, **query):
        params = {
            'FollowBetSettingId': [str(fid)],
            'pagesize': [str(query.get('pagesize', '30'))],
            'pageindex': [str(query.get('pageindex', '1'))],
        }
        if 'LogDate' in query:
            params['LogDate'] = [str(query['LogDate'])]
        if 'GameId' in query:
            params['GameId'] = [str(query['GameId'])]
        return self.sim.api_followbet_log(params)['Data']

    def change_status(self, fid, status):
        return self.sim.api_followbet_change_status({
            'followBetSettingId': [str(fid)],
            'followBetStatus': [str(status)],
        })


def seed(state_path):
    state = json.loads(Path(state_path).read_text(encoding='utf-8'))
    state['credit'] = TARGET_CREDIT
    state['balance'] = TARGET_BALANCE
    accounts = state.get('agent_followbet_member_accounts')
    if not isinstance(accounts, dict):
        accounts = {}
    accounts[MEMBER_ACCOUNT] = {
        'Account': MEMBER_ACCOUNT,
        'Credit': MEMBER_CREDIT,
        'Balance': MEMBER_BALANCE,
        'Profit': MEMBER_PROFIT,
        'OneBetMax': 50000.0,
        'FollowBetDisabled': False,
    }
    state['agent_followbet_member_accounts'] = accounts
    state['agent_followbets'] = []
    state['agent_followbet_logs'] = []
    Path(state_path).write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')


def visible_headers(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('#followlist thead tr.sub td')].map(td => ({
            text: (td.textContent || '').trim(),
            hidden: getComputedStyle(td).display === 'none'
        }))"""
    )


def visible_cells(page, name):
    return page.evaluate(
        """(name) => {
            const row = [...document.querySelectorAll('#followlist #tbody tr')]
                .find(tr => (tr.innerText || '').indexOf(name) >= 0);
            if (!row) return null;
            return [...row.querySelectorAll('td')].map(td => ({
                text: (td.innerText || '').trim(),
                hidden: getComputedStyle(td).display === 'none',
                red: td.classList.contains('red')
            }));
        }""",
        name,
    )


def login(page):
    page.goto(BASE + '/', wait_until='domcontentloaded')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(600)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(200)
    page.locator('a.url').first.click()
    page.wait_for_selector('input[name=account]', timeout=15000)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2500)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1500)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        layer = page.locator('.layui-layer:visible').first
        if layer.locator('.layui-layer-btn0').count():
            layer.locator('.layui-layer-btn0').first.click(force=True)
        elif layer.locator('.layui-layer-close').count():
            layer.locator('.layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)
    page.wait_for_function('() => window.G && G.util && G.util.setHash', timeout=15000)


def open_hash(page, href, selector):
    page.evaluate('(h) => G.util.setHash(h)', href)
    page.wait_for_selector(selector, timeout=15000)


def click_visible_button(page, label):
    page.locator('.layui-layer:visible').first.wait_for(state='visible', timeout=8000)
    button = page.locator('.layui-layer:visible a, .layui-layer:visible button').filter(has_text=label)
    button.first.click(force=True)


def confirm_phrase(page, phrase):
    layer = page.locator('.layui-layer:visible').filter(has_text=phrase)
    layer.first.wait_for(state='visible', timeout=8000)
    layer.first.locator('a,button').filter(has_text='确定').first.click(force=True)


def dismiss_success_alert(page):
    try:
        alert = page.locator('.layui-layer:visible').filter(has_text='操作成功')
        alert.first.wait_for(state='visible', timeout=8000)
        alert.first.locator('a,button').filter(has_text='确定').first.click(force=True)
    except Exception:
        pass
    page.locator('.layui-layer:visible').first.wait_for(state='hidden', timeout=8000)


def protected_files():
    found = []
    for path in (SHARED_STATE, SHARED_BETS, MAIN_SHARED_STATE, MAIN_SHARED_BETS):
        if path.is_file():
            resolved = path.resolve()
            if resolved not in found:
                found.append(resolved)
    if not found:
        raise RuntimeError('no shared state file to fingerprint')
    return found


def fingerprint(paths):
    return {str(path): sha256_file(path) for path in paths}


def prepare_seed_env():
    """工作区没有 state.json 时，把主仓共享状态只读复制到临时目录再交给 harness。"""
    if SHARED_STATE.is_file() and SHARED_BETS.is_file():
        return
    if not MAIN_SHARED_STATE.is_file() or not MAIN_SHARED_BETS.is_file():
        raise RuntimeError('missing seed state for isolated followbet')
    isolation = Path(tempfile.mkdtemp(prefix='riz1546-seed-'))
    shutil.copyfile(MAIN_SHARED_STATE, isolation / 'state.json')
    shutil.copyfile(MAIN_SHARED_BETS, isolation / 'bets.json')
    os.environ['DAXIN_STATE_FILE'] = str(isolation / 'state.json')
    os.environ['DAXIN_BETS_FILE'] = str(isolation / 'bets.json')
    os.environ['DAXIN_STATE_ISOLATION_DIR'] = str(isolation)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    protected = protected_files()
    before = fingerprint(protected)
    prepare_seed_env()
    sys.path.insert(0, str(ROOT / 'tools'))
    import local_sim_harness
    info = local_sim_harness.isolation_info()
    if Path(info['state_file']).resolve() in set(protected):
        raise RuntimeError('isolation resolved to the shared state file')
    seed(info['state_file'])
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim
    if Path(sim.STATE_FILE).resolve() != Path(info['state_file']).resolve():
        raise RuntimeError('sim state file is not the isolated harness file')
    global BASE
    BASE = local_sim_harness.base_url('agent')
    client = IsolatedFollowbet(sim)
    empty = client.rows()
    if empty:
        raise RuntimeError('isolated followbet list was not empty before create')
    row = client.create(GROUP)
    fid = int(row['FollowBetSettingId'])
    wallet = {
        'TargetCredit': row.get('TargetCredit'),
        'TargetBalance': row.get('TargetBalance'),
        'MemberCredit': row.get('MemberCredit'),
        'MemberBalance': row.get('MemberBalance'),
        'MemberProfit': row.get('MemberProfit'),
        'TargetCreditMarkSixTw': row.get('TargetCreditMarkSixTw'),
        'TargetBalanceMarkSixTw': row.get('TargetBalanceMarkSixTw'),
        'MemberCreditMarkSixTw': row.get('MemberCreditMarkSixTw'),
        'MemberBalanceMarkSixTw': row.get('MemberBalanceMarkSixTw'),
        'FollowBetRate': row.get('FollowBetRate'),
        'FollowBetStatus': row.get('FollowBetStatus'),
    }
    steps = []
    writes = []
    errors = []

    def step(name, ok, detail=None):
        steps.append({'name': name, 'passed': bool(ok), 'detail': detail})
        if not ok:
            raise AssertionError(name)

    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1600, 'height': 950}).new_page()
        page.set_default_timeout(15000)
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.on('request', lambda req: writes.append(req.url.split('?')[0]) if req.method == 'POST' and '/FollowBet/' in req.url else None)
        try:
            login(page)
            open_hash(page, '#!followbet.list', '#followlist #tbody tr')
            page.wait_for_timeout(800)
            headers = visible_headers(page)
            cells = visible_cells(page, GROUP)
            page.screenshot(path=str(OUT / 'list-nonempty.png'))
            visible_header_text = [item['text'] for item in headers if not item['hidden']]
            step('list_nonempty_row', bool(cells), {'headers': headers})
            step(
                'single_rate_and_profit_column',
                visible_header_text.count('跟投比例(%)') == 1 and visible_header_text.count('盈亏') == 1,
                {'visible_headers': visible_header_text},
            )
            bingo_hidden = any(item['text'] == '宾果彩' and item['hidden'] for item in headers)
            step('bingo_column_hidden_without_bingo_game', bingo_hidden, {
                'note': '默认隔离游戏不含宾果彩 ID；不把快乐彩当宾果彩。MarkSixTw 业务含义未验。',
            })
            shown = [item for item in cells if not item['hidden']]
            shown_text = '\n'.join(item['text'] for item in shown)
            step('target_and_member_wallets', (
                thousands(TARGET_CREDIT) in shown_text
                and thousands(TARGET_BALANCE) in shown_text
                and thousands(MEMBER_CREDIT) in shown_text
                and thousands(MEMBER_BALANCE) in shown_text
                and str(MEMBER_PROFIT) in shown_text
                and any(item['red'] and str(MEMBER_PROFIT) in item['text'] for item in shown)
            ), {'visible_cells': shown, 'api': wallet})
            step('rate_status_on_row', '20' in shown_text and '未启动' in shown_text, {'visible_cells': shown})

            mark = len(writes)
            row_box = page.locator('#tbody tr').filter(has_text=GROUP).first
            row_box.locator('a[href*="followbet.add"]').click(force=True)
            page.wait_for_selector('#FollowBetName', timeout=15000)
            name_value = page.locator('#FollowBetName').input_value()
            rate_value = page.locator('#FollowBetRate').input_value()
            target_names = page.locator('#TargetMemberNames').inner_text()
            page.screenshot(path=str(OUT / 'detail-readback.png'))
            step('detail_readback', name_value == GROUP and rate_value == '20' and 'huiyuan111' in target_names, {
                'name': name_value, 'rate': rate_value, 'targets': target_names.strip(),
            })
            page.fill('#FollowBetName', UNSAVED_NAME)
            page.locator('#add_followbet input[type=button][value=返回]').click(force=True)
            page.wait_for_timeout(1200)
            if not page.locator('#followlist').count():
                open_hash(page, '#!followbet.list', '#followlist')
            listed = client.rows()
            step('detail_back_does_not_save', (
                len(writes) == mark
                and any(item.get('FollowBetName') == GROUP for item in listed)
                and all(item.get('FollowBetName') != UNSAVED_NAME for item in listed)
            ), {'writes_after': writes[mark:]})

            mark = len(writes)
            open_hash(page, '#!followbet.add|edit?followBetSettingId=0', '#add_followbet')
            page.fill('#FollowBetName', CANCEL_NAME)
            page.locator('#add_followbet input[type=button][value=返回]').click(force=True)
            page.wait_for_timeout(800)
            listed = client.rows()
            step('add_cancel_does_not_write', (
                len(writes) == mark
                and all(item.get('FollowBetName') != CANCEL_NAME for item in listed)
                and len(listed) == 1
            ), {'writes_after': writes[mark:], 'count': len(listed)})

            if not page.locator('#followlist').count():
                open_hash(page, '#!followbet.list', '#followlist #tbody tr')
            mark = len(writes)
            page.locator('#tbody tr').filter(has_text=GROUP).first.locator('.fn-delete').click(force=True)
            click_visible_button(page, '取消')
            page.wait_for_timeout(500)
            listed = client.rows()
            step('delete_cancel_keeps_row', (
                len(writes) == mark
                and any(item.get('FollowBetName') == GROUP for item in listed)
            ), {'writes_after': writes[mark:]})

            page.locator('#followlist #tbody tr').filter(has_text=GROUP).first.locator('.fn-switch').click(force=True)
            confirm_phrase(page, '是否确定启用')
            dismiss_success_alert(page)
            page.locator('#followlist #tbody tr').filter(has_text=GROUP).filter(has_text='跟投中').first.wait_for(timeout=20000)
            step('start_shows_running', client.rows()[0]['FollowBetStatus'] == 1, None)

            page.locator('#followlist #tbody tr').filter(has_text=GROUP).first.locator('.fn-switch').click(force=True)
            confirm_phrase(page, '是否确定停止')
            dismiss_success_alert(page)
            page.locator('#followlist #tbody tr').filter(has_text=GROUP).filter(has_text='未启动').first.wait_for(timeout=20000)
            stopped = client.rows()
            step('stop_shows_idle', stopped[0]['FollowBetStatus'] == 0 and stopped[0]['FollowBetName'] == GROUP, {
                'status': stopped[0]['FollowBetStatus'],
            })

            other = client.create(OTHER)
            status = 1
            guard = 0
            while client.logs(fid, pagesize='10').get('RecordCount', 0) < 11 and guard < 12:
                changed = client.change_status(fid, status)
                if changed.get('Status') != 1:
                    raise RuntimeError('status change failed: %s' % changed.get('Data'))
                status = 0 if status == 1 else 1
                guard += 1
            filtered = client.logs(fid, pagesize='10', pageindex='1')
            page_two = client.logs(fid, pagesize='10', pageindex='2')
            step('api_log_page_boundary', (
                filtered.get('RecordCount', 0) >= 11
                and filtered.get('PageCount', 0) >= 2
                and len(filtered.get('DataList') or []) == 10
                and len(page_two.get('DataList') or []) >= 1
                and any(item.get('Description') == '新增跟投设置' for item in page_two.get('DataList') or [])
            ), {
                'record_count': filtered.get('RecordCount'),
                'page1': [item.get('Description') for item in filtered.get('DataList') or []],
                'page2': [item.get('Description') for item in page_two.get('DataList') or []],
            })

            log_urls = []
            page.on('response', lambda resp: log_urls.append(resp.url) if 'GetFollowBetLog' in resp.url else None)
            # 先从列表点「日志」。同一 followbet.log 模块已打开时只改查询不会重绘。
            if not page.locator('#followlist').count():
                open_hash(page, '#!followbet.list', '#followlist #tbody tr')
            page.locator('#followlist #tbody tr').filter(has_text=GROUP).first.locator('a[href*="followbet.log"]').click(force=True)
            page.wait_for_function(
                "() => { const el = document.querySelector('#followlog input[name=FollowBetSettingId]'); return !!(el && el.value === '%s'); }" % fid,
                timeout=15000,
            )
            own = page.locator('#followlog').inner_text()
            hidden_id = page.locator('#followlog input[name=FollowBetSettingId]').input_value()
            page.screenshot(path=str(OUT / 'log-group-filter.png'))
            step('group_filter_hides_other', GROUP in own and OTHER not in own and hidden_id == str(fid), {
                'hidden_id': hidden_id,
                'log_urls': [url.split('?', 1)[-1][:180] for url in log_urls],
                'excerpt': own[:500],
            })

            original_date = page.locator('#LogDate').input_value()
            page.locator('#LogDate').fill('1999-01-01')
            page.locator('#followlog input[type=submit]').click(force=True)
            page.wait_for_timeout(800)
            empty_text = page.locator('#followlog #tbody').inner_text()
            page.screenshot(path=str(OUT / 'log-date-empty.png'))
            step('date_filter_empty', '暂无数据' in empty_text and GROUP not in empty_text, {
                'original_date': original_date, 'text': empty_text[:200],
            })
            page.locator('#LogDate').fill(original_date or time.strftime('%Y-%m-%d'))
            page.locator('#followlog input[type=submit]').click(force=True)
            page.wait_for_timeout(800)
            restored = page.locator('#followlog #tbody').inner_text()
            step('date_filter_restore', GROUP in restored and '暂无数据' not in restored, {'excerpt': restored[:240]})

            game_values = page.locator('#followlog select[name=GameId] option').evaluate_all(
                '(opts) => opts.map(o => ({value:o.value, text:o.textContent.trim()}))'
            )
            game = next((item for item in game_values if item['value'] not in ('', '0')), None)
            step('game_filter_options', bool(game), {'options': game_values})
            page.locator('#followlog select[name=GameId]').select_option(game['value'])
            page.locator('#followlog input[type=submit]').click(force=True)
            page.wait_for_timeout(800)
            game_text = page.locator('#followlog #tbody').inner_text()
            step('game_filter_excludes_status_logs', '暂无数据' in game_text, {
                'game': game, 'text': game_text[:200],
                'note': '状态日志 GameId=0；选择具体游戏后不应把状态变化算进该游戏。',
            })
            page.locator('#followlog select[name=GameId]').select_option('0')
            page.locator('#followlog input[type=submit]').click(force=True)
            page.wait_for_timeout(800)
            back = page.locator('#followlog #tbody').inner_text()
            step('game_filter_restore_status', GROUP in back and '暂无数据' not in back, {'excerpt': back[:240]})

            page.locator('#pager .pagesize').select_option('10')
            page.wait_for_timeout(800)
            page1_text = page.locator('#followlog #tbody').inner_text()
            page1_index = page.locator('#pager .pageindex').inner_text().strip()
            page.locator('#pager .btn-next').click(force=True)
            page.wait_for_timeout(800)
            page2_text = page.locator('#followlog #tbody').inner_text()
            page2_index = page.locator('#pager .pageindex').inner_text().strip()
            page2_rows = page.locator('#followlog #tbody tr').count()
            page.screenshot(path=str(OUT / 'log-page2.png'))
            step('pager_second_page', (
                page1_index == '1'
                and page2_index == '2'
                and '新增跟投设置' in page2_text
                and GROUP in page2_text
                and OTHER not in page2_text
                and '新增跟投设置' not in page1_text
                and page2_rows == 1
            ), {
                'page1_index': page1_index,
                'page2_index': page2_index,
                'page2_rows': page2_rows,
                'page1': page1_text[:300],
                'page2': page2_text[:300],
                'other_setting_id': other.get('FollowBetSettingId'),
            })
            open_hash(page, '#!followbet.list', '#followlist')
            open_hash(page, '#!followbet.log', '#followlog #tbody tr')
            both = page.locator('#followlog').inner_text()
            step('unfiltered_log_shows_both_groups', GROUP in both and OTHER in both, {'excerpt': both[:400]})
            step('no_pageerror', not errors, {'errors': errors})
        except Exception as exc:
            try:
                page.screenshot(path=str(OUT / 'failure.png'))
            except Exception:
                pass
            result = {
                'passed': False,
                'exception': str(exc),
                'steps': steps,
                'pageerrors': errors,
                'wallet': wallet,
                'follow_writes': writes,
                'base': BASE,
            }
            (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            browser.close()
            raise
        browser.close()

    after = fingerprint(protected)
    result = {
        'passed': all(item['passed'] for item in steps) and not errors and before == after,
        'steps': steps,
        'pageerrors': errors,
        'wallet': wallet,
        'shared_unchanged': before == after,
        'shared_fingerprint': {'before': before, 'after': after},
        'isolation_state_is_shared': False,
        'real_site': 'not_visited',
        'marksix_tw': 'unverified_no_bingo_sample',
        'reused': [
            'RIZ-1492 Done column contract; this run does not repeat the colspan/display matrix',
        ],
    }
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'passed': result['passed'],
        'steps': [(item['name'], item['passed']) for item in steps],
        'shared_unchanged': result['shared_unchanged'],
    }, ensure_ascii=False, indent=2))
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
