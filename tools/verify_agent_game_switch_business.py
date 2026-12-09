#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端带业务上下文的游戏切换验收。

与旧 game-switch 烟测的区别：
- 从非默认玩法切入，而不是默认页；
- 覆盖 9 个游戏全部 36 组两两组合，每组都验证“切出 + 切回”两个方向；
- 用每个游戏自己的 G.betnoMapping/G.marketTypeId 校验 DOM 每一行，检测跨游戏串数据；
- 校验玩法标签数量/名称结构随游戏类型正确重建；
- 记录期号、GameId/GameType、hash，检查切游戏后 hash 只保留模块级。
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'shared'))
import sim

DEFAULT_OUTDIR = ROOT / 'capture-evidence/local-verification/agent-game-switch-business'
BASE = local_sim_harness.base_url('agent')
MODULE_HASH = '#!monitor?subCompanyId=0'

GAME_IDS = [str(x) for x in sorted(sim.GAME_CONFIGS)]
GAME_TYPES = {str(k): int(v['GameType']) for k, v in sim.GAME_CONFIGS.items()}
GAME_NAMES = {str(k): v['GameName'] for k, v in sim.GAME_CONFIGS.items()}
GAME_TYPE_NAMES = {str(k): v['GameTypeName'] for k, v in sim.GAME_CONFIGS.items()}

TYPE_TABS = {
    1: ['冠亚和', '两面盘', '1-5', '6-10'],
    2: ['整合'],
    3: ['正码', '两面盘', '第一球', '第二球', '第三球', '第四球', '第五球', '第六球', '第七球', '第八球', '其他'],
    4: ['整合'],
}
DEFAULT_BLUEPRINT_GAME = {1: 2003, 2: 2103, 3: 2203, 4: 2301}
NONDEFAULT_TABS = {
    1: {'key': '1to5', 'nav_index': 2, 'label': '1-5', 'row_count': 80},
    3: {'key': 'first', 'nav_index': 2, 'label': '第一球', 'row_count': 37},
}


def load_default_expectations():
    out = {}
    for gtype, gid in DEFAULT_BLUEPRINT_GAME.items():
        fp = ROOT / ('shared/game-blueprints/game%d_GetPageInit.json' % gid)
        rows = json.loads(fp.read_text(encoding='utf-8'))['Data']['MainData']['OddsData']
        out[gtype] = {
            'source': str(fp),
            'row_count': len(rows),
            'betnos': set(str(int(r['BetNo'])) for r in rows),
            'markettypes': sorted(set(int(r['MarketTypeId']) for r in rows)),
        }
    return out


DEFAULT_EXPECT = load_default_expectations()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def as_int(value, default=None):
    try:
        return int(value)
    except Exception:
        return default


def norm_period(value):
    return re.sub(r'\D', '', str(value or ''))


def decoded_hash(value):
    return urllib.parse.unquote(value or '')


def module_level_hash_ok(value):
    return decoded_hash(value) == MODULE_HASH


def url_game_id(url):
    try:
        return (urllib.parse.parse_qs(urllib.parse.urlsplit(url or '').query).get('GameId') or [None])[0]
    except Exception:
        return None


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
        page.wait_for_timeout(2000)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def deep_state(fr):
    return fr.evaluate("""()=>{
      const rows=[...document.querySelectorAll('tr[name=betno]')];
      const bm = (window.G && G.betnoMapping) || {};
      const unknown = rows.map(r=>r.id).filter(id=>!bm[id]);
      const navs=[...document.querySelectorAll('.subnav a.item')].map((a,i)=>({i,text:(a.innerText||'').trim().split('\\n')[0].trim(),on:a.classList.contains('on')}));
      const activeIdx = navs.findIndex(x=>x.on);
      const monitorDict = (window.G && G.dict && G.dict.monitor) || {};
      const activeMeta = activeIdx >= 0 ? (monitorDict[activeIdx] || {}) : (monitorDict[0] || {});
      const moduleName = activeMeta.module || '';
      const groups = ((window.G && G.marketTypeId) || {})[moduleName] || [];
      const allowed = new Set();
      groups.forEach(g=>(g||[]).forEach(x=>allowed.add(Number(x))));
      const rowMts = rows.map(r=>Number(r.getAttribute('marketType') || r.getAttribute('markettype') || 0));
      const foreign = [...new Set(rowMts.filter(x=>x && !allowed.has(x)))].sort((a,b)=>a-b);
      const text = document.body ? document.body.innerText : '';
      return {
        url: location.href,
        gid: window.G && G.map ? (G.GameId||null) : (typeof GameId!=='undefined'?GameId:null),
        gtype: typeof GameType!=='undefined'?GameType:(window.Global&&Global.GameType),
        global_gid: window.Global?Global.GameId:null,
        global_gtype: window.Global?Global.GameType:null,
        row_count: rows.length,
        betnos: rows.map(r=>r.id),
        markettypes: [...new Set(rowMts.filter(Boolean))].sort((a,b)=>a-b),
        foreign_markettypes: foreign,
        unknown_betnos: unknown.slice(0,30),
        unknown_count: unknown.length,
        navs: navs,
        active_nav_index: activeIdx,
        active_module: moduleName,
        period: (document.getElementById('PeriodId')||{}).innerText||'',
        hash: location.hash,
        body_len: text.length,
        main_children: (document.getElementById('main')||{children:[]}).children.length,
        has_guanyahe_text: text.includes('冠亚和'),
        template_error: text.includes('Template Error'),
      }
    }""")


