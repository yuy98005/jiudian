#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H1 管理端视觉配对共享库：批次 1 普通业务只读路由。

口径：
- 敏感配置模块（operator/operator_group/password/subcompany/setting.*）按风控纪律
  每次会话只扫一个且需冷却，本批次不含；留待后续冷却会话补拍。
- 本库只做只读导航取证：登录 -> shell -> 一次真实菜单点击证明导航链 ->
  hash 路由逐页截图（与 round1 grab 同一取证方式，非导航验收）。
- 管理端禁止任何功能按钮点击与写端点。
"""

# (route_key, hash, 中文名) — 全部只读列表/报表类普通业务模块
BATCH1_ROUTES = [
    ('lastnews', '#!lastnews?DataLimit=30', 'shell首页/最新公告'),
    ('account', '#!account', '账户管理'),
    ('report', '#!report', '报表'),
    ('profit-report', '#!profit_report', '盈亏统计'),
    ('total-report', '#!total_report', '总报表'),
    ('report-sell', '#!report_sell', '补货报表'),
    ('trading-backend-report', '#!trading_backend_report', '操盘报表'),
    ('followbet-list', '#!followbet.list', '跟投'),
    ('notice', '#!notice', '公告设定'),
    ('log-system', '#!log', '系统日志'),
    ('savedraw-log', '#!savedraw_log', '存取记录'),
]

VIEWPORT = {'width': 1500, 'height': 950}


def probe_main(page):
    """shell 页面主内容探针：locate 内容 iframe/div 文本量。"""
    try:
        return page.evaluate('''() => {
            const out = {url: location.href, hash: location.hash, frames: []};
            for (const f of document.querySelectorAll('iframe')) {
                try {
                    const d = f.contentDocument;
                    out.frames.push({
                        name: f.name || f.id || '',
                        text_len: d ? (d.body.innerText || '').length : -1,
                        main_children: d && d.getElementById('main') ? d.getElementById('main').children.length : null,
                        tables: d ? d.querySelectorAll('table').length : -1
                    });
                } catch (e) { out.frames.push({name: f.name || f.id || '', error: 'cross'}); }
            }
            out.body_len = (document.body.innerText || '').length;
            // 管理端 shell 业务模块渲染在主文档 #main，不在 iframe；iframe 只有期号小帧。
            const m = document.getElementById('main');
            out.main_text_len = m ? (m.innerText || '').length : -1;
            out.main_html_len = m ? m.innerHTML.length : -1;
            out.main_tables = m ? m.querySelectorAll('table').length : -1;
            return out;
        }''')
    except Exception as exc:
        return {'error': repr(exc)}


def nav_hash(page, h, wait_ms=3200):
    """hash+reload：与 shell bootstrap 语义一致（加载时读 location.hash 决定初始模块），
    避免 hashchange 不触发 Loader 造成的陈旧内容。"""
    base = page.url.split('#')[0]
    page.goto(base + h, wait_until='domcontentloaded')
    page.wait_for_timeout(wait_ms)


def capture_routes(page, routes, shoot, emit, probe=None):
    """在已建立 shell 会话的 page 上逐路由导航+截图。返回 rows。"""
    rows = []
    for key, h, cn in routes:
        row = {'key': key, 'hash': h, 'name': cn}
        try:
            nav_hash(page, h)
            st = (probe or probe_main)(page)
            row['state'] = st
            txt = st.get('main_text_len') or 0
            row['text_len'] = txt
            row['passed'] = txt > 30
            row['shot'] = shoot(key)
            emit(kind='route', key=key, hash=h, text_len=txt, passed=row['passed'])
        except Exception as exc:
            row['passed'] = False
            row['error'] = repr(exc)[:200]
            emit(kind='route_error', key=key, error=repr(exc)[:200])
        rows.append(row)
    return rows
