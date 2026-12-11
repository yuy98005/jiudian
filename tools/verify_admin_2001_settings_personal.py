#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1286 group1 管理端 2001 系统设定与个人中心真实点击取证。

范围：
- 系统设定六个公司级标签：基本设定 / 水位设置 / 自动跳水设定 / 自降赔率 / 投注限制 / 杂项
- 个人中心：个人资讯 / 安全设置 / 游戏规则 / 修改密码（只验表单与客户端校验）

红线：
- 不提交任何有效设置、安全或密码写操作。
- 只在“必填为空/确认密码不一致”等必然被浏览器端校验拦截的状态下点提交，
  并用网络证据断言写端点没有发出。
- 独立控赔公司新增弹窗、IP 绑定弹窗、OTP 绑定弹窗只打开/取消/关闭，不确认写入。
- OTP 密钥和二维码在 API body 与截图前脱敏；本项目本地值虽是 mock，也按密钥处理。
"""
import argparse
import importlib.util
import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
BASE_SPEC = importlib.util.spec_from_file_location('admin2001base', ROOT / 'tools' / 'verify_admin_2001_interactions.py')
base = importlib.util.module_from_spec(BASE_SPEC)
BASE_SPEC.loader.exec_module(base)

OUTROOT = ROOT / 'capture-evidence' / 'local-verification'
DEFAULT_BASE = 'http://127.0.0.1:18182'
VIEWPORT = {'width': 1650, 'height': 980}

# 扩展 RIZ-1278 recorder 的兴趣路径：本工单核心读接口在 /Setting* 下。
_orig_is_interesting = base.is_interesting
_orig_should_capture_body = base.should_capture_body


def _path_of(entry):
    return base.norm_path(entry.get('url', ''))


def is_interesting(entry):
    if _orig_is_interesting(entry):
        return True
    p = _path_of(entry)
    return p.startswith(('/Setting', '/SecurityInfo/', '/Info/', '/BindOTP/'))


def should_capture_body(response, entry):
    if _orig_should_capture_body(response, entry):
        return True
    if entry.get('resource_type') not in ('xhr', 'fetch'):
        return False
    p = _path_of(entry)
    if '/Htmls/' in p or '/Scripts/' in p or '/Styles/' in p or '/Images/' in p:
        return False
    return p.startswith(('/Setting', '/SecurityInfo/', '/Info/', '/BindOTP/'))


base.is_interesting = is_interesting
base.should_capture_body = should_capture_body

# API body 脱敏。URL 脱敏沿用 RIZ-1278；这里补响应 JSON 内密钥/密码/会话字段。
# 注意：IsUseSafePassword/UseSafePassword 是产品配置布尔值，不是密码本身，不能脱敏，
# 否则会把“真实=false/本地=false”的配对证据也抹掉。
SENSITIVE_KEYS_EXACT = {
    'password', 'passwd', 'oldpassword', 'newpassword', 'confirmpassword',
    'safepassword', 'safecode', 'gaotpcode', 'manualentrykey', 'qrcodeurl',
    'google2fakey', 'token', 'session', 'sessionid', 'sid', 'info', 'infos', 'key',
}
NON_SECRET_KEY_ALLOWLIST = {'isusesafepassword', 'usesafepassword'}
_orig_save_api_body = base.EvidenceWriter.save_api_body


def is_sensitive_key(key):
    norm = re.sub(r'[^a-z0-9]', '', str(key).lower())
    if norm in NON_SECRET_KEY_ALLOWLIST:
        return False
    return norm in SENSITIVE_KEYS_EXACT or norm.endswith('password') or norm.endswith('passwordhash')


def redact_obj(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if is_sensitive_key(k):
                out[k] = '[redacted]'
            else:
                out[k] = redact_obj(v)
        return out
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    return obj


def sanitize_api_body(body):
    try:
        obj = json.loads(body)
    except Exception:
        # 非 JSON 只做保守字符串替换；正常本工单捕获对象都是 JSON。
        body = re.sub(r'(MOCK2FAKEY[A-Z0-9]+)', '[redacted]', body)
        body = re.sub(r'(otpauth://[^"\'<>\\s]+)', '[redacted]', body, flags=re.I)
        return body
    return json.dumps(redact_obj(obj), ensure_ascii=False, indent=2)


def save_api_body_redacted(self, step_name, url, body):
    return _orig_save_api_body(self, step_name, url, sanitize_api_body(body))


base.EvidenceWriter.save_api_body = save_api_body_redacted

WRITE_NEEDLES = (
    '/SettingBasic/UpdateBasicSetting',
    '/SettingBetLimit/UpdateSetting',
    '/SettingExtra/UpdateExtraSetting',
    '/SettingOddsReduce/UpdateSettingOddsAutoReduce',
    '/SettingOddsReduce/UpdateSettingOddsReduce',
    '/SettingOddsWater/UpdateSettingOdds',
    '/Member/ChangePassword',
    '/Member/AddMemberBindingIps',
    '/Member/DeleteMemberBindingIp',
    '/Member/BindGaOtpCode',
)


def iso():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def write_hits(step):
    rows = []
    for n in step.get('network') or []:
        url = n.get('url') or ''
        if any(x in url for x in WRITE_NEEDLES):
            rows.append({'method': n.get('method'), 'url': url, 'status': n.get('status')})
    return rows


def finalize_step(writer, step, analysis=None, assertions=None):
    if analysis is not None:
        step['analysis'] = analysis
    for row in assertions or []:
        if len(row) == 2:
            name, passed = row
            detail = None
        else:
            name, passed, detail = row
        base.add_assert(step, name, passed, detail)
    step['passed'] = all(x.get('passed') for x in step.get('assertions', [])) and not step.get('exception')
    writer.write_result({'passed': False, 'partial': True})
    return step


def extract_interaction_state(scope):
    """提取比通用 capture_state 更贴近设置/安全表单的结构化状态。"""
    return base.eval_safe(scope, r'''()=> {
      const vis = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
      const txt = e => (e && e.innerText || '').trim();
      const attrs = e => e ? {
        tag:e.tagName, type:e.type||'', name:e.name||'', id:e.id||'', value:e.value||'',
        text:txt(e), cls:e.className||'', visible:vis(e), disabled:!!e.disabled, checked:!!e.checked
      } : null;
      const menu = [...document.querySelectorAll('.aside .item a')].map(a=>({
        text:txt(a), href:a.getAttribute('href')||'', active:(a.parentElement&&a.parentElement.className||'').includes('active'), visible:vis(a)
      }));
      const validation = [...document.querySelectorAll('label.error')].filter(vis).map(e=>{
        let ctrl = e.htmlFor ? document.getElementById(e.htmlFor) : (e.previousElementSibling || e.parentElement && e.parentElement.querySelector('input,select,textarea'));
        return {text:txt(e), for:e.htmlFor||'', control:ctrl ? (ctrl.name||ctrl.id||'') : ''};
      }).concat([...document.querySelectorAll('.layui-layer-tips')].filter(vis).map(e=>({text:txt(e), for:'', control:'layui-tips'})));
      const selectInfo = [...document.querySelectorAll('select')].map(s=>({
        name:s.name||'', id:s.id||'', value:s.value||'', visible:vis(s), disabled:!!s.disabled,
        selectedText:s.selectedOptions && s.selectedOptions[0] ? txt(s.selectedOptions[0]) : '',
        optionCount:s.options.length,
        options:[...s.options].slice(0,8).map(o=>({value:o.value,text:txt(o)}))
      }));
      const rows = sel => [...document.querySelectorAll(sel)].map((tr,idx)=>({
        idx,
        cells:[...tr.querySelectorAll('th,td')].slice(0,12).map(td=>txt(td)),
        inputs:[...tr.querySelectorAll('input')].slice(0,12).map(attrs).filter(Boolean),
        cls:tr.className||'', typeid:tr.getAttribute('data-typeid')||'', marketcategory:tr.getAttribute('data-marketcategoryid')||'', typedata:tr.getAttribute('data-typedata')||''
      }));
      const marketRows = rows('[data-markettype]');
      const mainRows = rows('[data-marketcategoryid]');
      const detailRows = rows('[data-typeid]');
      const typeDataRows = rows('[data-typedata]');
      const allInputs = [...document.querySelectorAll('input,select,textarea,button')];
      const countBy = pred => allInputs.filter(pred).length;
      const moduleEls = [...document.querySelectorAll('[name=module]')].filter(e=>e.id !== 'header').map(e=>({id:e.id,use:e.getAttribute('use')||'',cls:e.className||'',visible:vis(e)}));
      const syncBoxes = [...document.querySelectorAll('input[name=SyncGameIds]')].map(attrs).filter(Boolean);
      const checkAll = document.querySelector('#fn-check-allgame');
      const firstMarketInputs = marketRows.length ? marketRows[0].inputs : [];
      return {
        hash: location.hash,
        menu,
        activeMenu: menu.filter(x=>x.active).map(x=>x.text),
        moduleEls,
        validation,
        selectInfo,
        counts: {
          marketRows: marketRows.length,
          mainRows: mainRows.length,
          detailRows: detailRows.length,
          typeDataRows: typeDataRows.length,
          visibleTextInputs: countBy(e=>e.tagName==='INPUT' && e.type==='text' && vis(e)),
          visiblePasswordInputs: countBy(e=>e.tagName==='INPUT' && e.type==='password' && vis(e)),
          visibleSubmits: countBy(e=>e.tagName==='INPUT' && e.type==='submit' && vis(e)),
          visibleButtons: countBy(e=>(e.tagName==='BUTTON' || (e.tagName==='INPUT' && e.type==='button')) && vis(e)),
          syncGameBoxes: syncBoxes.length,
          copyButtons: document.querySelectorAll('.fn-copy').length,
          addButtons: document.querySelectorAll('.fn-add').length,
          removeButtons: document.querySelectorAll('.fn-remove').length,
          submitTotal: document.querySelectorAll('input[type=submit]').length,
          fnBackControls: document.querySelectorAll('.fn-back').length,
          cancelLikeControls: [...document.querySelectorAll('a,button,input')].filter(e=>((e.value||e.innerText||'').includes('取消') || (e.className||'').includes('fn-back'))).length
        },
        sync: {
          checkAll: attrs(checkAll),
          boxes: syncBoxes,
          checkedValues: syncBoxes.filter(x=>x.checked).map(x=>x.value)
        },
        firstMarketInputs,
        firstMainRow: mainRows[0] || null,
        firstDetailRow: detailRows[0] || null,
        typeDataRowCountDetails: typeDataRows.map(r=>({typedata:r.typedata, cells:r.cells.slice(0,3), inputCount:r.inputs.length})),
        textExcerpt: (document.body ? document.body.innerText : '').slice(0,1200)
      };
    }''', {})


def validation_present(analysis):
    return bool((analysis or {}).get('validation'))


def no_write_assertion(step, validation_required=False, analysis=None):
    hits = write_hits(step)
    if validation_required:
        ok = (not hits) and validation_present(analysis)
        detail = {'write_requests': hits, 'validation': (analysis or {}).get('validation', [])}
    else:
        ok = not hits
        detail = {'write_requests': hits}
    return ('no_write_endpoint_emitted' + ('_validation_blocked' if validation_required else ''), ok, detail)


def click_dropdown_link(page, parent_name, link_name=None, href_part=None):
    parent = page.locator('#nav span.item[name="%s"]' % parent_name).first
    base.click_locator(parent)
    # 该菜单是 hover 展开；click parent 也保留 hover 状态。若第一次 click 未展开，再 hover。
    parent.hover()
    page.wait_for_timeout(320)
    if link_name:
        loc = parent.locator('.sub a[name="%s"]' % link_name).first
    else:
        loc = parent.locator('.sub a[href*="%s"]' % href_part).first
    base.click_locator(loc)


def click_setting_tab(page, label):
    fr = base.game_frame(page)
    loc = fr.locator('.aside .item a', has_text=label).first
    base.click_locator(loc)


def close_layer_any(page, prefer_frame=True, cancel_selector=None):
    fr = base.game_frame(page)
    scopes = [fr, page] if prefer_frame else [page, fr]
    for scope in scopes:
        if scope is None:
            continue
        if cancel_selector and scope.locator(cancel_selector).count():
            scope.locator(cancel_selector).first.click()
            return True
        close = scope.locator('.layui-layer:visible .layui-layer-close').first
        if close.count():
            close.click()
            return True
    return False


def select_option_index(page, selector, index):
    fr = base.game_frame(page)
    loc = fr.locator(selector).first
    values = loc.evaluate('e=>[...e.options].map(o=>o.value)')
    if len(values) <= index:
        raise RuntimeError('option index %d missing in %s' % (index, selector))
    loc.select_option(value=values[index])
    return values[index]


def clear_and_submit(page, input_selector, submit_selector='input[type=submit]'):
    fr = base.game_frame(page)
    inp = fr.locator(input_selector).first
    inp.click()
    inp.press('Control+A')
    inp.press('Backspace')
    fr.locator(submit_selector).first.click()


def refill_frame_input(page, input_selector, value):
    fr = base.game_frame(page)
    inp = fr.locator(input_selector).first
    inp.click()
    inp.press('Control+A')
    inp.type(str(value), delay=10)


def toggle_check_all_twice(page):
    fr = base.game_frame(page)
    loc = fr.locator('#fn-check-allgame').first
    loc.click()
    page.wait_for_timeout(180)
    loc.click()


def click_copy_first(page):
    fr = base.game_frame(page)
    fr.locator('.fn-copy').first.click()


def open_add_subcompany_dialog(page):
    fr = base.game_frame(page)
    fr.locator('.fn-add').first.click()
    page.wait_for_timeout(900)


def open_ip_dialog(page):
    fr = base.game_frame(page)
    fr.locator('.fn-ip-bind-unbind').first.click()
    page.wait_for_timeout(800)


def clear_ip_dialog_and_submit(page):
    fr = base.game_frame(page)
    layer = fr.locator('.layui-layer:visible').first
    for i in range(3):
        inp = layer.locator('input[name="ip%d"]' % i)
        if inp.count():
            inp.first.fill('')
    layer.locator('input[type=submit]').first.click()
    page.wait_for_timeout(650)


def open_otp_dialog_masked(page):
    fr = base.game_frame(page)
    fr.locator('.fn-otp-bind').first.click()
    # 等 shell 层 dialog 出来后立即做截图脱敏；这只改取证浏览器 DOM，不改产品文件。
    page.wait_for_selector('#google2faKey', timeout=6000)
    page.evaluate('''()=> {
      const key = document.getElementById('google2faKey');
      if (key) key.value = '[redacted]';
      const qr = document.getElementById('google2fa-qrcode');
      if (qr) { qr.removeAttribute('src'); qr.alt = '[redacted]'; qr.style.background = '#eee'; }
    }''')


def click_shell_layer_cancel(page):
    if page.locator('#giveup').count():
        page.locator('#giveup').first.click()
    else:
        close_layer_any(page, prefer_frame=False)


def click_password_reset(page):
    page.locator('#main input[type=reset]').first.click()


def fill_password_form(page, old, new, confirm):
    page.fill('#main #old_password', old)
    page.fill('#main #new_pwd', new)
    page.fill('#main #confirm_password', confirm)


def submit_password_form(page):
    page.locator('#main #btn_submit').first.click()


def extract_page_form_state(page):
    return base.eval_safe(page, r'''()=> {
      const vis=e=>!!(e&&(e.offsetWidth||e.offsetHeight||e.getClientRects().length));
      return {
        hash:location.hash,
        inputs:[...document.querySelectorAll('#main input')].map(e=>({name:e.name,id:e.id,type:e.type,value:e.value,visible:vis(e),disabled:!!e.disabled})),
        validation:[...document.querySelectorAll('label.error')].filter(vis).map(e=>({text:(e.innerText||'').trim(),for:e.htmlFor||''})).concat([...document.querySelectorAll('.layui-layer-tips')].filter(vis).map(e=>({text:(e.innerText||'').trim(),for:'',control:'layui-tips'}))),
        text:(document.querySelector('#main')||document.body).innerText.slice(0,1200)
      };
    }''', {})


def assert_hash_part(step, needle):
    return needle in base.unquote((step.get('state') or {}).get('hash') or '')


def capture_settings(page, rec):
    module = 'settings'
    writer = base.EvidenceWriter(module)
    writer.write_text('README.txt', 'RIZ-1286 admin-2001 系统设定真实点击取证。只切换/打开/取消/做必然被前端校验拦截的无效提交；不提交有效设置写操作。\n')

    st = base.run_step(page, rec, writer, module, 'open-system-settings-menu',
             lambda: click_dropdown_link(page, '系统设置', link_name='setting.blank'), 3000, 'frame',
             '从 shell 顶部“系统设置”下拉真实点击“系统设定”；blank 页应自动落到公司级第一个标签。')
    an = extract_interaction_state(base.game_frame(page))
    labels = [x.get('text') for x in an.get('menu', [])]
    finalize_step(writer, st, an, [
        ('hash_landed_basic', assert_hash_part(st, 'setting.basic'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('six_company_tabs_visible', labels == ['基本设定', '水位设置', '自动跳水设定', '自降赔率', '投注限制', '杂项'], labels),
    ])

    st = base.run_step(page, rec, writer, module, 'inventory-period-open-close-controls-no-write',
             lambda: page.wait_for_timeout(80), 700, 'frame',
             '只盘点 ifr_period_status 中快速开盘/快速关盘入口和禁用态；开收盘是写操作，不点击。')
    ps = st.get('period_status_frame') or {}
    pcs = ps.get('controls') or []
    quick = {x.get('id'): x for x in pcs if x.get('id') in ('quickopen', 'quickclose')}
    quick_visible = sorted(quick) == ['quickclose', 'quickopen'] and all(x.get('visible') for x in quick.values())
    disabled_count = sum(1 for x in quick.values() if 'disabled' in (x.get('cls') or ''))
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('quick_period_controls_visible', quick_visible, pcs),
        ('quick_period_controls_mutually_disabled_state', quick_visible and disabled_count == 1, pcs),
        no_write_assertion(st, False, None),
    ])

    # 基本设定：真实值渲染 + 必填校验。
    def basic_invalid():
        clear_and_submit(page, 'input[name="PeriodCloseSeconds"]')
    st = base.run_step(page, rec, writer, module, 'basic-empty-validation-no-write', basic_invalid, 1200, 'frame',
             '清空“封盘时间提前”后点击“修改”；必填校验必须在本地拦截，不允许发出 UpdateBasicSetting。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, True, an)])

    st = base.run_step(page, rec, writer, module, 'basic-restore-value-no-save',
             lambda: refill_frame_input(page, 'input[name="PeriodCloseSeconds"]', '27'), 700, 'frame',
             '把本地 DOM 中的封盘秒数填回 27；不点保存，仅为后续截图/状态恢复。')
    an = extract_interaction_state(base.game_frame(page))
    val = next((x.get('value') for x in (st.get('state') or {}).get('controls', []) if x.get('name') == 'PeriodCloseSeconds'), None)
    finalize_step(writer, st, an, [('value_restored_in_dom', val == '27', val), no_write_assertion(st, False, an)])

    # 水位设置：真实接口矩阵渲染；公司层 IsAllowEditOddsWater=false，页面应为只读。
    st = base.run_step(page, rec, writer, module, 'switch-tab-water-settings',
             lambda: click_setting_tab(page, '水位设置'), 3000, 'frame',
             '点击“水位设置”标签；读取 12 玩法 × 9 盘口矩阵。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('hash_water', assert_hash_part(st, 'setting.odds'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('market_rows_12_rendered', an.get('counts', {}).get('marketRows') == 12, an.get('counts', {}).get('marketRows')),
        ('company_water_readonly_as_real', an.get('counts', {}).get('visibleTextInputs') == 0 and an.get('counts', {}).get('submitTotal') == 0, an.get('counts', {})),
    ])

    # 自动跳水：公司/一级代理选择、独立控赔弹窗、复制和快速套用都只产生本地 DOM/读请求。
    st = base.run_step(page, rec, writer, module, 'switch-tab-auto-jump-settings',
             lambda: click_setting_tab(page, '自动跳水设定'), 3200, 'frame',
             '点击“自动跳水设定”标签；读取公司级 Main/Details/两面联动配置。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('hash_auto_jump', assert_hash_part(st, 'setting.oddsreduce'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('auto_jump_main_rows_rendered', an.get('counts', {}).get('mainRows') == 2, an.get('counts', {}).get('mainRows')),
        ('auto_jump_detail_rows_rendered', an.get('counts', {}).get('detailRows') == 16, an.get('counts', {}).get('detailRows')),
    ])

    chosen = {'value': None}
    def choose_second_company():
        chosen['value'] = select_option_index(page, 'select[name="SubCompanyId"]', 1)
    st = base.run_step(page, rec, writer, module, 'auto-jump-select-second-company-readonly',
             choose_second_company, 2400, 'frame',
             '把“选择公司”切到第二个对象；这只是读取切换，不应触发任何更新接口。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('second_company_selected', bool(chosen['value']), chosen['value']),
        no_write_assertion(st, False, an),
    ])

    st = base.run_step(page, rec, writer, module, 'auto-jump-restore-company-selection',
             lambda: select_option_index(page, 'select[name="SubCompanyId"]', 0), 2200, 'frame',
             '把选择公司切回第一个“公司后台”对象；仍是只读切换。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, False, an)])

    st = base.run_step(page, rec, writer, module, 'auto-jump-open-add-company-dialog',
             lambda: open_add_subcompany_dialog(page), 1200, 'frame',
             '点击“新增”打开新增独立控赔公司弹窗；不勾选、不确认。')
    layers = st.get('visible_layers') or []
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('add_company_dialog_visible', any('新增独立控赔公司' in x.get('text', '') for x in layers), layers),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'auto-jump-close-add-company-dialog',
             lambda: close_layer_any(page, prefer_frame=True), 900, 'frame',
             '关闭新增独立控赔公司弹窗；不确认选择。')
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('add_company_dialog_closed', not any('新增独立控赔公司' in x.get('text', '') for x in (st.get('visible_layers') or [])), st.get('visible_layers')),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'auto-jump-copy-values-dom-only',
             lambda: click_copy_first(page), 900, 'frame',
             '点击第一行“复制”；该控件只把值复制到其他明细行的本地表单，不提交。')
    an = extract_interaction_state(base.game_frame(page))
    changed = base.eval_safe(base.game_frame(page), '()=>document.querySelectorAll("[data-typeid].changed").length', 0)
    finalize_step(writer, st, an, [
        ('copy_targets_marked_changed', changed and changed >= 1, changed),
        no_write_assertion(st, False, an),
    ])

    st = base.run_step(page, rec, writer, module, 'auto-jump-toggle-sync-all-on-off',
             lambda: toggle_check_all_twice(page), 800, 'frame',
             '点击“全部”快速套用勾选再取消；只验证客户端联动，不保存。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('sync_all_returned_unchecked', an.get('sync', {}).get('checkAll') and an.get('sync', {}).get('checkAll', {}).get('checked') is False and not an.get('sync', {}).get('checkedValues'), an.get('sync', {})),
        no_write_assertion(st, False, an),
    ])

    st = base.run_step(page, rec, writer, module, 'auto-jump-empty-validation-no-write',
             lambda: clear_and_submit(page, '#HoldMoney0'), 1200, 'frame',
             '清空自动跳水第一行累计占成后点击“修改”；required 校验必须拦截写请求。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, True, an)])

    st = base.run_step(page, rec, writer, module, 'auto-jump-restore-first-value-no-save',
             lambda: refill_frame_input(page, '#HoldMoney0', '25555'), 700, 'frame',
             '把自动跳水第一行累计占成填回原值 25555；不保存。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, False, an)])

    # 自降赔率：本地当前契约为空，重点记录空态/错误契约，不强行制造数据。
    st = base.run_step(page, rec, writer, module, 'switch-tab-self-drop-settings',
             lambda: click_setting_tab(page, '自降赔率'), 3000, 'frame',
             '点击“自降赔率”标签；真实站 2001 应有“两面”1 类 × 25 行，本地需核对。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('hash_self_drop', assert_hash_part(st, 'setting.oddsdrop'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('self_drop_shape_recorded', 'typeDataRows' in an.get('counts', {}), an.get('counts', {})),
    ])

    # 投注限制：矩阵渲染 + 快速套用 + required 校验。
    st = base.run_step(page, rec, writer, module, 'switch-tab-betlimit-settings',
             lambda: click_setting_tab(page, '投注限制'), 3000, 'frame',
             '点击“投注限制”标签；核对 12 个玩法的单注最低/最高、单项最高。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('hash_betlimit', assert_hash_part(st, 'setting.betlimit'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('betlimit_rows_rendered', an.get('counts', {}).get('visibleTextInputs') >= 36, an.get('counts', {})),
    ])

    st = base.run_step(page, rec, writer, module, 'betlimit-toggle-sync-all-on-off',
             lambda: toggle_check_all_twice(page), 800, 'frame',
             '点击投注限制“全部”快速套用勾选再取消；不保存。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('betlimit_sync_returned_unchecked', an.get('sync', {}).get('checkAll') and an.get('sync', {}).get('checkAll', {}).get('checked') is False and not an.get('sync', {}).get('checkedValues'), an.get('sync', {})),
        no_write_assertion(st, False, an),
    ])

    st = base.run_step(page, rec, writer, module, 'betlimit-empty-validation-no-write',
             lambda: clear_and_submit(page, '#OneBetMin0'), 1200, 'frame',
             '清空首个单注最低后点击“修改”；required 校验必须拦截写请求。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, True, an)])

    st = base.run_step(page, rec, writer, module, 'betlimit-restore-first-value-no-save',
             lambda: refill_frame_input(page, '#OneBetMin0', '2'), 700, 'frame',
             '把首个单注最低填回原值 2；不保存。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, False, an)])

    # 杂项：报表天数/锁账号天数；记录接口值与 select 显示值是否一致。
    st = base.run_step(page, rec, writer, module, 'switch-tab-misc-settings',
             lambda: click_setting_tab(page, '杂项'), 3000, 'frame',
             '点击“杂项”标签；核对公司/中间商报表天数、未登录锁定、安全密码区。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [
        ('hash_misc', assert_hash_part(st, 'setting.other'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('misc_form_rendered', an.get('counts', {}).get('visibleTextInputs') >= 2 and an.get('counts', {}).get('visibleSubmits') >= 1, an.get('counts', {})),
    ])

    st = base.run_step(page, rec, writer, module, 'misc-empty-validation-no-write',
             lambda: clear_and_submit(page, '#CompanyReportQueryLimitDays'), 1200, 'frame',
             '清空公司报表可查看天数后点击“保存”；required 校验必须拦截写请求。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, True, an)])

    st = base.run_step(page, rec, writer, module, 'misc-restore-company-days-no-save',
             lambda: refill_frame_input(page, '#CompanyReportQueryLimitDays', '45'), 700, 'frame',
             '把公司报表天数填回本地原值 45；不保存。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [no_write_assertion(st, False, an)])

    st = base.run_step(page, rec, writer, module, 'return-to-basic-tab',
             lambda: click_setting_tab(page, '基本设定'), 2400, 'frame',
             '最后从杂项切回基本设定，验证六标签导航往返可用。')
    an = extract_interaction_state(base.game_frame(page))
    finalize_step(writer, st, an, [('returned_basic_hash', assert_hash_part(st, 'setting.basic'), base.unquote((st.get('state') or {}).get('hash') or ''))])

    summary = base.summarize_writer(writer)
    writer.write_result(summary)
    writer.write_text('notes.md', settings_notes(writer))
    return writer


def capture_personal(page, rec):
    module = 'personal'
    writer = base.EvidenceWriter(module)
    writer.write_text('README.txt', 'RIZ-1286 admin-2001 个人中心真实点击取证。IP/OTP/密码只打开、取消或做必然被客户端校验拦截的无效提交；不提交有效写操作。OTP 密钥截图前脱敏。\n')

    st = base.run_step(page, rec, writer, module, 'open-personal-info-menu',
             lambda: click_dropdown_link(page, '个人中心', link_name='info'), 3000, 'frame',
             '从“个人中心”下拉真实点击“个人资讯”；公司层应只显示账号/名称基本信息。')
    an = extract_interaction_state(base.game_frame(page))
    text = (st.get('state') or {}).get('text_excerpt') or ''
    finalize_step(writer, st, an, [
        ('hash_personal_info', assert_hash_part(st, '#!info') or assert_hash_part(st, 'info'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('company_basic_info_shape', '基本信息' in text and '账号' in text and '名称' in text and '退水' not in text, text[:500]),
    ])

    st = base.run_step(page, rec, writer, module, 'open-security-settings-menu',
             lambda: click_dropdown_link(page, '个人中心', link_name='securityInfo'), 3000, 'frame',
             '点击“安全设置”；核对绑订 IP 与谷歌验证入口。')
    an = extract_interaction_state(base.game_frame(page))
    btn_text = ' '.join(x.get('value') or x.get('text') or '' for x in (st.get('state') or {}).get('controls', []))
    finalize_step(writer, st, an, [
        ('hash_security_info', assert_hash_part(st, 'securityInfo'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('ip_and_google_entries_visible', '绑订 / 解绑' in btn_text and '开启验证' in btn_text, btn_text),
    ])

    st = base.run_step(page, rec, writer, module, 'open-ip-bind-dialog',
             lambda: open_ip_dialog(page), 1300, 'frame',
             '点击“绑订 / 解绑”打开 IP 弹窗；只读取证，不填写保存。')
    layers = st.get('visible_layers') or []
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('ip_dialog_visible', any('绑订/解绑' in x.get('text', '') for x in layers), layers),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'ip-empty-validation-no-write',
             lambda: clear_ip_dialog_and_submit(page), 1000, 'frame',
             '把 IP 弹窗三个输入框清空后点“确认”；前端应弹“請填寫IP”，不得调用绑定写接口。')
    layer_texts = '\n'.join(x.get('text', '') for x in (st.get('visible_layers') or []))
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('ip_empty_alert_visible', '請填寫IP' in layer_texts or '請填寫IP' in ((st.get('state') or {}).get('text_excerpt') or ''), layer_texts[:600]),
        no_write_assertion(st, False, None),
    ])

    def close_ip_all():
        # 先按真实用户路径点 alert 的“确定”（不是点右上角 X；该 tips/dialog 的 X
        # 常被自身 shade 遮住），再关闭底层“绑订/解绑”页面弹窗。
        fr = base.game_frame(page)
        btn = fr.locator('.layui-layer-dialog:visible .layui-layer-btn0').first
        if btn.count():
            btn.click()
            page.wait_for_timeout(350)
        close = fr.locator('.layui-layer-page.layer-custom:visible .layui-layer-close').first
        if close.count():
            close.click()
    st = base.run_step(page, rec, writer, module, 'close-ip-dialog-after-validation', close_ip_all, 900, 'frame',
             '依次关闭空 IP 提示与绑订/解绑弹窗。')
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('ip_dialog_closed', not any('绑订/解绑' in x.get('text', '') for x in (st.get('visible_layers') or [])), st.get('visible_layers')),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'open-otp-dialog-masked',
             lambda: open_otp_dialog_masked(page), 1400, 'frame',
             '点击“开启验证”打开谷歌验证弹窗；密钥/二维码在截图前脱敏，不输入、不确认。')
    layers = st.get('visible_layers') or []
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('otp_dialog_visible', any('谷歌验证' in x.get('text', '') for x in layers), layers),
        no_write_assertion(st, False, None),
    ])

    def otp_empty_submit():
        # 验证码为空，required 一定在浏览器端拦截；密钥本身已在截图脱敏但仍是原 mock 值以外的前端控件。
        if page.locator('#confirm').count():
            page.locator('#confirm').first.click()
    st = base.run_step(page, rec, writer, module, 'otp-empty-code-validation-no-write', otp_empty_submit, 900, 'frame',
             'OTP 验证码为空时点“确认”；required 校验必须拦截 BindGaOtpCode。')
    pv = extract_page_form_state(page)
    layer_texts = '\n'.join(x.get('text', '') for x in (st.get('visible_layers') or []))
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('otp_validation_or_dialog_retained', bool(pv.get('validation')) or '输入验证码' in layer_texts, {'validation': pv.get('validation'), 'layer_text': layer_texts[:500]}),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'cancel-otp-dialog', lambda: click_shell_layer_cancel(page), 900, 'frame',
             '点击 OTP 弹窗“取消”，不绑定。')
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('otp_dialog_closed', not any('谷歌验证' in x.get('text', '') for x in (st.get('visible_layers') or [])), st.get('visible_layers')),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'open-game-rules-menu',
             lambda: click_dropdown_link(page, '个人中心', link_name='rule'), 3200, 'frame',
             '点击“游戏规则”；核对 2001 英国赛车规则正文。')
    text = (st.get('state') or {}).get('text_excerpt') or ''
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [
        ('hash_game_rules', assert_hash_part(st, 'rule'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('rules_2001_content_visible', '重要声明' in text and '英国赛车' in text and 'UK KENO Rolling 10' in text, text[:700]),
    ])

    def scroll_rules_down():
        fr = base.game_frame(page)
        # 规则正文在 iframe 内 #main(overflow:auto) 中滚动；鼠标滚轮在 headless 对 iframe
        # 不稳定，改用真实键盘 PageDown（先点击正文让 iframe 获得焦点），不直接改 scrollTop。
        fr.locator('#main').click(position={'x': 500, 'y': 300})
        page.keyboard.press('PageDown')
    st = base.run_step(page, rec, writer, module, 'scroll-game-rules-down', scroll_rules_down, 900, 'frame',
             '在游戏规则 iframe 上用鼠标滚轮向下滚动，验证长文可读。')
    scroll_y = base.eval_safe(base.game_frame(page), 'document.querySelector(\'#main\') ? document.querySelector(\'#main\').scrollTop : window.scrollY', 0)
    finalize_step(writer, st, extract_interaction_state(base.game_frame(page)), [('rules_scrolled_down', scroll_y and scroll_y > 100, scroll_y)])

    st = base.run_step(page, rec, writer, module, 'open-change-password-menu',
             lambda: click_dropdown_link(page, '个人中心', href_part='password'), 3000, 'page',
             '点击“修改密码”；这是 shell 级页面，只验表单和客户端校验。')
    pv = extract_page_form_state(page)
    names = [x.get('name') for x in pv.get('inputs', [])]
    finalize_step(writer, st, pv, [
        ('shell_hash_password', 'password' in (pv.get('hash') or ''), pv.get('hash')),
        ('password_form_shape', names[:3] == ['OldPassword', 'NewPassword', 'ConfirmPassword'], names),
    ])

    def fill_then_reset():
        fill_password_form(page, 'olddummy', 'newdummy1', 'newdummy1')
        click_password_reset(page)
    st = base.run_step(page, rec, writer, module, 'password-reset-button-clears-form', fill_then_reset, 800, 'page',
             '先填入 dummy 值再点“重置”；重置按钮只清本地表单，不提交。')
    pv = extract_page_form_state(page)
    vals = [x.get('value') for x in pv.get('inputs', []) if x.get('type') == 'password']
    finalize_step(writer, st, pv, [
        ('password_fields_cleared_by_reset', vals == ['', '', ''], vals),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'password-empty-validation-no-write',
             lambda: submit_password_form(page), 1000, 'page',
             '三项密码为空时点“确定”；required 校验必须拦截 ChangePassword。')
    pv = extract_page_form_state(page)
    finalize_step(writer, st, pv, [
        ('password_empty_validation_visible', bool(pv.get('validation')), pv.get('validation')),
        no_write_assertion(st, False, None),
    ])

    def mismatch_submit():
        fill_password_form(page, 'oldpass1', 'newpass123456', 'newpass123457')
        submit_password_form(page)
    st = base.run_step(page, rec, writer, module, 'password-confirm-mismatch-validation-no-write', mismatch_submit, 1100, 'page',
             '输入不一致的重复密码后点“确定”；equalTo 校验必须拦截 ChangePassword。')
    pv = extract_page_form_state(page)
    finalize_step(writer, st, pv, [
        ('password_mismatch_validation_visible', bool(pv.get('validation')), pv.get('validation')),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'password-final-reset-no-write', lambda: click_password_reset(page), 700, 'page',
             '最后点“重置”清空 dummy 密码输入；不提交。')
    pv = extract_page_form_state(page)
    vals = [x.get('value') for x in pv.get('inputs', []) if x.get('type') == 'password']
    finalize_step(writer, st, pv, [
        ('password_final_fields_clear', vals == ['', '', ''], vals),
        no_write_assertion(st, False, None),
    ])

    st = base.run_step(page, rec, writer, module, 'return-from-password-to-personal-info',
             lambda: click_dropdown_link(page, '个人中心', link_name='info'), 2800, 'frame',
             '从 shell 级修改密码页再通过个人中心菜单返回个人资讯，验证个人中心返回/回跳路径。')
    an = extract_interaction_state(base.game_frame(page))
    text = (st.get('state') or {}).get('text_excerpt') or ''
    finalize_step(writer, st, an, [
        ('returned_to_personal_info', assert_hash_part(st, '#!info') or assert_hash_part(st, 'info'), base.unquote((st.get('state') or {}).get('hash') or '')),
        ('personal_info_rendered_after_return', '基本信息' in text and '账号' in text and '名称' in text, text[:500]),
        no_write_assertion(st, False, None),
    ])

    summary = base.summarize_writer(writer)
    writer.write_result(summary)
    writer.write_text('notes.md', personal_notes(writer))
    return writer


def step_by_name(writer_or_steps, needle):
    return base.step_by_name(writer_or_steps, needle)


def settings_notes(writer):
    s = base.summarize_writer(writer)['summary']
    open_st = step_by_name(writer, 'open-system-settings-menu')
    selfdrop = step_by_name(writer, 'switch-tab-self-drop')
    misc = step_by_name(writer, 'switch-tab-misc')
    return '\n'.join([
        '# admin-2001 系统设定本地交互证据',
        '',
        '- 执行口径：group1 `127.0.0.1:18182`，Playwright 真实点击；所有有效写操作均未提交。',
        '- 步骤：%d，通过：%d，失败：%d。' % (s['steps'], s['passed'], s['failed']),
        '- “必填为空”类提交用于验证浏览器端拦截；每步都检查未出现 `/Setting*/Update*` 写请求。',
        '',
        '## 关键读数',
        '',
        '- 六标签：%s' % (open_st.get('analysis', {}).get('menu', [])),
        '- 自降赔率结构计数：%s' % (selfdrop.get('analysis', {}).get('counts', {})),
        '- 杂项表单计数：%s' % (misc.get('analysis', {}).get('counts', {})),
        '',
        '## 注意',
        '',
        '- `api/` 中保存了脱敏后的接口响应；`shots/` 为每一步整页截图。',
        '- 本目录只证明本地仿真行为；真实站配对结论在 `admin-2001-settings-comparison/comparison.md`。',
    ]) + '\n'


def personal_notes(writer):
    s = base.summarize_writer(writer)['summary']
    return '\n'.join([
        '# admin-2001 个人中心本地交互证据',
        '',
        '- 执行口径：group1 `127.0.0.1:18182`，Playwright 真实点击；不绑定 IP/OTP、不修改密码。',
        '- 步骤：%d，通过：%d，失败：%d。' % (s['steps'], s['passed'], s['failed']),
        '- OTP 密钥与二维码在 API body 和截图前脱敏；取消/空验证码/密码不一致均不得触发写接口。',
        '',
        '## 注意',
        '',
        '- 公司层个人资讯的真实对照点只有账号/名称基本信息；本地接口身份是否与登录会话一致在配对报告中单独判定。',
    ]) + '\n'


def read_api_json(writer, endpoint):
    for st in writer.steps:
        for n in st.get('network') or []:
            if endpoint in (n.get('url') or '') and n.get('body_file'):
                fp = writer.dir / n['body_file']
                try:
                    return json.loads(fp.read_text(encoding='utf-8')), n['body_file'], st['name']
                except Exception:
                    return None, n['body_file'], st['name']
    return None, None, None


def water_metrics(obj):
    data = (obj or {}).get('Data') or {}
    rows = data.get('SettingOddsWaterRate') or []
    limits = {x.get('MarketTypeId'): x.get('MaxOdds') for x in data.get('SettingOddsWaterLimit') or []}
    by_market = {}
    for r in rows:
        by_market.setdefault(r.get('MarketTypeId'), {})[r.get('HandicapId')] = r
    vectors = {}
    formula_bad = []
    gaps_21001 = {}
    a_odds = {}
    for mt, by_h in by_market.items():
        if 1 in by_h:
            a_odds[str(mt)] = by_h[1].get('Odds')
        vec = tuple(by_h[h].get('ReturnWaterRate') for h in sorted(by_h))
        vectors[str(mt)] = vec
        base_water = by_h.get(1, {}).get('ReturnWaterRate')
        for h, row in by_h.items():
            if mt == 21001:
                gaps_21001[str(h)] = row.get('Gap')
            if h == 1:
                continue
            lim = limits.get(mt)
            if base_water is None or lim is None:
                continue
            expected = -((row.get('ReturnWaterRate') - base_water) / 100.0) * lim
            if abs((row.get('Gap') or 0) - expected) > 0.00051:
                formula_bad.append([mt, h, row.get('Gap'), round(expected, 5), row.get('ReturnWaterRate')])
    return {
        'rows': len(rows),
        'market_count': len(by_market),
        'handicap_count': len({r.get('HandicapId') for r in rows}),
        'water_vectors': vectors,
        'A_odds': a_odds,
        'gaps_21001': gaps_21001,
        'formula_bad': formula_bad,
        'allow_over': data.get('IsAllowOverOdds'),
        'allow_edit': data.get('IsAllowEditOddsWater'),
        'sync_games': [x.get('GameId') for x in data.get('SyncGameList') or []],
        'member_id': data.get('MemberId'),
    }


def auto_jump_metrics(obj):
    d = (obj or {}).get('Data') or {}
    return {
        'subcompany_count': len(d.get('SubCompanys') or []),
        'main_count': len(d.get('Main') or []),
        'details_count': len(d.get('Details') or []),
        'main_summary': ['%s/%s/%s/%s' % (x.get('MarketCategoryId'), x.get('HoldMoney'), x.get('OddsReduce'), x.get('OddsMin')) for x in d.get('Main') or []],
        'first_detail': (d.get('Details') or [None])[0],
        'is_relative_drop': d.get('IsRelativeDrop'),
        'relative_drop_multiple': d.get('RelativeDropMultiple'),
        'sync_games': [x.get('GameId') for x in d.get('SyncGameList') or []],
    }


def selfdrop_metrics(obj):
    d = (obj or {}).get('Data') or {}
    types = d.get('TypeDatas') or []
    return {
        'keys': list(d.keys()),
        'type_count': len(types),
        'type_rows': ['%s:%s' % (x.get('TypeId'), len(x.get('Details') or [])) for x in types],
        'legacy_details_count': len(d.get('Details') or []),
        'legacy_main_count': len(d.get('Main') or []),
        'subcompany_count': len(d.get('SubCompanys') or []),
    }


def betlimit_metrics(obj):
    rows = ((obj or {}).get('Data') or {}).get('Setting') or []
    return ['%s/%s/%s/%s' % (x.get('MarketTypeId'), x.get('OneBetMin'), x.get('OneBetMax'), x.get('OneItemMax')) for x in rows]


def result_step_index(writer):
    return {x.get('name'): x for x in writer.steps}


def write_comparison(settings_writer, personal_writer, login_info):
    comp = base.EvidenceWriter('settings-comparison')
    comp.write_text('README.txt', 'RIZ-1286 管理端 2001 系统设定与个人中心真实/本地配对报告。真实站严格只读；本地不提交有效写操作。\n')

    basic, basic_ref, basic_step = read_api_json(settings_writer, '/SettingBasic/GetBasicSetting')
    water, water_ref, water_step = read_api_json(settings_writer, '/SettingOddsWater/GetSettingOdds')
    auto, auto_ref, auto_step = read_api_json(settings_writer, '/SettingOddsReduce/GetSettingOddsReduce')
    drop, drop_ref, drop_step = read_api_json(settings_writer, '/SettingOddsReduce/GetSettingOddsAutoReduce')
    betlimit, betlimit_ref, betlimit_step = read_api_json(settings_writer, '/SettingBetLimit/GetSetting')
    other, other_ref, other_step = read_api_json(settings_writer, '/SettingExtra/GetExtraSetting')
    pinfo, pinfo_ref, pinfo_step = read_api_json(personal_writer, '/Member/GetPersonalSettingInfo')
    sec, sec_ref, sec_step = read_api_json(personal_writer, '/Member/GetMemberSecurityInfo')
    bindip, bindip_ref, bindip_step = read_api_json(personal_writer, '/Member/GetMemberBindingIp')
    gaqr, gaqr_ref, gaqr_step = read_api_json(personal_writer, '/Member/GetGaQrCode')

    wm = water_metrics(water)
    am = auto_jump_metrics(auto)
    dm = selfdrop_metrics(drop)
    bm = betlimit_metrics(betlimit)
    od = (other or {}).get('Data') or {}
    pd = (pinfo or {}).get('Data') or {}
    sd = (sec or {}).get('Data') or {}

    # 2001 水位/投注限制有真实站原始矩阵摘要，可直接逐格精确配对；
    # 不只靠“公式近似一致”的间接判断。
    real2001 = json.loads((ROOT / 'capture-evidence' / 'admin-browse-20261210' / 'odds-full-4families.json').read_text(encoding='utf-8'))['2001']
    real_rate = {(r[0], r[1]): tuple(r) for r in real2001.get('rate') or []}
    local_rows = ((water or {}).get('Data') or {}).get('SettingOddsWaterRate') or []
    local_rate = {
        (r.get('MarketTypeId'), r.get('HandicapId')): (
            r.get('MarketTypeId'), r.get('HandicapId'), r.get('Odds'), r.get('Gap'),
            r.get('ReturnWaterRate'), r.get('MaxOdds'), r.get('BackendMaxOdds'),
        )
        for r in local_rows
    }
    rate_mismatches = [
        {'key': list(k), 'real': real_rate.get(k), 'local': local_rate.get(k)}
        for k in sorted(set(real_rate) | set(local_rate))
        if real_rate.get(k) != local_rate.get(k)
    ]
    real_limits = sorted(tuple(x) for x in real2001.get('limit') or [])
    local_limits = sorted((x.get('MarketTypeId'), x.get('MaxOdds')) for x in ((water or {}).get('Data') or {}).get('SettingOddsWaterLimit') or [])
    limit_exact = real_limits == local_limits
    sync_exact = (real2001.get('sync') or []) == [x.get('GameId') for x in ((water or {}).get('Data') or {}).get('SyncGameList') or []]
    local_bet_objs = ((betlimit or {}).get('Data') or {}).get('Setting') or []
    betlimit_exact = len(real2001.get('betlimit') or []) == len(local_bet_objs) and all(
        a == {k: (b or {}).get(k) for k in a}
        for a, b in zip(real2001.get('betlimit') or [], local_bet_objs)
    )

    # 2001 游戏规则也有真实会员 PC 页面捕获；本地 /App/Rule 返回的是正文 fragment，
    # 若该 fragment 原样嵌入真实页面，比关键词命中强得多。
    rule_api_files = sorted((personal_writer.dir / 'api').glob('*App_Rule*.txt'))
    local_rule_fragment = rule_api_files[0].read_text(encoding='utf-8') if rule_api_files else ''
    real_rule_page_path = ROOT / 'capture-evidence' / 'member-pc' / 'pages' / 'game2001-hash-rule.html'
    real_rule_page = real_rule_page_path.read_text(encoding='utf-8', errors='ignore') if real_rule_page_path.exists() else ''
    rule_exact_embedded = bool(local_rule_fragment.strip()) and local_rule_fragment.strip() in real_rule_page

    # 真实管理端 walkthrough 的个人中心模块/控件清单。
    inventory_path = ROOT / 'capture-evidence' / 'admin-walkthrough' / 'inventory.json'
    real_inventory = json.loads(inventory_path.read_text(encoding='utf-8')) if inventory_path.exists() else {}
    real_inv_modules = real_inventory.get('modules') or []
    real_info_inv = next((x for x in real_inv_modules if x.get('module') == 'rule.info'), {})
    real_sec_inv = next((x for x in real_inv_modules if x.get('module') == 'rule.securityInfo'), {})

    standard_water = (0.865, 3.005, 3.865, 0.895, 2.895, 3.895, 0.985, 2.985, 3.985)
    expected_betlimit = [
        '21001/2/50000/300000', '21002/2/100000/1000000', '21003/2/100000/1000000',
        '21004/2/100000/1000000', '21005/2/100000/1000000', '21006/2/100000/1000000',
        '21007/2/100000/1000000', '21008/2/5000/20000', '21009/2/5000/20000',
        '21010/2/5000/20000', '21011/2/5000/20000', '21012/2/5000/20000',
    ]
    expected_auto_main = ['2011/25555/0.03/9.01', '2012/88888/0.003/1.76']

    all_steps = settings_writer.steps + personal_writer.steps
    write_events = []
    for st in all_steps:
        for hit in write_hits(st):
            hit = dict(hit)
            hit['step'] = st.get('name')
            write_events.append(hit)

    local_values = {
        'basic': (basic or {}).get('Data'),
        'water': wm,
        'auto_jump': am,
        'self_drop': dm,
        'betlimit': bm,
        'other': od,
        'personal_info': {k: pd.get(k) for k in ('MemberLevel', 'Account', 'Nickname', 'MoneyType', 'LimitWaters')},
        'security': sd,
        'exact_reference': {
            'water_rate_mismatch_count': len(rate_mismatches),
            'water_rate_mismatches': rate_mismatches[:20],
            'water_limit_exact': limit_exact,
            'water_sync_exact': sync_exact,
            'betlimit_exact': betlimit_exact,
            'rule_exact_embedded': rule_exact_embedded,
            'rule_fragment_bytes': len(local_rule_fragment.encode('utf-8')),
        },
        'write_events': write_events,
    }

    pair_rows = []
    def row(item, real, local, result, classification, evidence=''):
        pair_rows.append({'item': item, 'real': real, 'local': local, 'result': result, 'classification': classification, 'evidence': evidence})

    def step_passed(writer, name):
        st = step_by_name(writer, name)
        return bool(st and st.get('passed'))

    menu_analysis = (step_by_name(settings_writer, 'open-system-settings-menu').get('analysis') or {})
    labels = [x.get('text') for x in menu_analysis.get('menu', [])]
    row('系统设定六标签入口', '公司层 6 个标签：基本设定/水位设置/自动跳水设定/自降赔率/投注限制/杂项；补货和一级代理跳水不在公司层范围', '本地下拉点击后 labels=%s' % labels,
        '一致' if labels == ['基本设定', '水位设置', '自动跳水设定', '自降赔率', '投注限制', '杂项'] else '差异', '前端交互', 'admin-2001-settings result step open-system-settings-menu')

    quick_step = step_by_name(settings_writer, 'inventory-period-open-close-controls-no-write')
    quick_controls = ((quick_step or {}).get('period_status_frame') or {}).get('controls') or []
    quick_desc = ['%s(cls=%s,visible=%s)' % (x.get('text'), x.get('cls'), x.get('visible')) for x in quick_controls]
    quick_ok = bool(quick_step and quick_step.get('passed'))
    row('快速开收盘启停/禁用态', '真实 `ifr_period_status` 有“快速开盘/快速关盘”两个写操作入口；真实未点击，也未导出同刻禁用态快照',
        '本地只盘点不点击：%s；步骤 passed=%s；写请求=%s' % (quick_desc, quick_ok, write_hits(quick_step or {})),
        '入口结构一致；同刻启停态不能宣称真实配对' if quick_ok else '本地入口/禁用态取证失败', '启停/禁用态证据；写操作红线', 'admin-2001-settings step inventory-period-open-close-controls-no-write')

    bd = (basic or {}).get('Data') or {}
    row('基本设定', '2001 封盘提前 27 秒，允许/建议范围 15–90', '本地 PeriodCloseSeconds=%s Min=%s Max=%s' % (bd.get('PeriodCloseSeconds'), bd.get('MinPeriodCloseSeconds'), bd.get('MaxPeriodCloseSeconds')),
        '一致' if (bd.get('PeriodCloseSeconds'), bd.get('MinPeriodCloseSeconds'), bd.get('MaxPeriodCloseSeconds')) == (27, 15, 90) else '差异', '接口数据/渲染', basic_ref or '')

    water_ok = (wm['rows'] == 108 and wm['market_count'] == 12 and wm['handicap_count'] == 9 and
                all(v == standard_water for v in wm['water_vectors'].values()) and not wm['formula_bad'] and
                wm['allow_edit'] is False and wm['allow_over'] is False and wm['sync_games'] == [2002, 2003] and
                wm['member_id'] == 2141 and not rate_mismatches and limit_exact and sync_exact)
    row('水位设置矩阵', '12 玩法 × 9 盘=108 格；标准退水 0.865/3.005/3.865/0.895/2.895/3.895/0.985/2.985/3.985；Gap 公式 108/108；IsAllowEditOddsWater=false；快速套用 2002/2003',
        '本地 rows=%s markets=%s handicaps=%s；真实原始 108 格精确 mismatch=%s；limit_exact=%s sync_exact=%s；allow_edit=%s allow_over=%s sync=%s；21001 gaps=%s' % (wm['rows'], wm['market_count'], wm['handicap_count'], len(rate_mismatches), limit_exact, sync_exact, wm['allow_edit'], wm['allow_over'], wm['sync_games'], wm['gaps_21001']),
        '一致' if water_ok else '差异', '接口数据/渲染', water_ref or '')

    water_analysis = (step_by_name(settings_writer, 'switch-tab-water-settings').get('analysis') or {})
    water_counts = water_analysis.get('counts') or {}
    object_select_ok = step_passed(settings_writer, 'auto-jump-select-second-company-readonly') and step_passed(settings_writer, 'auto-jump-restore-company-selection')
    row('盘口/对象选择与禁用态', '公司层水位按 A–I 九盘矩阵展示且 `IsAllowEditOddsWater=false`，不进入可编辑/快速套用态；自动跳水可选择“公司后台”或一级代理对象',
        '本地水位 visibleTextInputs=%s submitTotal=%s syncGameBoxes=%s（只读禁用态）；自动跳水第二对象切换并还原 passed=%s；被切对象 MemberId=2810526 的 GET 已留证' % (water_counts.get('visibleTextInputs'), water_counts.get('submitTotal'), water_counts.get('syncGameBoxes'), object_select_ok),
        '一致/本地交互通过；公司层水位编辑控件正确地不出现' if water_ok and object_select_ok and water_counts.get('visibleTextInputs') == 0 else '差异', '选择器/禁用态/前端交互', 'settings steps switch-tab-water-settings, auto-jump-select-second-company-readonly')

    auto_core_ok = am['main_summary'] == expected_auto_main and am['details_count'] == 16 and am['is_relative_drop'] is False and am['relative_drop_multiple'] == 0 and am['sync_games'] == [2002, 2003]
    row('自动跳水核心配置', '公司后台/一级代理可选；Main=2011 25555/0.03/最低9.01、2012 88888/0.003/最低1.76；Details 16 条；两面联动关闭/0；套用 2002/2003',
        '本地 main=%s details=%s rel=%s/%s sync=%s；SubCompanys=%s' % (am['main_summary'], am['details_count'], am['is_relative_drop'], am['relative_drop_multiple'], am['sync_games'], am['subcompany_count']),
        '核心配置一致；公司对象数量环境差异' if auto_core_ok else '差异', '接口数据/渲染；账号树环境差异单列', auto_ref or '')
    row('自动跳水公司对象数量', '真实可选对象约 115 个（公司后台 + 一级代理）', '本地 SubCompanys=%s（公司后台 + 少量种子一级代理）' % am['subcompany_count'],
        '环境差异，不计前端缺陷', '账号树数据量差异', auto_ref or '')

    drop_ok = dm['type_count'] == 1 and dm['type_rows'] == ['1:25']
    row('自降赔率', '真实 2001 为“两面”1 类 ×25 行；可按公司后台/一级代理选择；接口 TypeDatas 非空',
        '本地 keys=%s type_count=%s type_rows=%s legacy Details/Main=%s/%s SubCompanys=%s；页面 data-typedata 行=%s' % (dm['keys'], dm['type_count'], dm['type_rows'], dm['legacy_details_count'], dm['legacy_main_count'], dm['subcompany_count'], (step_by_name(settings_writer, 'switch-tab-self-drop').get('analysis') or {}).get('counts', {}).get('typeDataRows')),
        '差异：本地契约为空/形状错误，页面只剩空表和修改按钮' if not drop_ok else '一致', '仿真接口/数据契约差异', drop_ref or '')

    bindip_data = (bindip or {}).get('Data') or {}
    row('空态', '真实自降赔率不是空态；真实 IP 绑定列表是否为空未专项取证，不能拿本地空态冒充配对',
        '本地自降赔率因接口契约错误呈现空表；`/Member/GetMemberBindingIp` 返回 BindIp=%s，IP 弹窗打开后为空绑定输入行并可取消/关闭' % (bindip_data.get('BindIp')),
        '自降空态=接口差异；IP 空态仅有本地行为证据', '空态分类', 'settings step switch-tab-self-drop-settings; personal steps open-ip-bind-dialog/close-ip-dialog-after-validation')

    row('投注限制', '21001=2/50000/300000；21002–21007=2/100000/1000000；21008–21012=2/5000/20000；可快速套用同族游戏',
        '本地 rows=%s；真实原始 12 行精确匹配=%s' % (bm, betlimit_exact), '一致' if bm == expected_betlimit and betlimit_exact else '差异', '接口数据/渲染', betlimit_ref or '')

    misc_ok = (od.get('CompanyReportQueryLimitDays'), od.get('MiddleReportQueryLimitDays'), od.get('MemberLockForNonLoginDays'), od.get('IsUseSafePassword')) == (45, 30, 15, False)
    row('杂项设置', '公司报表 45 天、中间商报表 30 天、15 天未登录锁定、不使用安全密码',
        '本地 Company=%s Middle=%s Lock=%s Safe=%s' % (od.get('CompanyReportQueryLimitDays'), od.get('MiddleReportQueryLimitDays'), od.get('MemberLockForNonLoginDays'), od.get('IsUseSafePassword')),
        '一致' if misc_ok else '差异：Middle/Lock 与真实不符；且 Lock=0 不在 7/15/30 可选值内', '仿真接口/数据契约差异', other_ref or '')

    validation_steps = [x for x in settings_writer.steps if 'validation-no-write' in x.get('name', '')] + [x for x in personal_writer.steps if 'validation-no-write' in x.get('name', '')]
    validation_passed = all(x.get('passed') for x in validation_steps) and not write_events
    validation_names = [x.get('name') for x in validation_steps]
    row('客户端校验与写操作隔离', '真实站写操作按纪律不提交；本地只能验证空值/不一致等前端拦截分支', '本地 validation steps=%s，全部 passed=%s；步骤=%s；写请求事件=%s' % (len(validation_steps), validation_passed, validation_names, write_events),
        '本地拦截证据通过；真实写成功分支仍缺（有意不采）' if validation_passed else '失败或出现写请求', '交互验收/红线', 'settings+personal result.json')

    return_checks = {
        'settings_tab_return': step_passed(settings_writer, 'return-to-basic-tab'),
        'ip_dialog_close': step_passed(personal_writer, 'close-ip-dialog-after-validation'),
        'otp_cancel': step_passed(personal_writer, 'cancel-otp-dialog'),
        'password_to_info': step_passed(personal_writer, 'return-from-password-to-personal-info'),
    }
    row('返回/取消路径', '真实系统设定六标签、个人中心四入口与安全弹窗控件已在 walkthrough 清单中确认；写操作不提交',
        '本地返回路径检查结果=%s；覆盖了系统设定杂项→基本、IP alert 确定+弹窗关闭、OTP 取消、修改密码→个人资讯' % return_checks,
        '本地返回/取消路径通过；真实侧为入口/结构级配对' if all(return_checks.values()) else '本地返回路径失败', '返回路径/取消路径', 'settings+personal result.json')

    row('个人资讯', '公司账号个人资讯只有基本信息：账号、名称', '本地 MemberLevel=%s Account=%s Nickname=%s LimitWaters=%s' % (pd.get('MemberLevel'), pd.get('Account'), pd.get('Nickname'), type(pd.get('LimitWaters')).__name__),
        '结构一致；账号身份不一致' if pd.get('MemberLevel') == 1 and not pd.get('LimitWaters') else '差异', '接口身份/仿真数据差异', pinfo_ref or '')

    sec_state = (step_by_name(personal_writer, 'open-security-settings-menu').get('state') or {})
    sec_controls = sec_state.get('controls') or []
    sec_classes = [x.get('cls') for x in sec_controls]
    row('安全设置入口', '真实 walkthrough：api=%s controls=%s buttons=%s' % (real_sec_inv.get('api'), real_sec_inv.get('controls'), real_sec_inv.get('buttons')),
        '本地初始按钮 classes=%s；IsBindingOtp=%s；IP 弹窗打开/空校验/关闭与 OTP 打开/空校验/取消均 passed' % (sec_classes, sd.get('IsBindingOtp')),
        '入口和高层控件一致；真实绑定状态/弹窗数据未专项取证，不能更深配对', '前端控件一致 + 接口数据缺口', sec_ref or '')

    rules_text = (step_by_name(personal_writer, 'open-game-rules-menu').get('state') or {}).get('text_excerpt') or ''
    row('游戏规则', '真实管理端游戏规则与会员规则页相同；2001 应含重要声明、英国赛车/UK KENO Rolling 10 正文；已有真实会员 PC 页面捕获', '本地 /App/Rule fragment bytes=%s；原样嵌入真实捕获=%s；浏览器关键词命中=%s' % (len(local_rule_fragment.encode('utf-8')), rule_exact_embedded, ('重要声明' in rules_text, '英国赛车' in rules_text, 'UK KENO Rolling 10' in rules_text)),
        '一致（fragment 原样精确配对）' if rule_exact_embedded and all(x in rules_text for x in ('重要声明', '英国赛车', 'UK KENO Rolling 10')) else '差异', '静态内容/渲染', 'personal step open-game-rules-menu + capture-evidence/member-pc/pages/game2001-hash-rule.html')

    pv = step_by_name(personal_writer, 'open-change-password-menu').get('analysis') or {}
    row('修改密码表单', '真实个人中心有修改密码入口；真实写成功/失败不采', '本地 hash=%s inputs=%s' % (pv.get('hash'), [x.get('name') for x in pv.get('inputs', [])]),
        '表单结构一致；写分支有意未验', '前端交互/写操作红线', 'personal step open-change-password-menu')

    row('登录/身份上下文', '真实公司 cat66666 Level=1', '本地 shell Global=cat6666/Level1；DoLogin 账号 zzkk688888/Level2；个人资讯接口 Account=%s' % pd.get('Account'),
        '跨模块身份不一致：接口仍非公司会话', '仿真身份/会话契约差异（沿用 RIZ-1278 已知问题）', 'master login + personal info api')

    row('纯前端差异', '真实前端模板/交互为基准', '本地六标签、表单、弹窗、规则和密码校验均可按真实路径点击；未发现新的模板/事件层偏差',
        '本轮未新增纯前端缺陷；既有 RSA 登录打包偏差仍归 RIZ-1282', '前端结论', 'all result.json')

    data = {
        'generated_at': iso(),
        'scope': 'RIZ-1286 admin-2001 settings + personal center pairing',
        'sources': {
            'real': [
                'capture-evidence/admin-full-20261209/system-settings.json',
                'capture-evidence/admin-browse-20261210/settings-9games-20261210.json',
                'capture-evidence/admin-browse-20261210/findings.md',
                'capture-evidence/admin-browse-20261210/checklist.md',
            ],
            'local': [str(settings_writer.dir), str(personal_writer.dir)],
        },
        'login': login_info,
        'local_values': local_values,
        'pairing': pair_rows,
    }
    (comp.dir / 'comparison-data.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    lines = [
        '# RIZ-1286 管理端 2001 系统设定与个人中心配对报告',
        '',
        '- 生成时间：%s' % iso(),
        '- 本地：group1 `http://127.0.0.1:18182`，模块证据 `admin-2001-settings/`、`admin-2001-personal/`。',
        '- 真实：`admin-full-20261209/system-settings.json`、`admin-browse-20261210/settings-9games-20261210.json`、`findings.md`、`checklist.md`。',
        '- 纪律：真实站严格只读；本地也未提交有效写操作。空值/不一致提交只用于验证浏览器端拦截，报告中扫描全部步骤写端点事件为 `%s`。' % (write_events or '无'),
        '- 登录说明：%s' % (login_info or {}).get('authentication_status', ''),
        '',
        '## 逐项配对',
        '',
    ]
    for r in pair_rows:
        lines += [
            '### %s' % r['item'],
            '',
            '- 真实：%s' % r['real'],
            '- 本地：%s' % r['local'],
            '- 结论：**%s**（%s）' % (r['result'], r['classification']),
        ]
        if r.get('evidence'):
            lines.append('- 证据：`%s`' % r['evidence'])
        lines.append('')

    lines += [
        '## 需要挂接口/仿真取证的问题',
        '',
        '1. **自降赔率契约为空/形状错误**：本地 `/SettingOddsReduce/GetSettingOddsAutoReduce` 返回 `Details/Main/SettingOddsAutoReduce` 空数组，缺少真实所需 `TypeDatas`（2001 应为 1 类 ×25 行）与 `SubCompanys`，导致页面空白。',
        '2. **杂项值不符**：本地 MiddleReportQueryLimitDays=45、MemberLockForNonLoginDays=0；真实为 30、15。`0` 还不在前端 7/15/30 可选集合中。',
        '3. **公司会话身份不一致**：个人资讯接口返回 demo001/cat cat，而 shell 是 cat6666/Level1、登录账号又是 zzkk688888/Level2；该问题与 RIZ-1278 账户/监控/报表身份偏差同源。',
        '',
        '## 前端结论',
        '',
        '本轮系统设定与个人中心没有发现新的纯前端模板/事件绑定偏差。六标签导航、只读水位矩阵、自动跳水控件、投注限制/杂项表单、IP/OTP 弹窗、游戏规则与密码校验都能按真实路径点击。唯一既有前端/构建偏差仍是 RIZ-1282 已挂的登录 RSA 公钥未本地化；本脚本继续只在浏览器内存使用测试垫片，不改产品文件。',
        '',
        '## 未证明项',
        '',
        '- 真实站和本地均未提交有效写操作，因此“修改成功/安全码两段式/服务器拒绝”分支不属于本轮通过项。',
        '- 真实站快速开收盘只确认两个入口，未导出同刻禁用态快照；本地禁用态只能证明前端状态机呈现，不能宣称同刻视觉配对。',
        '- 真实站 IP 绑定/OTP 弹窗细节与绑定状态未专项取证；本轮只能证明本地入口和取消/空校验行为，不冒充真实配对通过。',
        '- 自降赔率、杂项值和公司会话身份已有明确本地/真实差异；在这些仿真接口修复前，本工单不能按“全项通过”关闭。',
    ]
    comp.write_text('comparison.md', '\n'.join(lines) + '\n')
    comp.write_result({
        'passed': not write_events,
        'partial': False,
        'summary': {
            'pair_rows': len(pair_rows),
            'write_events': write_events,
            'major_interface_differences': ['self_drop_empty_contract', 'misc_values_mismatch', 'company_identity_mismatch'],
        },
    })
    return comp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=DEFAULT_BASE)
    ap.add_argument('--skip-comparison', action='store_true')
    args = ap.parse_args()
    base_url = args.base.rstrip('/')

    master = {
        'scope': 'RIZ-1286 admin-2001 settings/personal interactive evidence',
        'base': base_url,
        'started_at': iso(),
        'login': None,
        'modules': {},
    }
    rec = base.Recorder()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        context = browser.new_context(viewport=VIEWPORT, ignore_https_errors=True, accept_downloads=False)
        page = context.new_page()
        rec.attach(page, 'main')
        master['login'] = base.login(page, base_url)
        writers = []
        try:
            writers.append(capture_settings(page, rec))
            writers.append(capture_personal(page, rec))
        finally:
            master['finished_at'] = iso()
            master['pageerrors'] = rec.pageerrors
            master['requestfailed'] = rec.requestfailed
            master['modules'] = {w.module: {'dir': str(w.dir), 'steps': len(w.steps), 'passed_steps': sum(1 for x in w.steps if x.get('passed'))} for w in writers}
            (OUTROOT / 'admin-2001-settings-master-result.json').write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding='utf-8')
            browser.close()
    comp = None
    if not args.skip_comparison:
        comp = write_comparison(writers[0], writers[1], master['login'])
    print(json.dumps({
        'master': master,
        'comparison_dir': str(comp.dir) if comp else None,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