def shell_state(page, gid):
    return page.evaluate("""gid=>{
      const items=[...document.querySelectorAll('#lottery_list .item[domain]')];
      const x=items.find(el=>(el.getAttribute('domain')||'').includes('GameId='+gid));
      const moreBox=document.querySelector('.link-more');
      const inside=x?x.closest('.link-more'):null;
      return {
        found: !!x,
        active: !!(x && (x.className||'').split(/\\s+/).includes('active')),
        text: x ? (x.innerText||'').trim().replace(/\\s+/g,' ') : '',
        inside_more: !!inside,
        more_label: moreBox ? (((moreBox.querySelector('#more_game_name')||{}).textContent)||'').trim() : null,
        more_active: !!(moreBox && (moreBox.className||'').split(/\\s+/).includes('active')),
      }
    }""", str(gid))


def click_game(page, gid):
    sel = '#lottery_list .item[domain*="GameId=%s"]' % gid
    loc = page.locator(sel).first
    try:
        if not loc.count():
            return False, 'menu item missing'
        visible = False
        try:
            visible = loc.is_visible(timeout=500)
        except Exception:
            visible = False
        if not visible:
            more = page.locator('.link-more').first
            more.hover(timeout=1800)
            deadline = time.monotonic() + 2.5
            while time.monotonic() < deadline:
                try:
                    if loc.is_visible():
                        visible = True
                        break
                except Exception:
                    pass
                page.wait_for_timeout(100)
        if not visible:
            return False, 'menu item not visible after expanding more games'
        loc.click(timeout=3000)
        return True, None
    except Exception as exc:
        return False, str(exc)


def safe_deep_state(fr):
    try:
        return deep_state(fr), None
    except Exception as exc:
        return {}, str(exc)


def wait_game_state(page, gid, timeout_ms=7000):
    deadline = time.monotonic() + timeout_ms / 1000.0
    last = {}
    last_error = None
    while time.monotonic() < deadline:
        fr = frame(page)
        if fr and url_game_id(fr.url) == str(gid):
            st, err = safe_deep_state(fr)
            if err:
                last_error = err
            elif st:
                last = st
                if str(st.get('global_gid') or st.get('gid')) == str(gid) and st.get('row_count', 0) > 0 and st.get('navs'):
                    page.wait_for_timeout(260)
                    fr = frame(page)
                    if fr:
                        last, last_error = safe_deep_state(fr)
                    return last, last_error, False
        page.wait_for_timeout(120)
    if last_error and 'wait_error' not in last:
        last['wait_error'] = last_error
    last['wait_timeout'] = True
    return last, last_error, True


def wait_rows(fr, want_count, timeout_ms=4500):
    deadline = time.monotonic() + timeout_ms / 1000.0
    last = {}
    while time.monotonic() < deadline:
        st, err = safe_deep_state(fr)
        if st:
            last = st
            if st.get('row_count') == want_count:
                time.sleep(0.18)
                st, err = safe_deep_state(fr)
                return st or last, err, False
        time.sleep(0.12)
    last['wait_timeout'] = True
    return last, None, True


def current_frame_game_id(page):
    fr = frame(page)
    if not fr:
        return None
    st, _ = safe_deep_state(fr)
    value = st.get('global_gid') or st.get('gid')
    return str(value) if value not in (None, '') else None


def period_candidates(gid, start_ts, end_ts):
    out = set()
    for base in (start_ts, end_ts, time.time()):
        for offset in (-1.0, 0.0, 1.0):
            try:
                out.add(str(sim.period_info(ts=base + offset, game_id=int(gid))['period_no']))
            except Exception:
                pass
    return sorted(out)


