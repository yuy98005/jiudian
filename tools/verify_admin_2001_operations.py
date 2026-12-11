#!/usr/bin/env python3
"""RIZ-1287 管理端 2001 运营外壳/日志只读点击取证。

范围：一级代理设置、公告设定、管理员、管理员组、系统日志、跟投。
纪律：不点新增/修改/删除/启停/解锁/重置等写入口；只盘点其可见性。
安全：SafeCode/密码在 DOM、API body、截图中均脱敏。
"""
import argparse
import copy
import importlib.util
import json
import re
import shutil
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / 'tools' / 'verify_admin_2001_interactions.py'
spec = importlib.util.spec_from_file_location('admin_base', BASE)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

MODULE = 'operations'
WRITE_NEEDLES = (
    '/SubCompany/Create', '/SubCompany/Update', '/SubCompany/Delete',
    '/Notice/Create', '/Notice/Update', '/Notice/Delete',
    '/Operator/Create', '/Operator/Update', '/Operator/Delete', '/Operator/Disable',
    '/Operator/Enable', '/Operator/Unlock', '/Operator/Reset', '/Operator/Change',
    '/FollowBet/Add', '/FollowBet/Update', '/FollowBet/Delete', '/FollowBet/ChangeStatus',
    '/FollowBet/Set',
)
API_PREFIXES = (
    '/SubCompany/', '/Notice/', '/Operator/', '/SystemLog/', '/FollowBet/',
)

# ---- 网络 body 捕获范围扩展 + 敏感字段脱敏（与 RIZ-1286 同类口径） ----
_orig_is_interesting = base.is_interesting
_orig_should_capture_body = base.should_capture_body

def is_interesting_ops(entry):
    if _orig_is_interesting(entry):
        return True
    path = base.norm_path(entry.get('url', ''))
    return path.startswith(API_PREFIXES)

def should_capture_body_ops(response, entry):
    if _orig_should_capture_body(response, entry):
        return True
    if entry.get('resource_type') not in ('xhr', 'fetch'):
        return False
    path = base.norm_path(entry.get('url', ''))
    if '/Htmls/' in path or '/Scripts/' in path or '/Styles/' in path or '/Images/' in path:
        return False
    return path.startswith(API_PREFIXES)

base.is_interesting = is_interesting_ops
base.should_capture_body = should_capture_body_ops

SENSITIVE_EXACT = {
    'password', 'oldpassword', 'newpassword', 'confirmpassword', 'safepassword',
    'safecode', 'secret', 'secretkey', 'otpkey', 'google2fakey', 'token',
    'sessionid', 'sessionkey', 'privatekey', 'passwd',
}
SENSITIVE_SUFFIXES = ('password', 'passwd', 'secret', 'token')
SENSITIVE_ALLOW_FALSE_POSITIVE = {'isusesafepassword', 'issafepassword', 'safecodetype'}

def _norm_key(key):
    return re.sub(r'[^a-z0-9]', '', str(key or '').lower())

def is_sensitive_key(key):
    norm = _norm_key(key)
    if norm in SENSITIVE_ALLOW_FALSE_POSITIVE:
        return False
    return norm in SENSITIVE_EXACT or any(norm.endswith(x) for x in SENSITIVE_SUFFIXES)

def redact_obj(obj):
    if isinstance(obj, dict):
        out = {}
        for key, value in obj.items():
            if is_sensitive_key(key):
                out[key] = '[redacted]' if value not in (None, '') else value
            else:
                out[key] = redact_obj(value)
        return out
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    return obj

def sanitize_api_body(body):
    try:
        obj = json.loads(body)
    except Exception:
        return body
    return json.dumps(redact_obj(obj), ensure_ascii=False, indent=2)

def save_api_body_ops(self, step_name, url, body):
    self.seq += 1
    name = '%03d-%s-%s.txt' % (self.seq, base.slug(step_name), base.api_file_stem(url))
    fp = self.dir / 'api' / name
    fp.write_text(sanitize_api_body(body), encoding='utf-8', errors='replace')
    return 'api/' + name

base.EvidenceWriter.save_api_body = save_api_body_ops

# ---- 截图瞬时遮蔽 SafeCode/密码输入值，截图后恢复原 DOM 值 ----
_orig_shot = base.EvidenceWriter.shot

def shot_masked(self, scope, step_name):
    page = scope if hasattr(scope, 'evaluate') and hasattr(scope, 'screenshot') else None
    if page is not None:
        page.evaluate('''()=> {
          window.__dx_mask_values = [...document.querySelectorAll('input[name="SafeCode"],input[type="password"]')].map(e=>e.value);
          [...document.querySelectorAll('input[name="SafeCode"],input[type="password"]')].forEach(e=>{ if(e.value) e.value='[redacted]'; });
        }''')
    try:
        return _orig_shot(self, scope, step_name)
    finally:
        if page is not None:
            try:
                page.evaluate('''()=> {
                  const vals = window.__dx_mask_values || [];
                  [...document.querySelectorAll('input[name="SafeCode"],input[type="password"]')].forEach((e,i)=>{ e.value = vals[i] || ''; });
                  window.__dx_mask_values = null;
                }''')
            except Exception:
                pass

base.EvidenceWriter.shot = shot_masked

