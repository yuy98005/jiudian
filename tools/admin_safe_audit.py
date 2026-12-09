#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""管理端 A+B 安全巡检：只读打开/筛选/填写/取消，禁止最终写提交。"""
import json, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright
import sys
sys.path.insert(0,'/opt/workspaces/other-project/tools')
from full_click_audit import Auditor

DANGER = re.compile(r'保存|确定|确认|提交|新增|添加|删除|停用|启用|禁用|锁定|解锁|注销|恢复|补开|重开|结算|重置|审核|转账|回收|开仓|关仓|封盘|开盘|暂停|运行|发布|修改密码|设为|设置密码|Create|Update|Delete|Disable|Enable|Lock|Unlock|Pause|Resume|Reset|Save|Submit|Suspend|Run', re.I)
SAFE_ALLOW = re.compile(r'取消|关闭|返回|重置条件|清除|关闭窗口|上一页|下一页|首页|尾页|刷新')

class AdminSafeAuditor(Auditor):
    def skip(self, el):
        if super().skip(el):
            return True
        txt = el.get('text','') or ''
        # 取消/关闭/分页/刷新明确安全，即使包含特殊词也允许。
        if SAFE_ALLOW.search(txt):
            return False
        blob = ' '.join(str(el.get(k,'') or '') for k in ('text','id','cls','name','onclick','type','href'))
        # 输入框本身不是 submit/button 时不按文本误杀；但最终动作一律禁止。
        if DANGER.search(blob):
            return True
        return False

    def scan_safe_current(self,page,context):
        # 先填充可见表单安全值，再扫非危险控件；危险按钮只记录存在，不点击。
        for fr in list(page.frames):
            try:
                fr.evaluate('''() => {for(const x of document.querySelectorAll('input[type=text],input:not([type]),textarea')){const r=x.getBoundingClientRect();if(r.width&&r.height&&!x.value)x.value='test'};for(const x of document.querySelectorAll('input[type=password]')){const r=x.getBoundingClientRect();if(r.width&&r.height&&!x.value)x.value='Test1234'}}''')
            except Exception: pass
        # 记录被安全策略禁点的控件。
        for e in self.extract(page):
            if not super().skip(e) and self.skip(e) and not SAFE_ALLOW.search(e.get('text','') or ''):
                self.emit('safe_skip',context=context,element={x:e.get(x) for x in ['tag','text','id','cls','name','type','path','frame_url']})
        self.scan_lite_current(page,context)

    def audit_admin(self,page):
        page.goto(self.base+'/App/Index',wait_until='domcontentloaded')
        self.wait(5)
        self.emit('open',state=self.state(page))
        # 顶部 shell 控件。click_shell_links 内部会走 skip()，危险动作不会点。
        self.click_shell_links(page,'admin/shell')
        # hash 直连模块补齐。
        for h in ['#!report','#!subcompany','#!notice','#!operator','#!operator_group','#!password','#!log','#!followbet.list']:
            if self.click_count>=self.max_events: break
            try:
                page.evaluate('h=>{location.hash=h}',h)
                self.wait(3)
                self.scan_safe_current(page,'admin/hash/'+h)
            except Exception as e: self.emit('hash_error',href=h,error=repr(e)[:180])
        # 9 个游戏监控页切换；只读监控和筛选，禁止保存/封盘类按钮。
        for gid in [2001,2002,2003,2102,2103,2202,2203,2300,2301]:
            if self.click_count>=self.max_events: break
            try:
                page.eval_on_selector('#lottery_list .item[id="%d"]'%gid,'e=>window.jQuery?window.jQuery(e).click():e.click()')
                self.wait(4)
                self.emit('game_open',game=gid,state=self.state(page))
                self.scan_safe_current(page,'admin/game%d'%gid)
            except Exception as e:
                self.emit('game_click_error',game=gid,error=repr(e)[:180])

    def run_admin(self):
        self.backup_state()
        (self.outdir/'events.jsonl').write_text('',encoding='utf-8')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1500,'height':930},ignore_https_errors=True)
            self.attach(page)
            try: self.audit_admin(page)
            except Exception as e: self.emit('fatal',error=repr(e)[:500])
            try: page.screenshot(path=str(self.outdir/'final.png'),full_page=True)
            except Exception: pass
            browser.close()
        self.restore_state()
        summary={
            'end':'admin-safe','clicks':self.click_count,'events':len(self.events),
            'pageerrors':self.pageerrors,'console':self.console[-120:],'404_unique':sorted(set(self.missing)),
            'failed_unique':sorted(set(self.failed_requests)),'dialogs':self.dialogs[-100:],
            'generic_api':self.generic_api,'api_count':len(self.api_seen),
            'safe_skips':sum(1 for x in self.events if x.get('kind')=='safe_skip')
        }
        (self.outdir/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'end':'admin-safe','clicks':self.click_count,'events':len(self.events),'pageerrors':len(self.pageerrors),'console':len(self.console),'404':len(set(self.missing)),'safe_skips':summary['safe_skips'],'out':str(self.outdir)},ensure_ascii=False,indent=2))

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--base',default='http://127.0.0.1:18082')
    ap.add_argument('--out',required=True)
    ap.add_argument('--max-events',type=int,default=1500)
    ap.add_argument('--fast',type=float,default=0.2)
    a=ap.parse_args()
    x=AdminSafeAuditor('agent',a.base,a.out,a.max_events,a.fast)
    x.run_admin()
