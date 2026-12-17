#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1542：会员真实站偏好写响应（游戏排序、PC/H5 快选），写后恢复。

凭据只经 real_evidence_capture.login_flow 从 secrets 读取。
不下注、不改密、不碰管理端。证据落盘前去掉令牌和会话号。
"""
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

import real_evidence_capture as rec

ROOT = Path('/opt/workspaces/other-project')
MODE = os.environ.get('RIZ1542_MODE', 'pc-sort-chain')
STEP = (
    'finish-h5-layout2-quickselect-save-reread-restore'
    if MODE == 'h5-layout2'
    else 'finish-pc-sort-save-reload-cold-restore-chain'
)
OUT = (
    ROOT
    / 'capture-evidence/local-verification/coordinator/RIZ-1542'
    / STEP
)
WRITE_MARKS = (
    'SetMemberGameSort',
    'UnMemberGameSort',
    'UpdateMemberQuickSelect',
    '/Bet/DoBet',
    'ChangePassword',
)
# 首轮保存已落到真实站：2002 被拖到首位，2301 被取消显示。原排序是平台默认。
ORIGINAL_ROWS = [
    [2001, True], [2002, True], [2003, True], [2102, True], [2103, True],
    [2202, True], [2203, True], [2300, True], [2301, True],
]
DIRTY_ROWS = [
    [2002, True], [2001, True], [2003, True], [2102, True], [2103, True],
    [2202, True], [2203, True], [2300, True], [2301, False],
]
HOOK_JS = r'''() => {
  if (!window.G || !G.post) return 'no-g';
  if (G.post.__pref) return 'already';
  const orig = G.post;
  function hooked(opts) {
    opts = opts || {};
    const url = String(opts.url || '');
    if (/SetMemberGameSort|UnMemberGameSort|UpdateMemberQuickSelect/.test(url)) {
      const userSuccess = opts.success;
      opts.success = function(data) {
        let status = null;
        try { status = data && data.Status; } catch (err) {}
        const payload = JSON.stringify({url: url, status: status});
        try { sessionStorage.setItem('prefWriteMarker', payload); } catch (err) {}
        try { console.info('PREFWRITE ' + payload); } catch (err) {}
        if (userSuccess) return userSuccess.apply(this, arguments);
      };
    }
    return orig.call(this, opts);
  }
  hooked.__pref = true;
  G.post = hooked;
  return 'hooked';
}'''


def safe_err(exc):
    text = str(exc).split('\n', 1)[0]
    text = re.sub(r'(?i)([?&](?:token|password|safecode)=)[^&\s]+', r'\1REDACTED', text)
    text = re.sub(r'\(S\([^)]*\)\)', '(S(REDACTED))', text)
    return text[:240]


def scrub_text(text):
    text = re.sub(r'(?i)([?&](?:Token|password|SafeCode|pwd)=)[^&\s"\']+', r'\1REDACTED', text)
    text = re.sub(
        r'(?i)("(?:token|password|safecode|pwd)"\s*:\s*")[^"]*"',
        r'\1REDACTED"',
        text,
    )
    text = re.sub(r'(?i)((?:window\.)?token\s*=\s*["\'])[^"\']+', r'\1REDACTED', text)
    text = re.sub(r'(?i)(TOKEN\s*=\s*")[^"]*"', r'\1REDACTED"', text)
    text = re.sub(r'("Data"\s*:\s*")[A-Fa-f0-9]{32,}"', r'\1REDACTED"', text)
    text = re.sub(r'\(S\([^)]*\)\)', '(S(REDACTED))', text)
    text = re.sub(r'(Info=)[A-Fa-f0-9]{16,}', r'\1REDACTED', text)
    return text


def scrub_tree(root):
    changed = 0
    for path in Path(root).rglob('*'):
        if not path.is_file():
            continue
        if path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.woff', '.woff2'}:
            continue
        data = path.read_bytes()
        if data.startswith((b'\x89PNG', b'\xff\xd8', b'GIF8', b'wOFF', b'RIFF')):
            continue
        if b'\0' in data[:1024]:
            continue
        text = data.decode('utf-8', errors='replace')
        new = scrub_text(text)
        if new != text:
            path.write_text(new, encoding='utf-8')
            changed += 1
    return changed


def install_headed_launch():
    from playwright.sync_api import BrowserType

    original = BrowserType.launch

    def launch(self, *args, **kwargs):
        if os.environ.get('DISPLAY'):
            kwargs['headless'] = False
        extra = list(kwargs.get('args') or [])
        if '--no-sandbox' not in extra:
            extra.append('--no-sandbox')
        kwargs['args'] = extra
        return original(self, *args, **kwargs)

    BrowserType.launch = launch


def step(res, name, passed=True, **detail):
    item = {'name': name, 'passed': bool(passed)}
    item.update(detail)
    res['steps'].append(item)
    try:
        print(('PASS' if passed else 'FAIL'), name, flush=True)
    except BrokenPipeError:
        pass
    return bool(passed)


def normalize_rows(rows):
    return [[int(item[0]), bool(item[1])] for item in (rows or [])]


MARK_SORT_JS = r'''() => {
  document.querySelectorAll('[data-pref-sort-layer]').forEach(el => el.removeAttribute('data-pref-sort-layer'));
  const layers = [...document.querySelectorAll('.layui-layer')];
  for (let i = layers.length - 1; i >= 0; i--) {
    const el = layers[i];
    const style = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    const text = (el.innerText || '').replace(/\s+/g, ' ').trim();
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    if (rect.width < 40 || rect.height < 40) continue;
    if (text.indexOf('选择显示游戏') !== 0) continue;
    if (!el.querySelector('.games-cb')) continue;
    el.setAttribute('data-pref-sort-layer', '1');
    return {
      boxes: el.querySelectorAll('.games-cb').length,
      w: Math.round(rect.width),
      h: Math.round(rect.height)
    };
  }
  return null;
}'''


def mark_sort_layer(page):
    try:
        return page.evaluate(MARK_SORT_JS)
    except Exception as exc:
        return {'error': safe_err(exc)}


def sort_layer(page):
    mark_sort_layer(page)
    return page.locator('.layui-layer[data-pref-sort-layer="1"]')


def sort_boxes(page):
    # 上一轮 #game_sort 后代选择器在弹层已经可见时仍抛 sort-dialog-not-visible。
    # 只认本次 evaluate 标出的可见「选择显示游戏」层。
    return sort_layer(page).locator('.game_sort, .games-cb')


def sort_ready(page):
    marked = mark_sort_layer(page)
    return bool(isinstance(marked, dict) and marked.get('boxes'))


def sort_census(page):
    try:
        return page.evaluate(
            '''() => {
              const pack = el => {
                const style = getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                return {
                  className: String(el.className || '').slice(0, 80),
                  boxes: el.querySelectorAll('.games-cb').length,
                  display: style.display,
                  visibility: style.visibility,
                  w: Math.round(rect.width),
                  h: Math.round(rect.height),
                  inLayer: !!el.closest('.layui-layer')
                };
              };
              const layers = [...document.querySelectorAll('.layui-layer')].slice(0, 4).map(el => {
                const style = getComputedStyle(el);
                const rect = el.getBoundingClientRect();
                return {
                  text: (el.innerText || '').replace(/\\s+/g, ' ').slice(0, 60),
                  display: style.display,
                  visibility: style.visibility,
                  w: Math.round(rect.width),
                  h: Math.round(rect.height),
                  boxes: el.querySelectorAll('.games-cb').length
                };
              });
              const btn = document.querySelector('#header .fn-game-sort');
              let button = null;
              if (btn) {
                const style = getComputedStyle(btn);
                const rect = btn.getBoundingClientRect();
                button = {
                  display: style.display,
                  visibility: style.visibility,
                  w: Math.round(rect.width),
                  h: Math.round(rect.height)
                };
              }
              return {
                gameSort: [...document.querySelectorAll('#game_sort')].map(pack),
                layers: layers,
                button: button,
                games: (window.Global && Global.ENABLE_GAMES) ? Global.ENABLE_GAMES.length : 0,
                hasDialog: !!(window.jQuery && jQuery.dialog),
                hasLayer: typeof layer !== 'undefined'
              };
            }'''
        )
    except Exception as exc:
        return {'error': safe_err(exc)}


def sort_box(page):
    mark_sort_layer(page)
    options = (
        '.layui-layer[data-pref-sort-layer="1"] .game_sort',
        '.layui-layer .game_sort',
        '.layui-layer #game_sort',
        '#game_sort',
    )
    trace = []
    for sel in options:
        loc = page.locator(sel)
        try:
            total = loc.count()
        except Exception as exc:
            trace.append({'sel': sel, 'error': safe_err(exc)})
            continue
        trace.append({'sel': sel, 'count': total})
        for index in range(total - 1, -1, -1):
            item = loc.nth(index)
            try:
                boxes = item.locator('.games-cb').count()
            except Exception as exc:
                trace.append({'sel': sel, 'index': index, 'error': safe_err(exc)})
                continue
            if boxes:
                trace.append({'sel': sel, 'index': index, 'boxes': boxes})
                sort_box.trace = trace
                return item
    sort_box.trace = trace
    raise RuntimeError('sort-dialog-not-visible')


def click_box(page, selector, timeout=4000):
    target = sort_box(page).locator(selector)
    try:
        target.click(timeout=timeout)
        return 'click'
    except Exception:
        target.click(timeout=timeout, force=True)
        return 'force'


def close_sort_dialog(page):
    for _ in range(4):
        if sort_boxes(page).count() == 0 and sort_layer(page).count() == 0:
            return True
        try:
            if sort_boxes(page).count():
                click_box(page, '.fn-close', 2000)
            else:
                sort_layer(page).last.locator('.fn-close, .layui-layer-close').first.click(timeout=2000)
        except Exception:
            return False
        page.wait_for_timeout(250)
    return sort_boxes(page).count() == 0 and sort_layer(page).count() == 0


def install_hook(target):
    try:
        return target.evaluate(HOOK_JS)
    except Exception as exc:
        return safe_err(exc)


def storage_marker(target):
    try:
        raw = target.evaluate(
            '''() => {
              let raw = '';
              try {
                raw = sessionStorage.getItem('prefWriteMarker') || '';
                if (raw) sessionStorage.removeItem('prefWriteMarker');
              } catch (err) {}
              return raw;
            }'''
        )
    except Exception:
        return None
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return {'status': None}


def wait_marker(target, res, timeout=6):
    start = len(res.get('markers') or [])
    deadline = time.time() + timeout
    while time.time() < deadline:
        markers = res.get('markers') or []
        if len(markers) > start:
            return markers[-1]
        stored = storage_marker(target)
        if stored:
            return stored
        try:
            target.wait_for_timeout(200)
        except Exception:
            break
    markers = res.get('markers') or []
    if len(markers) > start:
        return markers[-1]
    return storage_marker(target)


def summarize_response(response):
    path = urlsplit(response.url).path
    path = path.split(')')[-1]
    item = {
        'path': path[-90:],
        'http': response.status,
        'method': response.request.method,
    }
    try:
        payload = json.loads(response.text())
    except Exception:
        item['json'] = False
        return item
    item['json'] = True
    item['status'] = payload.get('Status')
    data = payload.get('Data')
    if isinstance(data, str):
        item['data'] = scrub_text(data)[:160]
    elif isinstance(data, dict):
        item['data_keys'] = sorted(data.keys())[:16]
    elif isinstance(data, list):
        item['data_len'] = len(data)
    return item


def arm(page, res):
    def on_response(response):
        path = urlsplit(response.url).path
        if not any(mark in path for mark in WRITE_MARKS):
            return
        try:
            res['writes'].append(summarize_response(response))
        except Exception as exc:
            res['writes'].append({'path': 'unreadable', 'error': safe_err(exc)})

    def on_console(msg):
        try:
            text = msg.text or ''
        except Exception:
            return
        if not text.startswith('PREFWRITE '):
            return
        try:
            res.setdefault('markers', []).append(json.loads(text[9:]))
        except Exception:
            res.setdefault('markers', []).append({'status': None})

    page.on('response', on_response)
    page.on('console', on_console)


def write_count(res):
    return len(res['writes'])


def close_notices(page):
    for _ in range(3):
        try:
            if sort_ready(page):
                return
            layer = page.locator('.layui-layer:visible')
            if not layer.count():
                return
            text = layer.first.inner_text()[:120]
        except Exception:
            return
        if any(word in text for word in ('退出', '重置', '注单', '密码', '保存成功')):
            return
        try:
            page.locator(
                '.layui-layer:visible .layui-layer-close1, .layui-layer:visible .layui-layer-btn0'
            ).first.click(timeout=1000)
        except Exception:
            return
        page.wait_for_timeout(250)


def session_alive(page):
    try:
        if page.is_closed():
            return False
        if page.locator('input[name="password"]').count():
            return False
        return page.locator('#lottery_list .item[domain]').count() > 0
    except Exception:
        return False


def wait_shell(page, timeout=25):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if session_alive(page):
            return True
        page.wait_for_timeout(400)
    return session_alive(page)


def nav_state(page):
    return page.evaluate(
        '''() => {
          const pack = el => ({
            id: Number(el.id || 0),
            text: (el.innerText || '').trim().slice(0, 24)
          });
          const top = [...document.querySelectorAll('#lottery_list > a.item[domain]')].map(pack);
          const more = [...document.querySelectorAll('.link-more .item[domain]')].map(pack);
          return {top, more};
        }'''
    )


def nav_ids(state):
    if not isinstance(state, dict):
        return []
    return [item['id'] for item in (state.get('top') or [])] + [item['id'] for item in (state.get('more') or [])]


def checked_ids(rows):
    return [gid for gid, checked in (rows or []) if checked]


def wait_nav(page, wanted, timeout=6):
    deadline = time.time() + timeout
    last = {'top': [], 'more': []}
    while time.time() < deadline:
        last = nav_state(page)
        if nav_ids(last) == wanted:
            return last, True
        page.wait_for_timeout(300)
    return last, nav_ids(last) == wanted


def try_drag(page, baseline):
    src = sort_box(page).locator('.game-item-div').nth(1)
    dst = sort_box(page).locator('.game-item-div').nth(0)
    errors = []
    try:
        src.drag_to(dst, timeout=4000)
        page.wait_for_timeout(350)
        if read_rows(page) != baseline:
            return True, errors
    except Exception as exc:
        errors.append(safe_err(exc))
    try:
        box1 = src.bounding_box()
        box2 = dst.bounding_box()
        if box1 and box2:
            page.mouse.move(box1['x'] + box1['width'] / 2, box1['y'] + min(14, box1['height'] / 2))
            page.mouse.down()
            page.mouse.move(box2['x'] + box2['width'] / 2, box2['y'] + 6, steps=20)
            page.mouse.up()
            page.wait_for_timeout(350)
            if read_rows(page) != baseline:
                return True, errors
    except Exception as exc:
        errors.append(safe_err(exc))
    return False, errors


def open_sort_once(page):
    close_notices(page)
    try:
        page.set_viewport_size({'width': 1800, 'height': 1000})
    except Exception:
        pass
    try:
        page.wait_for_function(
            '''() => !!(window.jQuery && window.layer && window.G && window.Global
              && Global.ENABLE_GAMES && Global.ENABLE_GAMES.length
              && document.querySelector('#tpl_game_sort')
              && document.querySelector('#header .fn-game-sort'))''',
            timeout=15000,
        )
    except Exception:
        pass
    clicked = 'not-tried'
    if not sort_ready(page):
        try:
            # 与已打开过弹层的那次相同：点顶栏「设置」，不另调 $.dialog。
            page.locator('#header .fn-game-sort').click(timeout=8000)
            clicked = 'header-click'
        except Exception as exc:
            clicked = 'header-click-failed:' + safe_err(exc)
    deadline = time.time() + 8
    while time.time() < deadline and not sort_ready(page):
        page.wait_for_timeout(200)
    if not sort_ready(page):
        try:
            page.evaluate(
                '''() => {
                  const el = document.querySelector('#header .fn-game-sort');
                  if (!el) throw new Error('sort-button-missing');
                  el.click();
                }'''
            )
            clicked += '+js-click'
        except Exception as exc:
            clicked += '|js-failed:' + safe_err(exc)
        deadline = time.time() + 5
        while time.time() < deadline and not sort_ready(page):
            page.wait_for_timeout(200)
    census = sort_census(page)
    census['clicked'] = clicked
    census['mark'] = mark_sort_layer(page)
    css = {}
    for sel in ('.layui-layer #game_sort', '.layui-layer #game_sort .games-cb', '.layui-layer'):
        try:
            css[sel] = page.locator(sel).count()
        except Exception as exc:
            css[sel] = 'err:' + safe_err(exc)
    census['css'] = css
    open_sort.last_census = census
    if not sort_ready(page):
        try:
            (OUT / 'shots').mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(OUT / 'shots' / 'sort-dialog-missing.png'))
        except Exception:
            pass
        try:
            (OUT / 'sort-census.json').write_text(
                json.dumps(census, ensure_ascii=False, indent=2) + '\n',
                encoding='utf-8',
            )
        except Exception:
            pass
        raise RuntimeError('sort-dialog-not-visible')
    box = sort_box(page)
    box.locator('.games-cb').first.wait_for(state='attached', timeout=8000)
    page.wait_for_timeout(300)
    try:
        shot = OUT / 'shots' / 'sort-dialog-open.png'
        if not shot.exists():
            shot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(shot))
    except Exception:
        pass
    return box


def open_sort(page):
    attempts = []
    last_error = None
    for attempt in range(1, 4):
        try:
            box = open_sort_once(page)
            box.locator('.games-cb').first.wait_for(state='attached', timeout=2500)
            attempts.append({'attempt': attempt, 'passed': True})
            open_sort.last_census = getattr(open_sort_once, 'last_census', None)
            open_sort.attempts = attempts
            return box
        except Exception as exc:
            last_error = exc
            attempts.append({'attempt': attempt, 'passed': False, 'error': safe_err(exc)})
            open_sort.last_census = getattr(open_sort_once, 'last_census', None)
            open_sort.attempts = attempts
            if not session_alive(page):
                raise
            page.wait_for_timeout(600)
    raise last_error


def read_rows(page):
    rows = sort_box(page).locator('.games-cb').evaluate_all(
        '''items => items.map(el => [
          Number(el.getAttribute('Gameid') || el.getAttribute('GameId') || 0),
          !!el.checked
        ])'''
    )
    return normalize_rows(rows)


def click_move(page, index, direction):
    row = sort_box(page).locator('.game-item-div').nth(index)
    try:
        row.locator('.fn-move%s' % direction).click(timeout=4000)
    except Exception:
        row.locator('.fn-move%s' % direction).click(timeout=4000, force=True)
    page.wait_for_timeout(350)


def toggle_game(page, gid):
    return sort_box(page).evaluate(
        '''(root, gid) => {
          const boxes = [...root.querySelectorAll('.games-cb')];
          const el = boxes.find(item => Number(item.getAttribute('Gameid') || item.getAttribute('GameId')) === gid);
          if (!el) return {found: false};
          const before = !!el.checked;
          const checkedCount = boxes.filter(item => item.checked).length;
          if (before && checkedCount <= 1) return {found: true, changed: false, reason: 'last-visible'};
          el.click();
          return {found: true, changed: true, before, after: !!el.checked};
        }''',
        gid,
    )


def confirm_dialog(page, text):
    dialog = page.locator('.layui-layer-dialog:visible').filter(has_text=text)
    dialog.last.wait_for(state='visible', timeout=8000)
    button = dialog.last.locator('.layui-layer-btn0')
    try:
        button.click(timeout=4000)
    except Exception:
        button.click(timeout=4000, force=True)


def dismiss_alert(page):
    try:
        vant = page.locator('.van-dialog:visible')
        if vant.count():
            vant.get_by_text('确认', exact=True).first.click(timeout=2000)
            page.wait_for_timeout(300)
            return
    except Exception:
        pass
    try:
        dialog = page.locator('.layui-layer-dialog:visible')
        if dialog.count():
            dialog.locator('.layui-layer-btn0').first.click(timeout=2000)
            page.wait_for_timeout(300)
    except Exception:
        pass


def dismiss_everywhere(page):
    frames = [page]
    try:
        frames.extend(frame for frame in page.frames if frame != page.main_frame)
    except Exception:
        pass
    for frame in frames:
        dismiss_alert(frame)


def submit_sort(page, res, kind):
    before = write_count(res)
    summary = {'path': kind, 'hook': install_hook(page)}
    try:
        with page.expect_response(
            lambda response: kind in response.url and response.request.method == 'POST',
            timeout=20000,
        ) as pending:
            if kind == 'UnMemberGameSort':
                confirm_dialog(page, '确定要重置')
            else:
                click_box(page, 'input[type=submit]', 5000)
        summary.update(summarize_response(pending.value))
    except PlaywrightTimeoutError:
        summary['timeout'] = True
    except Exception as exc:
        summary['error'] = safe_err(exc)
    # 成功回调会 location.reload()，响应体经常来不及读取。状态在刷新前记到控制台和 sessionStorage。
    marker = wait_marker(page, res, 6)
    try:
        page.wait_for_load_state('domcontentloaded', timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(800)
    wait_shell(page, 20)
    close_notices(page)
    if not marker:
        marker = storage_marker(page)
    if marker and marker.get('status') is not None:
        summary['status'] = marker.get('status')
        summary['marker'] = True
        summary['json'] = True
    summary['new_writes'] = write_count(res) - before
    return summary


def arrange_rows(page, desired):
    for index, (gid, checked) in enumerate(desired):
        for _ in range(12):
            current = read_rows(page)
            ids = [item[0] for item in current]
            if gid not in ids:
                return False
            found = ids.index(gid)
            if found == index:
                break
            click_move(page, found, 'up' if found > index else 'down')
        else:
            return False
        sort_box(page).evaluate(
            '''(root, pair) => {
              const gid = pair[0];
              const checked = pair[1];
              const el = [...root.querySelectorAll('.games-cb')].find(item =>
                Number(item.getAttribute('Gameid') || item.getAttribute('GameId')) === gid);
              if (!el) return;
              if (!!el.checked !== !!checked) el.click();
            }''',
            [gid, checked],
        )
        page.wait_for_timeout(120)
    return read_rows(page) == desired


def frame_with(page, selector):
    for frame in page.frames:
        try:
            if frame.locator(selector).count():
                return frame
        except Exception:
            continue
    return None


def personal_from_payload(payload):
    if not isinstance(payload, dict):
        return {'status': None, 'catalog': None, 'selected': None, 'rows': [], 'data_type': type(payload).__name__}
    data = payload.get('Data')
    data_type = type(data).__name__
    if isinstance(data, str):
        text = data.strip()
        if text[:1] in '{[':
            try:
                data = json.loads(text)
            except Exception:
                data = None
        else:
            data = None
    if not isinstance(data, dict):
        return {
            'status': payload.get('Status'),
            'catalog': None,
            'selected': None,
            'rows': [],
            'data_type': data_type,
        }
    raw_rows = data.get('MemberQuickSelectList') or []
    rows = []
    selected = []
    if isinstance(raw_rows, list):
        for item in raw_rows:
            if not isinstance(item, dict):
                continue
            qid = int(item.get('QuickSelectId') or 0)
            checked = bool(item.get('IsSelected'))
            rows.append({
                'id': qid,
                'checked': checked,
                'name': str(item.get('Name') or '')[:32],
            })
            if checked and qid:
                selected.append(qid)
    return {
        'status': payload.get('Status'),
        'catalog': len(rows),
        'selected': selected,
        'rows': rows,
        'data_type': 'dict',
    }


def selection_from(api):
    if isinstance(api, dict) and api.get('status') == 1 and isinstance(api.get('selected'), list):
        return list(api['selected'])
    return None


def is_personal_response(response):
    return (
        'GetPersonalInfo' in response.url
        and response.request.method == 'GET'
        and response.status == 200
    )


def read_personal_response(response):
    try:
        return personal_from_payload(response.json())
    except Exception as exc:
        return {'status': None, 'selected': None, 'rows': [], 'error': safe_err(exc)}


def open_personal_info(page):
    close_sort_dialog(page)
    api = {'status': None, 'selected': None, 'rows': []}

    def click_info():
        page.evaluate(
            '''() => {
              const link = document.querySelector('#nav a[href="#!info"]')
                || document.querySelector('#nav a[href*="info"]');
              if (!link) return;
              if (window.jQuery) window.jQuery(link).click();
              else link.click();
            }'''
        )

    try:
        with page.expect_response(is_personal_response, timeout=20000) as pending:
            click_info()
            deadline = time.time() + 12
            while time.time() < deadline:
                if frame_with(page, 'input[name=quickselect]'):
                    break
                page.wait_for_timeout(300)
        api = read_personal_response(pending.value)
    except PlaywrightTimeoutError:
        api = {'status': None, 'selected': None, 'rows': [], 'error': 'personal-info-timeout'}
    except Exception as exc:
        api = {'status': None, 'selected': None, 'rows': [], 'error': safe_err(exc)}
    frame = frame_with(page, 'input[name=quickselect]')
    if frame and selection_from(api) is None:
        fetched = fetch_selected(frame)
        if selection_from(fetched) is not None:
            api = fetched
    return frame, api


def read_quickselect(frame):
    return frame.evaluate(
        '''() => [...document.querySelectorAll('input[name=quickselect]')].map(el => ({
          id: Number(el.value),
          checked: !!el.checked,
          name: ((el.closest('label') || el.parentElement || {}).innerText || '').trim().slice(0, 32)
        }))'''
    )


def set_quickselect(frame, selected_ids):
    frame.evaluate(
        '''ids => {
          const wanted = new Set(ids.map(Number));
          document.querySelectorAll('input[name=quickselect]').forEach(el => {
            const on = wanted.has(Number(el.value));
            if (!!el.checked !== on) el.click();
          });
        }''',
        selected_ids,
    )


def selected_ids(rows):
    return [row['id'] for row in rows if row.get('checked')]


def click_labeled_save(frame):
    form = frame.locator('form').filter(has=frame.locator('input[name="quickselect"]'))
    if form.count():
        submit = form.last.locator('input[type=submit][value="保存"]')
        if submit.count():
            submit.last.click(timeout=8000)
            return 'form-submit'
    role = frame.get_by_role('button', name='保存', exact=True)
    if role.count():
        role.last.click(timeout=8000)
        return 'role-button'
    labeled = frame.locator('button, .van-button').filter(has_text='保存')
    if labeled.count():
        labeled.last.click(timeout=8000)
        return 'van-button'
    raise RuntimeError('save-control-missing')


def save_quickselect(page, frame, res):
    before = write_count(res)
    summary = {'path': 'UpdateMemberQuickSelect', 'hook': install_hook(frame)}
    try:
        with page.expect_response(
            lambda response: 'UpdateMemberQuickSelect' in response.url and response.request.method == 'POST',
            timeout=20000,
        ) as pending:
            try:
                summary['control'] = click_labeled_save(frame)
            except Exception as exc:
                summary['click_error'] = safe_err(exc)
                raise
        summary.update(summarize_response(pending.value))
    except PlaywrightTimeoutError:
        summary['timeout'] = True
    except Exception as exc:
        summary['error'] = safe_err(exc)
    marker = wait_marker(frame, res, 4)
    page.wait_for_timeout(700)
    dismiss_everywhere(page)
    if not marker:
        marker = storage_marker(frame)
    if marker and marker.get('status') is not None:
        summary['status'] = marker.get('status')
        summary['marker'] = True
    summary['new_writes'] = write_count(res) - before
    return summary


def bet_quick_names(page):
    page.evaluate(
        '''() => {
          const link = document.querySelector('#nav a[name=index]');
          if (!link) return;
          if (window.jQuery) window.jQuery(link).click();
          else link.click();
        }'''
    )
    page.wait_for_timeout(1500)
    frame = frame_with(page, '#quickselect .fn-quickselect, #quickselect .item')
    if not frame:
        return {'frame': False, 'names': []}
    try:
        frame.evaluate(
            '''() => {
              if (window.G && G.util && G.util.setHash) G.util.setHash('#!liangm?link=liangm');
            }'''
        )
    except Exception:
        pass
    page.wait_for_timeout(1200)
    try:
        names = frame.evaluate(
            '''() => [...document.querySelectorAll('#quickselect .fn-quickselect, #quickselect .item')].map(el =>
              (el.innerText || el.getAttribute('name') || '').trim().slice(0, 32)).filter(Boolean)'''
        )
    except Exception as exc:
        return {'frame': True, 'error': safe_err(exc), 'names': []}
    return {'frame': True, 'names': names}


def fetch_selected(frame):
    try:
        payload = frame.evaluate(
            '''async () => {
              const path = location.pathname || '';
              const match = path.match(/^(\\/\\(S\\([^)]*\\)\\))/);
              const sid = match ? match[1] : ((typeof SESSIONID !== 'undefined' && SESSIONID) ? SESSIONID : '');
              const response = await fetch(sid + '/App/GetPersonalInfo', {
                headers: {'X-Requested-With': 'XMLHttpRequest'}
              });
              return await response.json();
            }'''
        )
    except Exception as exc:
        return {'status': None, 'selected': None, 'rows': [], 'error': safe_err(exc)}
    return personal_from_payload(payload)


def recover_previous_dirty(page, res):
    open_sort(page)
    current = read_rows(page)
    if current != DIRTY_ROWS:
        try:
            click_box(page, '.fn-close', 3000)
        except Exception:
            pass
        return
    click_box(page, '.fn-reset', 4000)
    summary = submit_sort(page, res, 'UnMemberGameSort')
    after = []
    extra = None
    if session_alive(page):
        open_sort(page)
        after = read_rows(page)
        if after != ORIGINAL_ROWS and arrange_rows(page, ORIGINAL_ROWS):
            extra = submit_sort(page, res, 'SetMemberGameSort')
            if session_alive(page):
                open_sort(page)
                after = read_rows(page)
        try:
            click_box(page, '.fn-close', 3000)
        except Exception:
            pass
    step(
        res,
        'pc_sort_recovered_previous_write',
        after == ORIGINAL_ROWS and summary.get('status') == 1,
        summary=summary,
        follow=extra,
    )


def do_sort(page, res, hold):
    if not wait_shell(page):
        step(res, 'pc_shell_ready', False)
        return
    step(res, 'pc_shell_ready', True)
    close_notices(page)
    recover_previous_dirty(page, res)
    if not session_alive(page):
        step(res, 'pc_sort_baseline', False, reason='shell-lost-after-recover')
        return
    baseline_nav = nav_state(page)
    open_sort(page)
    baseline = read_rows(page)
    hold['baseline_rows'] = baseline
    hold['baseline_nav'] = baseline_nav
    if baseline == DIRTY_ROWS:
        try:
            click_box(page, '.fn-close', 3000)
        except Exception:
            pass
        hold['baseline_rows'] = ORIGINAL_ROWS
        hold['sort_dirty'] = True
        step(res, 'pc_sort_baseline', False, reason='previous-write-still-present', count=len(baseline))
        return
    step(
        res,
        'pc_sort_baseline',
        len(baseline) >= 2,
        count=len(baseline),
        visible=sort_boxes(page).count(),
        nav_top=[item['id'] for item in baseline_nav['top']],
    )
    before_writes = write_count(res)
    dragged, drag_errors = try_drag(page, baseline)
    if drag_errors:
        res['drag_error'] = drag_errors[-1]
    step(res, 'pc_sort_drag_changes_dialog', dragged, note='cancel-phase')
    click_box(page, '.fn-close', 4000)
    page.wait_for_timeout(400)
    cancel_clean = write_count(res) == before_writes
    open_sort(page)
    after_cancel = read_rows(page)
    step(
        res,
        'pc_sort_cancel_keeps_baseline',
        cancel_clean and after_cancel == baseline,
        writes=write_count(res) - before_writes,
    )
    if not dragged:
        click_move(page, 1, 'up')
    else:
        try:
            sort_box(page).locator('.game-item-div').nth(1).drag_to(
                sort_box(page).locator('.game-item-div').nth(0), timeout=4000
            )
            page.wait_for_timeout(400)
        except Exception:
            click_move(page, 1, 'up')
    toggle = toggle_game(page, 2301)
    desired = read_rows(page)
    hold['desired_rows'] = desired
    step(res, 'pc_sort_dialog_edited', desired != baseline, toggle=toggle)
    summary = submit_sort(page, res, 'SetMemberGameSort')
    saved = summary.get('status') == 1
    hold['sort_dirty'] = bool(saved or summary.get('new_writes', 0))
    step(res, 'pc_sort_save_response', saved, summary=summary)
    if not saved:
        return
    refreshed, nav_ok = wait_nav(page, checked_ids(desired))
    open_sort(page)
    reopened = read_rows(page)
    click_box(page, '.fn-close', 4000)
    step(
        res,
        'pc_sort_reopen_matches_save',
        reopened == desired and nav_ok,
        rows_match=reopened == desired,
        nav_match=nav_ok,
        nav_top=[item['id'] for item in refreshed['top']],
        more=[item['id'] for item in refreshed['more']],
    )
    page.reload(wait_until='domcontentloaded', timeout=30000)
    wait_shell(page, 25)
    close_notices(page)
    refreshed, nav_ok = wait_nav(page, checked_ids(desired))
    open_sort(page)
    after_reload = read_rows(page)
    click_box(page, '.fn-close', 4000)
    step(
        res,
        'pc_sort_reload_matches_save',
        after_reload == desired and nav_ok,
        rows_match=after_reload == desired,
        nav_match=nav_ok,
        nav_top=[item['id'] for item in refreshed['top']],
        more=[item['id'] for item in refreshed['more']],
    )


def restore_sort(page, res, hold):
    baseline = hold.get('baseline_rows')
    if not baseline or not session_alive(page):
        return False
    open_sort(page)
    current = read_rows(page)
    if current == baseline:
        click_box(page, '.fn-close', 3000)
        base_nav = nav_ids(hold.get('baseline_nav') or {})
        restored_nav, nav_ok = wait_nav(page, base_nav or checked_ids(baseline))
        hold['sort_dirty'] = False
        step(
            res,
            'pc_sort_restored_baseline',
            nav_ok,
            already=True,
            nav_match=nav_ok,
            nav_top=[item['id'] for item in restored_nav['top']],
            more=[item['id'] for item in restored_nav['more']],
        )
        return True
    click_box(page, '.fn-reset', 4000)
    summary = submit_sort(page, res, 'UnMemberGameSort')
    step(res, 'pc_sort_reset_response', summary.get('status') == 1, summary=summary)
    if not session_alive(page):
        return False
    open_sort(page)
    after_reset = read_rows(page)
    if after_reset != baseline:
        arranged = arrange_rows(page, baseline)
        if not arranged:
            click_box(page, '.fn-close', 3000)
            step(res, 'pc_sort_restore_arranged', False)
            return False
        summary = submit_sort(page, res, 'SetMemberGameSort')
        step(res, 'pc_sort_restore_baseline_save', summary.get('status') == 1, summary=summary)
        if not session_alive(page):
            return False
        open_sort(page)
        after_reset = read_rows(page)
        click_box(page, '.fn-close', 3000)
    else:
        click_box(page, '.fn-close', 3000)
    matched = after_reset == baseline
    base_nav = nav_ids(hold.get('baseline_nav') or {})
    restored_nav, nav_ok = wait_nav(page, base_nav or checked_ids(baseline))
    if matched:
        hold['sort_dirty'] = False
    step(
        res,
        'pc_sort_restored_baseline',
        matched and nav_ok,
        rows_match=matched,
        nav_match=nav_ok,
        nav_top=[item['id'] for item in restored_nav['top']],
        more=[item['id'] for item in restored_nav['more']],
    )
    return matched


def do_pc_quickselect(page, res, hold):
    if not session_alive(page):
        step(res, 'pc_quickselect_session', False)
        return
    close_sort_dialog(page)
    before_bar = bet_quick_names(page)
    frame, _api = open_personal_info(page)
    rows = read_quickselect(frame) if frame else []
    step(res, 'pc_quickselect_catalog', bool(rows), count=len(rows))
    if not rows:
        res['pc_bet_bar_before'] = before_bar
        return
    selected = selected_ids(rows)
    hold['qs_baseline'] = selected
    target = next((row for row in rows if row['checked']), None)
    if not target:
        target = rows[0]
    target_id = target['id']
    set_quickselect(frame, [item for item in selected if item != target_id] if target['checked'] else selected + [target_id])
    desired = selected_ids(read_quickselect(frame))
    summary = save_quickselect(page, frame, res)
    hold['qs_dirty'] = summary.get('status') == 1 or summary.get('new_writes', 0) > 0
    step(res, 'pc_quickselect_save_response', summary.get('status') == 1, summary=summary, target=target_id)
    _frame, reread = open_personal_info(page)
    reread_ids = selection_from(reread)
    step(
        res,
        'pc_quickselect_reread',
        reread_ids is not None and sorted(reread_ids) == sorted(desired),
        catalog=reread.get('catalog'),
        selected_count=len(reread_ids or []),
        source='api' if reread_ids is not None else (reread.get('error') or reread.get('data_type')),
    )
    after_bar = bet_quick_names(page)
    res['pc_bet_bar'] = {
        'before_count': len(before_bar.get('names') or []),
        'after_count': len(after_bar.get('names') or []),
        'target_name': target.get('name'),
        'target_in_before': target.get('name') in (before_bar.get('names') or []),
        'target_in_after': target.get('name') in (after_bar.get('names') or []),
    }
    step(res, 'pc_quickselect_bet_bar_observed', True, **res['pc_bet_bar'])
    restore_quickselect(page, res, hold)


def restore_quickselect(page, res, hold):
    baseline = hold.get('qs_baseline')
    if baseline is None or not session_alive(page):
        return False
    frame, api = open_personal_info(page)
    if not frame:
        step(res, 'pc_quickselect_restore', False, reason='no-frame')
        return False
    current = selection_from(api)
    if current is None:
        current = selected_ids(read_quickselect(frame))
    if sorted(current) == sorted(baseline):
        hold['qs_dirty'] = False
        step(res, 'pc_quickselect_restore', True, already=True)
        return True
    set_quickselect(frame, baseline)
    summary = save_quickselect(page, frame, res)
    _frame, reread = open_personal_info(page)
    got = selection_from(reread)
    matched = got is not None and sorted(got) == sorted(baseline)
    if matched and summary.get('status') == 1:
        hold['qs_dirty'] = False
    step(res, 'pc_quickselect_restore', matched and summary.get('status') == 1, summary=summary)
    return matched


def h5_surface(page):
    return page.evaluate(
        '''() => ({
          path: location.pathname,
          app: (document.querySelector('#app') || {}).className || '',
          menu: document.querySelectorAll('.ico_menu').length,
          password: document.querySelectorAll('input[name=password]').length,
          text: (document.body.innerText || '').replace(/\\s+/g, ' ').slice(0, 180)
        })'''
    )


def open_h5_config(page):
    api = {'status': None, 'selected': None, 'rows': []}
    for _ in range(2):
        clicked = False
        for scope in [page] + [frame for frame in page.frames if frame != page.main_frame]:
            try:
                menu = scope.locator('.ico_menu:visible')
                if menu.count():
                    menu.first.click(timeout=3000)
                    clicked = True
                    page.wait_for_timeout(500)
                    break
            except Exception:
                continue
        if not clicked:
            try:
                page.locator('.ico_menu').first.click(timeout=2000)
            except Exception:
                pass
        try:
            with page.expect_response(is_personal_response, timeout=12000) as pending:
                page.get_by_text('快选配置', exact=True).first.click(timeout=4000)
            api = read_personal_response(pending.value)
        except PlaywrightTimeoutError:
            api = {'status': None, 'selected': None, 'rows': [], 'error': 'personal-info-timeout'}
        except Exception as exc:
            api = {'status': None, 'selected': None, 'rows': [], 'error': safe_err(exc)}
            continue
        page.wait_for_timeout(800)
        for frame in page.frames:
            try:
                if frame.locator('.quickselect .item, input[name=quickselect]').count():
                    if selection_from(api) is None:
                        fetched = fetch_selected(frame)
                        if selection_from(fetched) is not None:
                            api = fetched
                    return frame, api
            except Exception:
                continue
    return None, api


def read_h5_items(frame):
    try:
        boxes = frame.locator('input[name=quickselect]').count()
    except Exception:
        boxes = 0
    if boxes:
        return read_quickselect(frame)
    return frame.evaluate(
        '''() => [...document.querySelectorAll('.quickselect .item')].map(el => ({
          id: Number(el.getAttribute('data-id') || el.getAttribute('value') || 0),
          checked: /selected/.test(el.className || ''),
          name: (el.innerText || '').trim().slice(0, 32)
        }))'''
    )


def set_h5_layout(page, target):
    current = page.locator('#app').get_attribute('class') or ''
    if current == target:
        return True
    for scope in [page] + [frame for frame in page.frames if frame != page.main_frame]:
        try:
            menu = scope.locator('.ico_menu:visible')
            if not menu.count():
                continue
            menu.first.click(timeout=4000)
            page.wait_for_timeout(400)
            page.get_by_text('盘面切换', exact=True).first.click(timeout=4000)
            page.wait_for_timeout(1000)
            if page.locator('.van-overlay:visible').count():
                page.mouse.click(20, 20)
                page.wait_for_timeout(300)
            return (page.locator('#app').get_attribute('class') or '') == target
        except Exception:
            continue
    return False


def do_h5(page, res, hold):
    if not session_alive(page):
        step(res, 'h5_same_session', False, reason='pc-session-closed')
        return
    current = page.url.split('?', 1)[0]
    hold['pc_url'] = current
    if '/App/Index' not in current:
        step(res, 'h5_same_session', False, reason='unexpected-pc-path')
        return
    h5_url = current.replace('/App/Index', '/H5/App/Index')
    page.goto(h5_url, wait_until='domcontentloaded', timeout=35000)
    page.wait_for_timeout(2500)
    surface = h5_surface(page)
    res['h5_surface'] = {key: surface[key] for key in ('path', 'app', 'menu', 'password')}
    if surface.get('password'):
        step(res, 'h5_same_session', False, reason='login-wall')
        page.goto(current, wait_until='domcontentloaded', timeout=30000)
        wait_shell(page, 20)
        return
    step(res, 'h5_same_session', True, app=surface.get('app'))
    hold['h5_layout_baseline'] = surface.get('app')
    if MODE == 'h5-layout2':
        switched = set_h5_layout(page, 'Layout_2')
        step(res, 'h5_layout2_switched', switched, app=page.locator('#app').get_attribute('class') or '')
        if not switched:
            page.goto(current, wait_until='domcontentloaded', timeout=30000)
            wait_shell(page, 20)
            return
    frame, api = open_h5_config(page)
    rows = list(api.get('rows') or [])
    if not rows and frame:
        rows = read_h5_items(frame)
    step(res, 'h5_quickselect_catalog', bool(rows), count=len(rows), layout=surface.get('app'))
    if not rows:
        page.goto(current, wait_until='domcontentloaded', timeout=30000)
        wait_shell(page, 20)
        return
    baseline = selection_from(api)
    if baseline is None:
        baseline = [row['id'] for row in rows if row.get('checked') and row.get('id')]
    hold['h5_baseline'] = baseline
    hold['qs_baseline'] = baseline
    target = next((row for row in rows if row.get('checked') and row.get('id') and row.get('name')), None)
    if not target:
        target = next((row for row in rows if row.get('id') and row.get('name')), None)
    if not target or not frame:
        step(res, 'h5_quickselect_save_response', False, reason='no-target' if target else 'no-frame')
        page.goto(current, wait_until='domcontentloaded', timeout=30000)
        wait_shell(page, 20)
        return
    desired = [item for item in baseline if item != target['id']] if target.get('checked') else baseline + [target['id']]
    if frame.locator('input[name=quickselect]').count():
        set_quickselect(frame, desired)
    else:
        frame.locator('.quickselect .item').get_by_text(target['name'], exact=True).click(timeout=4000)
    summary = save_quickselect(page, frame, res)
    hold['h5_dirty'] = summary.get('status') == 1 or summary.get('new_writes', 0) > 0
    step(res, 'h5_quickselect_save_response', summary.get('status') == 1, summary=summary, target=target['id'])
    if not hold['h5_dirty']:
        page.goto(current, wait_until='domcontentloaded', timeout=30000)
        wait_shell(page, 20)
        return
    _frame, reread = open_h5_config(page)
    reread_ids = selection_from(reread)
    step(
        res,
        'h5_quickselect_reread',
        reread_ids is not None and sorted(reread_ids) == sorted(desired),
        selected_count=len(reread_ids or []),
        source='api' if reread_ids is not None else (reread.get('error') or reread.get('data_type')),
    )
    frame, _again = open_h5_config(page)
    if frame and frame.locator('input[name=quickselect]').count():
        set_quickselect(frame, baseline)
    elif frame:
        frame.locator('.quickselect .item').get_by_text(target['name'], exact=True).click(timeout=4000)
    restore_summary = save_quickselect(page, frame, res) if frame else {'status': None, 'error': 'no-frame'}
    _frame, restored = open_h5_config(page)
    got = selection_from(restored)
    matched = got is not None and sorted(got) == sorted(baseline)
    if matched and restore_summary.get('status') == 1:
        hold['h5_dirty'] = False
    step(res, 'h5_quickselect_restore', matched and restore_summary.get('status') == 1, summary=restore_summary)
    if MODE == 'h5-layout2':
        restored_layout = set_h5_layout(page, hold['h5_layout_baseline'])
        hold['h5_layout_restored'] = restored_layout
        step(res, 'h5_layout_restored', restored_layout, app=page.locator('#app').get_attribute('class') or '')
    page.goto(hold['pc_url'], wait_until='domcontentloaded', timeout=30000)
    wait_shell(page, 25)


def do_cold(playwright, store, res, hold):
    desired = hold.get('desired_rows')
    if not desired or not hold.get('sort_dirty'):
        step(res, 'pc_sort_cold_login', False, reason='sort-not-dirty')
        return
    browser = ctx = page = None
    try:
        browser, ctx, page = rec.login_flow(playwright, store, 'member', 'pc')
        arm(page, res)
        hold['cold'] = (browser, ctx, page)
        alive = wait_shell(page, 25)
        if not alive:
            step(res, 'pc_sort_cold_login', False, reason='shell-missing')
            return
        close_notices(page)
        cold_nav, nav_ok = wait_nav(page, checked_ids(desired))
        open_sort(page)
        cold_rows = read_rows(page)
        click_box(page, '.fn-close', 3000)
        step(
            res,
            'pc_sort_cold_login',
            cold_rows == desired and nav_ok,
            count=len(cold_rows),
            rows_match=cold_rows == desired,
            nav_match=nav_ok,
            nav_top=[item['id'] for item in cold_nav['top']],
            more=[item['id'] for item in cold_nav['more']],
        )
    except rec.EntryIpLocked as exc:
        res['cold_block'] = safe_err(exc)
        step(res, 'pc_sort_cold_login', False, reason='entry-blocked')
    except Exception as exc:
        res['cold_error'] = safe_err(exc)
        step(res, 'pc_sort_cold_login', False, reason='exception')


def logout(page):
    try:
        if page.is_closed():
            return
        if page.locator('#btn_logout').count():
            page.locator('#btn_logout').click(timeout=3000)
            page.wait_for_timeout(400)
            dialog = page.locator('.layui-layer-dialog:visible').filter(has_text='确定退出')
            if dialog.count():
                dialog.locator('.layui-layer-btn0').click(timeout=3000)
                page.wait_for_timeout(800)
    except Exception:
        pass


def close_browser(trio):
    if not trio:
        return
    browser, ctx, page = trio
    try:
        logout(page)
    except Exception:
        pass
    for closer in (page.close, ctx.close, browser.close):
        try:
            closer()
        except Exception:
            pass


def finish_passed(res):
    if MODE == 'h5-layout2':
        needed = [
            'h5_same_session',
            'h5_layout2_switched',
            'h5_quickselect_catalog',
            'h5_quickselect_save_response',
            'h5_quickselect_reread',
            'h5_quickselect_restore',
            'h5_layout_restored',
        ]
        res['h5_attempted'] = True
        res['h5_passed'] = all(
            item.get('passed') for item in res['steps'] if item.get('name') in needed
        ) and all(any(item['name'] == name for item in res['steps']) for name in needed)
    else:
        needed = [
            'pc_sort_cancel_keeps_baseline',
            'pc_sort_save_response',
            'pc_sort_reopen_matches_save',
            'pc_sort_reload_matches_save',
            'pc_sort_cold_login',
            'pc_sort_restored_baseline',
        ]
        res['h5_attempted'] = False
        res['h5_passed'] = None
    by_name = {item['name']: item for item in res['steps']}
    ok = all(by_name.get(name, {}).get('passed') for name in needed)
    dobet = any('DoBet' in (item.get('path') or '') for item in res['writes'])
    password = any('ChangePassword' in (item.get('path') or '') for item in res['writes'])
    res['dobet'] = dobet
    res['password_write'] = password
    res['passed'] = bool(
        ok and not dobet and not password
        and not res.get('sort_left_dirty')
        and not res.get('qs_left_dirty')
        and not res.get('h5_left_dirty')
    )


def restore_preferences(res, hold, primary):
    if hold.get('h5_dirty') and hold.get('qs_baseline') is not None:
        hold['qs_dirty'] = True
    page = primary[2] if primary else None
    if page is not None and hold.get('pc_url'):
        try:
            if page.is_closed():
                page = None
            elif '/H5/' in (page.url or ''):
                page.goto(hold['pc_url'], wait_until='domcontentloaded', timeout=30000)
                wait_shell(page, 20)
        except Exception as exc:
            res['return_pc_error'] = safe_err(exc)
    restored = False
    for label, trio in (('cold', hold.get('cold')), ('primary', primary)):
        if not trio:
            continue
        try:
            if restore_sort(trio[2], res, hold):
                restored = True
                res['sort_restored_on'] = label
                break
        except Exception as exc:
            res['restore_sort_error'] = safe_err(exc)
    if hold.get('sort_dirty') and not restored:
        res['sort_left_dirty'] = True
    if hold.get('qs_dirty'):
        restored_qs = False
        for trio in (primary, hold.get('cold')):
            if not trio:
                continue
            try:
                page = trio[2]
                if page.is_closed():
                    continue
                if hold.get('pc_url') and '/H5/' in (page.url or ''):
                    page.goto(hold['pc_url'], wait_until='domcontentloaded', timeout=30000)
                    wait_shell(page, 20)
                if restore_quickselect(page, res, hold):
                    restored_qs = True
                    break
            except Exception as exc:
                res['restore_qs_error'] = safe_err(exc)
        if not restored_qs:
            res['qs_left_dirty'] = True
    if hold.get('h5_dirty') and (res.get('qs_left_dirty') or hold.get('qs_dirty')):
        res['h5_left_dirty'] = True


def main():
    install_headed_launch()
    if OUT.exists():
        # 保留同目录旧失败；本轮写到新的 run 子目录由调用方决定。此处清空仅限本步骤目录首次创建。
        pass
    OUT.mkdir(parents=True, exist_ok=True)
    store = rec.EvidenceStore(OUT)
    res = {
        'issue': 'RIZ-1542',
        'step': STEP,
        'account': 'huiyuan1111',
        'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'passed': False,
        'steps': [],
        'writes': [],
        'bets': 0,
    }
    hold = {'sort_dirty': False, 'qs_dirty': False, 'h5_dirty': False}
    primary = None
    try:
        with sync_playwright() as playwright:
            browser, ctx, page = rec.login_flow(playwright, store, 'member', 'pc')
            primary = (browser, ctx, page)
            arm(page, res)
            logged = wait_shell(page, 30)
            step(res, 'login_member_pc', logged)
            if not logged:
                html = ''
                try:
                    html = page.content()
                except Exception:
                    pass
                if '验证码' in html or 'seccaptcha' in html.lower() or '您的IP已被锁定' in html:
                    res['stop'] = 'risk-control'
                raise RuntimeError('member login did not reach the shell')
            try:
                store.shot(page, 'pc-shell')
            except Exception:
                pass
            if MODE == 'h5-layout2':
                try:
                    do_h5(page, res, hold)
                except Exception as exc:
                    res['h5_error'] = safe_err(exc)
                if hold.get('h5_layout_baseline') and not hold.get('h5_layout_restored'):
                    if '/H5/' not in (page.url or '') and hold.get('pc_url'):
                        page.goto(
                            hold['pc_url'].replace('/App/Index', '/H5/App/Index'),
                            wait_until='domcontentloaded',
                            timeout=30000,
                        )
                        page.wait_for_timeout(1500)
                    restored_layout = set_h5_layout(page, hold['h5_layout_baseline'])
                    hold['h5_layout_restored'] = restored_layout
                    if not any(item['name'] == 'h5_layout_restored' for item in res['steps']):
                        step(res, 'h5_layout_restored', restored_layout)
                    if '/H5/' in (page.url or '') and hold.get('pc_url'):
                        page.goto(hold['pc_url'], wait_until='domcontentloaded', timeout=30000)
                        wait_shell(page, 20)
            else:
                try:
                    do_sort(page, res, hold)
                except Exception as exc:
                    res['sort_error'] = safe_err(exc)
                    if hold.get('baseline_rows'):
                        hold['sort_dirty'] = True
                res['sort_open'] = getattr(open_sort, 'last_census', None)
                res['sort_open_attempts'] = getattr(open_sort, 'attempts', None)
                res['sort_box_trace'] = getattr(sort_box, 'trace', None)
                try:
                    do_cold(playwright, store, res, hold)
                except Exception as exc:
                    res['cold_error'] = safe_err(exc)
                    if not any(item['name'] == 'pc_sort_cold_login' for item in res['steps']):
                        step(res, 'pc_sort_cold_login', False, reason='exception')
            res['reused'] = {
                'pc_h5_quickselect': (
                    'capture-evidence/local-verification/coordinator/RIZ-1542/'
                    'rerun-preference-after-visible-sort-dialog/result.json'
                ),
                'local_pc_sort': (
                    'capture-evidence/local-verification/member-pc-1293/'
                    'riz1321-a66a331-frontend3-retest/result.json'
                ),
            }
            restore_preferences(res, hold, primary)
            close_browser(hold.get('cold'))
            close_browser(primary)
            hold['cold'] = None
            primary = None
    except rec.EntryIpLocked as exc:
        res['stop'] = 'entry-ip-locked'
        res['error'] = safe_err(exc)
        step(res, 'login_member_pc', False, reason='entry-blocked')
    except Exception as exc:
        res['error'] = safe_err(exc)
        if not any(item['name'] == 'login_member_pc' for item in res['steps']):
            step(res, 'login_member_pc', False, reason='exception')
    finally:
        close_browser(hold.get('cold'))
        close_browser(primary)
        try:
            res['scrubbed_files'] = scrub_tree(OUT)
        except Exception as exc:
            res['scrub_error'] = safe_err(exc)
        res.pop('markers', None)
        finish_passed(res)
        res['driver_fix'] = (
            'h5-layout2-native-entry-and-restore'
            if MODE == 'h5-layout2'
            else 'retry-transient-auto-open-sort-layer'
        )
        res['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        body = scrub_text(json.dumps(res, ensure_ascii=False, indent=2) + '\n')
        (OUT / 'result.json').write_text(body, encoding='utf-8')
        try:
            print('RESULT', 'PASS' if res['passed'] else 'FAIL', 'writes', len(res['writes']), flush=True)
        except BrokenPipeError:
            pass
    return 0 if res['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
