#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大信真实站取证器：登录后按真实前端路由逐模块导航，保存全部网络响应。

原则：
- 凭据只从 /opt/ops/secrets/daxin.env 读取，不打印、不写入产物。
- 不点保存/删除/下注/提交类按钮；只执行登录、协议接受、导航、hash 路由和退出。
- 每个响应 body 按 sha256 去重保存；index.jsonl 记录真实 URL/path/status/hash。
- 产物是后续页面映射/样式修复的事实源，不用猜测。
"""
import argparse, hashlib, json, os, re, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
SECRET_FILE = Path('/opt/ops/secrets/daxin.env')
UA_PC = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36'
UA_MOBILE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'
ENTRY = 'https://hhg5589.net'


def load_secrets():
    out = {}
    for line in SECRET_FILE.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        out[k.strip()] = v.strip()
    return out


def safe_name(s, maxlen=120):
    s = re.sub(r'[^A-Za-z0-9_.-]+', '_', s)
    return s[:maxlen] or 'root'


class EvidenceStore:
    def __init__(self, outdir):
        self.outdir = Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)
        (self.outdir/'bodies').mkdir(exist_ok=True)
        (self.outdir/'pages').mkdir(exist_ok=True)
        (self.outdir/'maps').mkdir(exist_ok=True)
        (self.outdir/'shots').mkdir(exist_ok=True)
        self.index_fp = open(self.outdir/'index.jsonl', 'a', encoding='utf-8')
        self.count = 0
        # G4：同名截图/页面不能互相覆盖（第一轮 pc-nav-_.png 被 14 个空导航名复写）。
        # 同一 outdir 内按子目录记录已用文件名，冲突时追加 -2/-3 序号，保证逐份证据可回溯。
        self._used_names = {}

    def unique_path(self, subdir, name, ext):
        used = self._used_names.setdefault(subdir, set())
        base = safe_name(name)
        candidate = base
        idx = 1
        while candidate in used or (self.outdir/subdir/(candidate+ext)).exists():
            idx += 1
            candidate = '%s-%d' % (base, idx)
        used.add(candidate)
        return self.outdir/subdir/(candidate+ext), candidate

    def emit(self, **kw):
        kw['ts'] = round(time.time(), 3)
        self.index_fp.write(json.dumps(kw, ensure_ascii=False)+'\n')
        self.index_fp.flush()

    def save_response(self, response, phase):
        try:
            req = response.request
            url = response.url
            status = response.status
            ctype = response.headers.get('content-type', '')
            rec = {'kind':'response','phase':phase,'url':url,'status':status,'method':req.method,
                   'resource_type':req.resource_type,'content_type':ctype}
            # 只对文本/静态资源保存 body；所有类型其实都可保存，体积可控且后续样式审计需要图片。
            try:
                body = response.body()
                h = hashlib.sha256(body).hexdigest()
                rec.update({'bytes':len(body),'sha256':h,'body_file':'bodies/'+h})
                fp = self.outdir/'bodies'/h
                if not fp.exists():
                    fp.write_bytes(body)
            except Exception as e:
                rec['body_error'] = repr(e)[:160]
            self.emit(**rec)
            self.count += 1
        except Exception:
            pass

    def save_page(self, name, html):
        fp, final_name = self.unique_path('pages', name, '.html')
        fp.write_text(html, encoding='utf-8', errors='replace')
        self.emit(kind='page', name=name, file=str(fp.relative_to(self.outdir)), bytes=fp.stat().st_size,
                  deduped=(final_name != safe_name(name)))

    def save_json(self, name, obj):
        fp = self.outdir/'maps'/(safe_name(name)+'.json')
        fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        self.emit(kind='map', name=name, file=str(fp.relative_to(self.outdir)))

    def shot(self, page, name):
        try:
            fp, final_name = self.unique_path('shots', name, '.png')
            page.screenshot(path=str(fp), full_page=True)
            self.emit(kind='screenshot', name=name, file=str(fp.relative_to(self.outdir)),
                      deduped=(final_name != safe_name(name)))
        except Exception as e:
            self.emit(kind='screenshot_error', name=name, error=repr(e)[:160])


class EntryIpLocked(Exception):
    pass


def detect_entry_block(html):
    """识别入口页风控阻断；返回 None 表示未阻断。"""
    text = html or ''
    if '您的IP已被锁定' in text:
        m = re.search(r'您的IP已被锁定\([^\s<)]*\)', text)
        if not m:
            m = re.search(r'您的IP已被锁定[^<\s]*', text)
        return {'type': 'ip_locked', 'text': m.group(0) if m else '您的IP已被锁定'}
    return None


def wait_game_frame(page, gid, timeout_ms=20000):
    import time
    deadline=time.time()+timeout_ms/1000.0
    while time.time()<deadline:
        fr=find_game_frame(page,gid)
        if fr:
            return fr
        page.wait_for_timeout(400)
    return None

def flatten_gmap():
    return '''() => {
      const out = {};
      if (typeof G === 'undefined' || !G.map) return out;
      const walk = (obj, prefix) => {
        for (const k in obj) {
          const v = obj[k];
          if (Array.isArray(v)) out[prefix + k] = {html: v[0] || null, json: v[1] || null, param: v[3] || null};
          else if (v && typeof v === 'object') walk(v, prefix + k + '.');
        }
      };
      walk(G.map, '');
      return out;
    }'''


def login_flow(p, store, end, platform, account_override=None, password_override=None):
    sec = load_secrets()
    safe = sec['DAXIN_ENTRY_CODE']
    if end == 'member':
        account = account_override or 'huiyuan1111'
        pw = password_override or sec['DAXIN_MEMBER_PASSWORD']
        url_group = '0'
    elif end == 'agent':
        account = account_override or 'zzkk688888'
        pw = password_override or sec['DAXIN_AGENT_PASSWORD']
        url_group = '1'
    else:
        raise ValueError(end)

    browser = p.chromium.launch(headless=True, args=['--no-sandbox','--disable-blink-features=AutomationControlled'])
    # 入口/测速使用手机 UA，与真实抓取路径一致。
    ctx0 = browser.new_context(user_agent=UA_MOBILE, ignore_https_errors=True)
    pg = ctx0.new_page()
    pg.on('response', lambda r: store.save_response(r, 'entry'))
    store.emit(kind='step', step='open_entry', end=end, platform=platform)
    pg.goto(ENTRY, wait_until='domcontentloaded', timeout=35000)
    pg.wait_for_timeout(1800)
    entry_html = pg.content()
    store.save_page('entry-rendered', entry_html)
    block = detect_entry_block(entry_html)
    if block:
        store.emit(kind='risk_block', block_type=block['type'], text=block['text'], url=pg.url)
        store.shot(pg, 'entry-ip-locked')
        try:
            pg.close(); ctx0.close(); browser.close()
        except Exception:
            pass
        raise EntryIpLocked(block['text'])
    pg.locator('input[name="SafeCode"]').fill(safe)
    pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
    pg.wait_for_timeout(1600)
    with pg.expect_navigation(wait_until='domcontentloaded', timeout=35000):
        pg.locator('input[type="submit"]').click()
    pg.wait_for_timeout(2200)
    store.save_page('testspeed-rendered', pg.content())
    data = pg.evaluate('() => ({token: window.token, urls: window.urls})')
    store.save_json('testspeed-data', data)
    hosts = data['urls'].get(url_group) or data['urls'].get('0')
    host_index = int(os.environ.get('DAXIN_LINE_INDEX', '1'))
    host = hosts[host_index] if len(hosts) > host_index else hosts[-1]
    if platform == 'h5':
        login_path = '/H5/Member/Login'
        device = '1'
        ua = UA_MOBILE
        viewport = {'width':430,'height':900}
    else:
        login_path = '/Member/Login'
        device = '0'
        ua = UA_PC
        viewport = {'width':1500,'height':950}
    login_url = 'https://%s%s?Token=%s&device=%s' % (host, login_path, urllib.parse.quote(data['token']), device)
    store.emit(kind='step', step='login_url_ready', host=host, platform=platform)
    pg.close(); ctx0.close()
    time.sleep(2.5)

    ctx = browser.new_context(user_agent=ua, viewport=viewport, ignore_https_errors=True)
    page = ctx.new_page()
    page.on('response', lambda r: store.save_response(r, platform+'-main'))
    if platform == 'h5':
        # DoLogin 成功后前端立刻跳转，普通 response 事件经常取不到 body。
        # 用 route.fetch+原样 fulfill 只做被动镜像，不改写请求/响应。
        def _capture_dologin_route(route):
            try:
                resp = route.fetch()
                try:
                    body_bytes = resp.body()
                    text = body_bytes.decode('utf-8', errors='replace')
                except Exception as e:
                    body_bytes = b''
                    text = ''
                    store.emit(kind='login_route_body_error', error=repr(e)[:160])
                try:
                    body_json = json.loads(text) if text else None
                except Exception:
                    body_json = None
                store.save_json(platform + '-dologin-route-response', {
                    'url': resp.url, 'status': resp.status,
                    'response_text': text, 'response_json': body_json,
                })
                route.fulfill(response=resp, body=body_bytes)
            except Exception as e:
                store.emit(kind='login_route_capture_error', error=repr(e)[:200])
                try:
                    route.continue_()
                except Exception:
                    pass
        page.route('**/H5/Member/DoLogin*', _capture_dologin_route)
    page.goto(login_url, wait_until='domcontentloaded', timeout=35000)
    page.wait_for_timeout(2200)
    store.save_page(platform+'-login-rendered', page.content())
    page.locator('input[name="account"]').fill(account)
    page.locator('input[name="password"]').fill(pw)
    page.wait_for_timeout(1600)
    # 低频取证必须拿到登录 XHR 本体；普通 response 事件在立即跳转时常取不到 body。
    # 不保存 post_data（其中是 RSA 后的登录 Info），只保存状态与响应契约。
    do_login_suffix = '/H5/Member/DoLogin' if platform == 'h5' else '/Member/DoLogin'
    try:
        with page.expect_response(lambda r: do_login_suffix in r.url, timeout=20000) as login_ri:
            page.locator('#btn_submit').click()
        login_resp = login_ri.value
        try:
            login_text = login_resp.body().decode('utf-8', errors='replace')
        except Exception as e:
            login_text = ''
            store.emit(kind='login_response_body_error', error=repr(e)[:160])
        try:
            login_json = json.loads(login_text) if login_text else None
        except Exception:
            login_json = None
        store.save_json(platform + '-dologin-response', {
            'url': login_resp.url,
            'status': login_resp.status,
            'response_text': login_text,
            'response_json': login_json,
        })
    except Exception as e:
        store.emit(kind='login_response_capture_error', error=repr(e)[:200])
        try:
            page.locator('#btn_submit').click()
        except Exception:
            pass
    page.wait_for_timeout(8000)
    store.emit(kind='step', step='after_login', url=page.url)
    if 'GetAgreement' in page.url:
        store.save_page(platform+'-agreement', page.content())
        try:
            page.evaluate('''async () => {
              const sid = (typeof SID !== 'undefined' && SID) ? '/' + SID : '';
              await fetch(sid + '/Member/AcceptAgreement?_=' + Date.now(), {headers:{'X-Requested-With':'XMLHttpRequest'}});
            }''')
        except Exception:
            pass
        page.wait_for_timeout(1800)
        try:
            page.evaluate('''() => { const sid=(typeof SID!=='undefined'&&SID)?'/'+SID:''; const h5=location.pathname.includes('/H5/'); location.href=sid+(h5?'/H5/App/Index':'/App/Index'); }''')
        except Exception:
            pass
        page.wait_for_timeout(7000)
    store.emit(kind='step', step='main_ready', url=page.url)
    # 登录成功后前端可能继续跳转/初始化 iframe；此时 content() 会偶发
    # "page is navigating"。主流程不应因取证快照失败而误判登录失败。
    try:
        store.save_page(platform+'-main-initial', page.content())
    except Exception as e:
        store.emit(kind='main_initial_capture_error', error=repr(e)[:180])
    return browser, ctx, page


def frame_dump(page, store, label):
    frames=[]
    for idx,fr in enumerate(page.frames):
        item={'idx':idx,'name':fr.name,'url':fr.url}
        try:
            item['gmap']=fr.evaluate(flatten_gmap())
        except Exception as e:
            item['gmap_error']=repr(e)[:120]
        try:
            item['title']=fr.title()
        except Exception: pass
        frames.append(item)
        try:
            store.save_page('%s-frame%d-%s'%(label,idx,fr.name or 'main'), fr.content())
        except Exception: pass
    store.save_json(label+'-frames', frames)
    return frames


def find_game_frame(page, gid):
    """按 frame 内真实 Global.GameId 找游戏 iframe；不用 URL/name 猜。"""
    for f in page.frames:
        try:
            v=f.evaluate('() => (window.Global && Global.GameId) || 0')
            if str(v)==str(gid):
                return f
        except Exception:
            pass
    return None


def navigate_hash_in_frame(fr, store, page, gid, key):
    try:
        fr.evaluate('h => { if (window.G && G.util && G.util.setHash) G.util.setHash(h); else location.hash=h }', '#!'+key)
    except Exception as e:
        store.emit(kind='nav_error', game=gid, hash=key, error=repr(e)[:160])
        return
    # 原站模块加载有模板+XHR，低速等待。
    time.sleep(1.2)
    try:
        store.save_page('game%s-hash-%s'%(gid,key), fr.content())
    except Exception:
        pass
    store.emit(kind='nav', game=gid, hash=key, frame_url=fr.url)


def capture_member_pc(page, store, skip_shell_nav=False, start_game=None):
    page.wait_for_timeout(4000)
    frame_dump(page, store, 'pc-open')
    store.shot(page, 'pc-open')

    # shell 顶部导航逐项点击（只导航，不点保存/退出）。
    if skip_shell_nav:
        navs=[]
        store.emit(kind='step', step='skip_shell_nav')
    else:
        try:
            navs=page.eval_on_selector_all('#nav a', "as => as.map(a=>({text:(a.innerText||'').trim(),href:a.getAttribute('href')||'',name:a.getAttribute('name')||'',cls:a.className||''}))")
        except Exception:
            navs=[]
        store.save_json('pc-shell-nav', navs)
        for i,n in enumerate(navs):
            label=n.get('text') or n.get('name') or ('nav%d'%i)
            if '退出' in label or '客服' in label or (n.get('href') or '').startswith('http'):
                continue
            try:
                page.eval_on_selector_all('#nav a', '(as,idx)=>{const e=as[idx];if(window.jQuery)window.jQuery(e).click();else e.click()}', i)
            except Exception as e:
                store.emit(kind='shell_nav_error', label=label, error=repr(e)[:160])
                continue
            page.wait_for_timeout(2600)
            store.emit(kind='shell_nav', label=label, href=n.get('href'), name=n.get('name'), url=page.url)
            store.save_page('pc-nav-'+label, page.content())
            frame_dump(page, store, 'pc-nav-'+label)
            store.shot(page, 'pc-nav-'+label)

    # 回首页，避免 hash 串扰。
    try:
        page.eval_on_selector('#nav a[name=index]', 'e=>window.jQuery?window.jQuery(e).click():e.click()')
        page.wait_for_timeout(1800)
    except Exception:
        pass

    # 游戏清单从 shell DOM 实取；更多游戏里可能有 2301。
    try:
        games=page.eval_on_selector_all('#lottery_list .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
    except Exception:
        games=[]
    try:
        more=page.eval_on_selector_all('#lottery_list .more .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
        games += [x for x in more if x not in games]
    except Exception:
        pass
    games=sorted({g['id']:g for g in games if g.get('id')}.values(), key=lambda x:int(x['id']))
    if start_game:
        games=[g for g in games if int(g['id'])>=int(start_game)]
    store.save_json('pc-games-continuation' if skip_shell_nav else 'pc-games', games)

    for g in games:
        gid=g['id']
        print('开始游戏', gid, flush=True)
        try:
            page.eval_on_selector('#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]'%(gid,gid), 'e=>window.jQuery?window.jQuery(e).click():e.click()')
        except Exception as e:
            store.emit(kind='game_click_error', game=gid, error=repr(e)[:160])
            continue
        page.wait_for_timeout(3000)
        fr=find_game_frame(page,gid)
        store.emit(kind='game_open', game=gid, frame_url=fr.url if fr else None)
        if not fr:
            print('游戏未找到 iframe', gid, flush=True)
            continue
        frame_dump(page, store, 'pc-game%s-open'%gid)
        store.shot(page, 'pc-game%s-open'%gid)
        try:
            gm=fr.evaluate(flatten_gmap())
        except Exception:
            gm={}
        store.save_json('pc-game%s-gmap'%gid, gm)
        for pos,key in enumerate(sorted(gm.keys()),1):
            print('游戏', gid, '模块', pos, '/', len(gm), key, flush=True)
            fr=find_game_frame(page,gid)
            if not fr:
                # 有些代理模块会让 iframe 替换/脱离；重新点击游戏菜单重建，而不是沿用旧引用。
                try:
                    page.eval_on_selector('#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]'%(gid,gid), 'e=>window.jQuery?window.jQuery(e).click():e.click()')
                    page.wait_for_timeout(2500)
                except Exception:
                    pass
                fr=find_game_frame(page,gid)
            if not fr:
                store.emit(kind='nav_error', game=gid, hash=key, error='game frame lost')
                continue
            navigate_hash_in_frame(fr, store, page, gid, key)
        print('完成游戏', gid, flush=True)

def capture_member_h5(page, store):
    # H5 深扫：外层 Vue 负责游戏切换；内层游戏也是 Vue，逐 route 导航。
    page.wait_for_timeout(5000)
    frame_dump(page, store, 'h5-open')
    store.shot(page, 'h5-open')
    try:
        games=page.evaluate('() => (window.Vue && Vue.instance && Vue.instance.games) || []')
    except Exception as e:
        games=[]
        store.emit(kind='h5_error', where='read_outer_games', error=repr(e)[:160])
    store.save_json('h5-outer-games', games)
    print('H5 游戏数', len(games), flush=True)

    wanted=['/bet','/info','/waybet','/quickselect','/weekstat','/doubledragons','/unsettle','/settle','/result','/rule']

    for g in games:
        gid=str(g.get('GameId'))
        print('H5 开始游戏', gid, g.get('GameName'), flush=True)
        try:
            page.evaluate('g => window.Vue.instance.change_game(g)', g)
        except Exception as e:
            store.emit(kind='h5_error', where='change_game', game=gid, error=repr(e)[:160])
            continue
        page.wait_for_timeout(4500)
        fr=next((f for f in page.frames if f.name=='ifr_main'), None)
        store.emit(kind='h5_game_open', game=gid, frame_url=fr.url if fr else None)
        if not fr:
            print('H5 游戏 iframe 未找到', gid, flush=True)
            continue
        frame_dump(page, store, 'h5-game%s-open'%gid)
        store.shot(page, 'h5-game%s-open'%gid)
        try:
            routes=fr.evaluate("() => (window.Vue && Vue.instance && Vue.instance.$router) ? Vue.instance.$router.options.routes.map(r => ({path:r.path,name:r.name})) : []")
        except Exception as e:
            routes=[]
            store.emit(kind='h5_error', where='read_routes', game=gid, error=repr(e)[:160])
        store.save_json('h5-game%s-routes'%gid, routes)
        print('H5', gid, '路由数', len(routes), flush=True)

        try:
            fr.evaluate("() => window.Vue.instance.$router.push({path:'/bet'}).catch(()=>{})")
            fr.wait_for_timeout(1200)
            playtypes=fr.eval_on_selector_all('.playtype .item', "els => els.map((e,idx)=>({idx,text:(e.innerText||'').trim(),cls:e.className||''}))")
        except Exception:
            playtypes=[]
        store.save_json('h5-game%s-playtypes'%gid, playtypes)
        for pt in playtypes:
            label=pt.get('text') or str(pt.get('idx'))
            print('H5', gid, '玩法', label, flush=True)
            try:
                fr.eval_on_selector_all('.playtype .item', '(els,idx)=>{const e=els[idx];if(e)e.click()}', pt['idx'])
                fr.wait_for_timeout(1300)
                store.save_page('h5-game%s-playtype-%s'%(gid,safe_name(label)), fr.content())
                store.emit(kind='h5_playtype', game=gid, playtype=label, frame_url=fr.url)
            except Exception as e:
                store.emit(kind='h5_error', where='playtype', game=gid, playtype=label, error=repr(e)[:160])

        for path in wanted:
            print('H5', gid, '路由', path, flush=True)
            try:
                fr.evaluate('p => window.Vue.instance.$router.push({path:p}).catch(()=>{})', path)
                fr.wait_for_timeout(1600)
                store.save_page('h5-game%s-route-%s'%(gid,safe_name(path.strip('/'))), fr.content())
                store.emit(kind='h5_route', game=gid, path=path, frame_url=fr.url)
            except Exception as e:
                store.emit(kind='h5_error', where='route', game=gid, path=path, error=repr(e)[:160])
        print('H5 完成游戏', gid, flush=True)


def capture_agent_pc(page, store, skip_shell_nav=False, start_game=None, only_game=None, structure_only=False, human_scan=False, start_module=None, only_modules=None):
    # 代理 PC：顶部菜单真实点击；游戏切换真实执行；模块按 G.map 直接读取模板/API，避免 iframe 被整页替换。
    page.wait_for_timeout(4000)
    frame_dump(page, store, 'agent-open')
    store.shot(page, 'agent-open')
    try:
        navs=page.eval_on_selector_all('#nav a', "as => as.map(a=>({text:(a.innerText||'').trim(),href:a.getAttribute('href')||'',name:a.getAttribute('name')||'',cls:a.className||''}))")
    except Exception:
        navs=[]
    store.save_json('agent-shell-nav', navs)
    for i,n in enumerate([] if skip_shell_nav else navs):
        label=n.get('text') or n.get('name') or ('nav%d'%i)
        if '退出' in label or '客服' in label or (n.get('href') or '').startswith('http'):
            continue
        print('代理顶部菜单', label, flush=True)
        try:
            page.eval_on_selector_all('#nav a', '(as,idx)=>{const e=as[idx];if(window.jQuery)window.jQuery(e).click();else e.click()}', i)
            page.wait_for_timeout(2400)
            store.emit(kind='shell_nav', label=label, href=n.get('href'), name=n.get('name'), url=page.url)
            store.save_page('agent-nav-'+label, page.content())
            frame_dump(page, store, 'agent-nav-'+label)
        except Exception as e:
            store.emit(kind='shell_nav_error', label=label, error=repr(e)[:160])

    try:
        games=page.eval_on_selector_all('#lottery_list .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
    except Exception:
        games=[]
    try:
        more=page.eval_on_selector_all('#lottery_list .more .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
        games += [x for x in more if x not in games]
    except Exception:
        pass
    games=sorted({g['id']:g for g in games if g.get('id')}.values(), key=lambda x:int(x['id']))
    if only_game:
        games=[g for g in games if str(g['id'])==str(only_game)]
    elif start_game:
        games=[g for g in games if int(g['id'])>=int(start_game)]
    store.save_json('agent-games', games)
    print('代理游戏数', len(games), flush=True)

    fetcher = r"""async (items) => {
      const out=[];
      function clean(p){return (p||'').replace(/^\/\(S\([^)]*\)\)/,'')}
      function sid(){let s=(window.SID||'').toString(); if(s && !s.startsWith('/')) s='/'+s; return s;}
      function urlfor(p,param){
        p=clean(p); if(!p) return null;
        let u=p;
        if(!p.startsWith('/Htmls')) u=sid()+p;
        const q=new URLSearchParams();
        if(param && typeof param==='object') for(const k in param) q.set(k,String(param[k]));
        const qs=q.toString(); if(qs) u += (u.includes('?')?'&':'?')+qs;
        return u;
      }
      for(const it of items){
        const row={key:it.key,template_status:null,api_status:null};
        for(const kind of ['html','json']){
          const p=it[kind]; if(!p) continue;
          const u=urlfor(p,it.param); if(!u) continue;
          try{
            const r=await fetch(u,{credentials:'same-origin',headers:{'X-Requested-With':'XMLHttpRequest'}});
            if(kind==='html') row.template_status=r.status; else row.api_status=r.status;
            await r.arrayBuffer();
          }catch(e){ if(kind==='html') row.template_status='ERR'; else row.api_status='ERR'; }
          await new Promise(r=>setTimeout(r,700));
        }
        out.push(row);
      }
      return out;
    }"""

    for g in games:
        gid=g['id']
        print('代理开始游戏', gid, flush=True)
        try:
            page.eval_on_selector('#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]'%(gid,gid), 'e=>window.jQuery?window.jQuery(e).click():e.click()')
        except Exception as e:
            store.emit(kind='game_click_error', game=gid, error=repr(e)[:160])
            continue
        fr=wait_game_frame(page,gid,timeout_ms=22000)
        store.emit(kind='game_open', game=gid, frame_url=fr.url if fr else None)
        if not fr:
            print('代理游戏 frame 未找到', gid, flush=True)
            continue
        frame_dump(page, store, 'agent-game%s-open'%gid)
        store.shot(page, 'agent-game%s-open'%gid)
        try:
            gm=fr.evaluate(flatten_gmap())
        except Exception as e:
            gm={}
            store.emit(kind='game_error', game=gid, where='read_gmap', error=repr(e)[:160])
        store.save_json('agent-game%s-gmap'%gid, gm)
        items=[]
        for key in sorted(gm.keys()):
            v=gm[key] or {}
            items.append({'key':key,'html':v.get('html'),'json':v.get('json'),'param':v.get('param')})
        print('代理游戏', gid, '模块数', len(items), flush=True)
        if structure_only: items=[]
        if only_modules:
            wanted=set(str(only_modules).split(','))
            items=[x for x in items if x.get('key') in wanted]
        results=[]
        if human_scan:
            import random
            if start_module:
                keys=[x["key"] for x in items]
                items=items[keys.index(start_module):] if start_module in keys else items
            for it in items:
                key=it['key']
                if key=='setting.blank':
                    print('代理游戏', gid, '跳过容器页', key, flush=True)
                    continue
                print('代理游戏', gid, '逐页打开', key, flush=True)
                try:
                    fr=wait_game_frame(page,gid,timeout_ms=8000) or fr
                    fr.evaluate('k => window.G && G.util && G.util.setHash("#!"+k)', key)
                    page.wait_for_timeout(random.randint(3500,5500))
                    content=None
                    last_err=None
                    for attempt in range(4):
                        try:
                            fr=wait_game_frame(page,gid,timeout_ms=6000) or fr
                            content=fr.content()
                            break
                        except Exception as ce:
                            last_err=ce
                            page.wait_for_timeout(1800)
                    if content is not None:
                        store.save_page('agent-game%s-human-%s'%(gid,safe_name(key)), content)
                        store.emit(kind='agent_human_module', game=gid, module=key, frame_url=fr.url)
                    else:
                        raise last_err or RuntimeError('content unavailable')
                except Exception as e:
                    store.emit(kind='game_error', game=gid, where='human_scan', module=key, error=repr(e)[:160])
                    page.wait_for_timeout(2500)
                    continue
            store.save_json('agent-game%s-module-fetch'%gid, results)
            print('代理完成游戏', gid, flush=True)
            continue
        for pos in range(0,len(items),6):
            batch=items[pos:pos+6]
            print('代理游戏', gid, '读取模块', pos+1, '-', pos+len(batch), flush=True)
            try:
                fr=wait_game_frame(page,gid,timeout_ms=6000) or fr
                part=fr.evaluate(fetcher, batch)
                results.extend(part)
                store.emit(kind='agent_module_batch', game=gid, start=pos+1, count=len(batch), result=part)
            except Exception as e:
                store.emit(kind='game_error', game=gid, where='fetch_batch', start=pos+1, error=repr(e)[:160])
            page.wait_for_timeout(800)
        store.save_json('agent-game%s-module-fetch'%gid, results)
        print('代理完成游戏', gid, flush=True)


def logout(page, store):
    # 实测游戏子域没有 /Member/Logout（返回 404），游戏会话只能自然过期。
    # 这里只登出 shell，避免额外 404 请求增加风控噪声。
    try:
        page.evaluate("""async()=>{const sid=(typeof SID!=='undefined'&&SID)?'/'+SID:'';await fetch(sid+'/Member/Logout',{method:'POST'}).catch(()=>{});}""")
        page.wait_for_timeout(1200)
        store.emit(kind='step',step='logout_done')
    except Exception as e:
        store.emit(kind='step',step='logout_error',error=repr(e)[:120])

def daxin_heartbeat():
    import threading,time
    def hb():
        while True:
            print("取证进行中...",flush=True)
            time.sleep(5)
    threading.Thread(target=hb,daemon=True).start()

def main():
    daxin_heartbeat()
    ap=argparse.ArgumentParser()
    ap.add_argument('--end',choices=['member','agent'],required=True)
    ap.add_argument('--platform',choices=['pc','h5'],default='pc')
    ap.add_argument('--out',required=True)
    ap.add_argument('--append',action='store_true')
    ap.add_argument('--skip-shell-nav',action='store_true')
    ap.add_argument('--start-game')
    ap.add_argument('--only-game')
    ap.add_argument('--structure-only',action='store_true')
    ap.add_argument('--human-scan',action='store_true')
    ap.add_argument('--start-module')
    ap.add_argument('--only-modules')
    args=ap.parse_args()
    outdir=Path(args.out)
    if outdir.exists() and not args.append:
        import shutil; shutil.rmtree(outdir)
    store=EvidenceStore(outdir)
    with sync_playwright() as p:
        browser=ctx=page=None
        logged_in=False
        try:
            browser,ctx,page=login_flow(p,store,args.end,args.platform)
            logged_in=('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
                print('登录失败，已终止，不重试', flush=True)
            elif args.platform=='pc':
                (capture_agent_pc(page,store,skip_shell_nav=args.skip_shell_nav,start_game=args.start_game,only_game=args.only_game,structure_only=args.structure_only,human_scan=args.human_scan,start_module=args.start_module,only_modules=args.only_modules) if args.end=='agent' else capture_member_pc(page,store,skip_shell_nav=args.skip_shell_nav,start_game=args.start_game))
            else:
                capture_member_h5(page,store)
        except EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            print('入口 IP 已锁定，已终止，不重试', flush=True)
        finally:
            # 只要可能已进 shell，就尽量退出；中断/异常也走这里。登录页未进入时不重复提交。
            if logged_in and page is not None:
                logout(page,store)
            try:
                if ctx: ctx.close()
                if browser: browser.close()
            except Exception:
                pass
    store.emit(kind='done',responses=store.count)
    print(json.dumps({'out':str(outdir),'responses':store.count},ensure_ascii=False))

if __name__=='__main__':
    main()