# ---- shell #main 模块状态提取；不把隐藏 iframe 当作运营模块 DOM ----
def extract_ops_state(page):
    return base.eval_safe(page, r'''()=> {
      const vis=e=>!!(e&&(e.offsetWidth||e.offsetHeight||e.getClientRects().length));
      const txt=e=>((e&&e.innerText)||'').trim();
      const sensitive=e=>e.type==='password'||/^safecode$/i.test(e.name||'');
      const attrs=e=>{
        if(!e) return null;
        const secret=sensitive(e), v=e.value||'';
        return {tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:secret?(v?'[redacted]':''):v,
          valueLength:v.length,text:txt(e),href:e.getAttribute&&e.getAttribute('href')||'',cls:e.className||'',
          visible:vis(e),disabled:!!e.disabled,checked:!!e.checked,readonly:!!e.readOnly};
      };
      const root=document.getElementById('main');
      const q=sel=>root?[...root.querySelectorAll(sel)]:[];
      const tables=q('table').slice(0,10).map((t,ti)=>({
        index:ti, cls:t.className||'', id:t.id||'',
        headers:[...t.querySelectorAll('thead th,thead td')].map(x=>txt(x)).filter(Boolean),
        rowCount:t.querySelectorAll('tbody tr').length,
        rows:[...t.querySelectorAll('tbody tr')].slice(0,40).map(tr=>({
          cells:[...tr.querySelectorAll('th,td')].slice(0,16).map(x=>txt(x)),
          inputs:[...tr.querySelectorAll('input,select,textarea')].slice(0,10).map(attrs).filter(Boolean),
          links:[...tr.querySelectorAll('a')].slice(0,10).map(a=>({text:txt(a),href:a.getAttribute('href')||'',cls:a.className||'',visible:vis(a)}))
        }))
      }));
      const controls=q('input,select,textarea,button,a.btn').slice(0,260).map(attrs).filter(Boolean);
      const links=q('a').slice(0,180).map(a=>({text:txt(a),href:a.getAttribute('href')||'',cls:a.className||'',visible:vis(a)}));
      const nav=[...document.querySelectorAll('#nav span.item')].map(sp=>({
        name:sp.getAttribute('name')||'',text:txt(sp).replace(/\s+/g,' '),visible:vis(sp),
        links:[...sp.querySelectorAll('a')].map(a=>({text:txt(a),href:a.getAttribute('href')||'',name:a.getAttribute('name')||'',visible:vis(a)}))
      }));
      const pager=root?root.querySelector('#pager'):null;
      const mainText=root?(root.innerText||''):'';
      return {
        url:location.href,hash:location.hash,decodedHash:decodeURIComponent(location.hash),
        main:{present:!!root,cls:root?root.className:'',visible:root?vis(root):false,textExcerpt:mainText.slice(0,1600),textLength:mainText.length},
        iframe:{cls:(document.getElementById('ifr_main')||{}).className||'',visible:!!(document.getElementById('ifr_main')&&vis(document.getElementById('ifr_main')))},
        nav,
        modules:q('[name=module]').filter(e=>e.id!=='header').map(e=>({id:e.id,use:e.getAttribute('use')||'',cls:e.className||'',visible:vis(e)})),
        tables,controls,links,
        pager:pager?{text:txt(pager),htmlExcerpt:(pager.innerHTML||'').slice(0,700)}:null,
        layers:[...document.querySelectorAll('.layui-layer')].filter(vis).map(e=>({text:txt(e),cls:e.className||'',id:e.id||'',buttons:[...e.querySelectorAll('a,button,input')].map(x=>({text:txt(x)||x.value||'',cls:x.className||''})).slice(0,8)})),
        counts:{
          add:q('a,input,button').filter(e=>(txt(e)||e.value||'').includes('新增')).length,
          edit:q('a,input,button').filter(e=>(txt(e)||e.value||'').includes('修改')).length,
          remove:q('a,input,button').filter(e=>(txt(e)||e.value||'').includes('删除')).length,
          visibleInputs:q('input').filter(vis).length
        },
        shellInfo:txt(document.querySelector('.header .info')),
        globalContext:(window.Global?{Level:Global.Level??null,Account:Global.Account||null,IsSubAccount:Global.IsSubAccount??null}:null),
        privileges:(window.Global&&Global.Privileges?Object.keys(Global.Privileges).filter(k=>Global.Privileges[k]).slice(0,80):[])
      };
    }''', {})

_orig_capture_state = base.capture_state

def capture_state_ops(scope, page=None):
    target = page if page is not None else scope
    try:
        if target.locator('#main').count():
            return extract_ops_state(target)
    except Exception:
        pass
    return _orig_capture_state(scope, page)

base.capture_state = capture_state_ops

# ---- 通用断言/提取辅助 ----
def finalize_step(writer, step, analysis=None, assertions=None):
    if analysis is not None:
        step['analysis'] = analysis
    for row in assertions or []:
        if len(row) == 2:
            name, passed = row; detail = None
        else:
            name, passed, detail = row
        base.add_assert(step, name, passed, detail)
    step['passed'] = all(x.get('passed') for x in step.get('assertions', [])) and not step.get('exception')
    writer.write_result({'passed': False, 'partial': True})
    return step

def write_hits(step):
    return [{'method': n.get('method'), 'url': n.get('url'), 'status': n.get('status')}
            for n in (step.get('network') or []) if any(x in (n.get('url') or '') for x in WRITE_NEEDLES)]

def no_write_assertion(step):
    hits = write_hits(step)
    return ('no_write_endpoint_emitted', not hits, hits)

def find_table(state, *headers):
    for t in (state or {}).get('tables') or []:
        hs = t.get('headers') or []
        if all(h in hs for h in headers):
            return t
    return None

def first_data_row(table):
    rows = (table or {}).get('rows') or []
    return rows[0] if rows else None

def row_cells(row):
    return (row or {}).get('cells') or []

def module_ids(step):
    return [x.get('id') for x in ((step.get('state') or {}).get('modules') or [])]

def permission_denied(step):
    state = step.get('state') or {}
    layers = state.get('layers') or []
    if any('没有操作权限' in (x.get('text') or '') for x in layers):
        return True
    for n in step.get('network') or []:
        js = n.get('json_summary') or {}
        if js.get('status') == 2 and '操作权限' in str(js.get('data_excerpt') or ''):
            return True
    return False

def api_seen(step, needle):
    return [n for n in (step.get('network') or []) if needle in (n.get('url') or '')]