def shell_check(gid, shell):
    if not shell.get('found') or not shell.get('active'):
        return False
    if str(gid) == '2301':
        return bool(shell.get('inside_more') and shell.get('more_active') and shell.get('more_label') == GAME_NAMES[str(gid)])
    return bool((not shell.get('inside_more')) and (not shell.get('more_active')) and shell.get('more_label') in (None, '', '更多游戏'))


def assess_business_state(st, gid, shell, start_ts, end_ts, expect_default=True):
    gtype = GAME_TYPES[str(gid)]
    exp = DEFAULT_EXPECT[gtype]
    period = norm_period(st.get('period'))
    digits = int(sim.game_config(int(gid))['PeriodDigits'])
    row_betnos = set(str(x) for x in (st.get('betnos') or []))
    nav_labels = [x.get('text') for x in (st.get('navs') or [])]
    checks = {
        'frame_url_ok': url_game_id(st.get('url')) == str(gid),
        'gid_ok': str(st.get('global_gid') or st.get('gid')) == str(gid),
        'type_ok': as_int(st.get('global_gtype'), as_int(st.get('gtype'))) == gtype,
        'not_blank': bool(st.get('row_count', 0) > 0 and st.get('body_len', 0) > 400 and st.get('main_children', 0) > 0),
        'template_ok': not st.get('template_error'),
        'row_count_ok': st.get('row_count') == exp['row_count'],
        'betno_set_ok': row_betnos == exp['betnos'],
        'unknown_betno_ok': st.get('unknown_count') == 0,
        'foreign_markettype_ok': not st.get('foreign_markettypes'),
        'nav_labels_ok': nav_labels == TYPE_TABS[gtype],
        'period_digits_ok': len(period) == 8 + digits,
        'period_ok': period in period_candidates(gid, start_ts, end_ts),
        'hash_module_only': module_level_hash_ok(st.get('hash')),
        'shell_active_ok': shell_check(gid, shell or {}),
    }
    if expect_default:
        checks['default_tab_active'] = st.get('active_nav_index') == 0
    return checks


def first_failure_keys(checks):
    return sorted(k for k, v in (checks or {}).items() if not v)


def screenshot_frame(page, outdir, name, entry):
    if not frame(page):
        return None
    fp = outdir / name
    try:
        page.screenshot(path=str(fp), full_page=False)
        entry['screenshot'] = str(fp)
        return str(fp)
    except Exception as exc:
        entry['screenshot_error'] = str(exc)
        return None


def switch_game(page, gid, role, seq, outdir, page_errors, pair=None, source_context='module_default'):
    start_ts = time.time()
    del page_errors[:]
    clicked, click_error = click_game(page, gid)
    st, wait_error, timed_out = wait_game_state(page, gid)
    end_ts = time.time()
    shell = {}
    try:
        shell = shell_state(page, gid)
    except Exception as exc:
        shell = {'probe_error': str(exc)}
    checks = assess_business_state(st, gid, shell, start_ts, end_ts, expect_default=True)
    checks['clicked'] = bool(clicked)
    checks['wait_ready'] = not timed_out
    passed = all(checks.values()) and not page_errors
    leg = {
        'seq': seq,
        'role': role,
        'pair': pair,
        'target': str(gid),
        'game_name': GAME_NAMES[str(gid)],
        'game_type': GAME_TYPES[str(gid)],
        'game_type_name': GAME_TYPE_NAMES[str(gid)],
        'source_context': source_context,
        'clicked': clicked,
        'click_error': click_error,
        'wait_error': wait_error,
        'wait_timeout': timed_out,
        'state': st,
        'shell': shell,
        'decoded_hash': decoded_hash(st.get('hash')),
        'period_candidates': period_candidates(gid, start_ts, end_ts),
        'checks': checks,
        'failed_checks': first_failure_keys(checks),
        'pageerrors': list(page_errors),
        'passed': bool(passed),
    }
    if (not passed) or str(gid) not in getattr(switch_game, '_canonical_shots', set()):
        name = ('fail-%03d-to-%s.png' % (seq, gid)) if not passed else ('game-%s.png' % gid)
        if screenshot_frame(page, outdir, name, leg):
            if passed:
                switch_game._canonical_shots.add(str(gid))
    return leg


