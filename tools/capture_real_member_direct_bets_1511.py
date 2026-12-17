#!/usr/bin/env python3
"""RIZ-1511 七款会员 PC 真实直注、提交前取消、回读与逐笔记账。"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import time
import urllib.parse
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

import sys

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import real_evidence_capture as rec

ISSUE = 'RIZ-1511'
LEDGER = ROOT / 'docs/daxin-map/real-bet-ledger.md'
LOCK = Path('/opt/ops/devin-dispatcher/real-site.lock')
OUT_ROOT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1511/capture-real-direct-bets-seven-games-batch1'
GAME_CONTRACTS = {
    2003: {'name': '英国飞艇', 'link': 'liangm', 'template': '/Htmls/Bet/liangm.html'},
    2102: {'name': '英国时时彩', 'link': 'zhengh', 'template': '/Htmls/Bet/zhengh.html'},
    2103: {'name': '英国极速时时彩', 'link': 'zhengh', 'template': '/Htmls/Bet/zhengh.html'},
    2202: {'name': '英国快乐彩', 'link': 'liangm', 'template': '/Htmls/Bet/liangm.html'},
    2203: {'name': '英国极速快乐彩', 'link': 'liangm', 'template': '/Htmls/Bet/liangm.html'},
    2300: {'name': '英国快三', 'link': 'zhengh', 'template': '/Htmls/Bet/zhengh.html'},
    2301: {'name': '英国极速快三', 'link': 'zhengh', 'template': '/Htmls/Bet/zhengh.html'},
}
SESSION_RE = re.compile(r'\(S\([^)]+\)\)', re.I)
SENSITIVE_PARAM_RE = re.compile(r'([?&](?:Token|Info)=)[^&\s"\']+', re.I)
SENSITIVE_KEYS = {
    'authorization', 'cookie', 'info', 'infos', 'newpassword', 'oldpassword', 'otpkey',
    'password', 'passwd', 'privatekey', 'qrcodeurl', 'safecode', 'secret', 'secretkey',
    'sessionid', 'sessionkey', 'sid', 'token',
}


def scrub_text(value):
    return SENSITIVE_PARAM_RE.sub(r'\1REDACTED', SESSION_RE.sub('(S(REDACTED))', value))


def scrub(value, key=''):
    norm = re.sub(r'[^a-z0-9]', '', str(key).lower())
    if norm in SENSITIVE_KEYS or norm.endswith(('password', 'passwd', 'secret', 'token', 'otpkey')):
        return '[redacted]' if value not in (None, '') else value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: scrub(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, str):
        return scrub_text(value)
    return value


class SafeStore(rec.EvidenceStore):
    def emit(self, **row):
        row['ts'] = round(time.time(), 3)
        self.index_fp.write(json.dumps(scrub(row), ensure_ascii=False) + '\n')
        self.index_fp.flush()

    def save_response(self, response, phase):
        try:
            req = response.request
            self.emit(
                kind='response', phase=phase, url=response.url, status=response.status,
                method=req.method, resource_type=req.resource_type,
                content_type=response.headers.get('content-type', ''), body_saved=False,
            )
            self.count += 1
        except Exception:
            pass

    def save_page(self, name, html):
        self.emit(kind='page_omitted', name=name, reason='credential-minimization')

    def save_json(self, name, obj):
        fp = self.outdir / 'maps' / (rec.safe_name(name) + '.json')
        fp.write_text(json.dumps(scrub(obj), ensure_ascii=False, indent=2), encoding='utf-8')
        self.emit(kind='map', name=name, file=str(fp.relative_to(self.outdir)))


def step(game_result, name, passed=True, **detail):
    row = {'name': name, 'passed': bool(passed)}
    row.update(scrub(detail))
    game_result['steps'].append(row)
    print(('PASS' if passed else 'FAIL'), game_result['game_id'], name,
          json.dumps(scrub(detail), ensure_ascii=False)[:700], flush=True)
    return bool(passed)


def fetch_json(fr, path):
    return fr.evaluate(
        '''async path => {
          const sid = (typeof SESSIONID !== 'undefined') ? SESSIONID : '';
          const r = await fetch(sid + path, {headers:{'X-Requested-With':'XMLHttpRequest'}});
          return {status:r.status, text:await r.text()};
        }''',
        path,
    )


def parse_fetch(out):
    try:
        return {'status': out.get('status'), 'json': json.loads(out.get('text') or '')}
    except Exception:
        return {'status': out.get('status'), 'text_prefix': (out.get('text') or '')[:300]}


def balance_of(payload):
    return ((payload.get('json') or {}).get('Data') or {}).get('Balance')


def close_shell_layers(page):
    for _ in range(3):
        try:
            layers = page.locator('.layui-layer:visible')
            if not layers.count():
                return
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(
                force=True, timeout=1200
            )
            page.wait_for_timeout(300)
        except Exception:
            return


def dismiss_frame_layers(fr, page):
    for _ in range(4):
        try:
            visible = fr.evaluate(
                '''() => [...document.querySelectorAll('.layui-layer')]
                  .filter(el => el.style.display !== 'none' && el.offsetParent !== null).length'''
            )
        except Exception:
            return
        if not visible:
            return
        for selector in ('.layui-layer-btn0', '.layui-layer-close1', '.layui-layer-close'):
            try:
                if fr.locator(selector).count():
                    fr.locator(selector).first.click(force=True, timeout=800)
                    page.wait_for_timeout(350)
                    break
            except Exception:
                pass


def click_game(page, gid):
    selector = '#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]' % (gid, gid)
    page.eval_on_selector(selector, 'e=>window.jQuery?window.jQuery(e).click():e.click()')
    page.wait_for_timeout(2800)


def wait_betting_frame(page, gid, timeout_ms=30000):
    deadline = time.time() + timeout_ms / 1000
    samples = []
    while time.time() < deadline:
        samples = []
        for fr in page.frames:
            try:
                row = fr.evaluate(
                    '''() => ({
                      gid:(window.Global && Global.GameId) || 0,
                      items:document.querySelectorAll('.item').length,
                      has_order_button:!!document.querySelector('#btn_orderconfirm'),
                      has_period:!!document.querySelector('#PeriodId')
                    })'''
                )
                row['url'] = fr.url
                samples.append(row)
                if str(row['gid']) == str(gid) and (row['items'] or row['has_order_button']):
                    return fr, samples
            except Exception:
                pass
        page.wait_for_timeout(500)
    return None, samples


def nav_initial(fr, link):
    fr.evaluate(
        '''link => {
          const hash = '#!' + link + '%3Flink%3D' + link;
          if (window.G && G.util && G.util.setHash) G.util.setHash(hash);
          else location.hash = hash;
        }''',
        link,
    )


def period_state(fr):
    try:
        return fr.evaluate(
            '''() => ({
              status:!!(window.G && G.instance && G.instance.bet && G.instance.bet.status),
              period:document.querySelector('#PeriodId') && document.querySelector('#PeriodId').textContent,
              close_time:document.querySelector('#CloseTime') && document.querySelector('#CloseTime').textContent,
              item_count:document.querySelectorAll('.item').length,
              hash:location.hash || ''
            })'''
        )
    except Exception as exc:
        return {'error': repr(exc)}


def pick_item(fr):
    return fr.evaluate(
        '''() => {
          const bad = /status-stop|stop|disabled/;
          const pack = el => el ? {
            id:el.id,
            text:(el.innerText || '').trim().replace(/\s+/g,'|').slice(0,120),
            odds:((el.querySelector('.status1') || {}).innerText || '').trim(),
            cls:el.className || ''
          } : null;
          const els = [...document.querySelectorAll('.item')].filter(el => {
            const inp = el.querySelector('input');
            const style = getComputedStyle(el);
            const visible = !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
            return el.id && visible && style.visibility !== 'hidden' && !bad.test(el.className || '')
              && (!inp || !inp.disabled) && parseFloat(pack(el).odds) > 1;
          });
          return pack(els[0]);
        }'''
    )


def order_dialog_open(fr):
    if not fr.locator('#order').count():
        return False, ''
    text = fr.locator('#order').inner_text()
    return '注数' in text and '总金额' in text, text[:500]


def pre_submit_cancel(fr, page, amount):
    opened = False
    clicked = False
    item = pick_item(fr)
    if not item:
        return {'passed': False, 'reason': 'no-selectable-item'}
    fr.locator('[id="%s"]' % item['id']).first.click(force=True)
    page.wait_for_timeout(350)
    fr.fill('#betmoney', '%g' % amount)
    fr.locator('#btn_orderconfirm').click(force=True)
    page.wait_for_timeout(900)
    opened, order_text = order_dialog_open(fr)
    if opened:
        try:
            fr.locator('#order .fn-close').first.click(force=True)
            clicked = True
            page.wait_for_timeout(450)
            try:
                dialog_text = fr.locator('.layui-layer-dialog .layui-layer-content').last.inner_text()
            except Exception:
                dialog_text = ''
            if '取消' in dialog_text and fr.locator('.layui-layer-dialog .layui-layer-btn0').count():
                fr.locator('.layui-layer-dialog .layui-layer-btn0').first.click(force=True)
                page.wait_for_timeout(400)
        except Exception as exc:
            return {'passed': False, 'item': item, 'order_text': order_text, 'error': repr(exc)}
    dismiss_frame_layers(fr, page)
    try:
        if fr.locator('#btn_reset').count():
            fr.locator('#btn_reset').first.click(force=True)
            page.wait_for_timeout(500)
    except Exception:
        pass
    return {'passed': opened and clicked, 'item': item, 'order_opened': opened, 'cancel_clicked': clicked}


def ledger_row(entry):
    evidence = entry['evidence']
    return '| %s | huiyuan1111 | %s / %s | %s 元 | %s 会员 PC 直注，BetId %s | `%s` | 待结算 | 待结算 |' % (
        entry['date'], entry['game_id'], entry['period'], entry['amount'], ISSUE, entry['bet_id'], evidence,
    )


def append_ledger(entry, ledger_path=LEDGER):
    with ledger_path.open('r+', encoding='utf-8') as fp:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
        text = fp.read()
        if ('BetId %s' % entry['bet_id']) in text:
            return False
        lines = text.splitlines()
        start = next(i for i, line in enumerate(lines) if line.strip() == '## 逐笔账（新发生的写这里，最新在最上）')
        separator = next(i for i in range(start, len(lines)) if lines[i].startswith('|---|'))
        lines.insert(separator + 1, ledger_row(entry))
        fp.seek(0)
        fp.write('\n'.join(lines) + '\n')
        fp.truncate()
        fp.flush()
        os.fsync(fp.fileno())
        return True


def settle_ledger(bet_id, profit, result_money, water, net_cost, ledger_path=LEDGER):
    with ledger_path.open('r+', encoding='utf-8') as fp:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
        lines = fp.read().splitlines()
        found = False
        for i, line in enumerate(lines):
            if ('BetId %s' % bet_id) in line:
                lines[i] = line.replace(
                    '| 待结算 | 待结算 |',
                    '| 盈亏 %s；未含水输赢 %s；退水 %s | %s 元 |' % (profit, result_money, water, net_cost),
                )
                found = True
                break
        if not found:
            raise RuntimeError('ledger row missing for BetId %s' % bet_id)
        fp.seek(0)
        fp.write('\n'.join(lines) + '\n')
        fp.truncate()
        fp.flush()
        os.fsync(fp.fileno())


def week_stake(ledger_path=LEDGER, today=None):
    today = today or datetime.now().date()
    monday = today.toordinal() - today.weekday()
    total = Decimal('0')
    for line in ledger_path.read_text(encoding='utf-8').splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 4:
            continue
        try:
            day = datetime.strptime(cells[0], '%Y-%m-%d').date()
        except ValueError:
            continue
        if monday <= day.toordinal() <= monday + 6:
            match = re.fullmatch(r'([0-9.]+) 元', cells[3])
            if match:
                total += Decimal(match.group(1))
    return total


def existing_issue_games(ledger_path=LEDGER):
    games = set()
    for line in ledger_path.read_text(encoding='utf-8').splitlines():
        if ISSUE not in line or 'BetId ' not in line:
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) > 2:
            try:
                games.add(int(cells[2].split('/')[0].strip()))
            except ValueError:
                pass
    return games


def accepted_item(response_json):
    if not response_json or response_json.get('Status') != 1:
        return None
    data = response_json.get('Data') or {}
    items = data.get('BetItems') or []
    return next((x for x in items if x.get('Status') == 1), None)


def find_detail(payload, bet_id):
    data = (payload.get('json') or {}).get('Data') or {}
    rows = data.get('BetDetails') or []
    return next((x for x in rows if str(x.get('BetId')) == str(bet_id)), None)


def find_history(payload, bet_id):
    data = (payload.get('json') or {}).get('Data') or {}
    rows = data.get('DataList') or []
    return next((x for x in rows if str(x.get('BetId')) == str(bet_id)), None)


def decimal_text(value):
    return format(Decimal(str(value or 0)).normalize(), 'f')


def settlement_values(row):
    profit = Decimal(str(row.get('MemberProfitMoney') or 0))
    result_money = Decimal(str(row.get('MemberResultMoney') or 0))
    water = Decimal(str(row.get('MemberWaterMoney') or 0))
    if row.get('MemberNetProfitMoney') is not None:
        net = -Decimal(str(row.get('MemberNetProfitMoney')))
    else:
        net = -profit
    return tuple(decimal_text(x) for x in (profit, result_money, water, net))


def capture_game(page, store, gid, amount, execute, dobet_events):
    result = {'game_id': gid, 'contract': GAME_CONTRACTS[gid], 'status': '未验', 'steps': []}
    fr = None
    try:
        close_shell_layers(page)
        click_game(page, gid)
        fr, samples = wait_betting_frame(page, gid)
        store.save_json('game-%s-frames' % gid, samples)
        if not step(result, 'game_frame', bool(fr), samples=samples[-3:]):
            return result, fr, False
        nav_initial(fr, GAME_CONTRACTS[gid]['link'])
        page.wait_for_timeout(1500)
        opened = False
        samples = []
        for _ in range(25):
            sample = period_state(fr)
            samples.append(sample)
            if sample.get('status'):
                opened = True
                break
            page.wait_for_timeout(3000)
        store.save_json('game-%s-open-period' % gid, samples[-6:])
        if not step(result, 'open_period', opened, sample=samples[-1] if samples else None):
            return result, fr, False
        item = pick_item(fr)
        if not step(result, 'selectable_item', bool(item), item=item):
            return result, fr, False
        before = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
        balance_before = balance_of(before)
        step(result, 'balance_before_cancel', balance_before is not None, balance=balance_before)
        before_count = len(dobet_events)
        cancel = pre_submit_cancel(fr, page, amount)
        step(result, 'pre_submit_cancel_ui', cancel['passed'], detail=cancel)
        page.wait_for_timeout(400)
        no_dobet = len(dobet_events) == before_count
        step(result, 'pre_submit_no_dobet', no_dobet, before=before_count, after=len(dobet_events))
        after_cancel = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
        cancel_balance = balance_of(after_cancel)
        unchanged = balance_before is not None and cancel_balance == balance_before
        step(result, 'pre_submit_no_balance_change', unchanged, before=balance_before, after=cancel_balance)
        store.shot(page, 'game-%s-after-cancel' % gid)
        result['pre_submit_cancel_passed'] = cancel['passed'] and no_dobet and unchanged
        if not execute:
            result['status'] = '仅取消已实测' if result['pre_submit_cancel_passed'] else '未验'
            return result, fr, False
        if not result['pre_submit_cancel_passed']:
            return result, fr, False
        stake = week_stake()
        if stake + Decimal(str(amount)) > Decimal('30'):
            step(result, 'weekly_budget_guard', False, committed_stake=str(stake), amount=amount)
            return result, fr, True
        step(result, 'weekly_budget_guard', True, committed_stake=str(stake), amount=amount)
        dismiss_frame_layers(fr, page)
        item = pick_item(fr)
        if not item:
            step(result, 'execute_item', False)
            return result, fr, False
        fr.locator('[id="%s"]' % item['id']).first.click(force=True)
        page.wait_for_timeout(350)
        fr.fill('#betmoney', '%g' % amount)
        fr.locator('#btn_orderconfirm').click(force=True)
        page.wait_for_timeout(1000)
        order_ok, order_text = order_dialog_open(fr)
        step(result, 'execute_order_dialog', order_ok, text=order_text)
        if not order_ok:
            return result, fr, False
        response = None
        response_json = None
        response_text = ''
        before_submit_count = len(dobet_events)
        try:
            with page.expect_response(lambda r: '/Bet/DoBet' in r.url, timeout=25000) as response_info:
                fr.locator('#order #btn_submit').click(force=True)
            response = response_info.value
            response_text = response.body().decode('utf-8', errors='replace')
            response_json = json.loads(response_text)
        except PlaywrightTimeoutError:
            pass
        except Exception as exc:
            step(result, 'dobet_submit_capture', False, error=repr(exc))
        store.save_json('game-%s-dobet' % gid, {
            'http_status': response.status if response else None,
            'response_json': response_json,
            'response_text_prefix': response_text[:500],
            'event_count_before': before_submit_count,
            'event_count_after': len(dobet_events),
        })
        if response is None:
            step(result, 'dobet_response', False, events=len(dobet_events), note='submission-outcome-unknown')
            return result, fr, True
        step(result, 'dobet_response', True, status=response.status)
        accepted = accepted_item(response_json)
        step(result, 'dobet_business_success', bool(accepted), response=response_json)
        if not accepted:
            result['status'] = '真实拒单已实测'
            return result, fr, False
        period = (response_json.get('Data') or {}).get('PeriodNo') or period_state(fr).get('period')
        result['bet'] = {
            'bet_id': accepted.get('BetId'), 'period': period, 'bet_no': accepted.get('BetNo'),
            'odds': accepted.get('Odds'), 'amount': accepted.get('BetMoney'),
            'handicap_id': (response_json.get('Data') or {}).get('HandicapId'),
            'bet_time': accepted.get('BetTime'), 'fail_reason': accepted.get('FailReason'),
        }
        entry = {
            'date': (accepted.get('BetTime') or time.strftime('%Y-%m-%d'))[:10],
            'game_id': gid, 'period': period, 'amount': decimal_text(accepted.get('BetMoney')),
            'bet_id': accepted.get('BetId'),
            'evidence': str((store.outdir / 'maps' / ('game-%s-dobet.json' % gid)).relative_to(ROOT)),
        }
        store.save_json('game-%s-ledger-entry' % gid, entry)
        append_ledger(entry)
        step(result, 'ledger_recorded_immediately', True, bet_id=entry['bet_id'])
        page.wait_for_timeout(1500)
        store.shot(page, 'game-%s-after-dobet' % gid)
        after = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
        balance_after = balance_of(after)
        store.save_json('game-%s-memberinfo-after' % gid, after)
        step(result, 'balance_after_dobet', balance_after is not None, before=balance_before, after=balance_after)
        if balance_before is not None and balance_after is not None:
            delta = Decimal(str(balance_before)) - Decimal(str(balance_after))
            step(result, 'balance_delta_matches_amount', delta == Decimal(str(amount)), delta=str(delta), amount=amount)
        details = parse_fetch(fetch_json(fr, '/App/GetBetDetails?gameid=%s&pageindex=1&pagesize=10&fail=0' % gid))
        store.save_json('game-%s-betdetails-after' % gid, details)
        detail = find_detail(details, accepted.get('BetId'))
        step(result, 'unsettled_readback', bool(detail), detail=detail)
        if detail:
            result['bet']['handicap_name'] = detail.get('HandicapName')
            result['bet']['can_cancel'] = detail.get('CanCancel')
            step(result, 'accepted_bet_cannot_cancel', detail.get('CanCancel') is False)
        result['status'] = '已实测'
        return result, fr, False
    except Exception as exc:
        step(result, 'capture_exception', False, error=repr(exc))
        return result, fr, False


def settlement_readback(page, store, games, timeout_seconds):
    accepted = [g for g in games.values() if g.get('bet', {}).get('bet_id')]
    if not accepted:
        return
    deadline = time.time() + timeout_seconds
    pending = {g['game_id']: g for g in accepted}
    while pending:
        fr = None
        for candidate in page.frames:
            try:
                if candidate.evaluate('() => !!document.querySelector("#PeriodId")'):
                    fr = candidate
                    break
            except Exception:
                pass
        if fr is None:
            for g in pending.values():
                g['settlement_status'] = '待结算'
                step(g, 'history_readback', False, reason='no-readable-game-frame')
            return
        for gid, game in list(pending.items()):
            bet = game['bet']
            query = urllib.parse.urlencode({
                'date': (bet.get('bet_time') or time.strftime('%Y-%m-%d'))[:10],
                'gameid': gid, 'SettleStatus': 1, 'period': bet['period'],
            })
            payload = parse_fetch(fetch_json(fr, '/Member/GetBetDateDetail?' + query))
            store.save_json('game-%s-settlement-latest' % gid, payload)
            row = find_history(payload, bet['bet_id'])
            if not row:
                game['settlement_status'] = '待结算'
                continue
            if row.get('SettleStatus') != 1:
                game['settlement_status'] = '待结算'
                continue
            profit, result_money, water, net = settlement_values(row)
            game['settlement'] = {
                'result_status': row.get('ResultStatus'), 'member_profit': profit,
                'member_result_money': result_money, 'member_water_money': water, 'net_cost': net,
            }
            game['settlement_status'] = '已结算'
            settle_ledger(bet['bet_id'], profit, result_money, water, net)
            step(game, 'history_readback', True, bet_id=bet['bet_id'], settlement=game['settlement'])
            del pending[gid]
            page.wait_for_timeout(1000)
        if pending and time.time() >= deadline:
            for game in pending.values():
                step(game, 'history_readback', False, reason='settlement-wait-timeout')
            return
        if pending:
            print('WAIT settlement', sorted(pending), flush=True)
            page.wait_for_timeout(30000)


def acquire_lock():
    try:
        LOCK.mkdir()
    except FileExistsError:
        return False
    try:
        (LOCK / 'issue').write_text(ISSUE + '\n', encoding='utf-8')
        (LOCK / 'owner').write_text(str(os.getpid()) + '\n', encoding='utf-8')
        return True
    except Exception:
        try:
            (LOCK / 'issue').unlink(missing_ok=True)
            (LOCK / 'owner').unlink(missing_ok=True)
            LOCK.rmdir()
        except Exception:
            pass
        raise


def release_lock():
    try:
        if (LOCK / 'issue').read_text(encoding='utf-8').strip() != ISSUE:
            raise RuntimeError('real-site lock owner changed')
        if (LOCK / 'owner').read_text(encoding='utf-8').strip() != str(os.getpid()):
            raise RuntimeError('real-site lock pid changed')
        (LOCK / 'issue').unlink()
        (LOCK / 'owner').unlink()
        LOCK.rmdir()
    except FileNotFoundError:
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--amount', type=Decimal, default=Decimal('2'))
    parser.add_argument('--settlement-timeout', type=int, default=900)
    args = parser.parse_args()
    if args.amount != Decimal('2'):
        raise SystemExit('RIZ-1511 仅允许平台最低注额 2 元')
    if not acquire_lock():
        raise SystemExit('real-site.lock 已被占用，本轮不访问真实站')
    run_dir = OUT_ROOT / ('run-' + time.strftime('%Y%m%d-%H%M%S') + '-' + str(os.getpid()))
    store = SafeStore(run_dir)
    result = {
        'issue': ISSUE, 'execute': args.execute, 'amount': str(args.amount),
        'started_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'passed': False,
        'base': 'aa59507aec5ffd5c28015425ed0aa23d78698a8b',
        'fact_sources': [
            {'commit': 'e54749e65d2efd1aafa24ec382e8acb4cde02bcf', 'path': 'docs/design/market-enum-map-riz-1496.md'},
            {'commit': 'cc26f4cd26350edd42ba445c30a1c6ab5c3ccb05', 'path': 'docs/design/market-enum-map-riz-1496.md'},
            {
                'path': 'capture-evidence/real-site-survey-20261216/round2-member-pc-notes.md',
                'sha256': hashlib.sha256((ROOT / 'capture-evidence/real-site-survey-20261216/round2-member-pc-notes.md').read_bytes()).hexdigest(),
            },
            {
                'path': 'docs/daxin-map/member-pc-pages.md',
                'sha256': hashlib.sha256((ROOT / 'docs/daxin-map/member-pc-pages.md').read_bytes()).hexdigest(),
            },
        ],
        'run_dir': str(run_dir.relative_to(ROOT)), 'games': {}, 'dobet_events': [],
    }
    browser = ctx = page = playwright = None
    logged = False
    abort = False
    locked = True
    try:
        playwright = sync_playwright().start()
        browser, ctx, page = rec.login_flow(playwright, store, 'member', 'pc')
        logged = '/App/Index' in page.url
        result['login_passed'] = logged
        if not logged:
            raise RuntimeError('member login failed; no retry')
        def on_response(response):
            if '/Bet/DoBet' in response.url:
                result['dobet_events'].append({
                    'status': response.status, 'method': response.request.method,
                    'path': scrub_text(response.url.split('?')[0]),
                })
        page.on('response', on_response)
        already = existing_issue_games()
        for gid, contract in GAME_CONTRACTS.items():
            if gid in already:
                result['games'][str(gid)] = {'game_id': gid, 'status': '复用既有台账', 'steps': []}
                continue
            game, fr, abort = capture_game(page, store, gid, args.amount, args.execute, result['dobet_events'])
            result['games'][str(gid)] = game
            store.save_json('game-%s-result' % gid, game)
            store.save_json('result', result)
            if abort:
                result['abort_reason'] = '提交结果不确定或预算保护触发；停止后续游戏'
                break
            page.wait_for_timeout(4000)
        if args.execute and not abort:
            settlement_readback(page, store, result['games'], args.settlement_timeout)
        direct_games = [g for g in result['games'].values() if g['game_id'] in GAME_CONTRACTS]
        result['direct_bet_passed_count'] = sum(g.get('status') == '已实测' for g in direct_games)
        result['settled_count'] = sum(g.get('settlement_status') == '已结算' for g in direct_games)
        result['passed'] = len(direct_games) == 7 and result['direct_bet_passed_count'] == 7 and result['settled_count'] == 7
    except rec.EntryIpLocked as exc:
        result['exception'] = 'entry-ip-locked'
        print('ABORT entry IP locked; no retry', flush=True)
    except Exception as exc:
        result['exception'] = repr(exc)
        print('EXCEPTION', repr(exc), flush=True)
    finally:
        try:
            if logged and page is not None:
                rec.logout(page, store)
        except Exception:
            pass
        try:
            if ctx:
                ctx.close()
            if browser:
                browser.close()
        except Exception:
            pass
        try:
            if playwright:
                playwright.stop()
        except Exception:
            pass
        result['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        try:
            store.save_json('result', result)
            (run_dir / 'result.json').write_text(json.dumps(scrub(result), ensure_ascii=False, indent=2), encoding='utf-8')
        finally:
            if locked:
                release_lock()
        print('RESULT', json.dumps({
            'passed': result.get('passed'), 'exception': result.get('exception'),
            'direct_bet_passed_count': result.get('direct_bet_passed_count'),
            'settled_count': result.get('settled_count'), 'run_dir': result['run_dir'],
            'dobet_count': len(result['dobet_events']),
        }, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
