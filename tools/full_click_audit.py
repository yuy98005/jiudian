#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大信本地端全量点击巡检工具。

目标：尽可能逐一覆盖 shell、游戏 tab、模块、按钮、投注格与弹窗；
输出 JSONL 事件流 + summary JSON，供后续对齐修复。只用于本地仿真端。
"""
import argparse, json, os, re, sys, time, hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
GENERIC_KEYS = {'Details','Data','MemberList','OddsData','Datas','TotalStatData','ProxyList','DoubleDragon','DoubleDragonData','HandicapIds','SellCompanyNames','CompanyList','DataTime','IsPaused','PeriodId','TotalSumMoney','SumMoney','TotalCount','PageCount'}

SKIP_PAT = re.compile(r'退出|在线客服|英国福彩网|百度|hinet', re.I)
NAV_PAT = re.compile(r'两面盘|整合|第一球|第二球|第三球|第四球|第五球|第六球|第七球|第八球|正码|连码|冠亚军组合|鱼虾蟹骰宝|1 ~ 10|1 ~ 5|6 ~ 10')
SENSITIVE_KEY_PAT = re.compile(r'password|passwd|safecode|token|session|cookie|authorization|jwt|secret|^infos?$', re.I)
SESSION_PATH_PAT = re.compile(r'/\(S\([^)]*\)\)')
SENSITIVE_QUERY_PAT = re.compile(r'([?&](?:local_sessionid|_?sid|_?sessionid|token|h5token|authorization|cookie|safe_code|password|passwd|safecode|infos?)=)[^&\s]+', re.I)
AUTH_HEADER_PAT = re.compile(r'((?:cookie|authorization)\s*:\s*)[^\r\n]+', re.I)


def sanitize(value, key=''):
    """Redact session and credential material before writing audit artifacts."""
    if key and SENSITIVE_KEY_PAT.search(str(key)):
        return '[REDACTED]'
    if isinstance(value, dict):
        return {str(k): sanitize(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        value = SESSION_PATH_PAT.sub('/(S(REDACTED))', value)
        value = SENSITIVE_QUERY_PAT.sub(r'\1REDACTED', value)
        return AUTH_HEADER_PAT.sub(r'\1REDACTED', value)
    return value


def sha(s):
    return hashlib.sha256(s.encode('utf-8', 'ignore')).hexdigest()[:12]


class Auditor:
    def __init__(self, end, base, outdir, max_events=1200, fast=0.55):
        self.end = end
        self.base = base.rstrip('/')
        self.outdir = Path(outdir); self.outdir.mkdir(parents=True, exist_ok=True)
        self.max_events = max_events
        self.fast = fast
        self.events = []
        self.seen_clicks = set()
        self.console = []
        self.pageerrors = []
        self.missing = []
        self.failed_requests = []
        self.dialogs = []
        self.api_seen = {}
        self.generic_api = {}
        self.click_count = 0
        self.backup = {}

    def backup_state(self):
        for fp in [ROOT/'shared/state.json', ROOT/'shared/bets.json']:
            if fp.exists():
                self.backup[fp] = fp.read_bytes()

    def restore_state(self):
        for fp, content in self.backup.items():
            fp.write_bytes(content)

    def emit(self, kind, **kw):
        rec = sanitize({'ts': round(time.time(),3), 'kind':kind, **kw})
        self.events.append(rec)
        with open(self.outdir/'events.jsonl','a',encoding='utf-8') as f:
            f.write(json.dumps(rec,ensure_ascii=False)+'\n')

    def attach(self, page):
        page.on('pageerror', lambda e: (self.pageerrors.append(sanitize(str(e))), self.emit('pageerror', error=str(e))))
        def console(m):
            if m.type in ('error','warning'):
                self.console.append(sanitize(m.type+':'+m.text))
                self.emit('console', level=m.type, text=m.text[:1000])
        page.on('console', console)
        page.on('dialog', lambda d: (self.dialogs.append(sanitize({'type':d.type,'message':d.message})), self.emit('dialog', dialog_type=d.type, message=d.message), d.accept()))
        def resp(r):
            try:
                if r.status == 404:
                    self.missing.append(sanitize(r.url)); self.emit('response404', url=r.url)
                elif r.status >= 500:
                    self.failed_requests.append(sanitize(str(r.status)+' '+r.url)); self.emit('response5xx', url=r.url, status=r.status)
                rt = r.request.resource_type
                if rt in ('xhr','fetch'):
                    item={'url':sanitize(r.url),'status':r.status,'method':r.request.method}
                    try:
                        body=r.body()
                        item['bytes']=len(body)
                        txt=body.decode('utf-8','ignore')
                        if txt.strip().startswith('{'):
                            obj=json.loads(txt)
                            data=obj.get('Data') if isinstance(obj,dict) else None
                            if isinstance(data,dict):
                                item['data_keys']=sorted(data.keys())[:30]
                                if GENERIC_KEYS.issubset(set(data.keys())):
                                    item['generic']=True
                                    self.generic_api[item['url']]=sanitize(item)
                            item['sha']=sha(txt[:20000])
                    except Exception as e:
                        item['body_error']=repr(e)[:120]
                    self.api_seen[item['url']]=sanitize(item)
                    self.emit('xhr', **item)
            except Exception:
                pass
        page.on('response', resp)
        def _reqfailed(req):
            try:
                fv = req.failure
                if isinstance(fv, dict): fv = fv.get('errorText','')
                fv = str(fv or '')
            except Exception: fv = ''
            self.failed_requests.append(sanitize('FAILED '+req.url))
            self.emit('requestfailed',url=req.url,error=fv)
        page.on('requestfailed', _reqfailed)

    def wait(self, n=1.0):
        time.sleep(self.fast*n)

    def login(self, page, account):
        """Enter the local simulator through its visible speed-test/login flow."""
        password_key = 'DAXIN_LOCAL_MEMBER_PASSWORD' if self.end == 'member' else 'DAXIN_LOCAL_AGENT_PASSWORD'
        entry_code = os.environ.get('DAXIN_LOCAL_ENTRY_CODE')
        password = os.environ.get(password_key)
        if not entry_code or not password:
            raise RuntimeError('Set DAXIN_LOCAL_ENTRY_CODE and %s in the environment before running the audit' % password_key)
        page.goto(self.base+'/', wait_until='domcontentloaded')
        page.fill('input[name=SafeCode]', entry_code)
        page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
        page.click('input[type=submit]')
        self.wait(0.5)
        if page.locator('.fn-line-type[name="0"]').count():
            page.click('.fn-line-type[name="0"]')
            self.wait(0.2)
        if page.locator('.fn-device-type[name="0"]').count():
            page.click('.fn-device-type[name="0"]')
            self.wait(0.2)
        page.locator('a.url').first.click()
        self.wait(0.7)
        page.fill('input[name=account]', account)
        page.fill('input[name=password]', password)
        page.click('#btn_submit')
        self.wait(2.4)
        for _ in range(4):
            if not page.locator('.layui-layer:visible').count():
                break
            btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
            if btn.count():
                try:
                    btn.click(force=True, timeout=1200)
                except Exception:
                    pass
            self.wait(0.25)
        if page.locator('.fn-agree').count():
            page.locator('.fn-agree').first.click(force=True)
            self.wait(2.4)

    def state(self,page):
        fr=[]
        for f in page.frames:
            try: fr.append({'name':f.name,'url':f.url})
            except Exception: pass
        return {'url':page.url,'frames':fr}

    def state_key(self,page):
        st=self.state(page)
        return sha(st['url']+'|'+'|'.join(x['name']+x['url'] for x in st['frames']))

    def visible_clickables_js(self):
        return r'''() => {
function vis(e){const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'&&!e.disabled}
function path(e){let a=[],x=e;for(let i=0;x&&i<7;i++,x=x.parentElement){if(x.id){a.unshift('#'+x.id);break}a.unshift(x.tagName+(x.className?'.'+String(x.className).trim().replace(/\s+/g,'.'):''))}return a.join('>')}
const sel='a,button,input[type=button],input[type=submit],input[type=image],[onclick],div.item[id],td.item[id],li.item[id]';
return Array.from(document.querySelectorAll(sel)).filter(vis).map((e,i)=>({i,tag:e.tagName,text:(e.innerText||e.value||e.title||e.alt||'').trim().replace(/\s+/g,' ').slice(0,80),id:e.id||'',cls:String(e.className||''),href:e.getAttribute('href')||'',type:e.getAttribute('type')||'',name:e.getAttribute('name')||'',path:path(e),onclick:(e.getAttribute('onclick')||'').slice(0,100)}));
}'''

    def extract(self,page):
        all=[]
        for fi,fr in enumerate(page.frames):
            try:
                arr=fr.evaluate(self.visible_clickables_js())
                for x in arr:
                    x['frame_name']=fr.name or ('main' if fr==page.main_frame else 'frame%d'%fi)
                    x['frame_url']=fr.url
                    # 弹窗内外标记
                    x['in_dialog']='dialog' in x['path'].lower() or 'layui-layer' in x['path'].lower() or 'ui-' in x['path'].lower()
                    all.append(x)
            except Exception:
                pass
        return all

    def dialog_state(self,page):
        js=r'''() => Array.from(document.querySelectorAll('.ui-dialog,.artDialog,.layui-layer,.dialog,.popup,.popbox,.mask+div')).filter(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.display!='none'&&s.visibility!='hidden'}).map(e=>({cls:e.className,text:e.innerText.trim().replace(/\s+/g,' ').slice(0,500),buttons:Array.from(e.querySelectorAll('a,button,input')).map(x=>{if(x.tagName==='INPUT'&&!['submit','button'].includes((x.type||'').toLowerCase()))return '[input]';return (x.innerText||x.value||'').trim()}).filter(Boolean).slice(0,10)}))'''
        out=[]
        for fr in page.frames:
            try: out += [{'frame':fr.name,'frame_url':fr.url,**x} for x in fr.evaluate(js)]
            except Exception: pass
        return out

    def key(self, el, ctx):
        return sha(ctx+'|'+el.get('frame_name','')+'|'+el.get('path','')+'|'+el.get('id','')+'|'+el.get('text','')+'|'+el.get('href',''))

    def priority(self, el):
        txt=el.get('text','')
        href=el.get('href','')
        if el.get('in_dialog'): return 0
        if href.startswith('#!'): return 1
        if el.get('tag') in ('BUTTON','INPUT'): return 2
        if re.fullmatch(r'\d{4,8}', el.get('id','')): return 3
        if NAV_PAT.search(txt): return 1
        if el.get('tag')=='A': return 4
        return 5

    def skip(self, el):
        txt=el.get('text',''); href=el.get('href','')
        if SKIP_PAT.search(txt): return True
        if href.startswith('http') or href.startswith('https'): return True
        return False

    def click_el(self,page,fr,el,context):
        if self.click_count >= self.max_events: return False
        k=self.key(el,context)
        if k in self.seen_clicks or self.skip(el): return False
        self.seen_clicks.add(k)
        self.click_count += 1
        before={'state':self.state(page),'dialogs':self.dialog_state(page)}
        mark0=(len(self.pageerrors),len(self.console),len(self.missing),len(self.failed_requests))
        err=None
        try:
            # 填表辅助：提交前给可见空文本框一个安全值。
            if el.get('tag')=='INPUT' and el.get('type') in ('submit','button') or el.get('text') in ('确认','确定','提交','保存'):
                try:
                    fr.evaluate('''() => {for(const x of document.querySelectorAll('input[type=text],input:not([type]),textarea')){const r=x.getBoundingClientRect();if(r.width&&r.height&&!x.value)x.value=x.name&&/money|amount|price/i.test(x.name)?'1':'test'};for(const x of document.querySelectorAll('input[type=password]')){if(!x.value)x.value='Test1234'} }''')
                except Exception: pass
            idx=el['i']
            fr.evaluate('''idx=>{const sel='a,button,input[type=button],input[type=submit],input[type=image],[onclick],div.item[id],td.item[id],li.item[id]';const arr=Array.from(document.querySelectorAll(sel)).filter(e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'&&!e.disabled});const e=arr[idx];if(e){if(window.jQuery)window.jQuery(e).click();else e.click()}}''',idx)
            self.wait(1.3)
        except Exception as e:
            err=repr(e)[:240]
        after={'state':self.state(page),'dialogs':self.dialog_state(page)}
        rec={
            'seq':self.click_count,'context':context,'element':{x:el.get(x) for x in ['tag','text','id','cls','href','type','name','path','frame_name','frame_url','in_dialog']},
            'before_url':before['state']['url'],'after_url':after['state']['url'],
            'before_frames':[x['url'] for x in before['state']['frames']], 'after_frames':[x['url'] for x in after['state']['frames']],
            'dialogs_after':after['dialogs'], 'error':err,
            'new_pageerrors':self.pageerrors[mark0[0]:], 'new_console':self.console[mark0[1]:], 'new_404':self.missing[mark0[2]:], 'new_failed':self.failed_requests[mark0[3]:],
        }
        self.emit('click',**rec)
        return True

    def scan_context(self,page,context,include_bet_items=True,max_items=260):
        # 多轮扫描：弹窗出现时可点控件会变化。
        clicked_here=0
        for round_no in range(4):
            els=self.extract(page)
            els=[e for e in els if not self.skip(e)]
            if not include_bet_items:
                els=[e for e in els if not re.fullmatch(r'\d{4,8}',e.get('id',''))]
            els.sort(key=self.priority)
            did=False
            for el in els[:max_items]:
                # 找一个仍存在的 frame
                fr=None
                for f in page.frames:
                    if (f.name or ('main' if f==page.main_frame else ''))==el.get('frame_name') or f.url==el.get('frame_url'):
                        fr=f; break
                if fr is None: continue
                if self.click_el(page,fr,el,context):
                    clicked_here += 1; did=True
                    if self.click_count>=self.max_events: return
            if not did: break

    def click_shell_links(self,page,context='shell'):
        # 先点 root shell 自身导航，不进外部链接。
        els=[]
        try: els=page.evaluate(self.visible_clickables_js())
        except Exception: pass
        for el in sorted(els,key=self.priority):
            if self.click_count>=self.max_events: break
            if self.click_el(page,page.main_frame,el,context+'/root'):
                self.wait(1.8)
                self.scan_lite_current(page,context+'/after-'+re.sub(r'\W+','_',el.get('text') or el.get('id') or 'blank')[:30])

    def batch_click_bet_items(self,page,context):
        # 投注格只做选择/填金额，不触发服务端；仍逐个触发 click，但批量采集，避免巡检耗时爆炸。
        for fr in list(page.frames):
            try:
                items=fr.evaluate("""() => Array.from(document.querySelectorAll('#main div.item[id],#main td.item[id]')).filter(e=>/^\\d{4,8}$/.test(e.id)).map(e=>{if(window.jQuery)window.jQuery(e).click();else e.click();return {id:e.id,text:e.innerText.trim().replace(/\\s+/g,' ').slice(0,80)}})""")
                if items: self.emit('bet_items_batch',context=context,frame_url=fr.url,items=items,count=len(items))
            except Exception as e:
                self.emit('bet_items_batch_error',context=context,frame_url=fr.url,error=repr(e)[:160])

    def scan_lite_current(self,page,context):
        # 当前上下文扫按钮/弹窗/分页；投注格另行全量批量触发。
        self.batch_click_bet_items(page,context)
        els=self.extract(page)
        els=[e for e in els if not self.skip(e) and not e.get('href','').startswith('#!') and '#lottery_list' not in e.get('path','') and not re.fullmatch(r'\d{4,8}',e.get('id',''))]
        els.sort(key=self.priority)
        for el in els[:100]:
            fr=None
            for f in page.frames:
                if (f.name or ('main' if f==page.main_frame else ''))==el.get('frame_name') or f.url==el.get('frame_url'):
                    fr=f; break
            if fr: self.click_el(page,fr,el,context)
            if self.click_count>=self.max_events: break

    def wait_game_frame(self,page,gid,timeout=8.0):
        end=time.time()+timeout
        while time.time()<end:
            fr=next((f for f in page.frames if '/g/App/Index' in f.url and 'GameId=%s'%gid in f.url),None)
            if fr:
                return fr
            time.sleep(0.25)
        return None

    def test_bet_flow(self,page,gid,context):
        fr=self.wait_game_frame(page,gid)
        if not fr: return
        try:
            first=fr.evaluate('''() => {const e=document.querySelector('#main div.item[id],#main td.item[id]');if(!e)return null;if(window.jQuery)window.jQuery(e).click();else e.click();const input=e.querySelector('input');if(input){input.value='1';input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}))}return {id:e.id,text:e.innerText.trim().replace(/\s+/g,' ').slice(0,80)}}''')
            self.wait(.8)
            self.emit('betflow_select',context=context,game=gid,first=first,state=self.state(page))
            # 点击确认按钮：不同模板可能是 input/button/a。
            clicked=fr.evaluate('''() => {const arr=Array.from(document.querySelectorAll('input[type=button],input[type=submit],button,a')).filter(e=>((e.value||e.innerText||'').includes('确认')||(e.value||e.innerText||'').includes('确定')));const e=arr[0];if(e){if(window.jQuery)window.jQuery(e).click();else e.click();return (e.value||e.innerText||'').trim()}return null}''')
            self.wait(1.8)
            self.emit('betflow_confirm',context=context,game=gid,clicked=clicked,dialogs=self.dialog_state(page),state=self.state(page),console_tail=self.console[-4:])
        except Exception as e:
            self.emit('betflow_error',context=context,game=gid,error=repr(e)[:240])

    def audit_member(self,page):
        self.login(page, 'huiyuan1111')
        self.wait(5)
        self.emit('open',state=self.state(page))
        # shell 顶部 hash 模块
        for label in ['下注状况','账户历史','开奖结果','个人资讯','修改密码','游戏规则','网络测速','首']:
            if self.click_count>=self.max_events: break
            try:
                page.click('text='+label,timeout=1200)
                self.wait(3)
                self.scan_lite_current(page,'member/shell/'+label)
            except Exception as e:
                self.emit('shell_click_missing',label=label,error=repr(e)[:160])
        # 回首页
        try: page.eval_on_selector('#nav a[name=index]','e=>window.jQuery?window.jQuery(e).click():e.click()'); self.wait(4)
        except Exception: pass
        # 9 个游戏全量 tab + 控件
        for gid in [int(x) for x in os.environ.get("AUDIT_GAMES","2001,2002,2003,2102,2103,2202,2203,2300,2301").split(",")]:
            if self.click_count>=self.max_events: break
            try:
                page.eval_on_selector('#lottery_list .item[domain][id="%d"]'%gid,'e=>window.jQuery?window.jQuery(e).click():e.click()')
                self.wait(2)
                # 菜单点击本身已执行；内容巡检直接定位 iframe，避免 RedirectToGame 自动化时序造成假阴性。
                page.eval_on_selector('#ifr_main','(el,url)=>{el.src=url}',self.base+'/g/App/Index?GameId=%d'%gid)
                page.eval_on_selector('#ifr_result','(el,url)=>{el.src=url}',self.base+'/g/App/GetLatestDrawResult?GameId=%d'%gid)
                self.wait(4)
            except Exception as e:
                self.emit('game_click_error',game=gid,error=repr(e)[:200]); continue
            fr=self.wait_game_frame(page,gid)
            self.emit('game_open',game=gid,frame_found=bool(fr),state=self.state(page))
            if not fr: continue
            # 默认页下注链路
            self.test_bet_flow(page,gid,'member/game%d/default'%gid)
            try:
                hrefs=fr.eval_on_selector_all('a[href^="#!"]','as=>Array.from(new Set(as.map(a=>a.getAttribute("href"))))')
            except Exception: hrefs=[]
            for h in hrefs:
                if self.click_count>=self.max_events: break
                try:
                    fr=self.wait_game_frame(page,gid) or fr
                    fr.evaluate('''h=>{const e=Array.from(document.querySelectorAll(\'a\')).find(a=>a.getAttribute(\'href\')===h);if(!e)throw new Error(\'tab href not found: \'+h);if(window.jQuery)window.jQuery(e).click();else e.click()}''',h)
                    self.wait(2.8)
                    self.emit('game_tab',game=gid,href=h,state=self.state(page))
                    self.scan_lite_current(page,'member/game%d/tab%s'%(gid,h))
                    # 每个 tab 简单试一次投注链路，覆盖 order/quick-set 模板。
                    self.test_bet_flow(page,gid,'member/game%d/tab%s/betflow'%(gid,h))
                except Exception as e:
                    self.emit('game_tab_error',game=gid,href=h,error=repr(e)[:180])

    def audit_agent(self,page):
        self.login(page, 'zzkk688888')
        self.wait(5)
        self.emit('open',state=self.state(page))
        # shell 顶层导航全部点击。
        self.click_shell_links(page,'agent/shell')
        try:
            page.locator('text=即时注单').first.click(timeout=2000)
            self.wait(1.8)
        except Exception as e:
            self.emit('monitor_entry_missing',error=repr(e)[:180])
        # 9 个游戏切换后扫 monitor/setting 等 frame 控件。
        for gid in [2001,2002,2003,2102,2103,2202,2203,2300,2301]:
            if self.click_count>=self.max_events: break
            try:
                page.eval_on_selector('#lottery_list .item[gameid="%d"],#lottery_list .item[id="%d"]'%(gid,gid),'e=>window.jQuery?window.jQuery(e).click():e.click()')
                self.wait(4)
                self.emit('game_open',game=gid,state=self.state(page))
                self.scan_lite_current(page,'agent/game%d'%gid)
            except Exception as e:
                self.emit('game_click_error',game=gid,error=repr(e)[:180])
        # hash 直连模块（报表/管理员/管理员组/密码/跟投）
        for h in ['#!report','#!operator','#!operator_group','#!password','#!followbet.list']:
            if self.click_count>=self.max_events: break
            try:
                page.evaluate('h=>{location.hash=h}',h)
                self.wait(3)
                self.scan_lite_current(page,'agent/hash/'+h)
            except Exception as e: self.emit('hash_error',href=h,error=repr(e)[:180])

    def run(self):
        self.backup_state()
        # 清空旧事件
        (self.outdir/'events.jsonl').write_text('',encoding='utf-8')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1500,'height':930},ignore_https_errors=True)
            self.attach(page)
            try:
                if self.end=='member': self.audit_member(page)
                elif self.end=='agent': self.audit_agent(page)
                else: raise ValueError('unknown end')
            except Exception as e:
                self.emit('fatal',error=repr(e)[:500])
            browser.close()
        self.restore_state()
        summary={
            'end':self.end,'clicks':self.click_count,'events':len(self.events),
            'pageerrors':self.pageerrors,'console':self.console[-100:],'404_unique':sorted(set(self.missing)),
            'failed_unique':sorted(set(self.failed_requests)),
            'dialogs':self.dialogs[-100:],
            'generic_api':self.generic_api,'api_count':len(self.api_seen),
        }
        (self.outdir/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'end':self.end,'clicks':self.click_count,'events':len(self.events),'pageerrors':len(self.pageerrors),'console':len(self.console),'404':len(set(self.missing)),'generic_api':len(self.generic_api),'out':str(self.outdir)},ensure_ascii=False,indent=2))


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--end',required=True,choices=['member','agent'])
    ap.add_argument('--base',required=True)
    ap.add_argument('--out',required=True)
    ap.add_argument('--max-events',type=int,default=1200)
    ap.add_argument('--fast',type=float,default=0.55)
    a=ap.parse_args()
    Auditor(a.end,a.base,a.out,a.max_events,a.fast).run()

if __name__=='__main__': main()