def probe_nondefault_entry(page, gid, seq, outdir, page_errors):
    gtype = GAME_TYPES[str(gid)]
    spec = NONDEFAULT_TABS.get(gtype)
    if not spec:
        fr = frame(page)
        st, err = safe_deep_state(fr) if fr else ({}, 'ifr_main missing')
        nav_labels = [x.get('text') for x in (st.get('navs') or [])]
        passed = bool(fr and nav_labels == TYPE_TABS[gtype] and st.get('row_count', 0) > 0 and not st.get('template_error'))
        return {
            'seq': seq,
            'game': str(gid),
            'game_type': gtype,
            'applicable': False,
            'reason': '该游戏类型 monitor 只有一个“整合”玩法标签，无非默认子玩法；按默认整合视图检查',
            'state': st,
            'state_error': err,
            'nav_labels': nav_labels,
            'passed': passed,
        }

    start_ts = time.time()
    del page_errors[:]
    entry = {
        'seq': seq,
        'game': str(gid),
        'game_type': gtype,
        'applicable': True,
        'tab': spec,
    }
    fr = frame(page)
    if not fr:
        entry.update({'passed': False, 'error': 'ifr_main missing'})
        return entry
    click_error = None
    try:
        navs = fr.locator('.subnav a.item')
        if navs.count() <= spec['nav_index']:
            click_error = 'subnav index %s missing' % spec['nav_index']
        else:
            navs.nth(spec['nav_index']).click()
    except Exception as exc:
        click_error = str(exc)
    st, wait_error, timed_out = wait_rows(fr, spec['row_count'])
    end_ts = time.time()
    nav_labels = [x.get('text') for x in (st.get('navs') or [])]
    active_ok = st.get('active_nav_index') == spec['nav_index']
    hash_text = decoded_hash(st.get('hash'))
    checks = {
        'clicked': click_error is None,
        'wait_ready': not timed_out,
        'row_count_ok': st.get('row_count') == spec['row_count'],
        'active_tab_ok': active_ok,
        'tab_label_ok': nav_labels[spec['nav_index']] == spec['label'] if len(nav_labels) > spec['nav_index'] else False,
        'nav_labels_ok': nav_labels == TYPE_TABS[gtype],
        'submodule_hash_present': 'monitor.' in hash_text,
        'unknown_betno_ok': st.get('unknown_count') == 0,
        'foreign_markettype_ok': not st.get('foreign_markettypes'),
        'period_digits_ok': len(norm_period(st.get('period'))) == 8 + int(sim.game_config(int(gid))['PeriodDigits']),
        'period_ok': norm_period(st.get('period')) in period_candidates(gid, start_ts, end_ts),
        'template_ok': not st.get('template_error'),
        'not_blank': bool(st.get('row_count', 0) > 0 and st.get('body_len', 0) > 400 and st.get('main_children', 0) > 0),
    }
    entry.update({
        'click_error': click_error,
        'wait_error': wait_error,
        'wait_timeout': timed_out,
        'state': st,
        'decoded_hash': hash_text,
        'checks': checks,
        'failed_checks': first_failure_keys(checks),
        'pageerrors': list(page_errors),
        'passed': bool(all(checks.values()) and not page_errors),
    })
    screenshot_frame(page, outdir, 'entry-%s-%s.png' % (gid, spec['key']), entry)
    return entry


def matrix_pairs(game_ids=None):
    ids = list(game_ids or GAME_IDS)
    return [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]]


def pair_key(a, b):
    return '%s-%s' % (a, b)


def open_monitor(page):
    try:
        page.locator('text=即时注单').first.click(timeout=2500)
        page.wait_for_timeout(1800)
        return True
    except Exception:
        return False