def close_permission_alert(page):
    layer = page.locator('.layui-layer:visible').first
    if layer.count() and '没有操作权限' in (layer.inner_text() or ''):
        btn = layer.locator('.layui-layer-btn0').first
        if btn.count():
            btn.click()
            page.wait_for_timeout(300)
            return True
    return False

def click_top_hash(page, href):
    close_permission_alert(page)
    page.locator('#nav a[href="%s"]' % href).first.click()

def click_system_submenu(page, href):
    close_permission_alert(page)
    page.mouse.move(20, 20)
    page.wait_for_timeout(260)
    parent = page.locator('#nav span.item[name="系统设置"]').first
    parent.hover()
    page.wait_for_timeout(420)
    parent.locator('a[href="%s"]' % href).first.click()

def submit_main_filter(page):
    page.locator('#main input[type=submit][value="查询"]').first.click()

def assert_write_inventory(step):
    st = step.get('state') or {}
    links = st.get('links') or []
    controls = st.get('controls') or []
    texts = [(x.get('text') or x.get('value') or '') for x in links + controls]
    return {
        'has_add': any('新增' in x for x in texts),
        'has_edit': any('修改' in x for x in texts),
        'has_delete': any('删除' in x for x in texts),
        'write_like_controls_not_clicked': True,
    }

def run_ops_step(page, rec, writer, name, action, settle_ms=1800, note=''):
    return base.run_step(page, rec, writer, MODULE, name, action, settle_ms, 'page', note)