def run_matrix(outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    switch_game._canonical_shots = set()
    result = {
        'meta': {
            'generated_at': now_iso(),
            'base': BASE,
            'scope': '9 游戏全部 36 组两两组合；每组切出+切回；多玩法游戏先进入非默认玩法再切出',
            'games': [{'id': gid, 'name': GAME_NAMES[gid], 'type': GAME_TYPES[gid], 'type_name': GAME_TYPE_NAMES[gid]} for gid in GAME_IDS],
        },
        'entries': [],
        'legs': [],
        'pairs': {},
        'errors': [],
    }
    page_errors = []
    seq = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1650, 'height': 950}).new_page()
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        login(page)
        result['meta']['monitor_menu_clicked'] = open_monitor(page)
        initial_state, initial_wait_error, initial_timed_out = wait_game_state(page, '2001')
        result['meta']['initial_monitor_ready'] = not initial_timed_out
        if initial_wait_error:
            result['meta']['initial_wait_error'] = initial_wait_error

        current = '2001'
        for i, a in enumerate(GAME_IDS):
            if current != a:
                seq += 1
                leg = switch_game(page, a, 'position', seq, outdir, page_errors)
                result['legs'].append(leg)
                current = str((leg['state'].get('global_gid') or leg['state'].get('gid') or a))

            seq += 1
            entry = probe_nondefault_entry(page, a, seq, outdir, page_errors)
            result['entries'].append(entry)

            for pos, b in enumerate(GAME_IDS[i + 1:]):
                actual = current_frame_game_id(page) or ''
                if actual != a:
                    seq += 1
                    leg = switch_game(page, a, 'repair-position', seq, outdir, page_errors)
                    result['legs'].append(leg)
                    current = str((leg['state'].get('global_gid') or leg['state'].get('gid') or a))

                key = pair_key(a, b)
                result['pairs'].setdefault(key, {})
                source_context = 'nondefault_entry' if pos == 0 and entry.get('applicable') else 'module_default'
                seq += 1
                out_leg = switch_game(page, b, 'pair_out', seq, outdir, page_errors, pair=key, source_context=source_context)
                result['legs'].append(out_leg)
                result['pairs'][key]['out'] = {'seq': out_leg['seq'], 'passed': out_leg['passed'], 'failed_checks': out_leg['failed_checks']}

                seq += 1
                back_leg = switch_game(page, a, 'pair_return', seq, outdir, page_errors, pair=key, source_context='return_to_base')
                result['legs'].append(back_leg)
                result['pairs'][key]['return'] = {'seq': back_leg['seq'], 'passed': back_leg['passed'], 'failed_checks': back_leg['failed_checks']}
                result['pairs'][key]['passed'] = bool(out_leg['passed'] and back_leg['passed'])
                current = str((back_leg['state'].get('global_gid') or back_leg['state'].get('gid') or a))

        try:
            browser.close()
        except Exception:
            pass

    pair_legs = [x for x in result['legs'] if x.get('role') in ('pair_out', 'pair_return')]
    support_legs = [x for x in result['legs'] if x.get('role') not in ('pair_out', 'pair_return')]
    failed_pairs = sorted(k for k, v in result['pairs'].items() if not v.get('passed'))
    games_seen = sorted(set(x['target'] for x in pair_legs if x.get('passed')))
    result['coverage'] = {
        'game_count': len(GAME_IDS),
        'unordered_pair_count': len(GAME_IDS) * (len(GAME_IDS) - 1) // 2,
        'covered_pair_count': len(result['pairs']),
        'pair_transition_count': len(pair_legs),
        'support_transition_count': len(support_legs),
        'all_pairs_covered': len(result['pairs']) == len(GAME_IDS) * (len(GAME_IDS) - 1) // 2,
        'all_pairs_passed': not failed_pairs,
        'failed_pairs': failed_pairs,
        'games_with_passing_pair_render': games_seen,
        'all_games_seen_passing': len(games_seen) == len(GAME_IDS),
    }
    result['passed'] = bool(
        result['coverage']['all_pairs_covered']
        and result['coverage']['all_pairs_passed']
        and all(x.get('passed') for x in result['entries'])
        and all(x.get('passed') for x in support_legs)
    )
    (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    failed_legs = [x for x in result['legs'] if not x.get('passed')]
    failed_entries = [x for x in result['entries'] if not x.get('passed')]
    print(json.dumps({
        'passed': result['passed'],
        'coverage': result['coverage'],
        'entries': [{'game': x.get('game'), 'applicable': x.get('applicable'), 'passed': x.get('passed'), 'failed_checks': x.get('failed_checks')} for x in result['entries']],
        'failed_entries': [{'game': x.get('game'), 'failed_checks': x.get('failed_checks'), 'error': x.get('error') or x.get('click_error')} for x in failed_entries],
        'failed_leg_count': len(failed_legs),
        'failed_legs': [{
            'seq': x['seq'], 'role': x['role'], 'pair': x.get('pair'), 'target': x['target'],
            'failed_checks': x['failed_checks'], 'hash': x.get('decoded_hash'),
            'row_count': x.get('state', {}).get('row_count'), 'period': x.get('state', {}).get('period'),
            'pageerrors': x.get('pageerrors', [])[:2], 'click_error': x.get('click_error'),
        } for x in failed_legs[:20]],
        'evidence': str(outdir / 'result.json'),
    }, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description='代理端 9 游戏两两切换业务验收')
    parser.add_argument('--outdir', default=str(DEFAULT_OUTDIR))
    args = parser.parse_args(argv)
    return run_matrix(Path(args.outdir))


if __name__ == '__main__':
    sys.exit(main())