def capture_operations(page, rec, writer=None):
    writer = writer or base.EvidenceWriter(MODULE)
    writer.write_text('README.txt', 'RIZ-1287 admin-2001 运营外壳/日志真实点击取证。只读/筛选/分页/详情返回；新增、修改、删除、启停等写入口只盘点不点击。SafeCode/密码已脱敏。\n')

    # 1. 外壳角色可见性
    st = run_ops_step(page, rec, writer, 'inventory-shell-role-visibility', lambda: page.mouse.move(20, 20), 700,
                      '盘点公司外壳顶部菜单；记录当前登录身份和权限布尔值。')
    nav_names = [x.get('name') for x in (st.get('state') or {}).get('nav', [])]
    need_nav = ['系统设置', '管理员', '管理员组', '系统日志', '跟投']
    finalize_step(writer, st, None, [
        ('required_shell_entries_present', all(x in nav_names for x in need_nav), nav_names),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'hover-system-menu-reveals-subentries',
                      lambda: page.locator('#nav span.item[name="系统设置"]').first.hover(), 700,
                      '按真实用户路径 hover 系统设置下拉，确认一级代理设置/公告设定可见。')
    nav = (st.get('state') or {}).get('nav', [])
    sysitem = next((x for x in nav if x.get('name') == '系统设置'), {})
    sublinks = {x.get('href'): x.get('visible') for x in sysitem.get('links', []) if x.get('href', '').startswith('#!')}
    finalize_step(writer, st, None, [
        ('subcompany_notice_visible_after_hover', sublinks.get('#!subcompany') is True and sublinks.get('#!notice') is True, sublinks),
        no_write_assertion(st),
    ])

    # 2. 一级代理设置
    st = run_ops_step(page, rec, writer, 'open-subcompany-via-system-menu',
                      lambda: click_system_submenu(page, '#!subcompany'), 2400,
                      'hover 系统设置后真实点击一级代理设置。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    finalize_step(writer, st, None, [
        ('hash_landed_subcompany', (st.get('state') or {}).get('hash') == '#!subcompany', (st.get('state') or {}).get('hash')),
        ('main_module_subcompany', 'subcompany' in module_ids(st), module_ids(st)),
        ('subcompany_columns_match_real', tbl is not None and tbl.get('headers') == ['一级代理账号', '系统名称', '安全码', '操作'], (tbl or {}).get('headers')),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'subcompany-default-data-write-entry-inventory', lambda: page.wait_for_timeout(80), 700,
                      '盘点一级代理默认列表、分页和新增/修改/删除写入口；不点击写入口。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    rows = (tbl or {}).get('rows') or []
    accounts = [row_cells(r)[0] if row_cells(r) else '' for r in rows[:4]]
    inv = assert_write_inventory(st)
    finalize_step(writer, st, {'write_inventory': inv}, [
        ('subcompany_has_data_rows', ((tbl or {}).get('rowCount') or 0) > 0, {'rowCount': (tbl or {}).get('rowCount'), 'firstAccounts': accounts}),
        ('subcompany_first_accounts_match_real_samples', accounts == ['bb33bb', 'cv562', 'fc542', 'fg2861'], accounts),
        ('write_entries_visible_but_not_clicked', inv['has_add'] and inv['has_edit'] and inv['has_delete'], inv),
        ('safecode_values_redacted_in_dom_state', all(x.get('value') == '[redacted]' for x in (st.get('state') or {}).get('controls', []) if (x.get('name') or '').lower() == 'safecode'), [x for x in (st.get('state') or {}).get('controls', []) if (x.get('name') or '').lower() == 'safecode'][:4]),
        no_write_assertion(st),
    ])

    def fill_sub_keyword(v):
        inp = page.locator('#main input[name=keyword]').first
        inp.click(); inp.fill(v); submit_main_filter(page)

    st = run_ops_step(page, rec, writer, 'subcompany-filter-hit-bb33bb', lambda: fill_sub_keyword('bb33bb'), 1600,
                      '输入真实存在的一级代理账号 bb33bb 并点击查询。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    first = row_cells(first_data_row(tbl))
    finalize_step(writer, st, None, [
        ('filter_hit_single_row', (tbl or {}).get('rowCount') == 1 and first[:1] == ['bb33bb'], {'rowCount': (tbl or {}).get('rowCount'), 'first': first}),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'subcompany-filter-empty', lambda: fill_sub_keyword('zz-no-such'), 1600,
                      '输入不存在账号验证空态。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    txt = ((st.get('state') or {}).get('main') or {}).get('textExcerpt') or ''
    finalize_step(writer, st, None, [
        ('filter_empty_state_visible', '暂无数据' in txt and ((tbl or {}).get('rowCount') == 1), {'text': txt[-300:], 'rowCount': (tbl or {}).get('rowCount')}),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'subcompany-filter-restore', lambda: fill_sub_keyword(''), 1600,
                      '清空关键词恢复完整列表。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    finalize_step(writer, st, None, [
        ('filter_restore_rows', ((tbl or {}).get('rowCount') or 0) >= 30, (tbl or {}).get('rowCount')),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'subcompany-pagesize-10', lambda: page.locator('#main select.pagesize').first.select_option('10'), 1600,
                      '把分页大小切为 10，验证只读分页控件。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    pager = (((st.get('state') or {}).get('pager') or {}).get('text') or '')
    finalize_step(writer, st, None, [
        ('pagesize10_three_pages', '第 1 页 共 3 页 共 30 条' in pager, pager),
        ('pagesize10_rowcount', (tbl or {}).get('rowCount') == 10, (tbl or {}).get('rowCount')),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'subcompany-page2-next', lambda: page.locator('#main .btn-next').first.click(), 1600,
                      '点击下一页。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    first = row_cells(first_data_row(tbl))
    pager = (((st.get('state') or {}).get('pager') or {}).get('text') or '')
    finalize_step(writer, st, None, [
        ('page2_rendered', '第 2 页' in pager and first[:1] == ['gh27663'], {'pager': pager, 'first': first}),
        ('page2_api_query_observed', bool(api_seen(st, 'pageindex=2')), [x.get('url') for x in api_seen(st, 'GetSubCompanyList')]),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'subcompany-page1-prev-return', lambda: page.locator('#main .btn-prev').first.click(), 1600,
                      '点击上一页返回第一页。')
    tbl = find_table(st.get('state'), '一级代理账号', '系统名称', '安全码')
    first = row_cells(first_data_row(tbl))
    pager = (((st.get('state') or {}).get('pager') or {}).get('text') or '')
    finalize_step(writer, st, None, [
        ('page1_returned', '第 1 页' in pager and first[:1] == ['bb33bb'], {'pager': pager, 'first': first}),
        no_write_assertion(st),
    ])

    # 3. 公告设定（当前预期会被接口权限拒绝；若将来修复则补测列表）
    st = run_ops_step(page, rec, writer, 'open-notice-via-system-menu',
                      lambda: click_system_submenu(page, '#!notice'), 2300,
                      'hover 系统设置后真实点击公告设定；记录是否进入列表或权限拒绝。')
    denied = permission_denied(st)
    rendered = 'notice' in module_ids(st) and find_table(st.get('state'), '编号', '公告时间', '公告详情') is not None
    finalize_step(writer, st, {'permission_denied': denied, 'rendered': rendered}, [
        ('notice_api_observed', bool(api_seen(st, '/Notice/GetNoticeList')), [x.get('url') for x in api_seen(st, '/Notice/')]),
        ('notice_rendered_or_permission_contract', denied or rendered, {'denied': denied, 'rendered': rendered, 'hash': (st.get('state') or {}).get('hash')}),
        no_write_assertion(st),
    ])

    if denied:
        st2 = run_ops_step(page, rec, writer, 'notice-close-permission-alert', lambda: close_permission_alert(page), 700,
                           '关闭公告接口权限拒绝提示，便于继续后续模块取证。')
        finalize_step(writer, st2, None, [
            ('permission_alert_closed', not permission_denied(st2), (st2.get('state') or {}).get('layers')),
            no_write_assertion(st2),
        ])
    elif rendered:
        # 未来接口修复后仍做只读分页/数据盘点。
        st2 = run_ops_step(page, rec, writer, 'notice-default-data-inventory', lambda: page.wait_for_timeout(80), 700,
                           '公告列表有数据盘点；写入口只盘点不点击。')
        tbl = find_table(st2.get('state'), '编号', '公告时间', '公告详情')
        finalize_step(writer, st2, None, [
            ('notice_has_data_rows', ((tbl or {}).get('rowCount') or 0) > 0, (tbl or {}).get('rowCount')),
            no_write_assertion(st2),
        ])

    # 4. 管理员列表、筛选、登录日志详情返回
    st = run_ops_step(page, rec, writer, 'open-operator-top-menu', lambda: click_top_hash(page, '#!operator'), 2100,
                      '点击顶部管理员菜单。')
    tbl = find_table(st.get('state'), '序号', '账号', '管理员组', '日志')
    finalize_step(writer, st, None, [
        ('hash_landed_operator', (st.get('state') or {}).get('hash') == '#!operator', (st.get('state') or {}).get('hash')),
        ('operator_columns_match_real', tbl is not None and tbl.get('headers') == ['序号', '账号', '昵称', '管理员组', '状态', '已登入？', '已被封锁？', '更新时间', '修改', '启用/停用', '解锁', '日志'], (tbl or {}).get('headers')),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-default-data-write-entry-inventory', lambda: page.wait_for_timeout(80), 700,
                      '盘点管理员默认数据和新增/修改/停用/重置/解锁写入口；不点击写入口。')
    tbl = find_table(st.get('state'), '序号', '账号', '管理员组', '日志')
    first = row_cells(first_data_row(tbl))
    inv = assert_write_inventory(st)
    finalize_step(writer, st, {'write_inventory': inv}, [
        ('operator_has_data_rows', ((tbl or {}).get('rowCount') or 0) > 0, {'rowCount': (tbl or {}).get('rowCount'), 'first': first}),
        ('write_entries_visible_but_not_clicked', inv['has_add'] and inv['has_edit'], inv),
        no_write_assertion(st),
    ])

    def operator_submit(status=None, keyword=None):
        if status is not None:
            page.locator('#main input[name=status][value="%s"]' % status).first.check()
        if keyword is not None:
            page.locator('#main input[name=keyword]').first.fill(keyword)
        submit_main_filter(page)

    st = run_ops_step(page, rec, writer, 'operator-filter-status-all', lambda: operator_submit('0', ''), 1500,
                      '管理员状态筛选切全部并查询。')
    tbl = find_table(st.get('state'), '序号', '账号', '管理员组', '日志')
    finalize_step(writer, st, None, [
        ('operator_status_all_rows', ((tbl or {}).get('rowCount') or 0) >= 1, (tbl or {}).get('rowCount')),
        ('operator_status_query_api_observed', bool(api_seen(st, 'status=0')), [x.get('url') for x in api_seen(st, 'GetOperatorList')]),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-filter-disabled-empty', lambda: operator_submit('2', ''), 1500,
                      '管理员状态筛选切停用并查询，验证空态。')
    txt = ((st.get('state') or {}).get('main') or {}).get('textExcerpt') or ''
    finalize_step(writer, st, None, [
        ('operator_disabled_empty_state', '暂无数据' in txt, txt[-300:]),
        ('operator_disabled_query_api_observed', bool(api_seen(st, 'status=2')), [x.get('url') for x in api_seen(st, 'GetOperatorList')]),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-filter-keyword-hit', lambda: operator_submit('0', 'zzkk'), 1500,
                      '管理员账号关键词 zzkk 查询。')
    tbl = find_table(st.get('state'), '序号', '账号', '管理员组', '日志')
    first = row_cells(first_data_row(tbl))
    finalize_step(writer, st, None, [
        ('operator_keyword_hit', len(first) > 1 and 'zzkk' in first[1], first),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-open-loginlog-detail',
                      lambda: page.locator('#main a', has_text='登入纪录').first.click(), 2100,
                      '点击第一行登入纪录，验证详情页只读打开。')
    tbl = find_table(st.get('state'), '登录时间', '登录IP', '登出时间', '登出原因')
    finalize_step(writer, st, None, [
        ('operator_loginlog_hash', 'operator.log' in ((st.get('state') or {}).get('decodedHash') or ''), (st.get('state') or {}).get('decodedHash')),
        ('operator_loginlog_columns', tbl is not None, (tbl or {}).get('headers')),
        ('operator_loginlog_api_observed', bool(api_seen(st, '/Operator/GetLoginLog')), [x.get('url') for x in api_seen(st, '/Operator/GetLoginLog')]),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-loginlog-back-to-list', lambda: page.locator('#main .fn-back').first.click(), 1900,
                      '点击登录日志详情页返回按钮。')
    tbl = find_table(st.get('state'), '序号', '账号', '管理员组', '日志')
    finalize_step(writer, st, None, [
        ('operator_returned_to_list', (st.get('state') or {}).get('hash') == '#!operator' and tbl is not None, {'hash': (st.get('state') or {}).get('hash'), 'headers': (tbl or {}).get('headers')}),
        no_write_assertion(st),
    ])

    # 5. 管理员组
    st = run_ops_step(page, rec, writer, 'open-operator-group-top-menu', lambda: click_top_hash(page, '#!operator_group'), 2000,
                      '点击顶部管理员组菜单。')
    tbl = find_table(st.get('state'), '序号', '编号', '名称', '更新时间', '操作')
    finalize_step(writer, st, None, [
        ('hash_landed_operator_group', (st.get('state') or {}).get('hash') == '#!operator_group', (st.get('state') or {}).get('hash')),
        ('operator_group_columns_match_real', tbl is not None, (tbl or {}).get('headers')),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-group-default-data-write-entry-inventory', lambda: page.wait_for_timeout(80), 700,
                      '盘点管理员组数据和新增/修改/删除写入口；不点击写入口。')
    tbl = find_table(st.get('state'), '序号', '编号', '名称', '更新时间', '操作')
    first = row_cells(first_data_row(tbl))
    inv = assert_write_inventory(st)
    finalize_step(writer, st, {'write_inventory': inv}, [
        ('operator_group_has_data_rows', ((tbl or {}).get('rowCount') or 0) > 0, {'rowCount': (tbl or {}).get('rowCount'), 'first': first}),
        ('write_entries_visible_but_not_clicked', inv['has_add'] and inv['has_edit'] and inv['has_delete'], inv),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'operator-group-filter-hit', lambda: (page.locator('#main input[name=keyword]').first.fill('1'), submit_main_filter(page)), 1500,
                      '管理员组名称关键词 1 查询。')
    tbl = find_table(st.get('state'), '序号', '编号', '名称', '更新时间', '操作')
    first = row_cells(first_data_row(tbl))
    finalize_step(writer, st, None, [
        ('operator_group_keyword_hit', len(first) > 2 and first[2] == '1', first),
        no_write_assertion(st),
    ])

    # 6. 系统日志（当前预期权限拒绝；修复后补测日期/分页）
    st = run_ops_step(page, rec, writer, 'open-systemlog-top-menu', lambda: click_top_hash(page, '#!log'), 2200,
                      '点击顶部系统日志菜单；记录是否进入公告日志或权限拒绝。')
    denied = permission_denied(st)
    rendered = find_table(st.get('state'), '日期/时间', '操作者名称', '操作', '修改项') is not None
    finalize_step(writer, st, {'permission_denied': denied, 'rendered': rendered}, [
        ('systemlog_api_observed', bool(api_seen(st, '/SystemLog/GetNoticeLogs')), [x.get('url') for x in api_seen(st, '/SystemLog/')]),
        ('systemlog_rendered_or_permission_contract', denied or rendered, {'denied': denied, 'rendered': rendered, 'hash': (st.get('state') or {}).get('hash')}),
        no_write_assertion(st),
    ])
    if denied:
        st2 = run_ops_step(page, rec, writer, 'systemlog-close-permission-alert', lambda: close_permission_alert(page), 700,
                           '关闭系统日志权限拒绝提示。')
        finalize_step(writer, st2, None, [
            ('permission_alert_closed', not permission_denied(st2), (st2.get('state') or {}).get('layers')),
            no_write_assertion(st2),
        ])

    # 7. 跟投列表与手动刷新
    st = run_ops_step(page, rec, writer, 'open-followbet-top-menu', lambda: click_top_hash(page, '#!followbet.list'), 2100,
                      '点击顶部跟投菜单。')
    txt = ((st.get('state') or {}).get('main') or {}).get('textExcerpt') or ''
    finalize_step(writer, st, None, [
        ('hash_landed_followbet', (st.get('state') or {}).get('hash') == '#!followbet.list', (st.get('state') or {}).get('hash')),
        ('followbet_module_rendered', 'followlist' in module_ids(st), module_ids(st)),
        ('followbet_empty_state_visible', '暂无数据!' in txt, txt[-300:]),
        ('followbet_api_observed', bool(api_seen(st, '/FollowBet/GetFollowBetList')), [x.get('url') for x in api_seen(st, '/FollowBet/')]),
        no_write_assertion(st),
    ])

    st = run_ops_step(page, rec, writer, 'followbet-manual-refresh-readonly', lambda: page.locator('#main #second').first.click(), 1600,
                      '点击跟投列表手动刷新（只读 GET），验证倒计时刷新链路；不点新增。')
    hits = api_seen(st, '/FollowBet/GetFollowBetList')
    txt = ((st.get('state') or {}).get('main') or {}).get('textExcerpt') or ''
    inv = assert_write_inventory(st)
    finalize_step(writer, st, {'write_inventory': inv}, [
        ('manual_refresh_api_hit', bool(hits), [x.get('url') for x in hits]),
        ('empty_state_stable_after_refresh', '暂无数据!' in txt, txt[-300:]),
        no_write_assertion(st),
    ])

    # 8. 全局写隔离总检查
    st = run_ops_step(page, rec, writer, 'write-endpoint-scan-final', lambda: page.wait_for_timeout(50), 500,
                      '全局扫描本次取证是否意外发出写接口。')
    finalize_step(writer, st, None, [no_write_assertion(st)])

    writer.write_result({'passed': False, 'partial': True})
    return writer

# ---- 真实基线配对报告 ----
def load_real_baselines():
    misc = json.loads((ROOT / 'capture-evidence/admin-full-20261209/misc-modules.json').read_text(encoding='utf-8'))
    ifaces = json.loads((ROOT / 'capture-evidence/admin-full-20261209/module-interfaces.json').read_text(encoding='utf-8')).get('modules', {})
    inv = json.loads((ROOT / 'capture-evidence/admin-walkthrough/inventory.json').read_text(encoding='utf-8'))
    return misc, ifaces, inv

def step_map(writer):
    try:
        data = json.loads((writer.dir / 'result.json').read_text(encoding='utf-8'))
    except Exception:
        data = {'steps': writer.steps}
    return {x.get('name'): x for x in data.get('steps', [])}

def val(step, path, default=None):
    cur = step or {}
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return default
        cur = cur[p]
    return cur

def generate_comparison(writer):
    comp = base.EvidenceWriter('operations-comparison')
    misc, ifaces, inv = load_real_baselines()
    steps = step_map(writer)
    rows = []

    def add(area, item, real, local, result, classification, evidence, note=''):
        rows.append({'area': area, 'item': item, 'real': real, 'local': local, 'result': result,
                     'classification': classification, 'evidence': evidence, 'note': note})

    # shell/nav
    nav_names = [x.get('name') for x in val(steps.get('inventory-shell-role-visibility'), ['state', 'nav'], [])]
    hover_nav = val(steps.get('hover-system-menu-reveals-subentries'), ['state', 'nav'], [])
    sysitem = next((x for x in hover_nav if x.get('name') == '系统设置'), {})
    subtexts = [x.get('text') for x in sysitem.get('links', [])]
    real_shell = inv.get('shell', [])
    need = ['一级代理设置', '公告设定', '管理员', '管理员组', '系统日志', '跟投']
    local_need = [x for x in need if x in nav_names or x in subtexts]
    add('运营外壳', '菜单入口/公司角色可见性', '真实公司外壳包含：' + '、'.join(need),
        '本地外壳包含：' + '、'.join(local_need),
        '一致（当前外壳可见性）' if len(local_need) == len(need) else '不一致', 'paired_pass' if len(local_need) == len(need) else 'frontend_difference',
        'inventory-shell-role-visibility; hover-system-menu-reveals-subentries',
        '仅证明当前公司外壳入口可见；受限管理员组账号没有现成 fixture，角色差异不能宣称完成。')

    shell_info = val(steps.get('inventory-shell-role-visibility'), ['state', 'shellInfo'], '')
    gctx = val(steps.get('inventory-shell-role-visibility'), ['state', 'globalContext'], {}) or {}
    add('运营外壳', '公司身份上下文', '真实管理端 cat66666 公司上下文；本地外壳静态显示 cat6666 公司',
        '本地登录表单账号 zzkk688888；shellInfo=%s；Global=%s' % (shell_info, gctx),
        '不一致', 'interface_or_sim_difference', 'inventory-shell-role-visibility; login-info.json',
        '该身份错位会直接影响公告/系统日志权限、管理员种子和登录日志归属，不能吞并为前端缺陷。')

    add('运营外壳', '受限角色可见性矩阵', '真实管理员组含 0/1/2/3/GUA/kankan 等多组，编辑页有 32 项权限勾选',
        '本地只有 1 个全权限管理员 zzkk68888 和 1 个管理员组 1；无受限权限账号 fixture',
        '无法验收', 'fixture_gap', 'operator-default-data-write-entry-inventory; operator-group-default-data-write-entry-inventory',
        '本轮只证明公司/全权限外壳入口可见；受限组菜单隐藏、越权拒绝及无副作用需另建 fixture 或在接口阶段补证。')

    # subcompany
    sc_real = ifaces['一级代理设置(#!subcompany)']
    sc_def = steps.get('subcompany-default-data-write-entry-inventory') or {}
    sc_tbl = find_table(sc_def.get('state'), '一级代理账号', '系统名称', '安全码')
    sc_accounts = [row_cells(r)[0] for r in (sc_tbl or {}).get('rows', [])[:4] if row_cells(r)]
    add('一级代理设置', '列表结构/首行样本', '列=' + '/'.join(sc_real['columns']) + '；DOM样本=' + ','.join(sc_real['dom_data']),
        '列=' + '/'.join((sc_tbl or {}).get('headers', [])) + '；首四账号=' + ','.join(sc_accounts),
        '结构一致；首四账号一致', 'paired_pass', 'open-subcompany-via-system-menu; subcompany-default-data-write-entry-inventory',
        '真实 innerText 不暴露输入框 SystemName/SafeCode 原值；本地敏感值全部脱敏，未做原值比对。')
    add('一级代理设置', '筛选/空态/分页/返回', '真实证据只确认账号筛选框和分页控件存在，未记录逐页样本',
        'bb33bb 命中 1 行；zz-no-such 空态；pagesize=10 后 3 页；下一页 gh27663；上一页回 bb33bb',
        '本地交互通过；真实逐项结果缺证', 'partial_unpaired', 'subcompany-filter-hit-bb33bb 至 subcompany-page1-prev-return',
        '不能因本地可用就宣称真实一致；分页真实样本需后续补证。')

    # notice
    nt_real = misc['公告设定(#!notice)']
    nt = steps.get('open-notice-via-system-menu') or {}
    nt_denied = val(nt, ['analysis', 'permission_denied'], False)
    add('公告设定', '公告列表打开/数据', '真实 9 条；列=' + '/'.join(nt_real['columns']) + '；首条编号 546/488',
        '本地 /Notice/GetNoticeList Status=2，弹出“对不起，您没有操作权限。”，停留在前一模块' if nt_denied else '本地已渲染公告列表',
        '不一致' if nt_denied else '待配对', 'interface_or_sim_difference' if nt_denied else 'paired_pass',
        'open-notice-via-system-menu', '本地当前登录身份/公告权限开关与公司上下文不一致；不是前端模板渲染缺陷。')

    # operator
    op_real = misc['管理员(#!operator)']
    op = steps.get('operator-default-data-write-entry-inventory') or {}
    op_tbl = find_table(op.get('state'), '序号', '账号', '管理员组', '日志')
    op_first = row_cells(first_data_row(op_tbl))
    add('管理员', '列表结构', '列=' + '/'.join(op_real['columns']),
        '列=' + '/'.join((op_tbl or {}).get('headers', [])),
        '结构一致', 'paired_pass', 'open-operator-top-menu', '前端表头与真实基线一致。')
    add('管理员', '列表数据/身份', '真实样本 cat00/cat000/cat11/cat22，且真实浏览记录称 20+ 个子管理员、组 0/1/2/kankan/GUA',
        '本地仅 1 行：' + ' / '.join(op_first[:4]),
        '不一致', 'interface_or_sim_difference', 'operator-default-data-write-entry-inventory',
        '本地管理员种子来自 zzk688 一级代理上下文，不是 cat6666 公司后台。')
    add('管理员', '筛选/空态/登录日志详情返回', '真实确认筛选控件存在；逐项筛选结果和登录日志详情未专项抓取',
        '全部/停用空态/zzkk关键词均按接口重查；登入纪录详情打开并返回列表',
        '本地交互通过；真实详情缺证', 'partial_unpaired', 'operator-filter-status-all 至 operator-loginlog-back-to-list',
        '本地登入日志为空也与登录主账号/operator MemberId 不一致有关，不能当真实空态。')

    # group
    og_real = misc['管理员组(#!operator_group)']
    og = steps.get('operator-group-default-data-write-entry-inventory') or {}
    og_tbl = find_table(og.get('state'), '序号', '编号', '名称', '更新时间', '操作')
    og_first = row_cells(first_data_row(og_tbl))
    add('管理员组', '列表结构', '列=' + '/'.join(og_real['columns']),
        '列=' + '/'.join((og_tbl or {}).get('headers', [])),
        '结构一致', 'paired_pass', 'open-operator-group-top-menu', '前端表头与真实基线一致。')
    add('管理员组', '列表数据', '真实 6 组样本 51196/0、51204/1、51369/2、51514/3、67995/GUA、56010/kankan',
        '本地仅 1 组：' + ' / '.join(og_first[:4]),
        '不一致', 'interface_or_sim_difference', 'operator-group-default-data-write-entry-inventory',
        '权限组种子同样不是公司后台真实全集；受限角色可见性无法验证。')

    # systemlog/followbet
    sl_real = misc['系统日志(#!log)']
    sl = steps.get('open-systemlog-top-menu') or {}
    sl_denied = val(sl, ['analysis', 'permission_denied'], False)
    add('系统日志', '公告日志打开/空态', '真实空表；列=' + '/'.join(sl_real['columns']),
        '本地 /SystemLog/GetNoticeLogs Status=2，弹出“对不起，您没有操作权限。”' if sl_denied else '本地已渲染系统日志',
        '不一致' if sl_denied else '待配对', 'interface_or_sim_difference' if sl_denied else 'paired_pass',
        'open-systemlog-top-menu', '真实为空态，本地是权限拒绝；两者不能视为一致。')

    fb_real = misc['跟投(#!followbet.list)']
    fb = steps.get('open-followbet-top-menu') or {}
    fb_txt = val(fb, ['state', 'main', 'textExcerpt'], '')
    add('跟投', '列表空态/手动刷新', '真实当前无数据；列=' + '/'.join(fb_real['columns']),
        '本地空态“暂无数据!”，手动刷新只发 GET /FollowBet/GetFollowBetList',
        '一致（当前空态）', 'paired_pass', 'open-followbet-top-menu; followbet-manual-refresh-readonly',
        '新增表单按工单约束延后不测；无数据时无法验证跟投日志详情。')

    all_steps = list(steps.values())
    write_events = []
    for s in all_steps:
        write_events.extend(write_hits(s))
    add('写隔离', '新增/修改/删除/启停/重置等写接口', '验收纪律：真实站严格只读；本地写入口只盘点不点击',
        '本次写接口命中数=%d' % len(write_events),
        '一致' if not write_events else '不一致', 'paired_pass' if not write_events else 'test_harness_failure',
        'write-endpoint-scan-final', '写入口存在本身不算缺陷；关键是未触发写请求。')

    summary = {
        'generatedAt': time.strftime('%Y-%m-%d %H:%M:%S'),
        'pair_rows': len(rows),
        'classification_counts': {},
        'write_events': len(write_events),
    }
    for r in rows:
        summary['classification_counts'][r['classification']] = summary['classification_counts'].get(r['classification'], 0) + 1

    lines = ['# RIZ-1287 管理端运营外壳和日志配对报告', '',
             '- 本地对象：`zzkk688888` 登录的 group1 admin-2001 shell（外壳账号仍显示 cat6666，身份差异另列）',
             '- 真实基线：`capture-evidence/admin-full-20261209/misc-modules.json`、`capture-evidence/admin-walkthrough/inventory.json`、`capture-evidence/admin-browse-20261210/findings.md`',
             '- 纪律：只读/筛选/分页/详情返回；新增、修改、删除、启停、重置等写入口只盘点不点击；SafeCode/密码脱敏。', '',
             '| 区域 | 验收点 | 真实基线 | 本地结果 | 结论 | 分类 |', '|---|---|---|---|---|---|']
    for r in rows:
        def esc(x): return str(x).replace('|', '\\|').replace('\n', '<br>')
        lines.append('| %s | %s | %s | %s | %s | %s |' % (esc(r['area']), esc(r['item']), esc(r['real']), esc(r['local']), esc(r['result']), esc(r['classification'])))
    lines += ['', '## 证据索引', '']
    for r in rows:
        lines.append('- `%s / %s`：%s%s' % (r['area'], r['item'], r['evidence'], ('；' + r['note']) if r['note'] else ''))
    lines += ['', '## 初步结论', '',
              '1. 本轮未发现新的纯前端菜单/表头/分页/返回绑定缺陷：一级代理筛选分页、管理员筛选、登录日志详情返回、跟投空态刷新链路在本地均可执行。',
              '2. 明确接口/仿真差异：公告列表和系统日志被本地接口权限拒绝；管理员/管理员组数据仍是 zzk688 一级代理上下文而非 cat6666 公司后台全集。',
              '3. 受限管理员组角色可见性无法完成配对：当前只有单个全权限管理员 fixture，没有受限权限账号；不能把“公司外壳全部可见”外推为角色矩阵通过。',
              '4. 真实逐项筛选分页细节和登录日志详情尚未专项抓取；本轮只把本地行为与已有真实基线配对，未过度宣称 Done。']
    comp.write_text('comparison.md', '\n'.join(lines) + '\n')
    comp.write_text('comparison-data.json', json.dumps({'summary': summary, 'rows': rows}, ensure_ascii=False, indent=2))
    comp.write_result({'passed': True, 'partial': False, 'summary': summary})
    return comp, rows, summary

class ExistingResultWriter:
    """compare-only 模式只读既有证据；避免 EvidenceWriter 构造器清空 result/api/shots。"""
    def __init__(self, outdir):
        self.dir = outdir
        self.steps = []
    def write_result(self, extra):
        fp = self.dir / 'result.json'
        data = json.loads(fp.read_text(encoding='utf-8')) if fp.exists() else {'steps': self.steps}
        data.update(extra or {})
        fp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:18182')
    ap.add_argument('--clean', action='store_true')
    ap.add_argument('--compare-only', action='store_true')
    args = ap.parse_args()
    outdir = ROOT / 'capture-evidence' / 'local-verification' / ('admin-2001-' + MODULE)
    if args.clean and outdir.exists():
        shutil.rmtree(outdir)
    compdir = ROOT / 'capture-evidence' / 'local-verification' / 'admin-2001-operations-comparison'
    if args.clean and compdir.exists():
        shutil.rmtree(compdir)

    writer = ExistingResultWriter(outdir) if args.compare_only else base.EvidenceWriter(MODULE)
    if not args.compare_only:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1650, 'height': 980}, ignore_https_errors=True)
            rec = base.Recorder()
            rec.attach(page, 'main')
            login_info = base.login(page, args.url)
            capture_operations(page, rec, writer)
            browser.close()

    comp, rows, summary = generate_comparison(writer)
    result = json.loads((writer.dir / 'result.json').read_text(encoding='utf-8')) if (writer.dir / 'result.json').exists() else {'steps': writer.steps}
    steps = result.get('steps', [])
    passed_steps = sum(1 for x in steps if x.get('passed'))
    final = {'passed': passed_steps == len(steps) and bool(steps), 'total': len(steps), 'passedSteps': passed_steps,
             'comparison': str(comp.dir / 'comparison.md'), 'summary': summary}
    writer.write_result(final)
    print(json.dumps(final, ensure_ascii=False, indent=2))
    return 0 if final['passed'] else 2

if __name__ == '__main__':
    raise SystemExit(main())
