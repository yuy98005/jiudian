#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成会员/代理端“入口-路由-模板-接口-视觉”对齐清单。

原则：
1. 真实页面/接口只从 capture-evidence 与真实 G.map 取；
2. 本地状态只代表本地是否有模板/路由，不代表真实站已闭合；
3. 视觉截图按“游戏级”记录，未逐页截图时明确标未覆盖；
4. 浏览器勾选从 verification-status.json 读取，人工/脚本验收后回写。
"""
import json, os, re, sys, urllib.parse, urllib.request, hashlib
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map'
sys.path.insert(0, str(ROOT / 'shared'))
import sim

PORTS = {'member': 18084, 'agent': 18083}
PLACEHOLDER_SHA = '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1'

# 代理 9 个游戏各自最完整的真实 gmap 来源。
AGENT_GAME_EVIDENCE = {
    '2001': 'capture-evidence/agent-pc-full',
    '2002': 'capture-evidence/agent-pc-games2002plus',
    '2003': 'capture-evidence/agent-missing-games-dynamic-b1',
    '2102': 'capture-evidence/agent-game-2102-slow',
    '2103': 'capture-evidence/agent-missing-games-dynamic-b1',
    '2202': 'capture-evidence/agent-game-2202-structure3',
    '2203': 'capture-evidence/agent-missing-games-dynamic-b1',
    '2300': 'capture-evidence/agent-2300-sensitive-headless-b1',
    '2301': 'capture-evidence/agent-missing-games-dynamic-b1',
}
AGENT_SHELL_EVIDENCE = 'capture-evidence/agent-exp-setting-all9-cooled'
AGENT_SHELL_EXTRA_EVIDENCE = [
    # notice.notice 是顶层 shell 模块；真实权限取证在独立目录，不能混用游戏子域证据。
    'capture-evidence/agent-notice-readonly-20261209',
]

MEMBER_SHELL_NAV = [
    ('首　　页', '#!index', 'ifr_main'), ('下注状况', '#!betdetail', 'ifr_main'),
    ('账户历史', '#!history', 'ifr_main'), ('开奖结果', '#!result', 'ifr_main'),
    ('个人资讯', '#!info', 'ifr_main'), ('修改密码', '#!password', ''),
    ('游戏规则', '#!rule', 'ifr_main'), ('网络测速', 'fn-netspeed', ''),
]
AGENT_SHELL_NAV = [
    ('账户管理', 'account.list', 'ifr_main'), ('即时注单', 'monitor.monitor', 'ifr_main'),
    ('盈亏统计', 'stat.stat', 'ifr_main'), ('调赔记录', 'oddslog.oddslog', 'ifr_main'),
    ('报表', '#!report', ''), ('开奖结果', 'result', 'ifr_main'),
    ('系统设置', 'setting.basic', 'ifr_main'), ('管理员', '#!operator', ''),
    ('管理员组', '#!operator_group', ''), ('个人资讯', 'info', 'ifr_main'),
    ('安全设置', 'securityInfo', 'ifr_main'), ('游戏规则', 'rule', 'ifr_main'),
    ('修改密码', '#!password', ''), ('跟投', '#!followbet.list', ''), ('网络测速', 'fn-netspeed', ''),
]
MEMBER_BET_TABS = [('两面盘','liangm'),('1 ~ 10','1to10'),('1 ~ 5','1to5'),('6 ~ 10','6to10'),('冠亚军组合','guany')]

LABELS = {
    'member': {
        'liangm':'两面盘','1to10':'1~10名','1to5':'1~5名','6to10':'6~10名','guany':'冠亚军组合',
        'result':'开奖结果','history.history':'账户历史','history.date':'按日汇总','history.period':'按期汇总',
        'history.detail':'注单明细','history.betprint':'注单打印','betdetail.betdetail':'下注状况',
        'betpackagelist':'套投注单','rule':'游戏规则','info':'个人资讯','waybet.waybet':'方式投',
        'waybet.add':'添加方式投','waybet.position':'指定位置投注','waybet.double':'跟上期两面',
        'waybet.dragon':'长龙投注','waybet.draw':'开某投某','waybet.track':'追号','password':'修改密码',
    },
    'agent': {
        'lastnews':'最新公告','password':'修改密码','account.list':'账户列表','account.account_basic':'账户基本设置',
        'account.account_returnwater':'账户退水','account.parent':'下级账户','account.add':'添加账户',
        'account.edit_member':'编辑账户','operator.operator':'管理员列表','operator.add':'添加管理员',
        'operator.edit':'编辑管理员','operator.log':'管理员登录日志','operator_group.operator_group':'管理员组',
        'operator_group.add':'添加管理员组','operator_group.edit':'编辑管理员组','subcompany.subcompany':'分公司',
        'followbet.list':'跟投列表','followbet.add':'添加跟投','followbet.edit':'编辑跟投','followbet.log':'跟投日志',
        'notice.notice':'公告管理','log.log':'系统日志','log.memberlogin':'会员登录日志',
        'log.membermanage':'会员管理日志','savedraw_log':'开奖日志','report.report':'报表首页',
        'report.list':'报表汇总','report.discount':'退水报表','report.discount_member_summary':'会员退水汇总',
        'report.discount_detail':'退水明细','report.ledger':'总账','report.larger':'大额报表',
        'report.myhold':'我的占成','report.member_summary':'会员汇总','report.detail':'报表明细',
        'monitor.monitor':'即时注单-冠亚和','monitor.liangm':'即时注单-两面盘','monitor.1to5':'即时注单-1~5名',
        'monitor.6to10':'即时注单-6~10名','monitor.detail':'注单详情','monitor.companysellbet':'公司占成',
        'monitor.sellbet':'卖注','monitor.tiaopei':'调赔','monitor.betlist':'实时注单列表',
        'stat.stat':'盈亏统计','stat.detail':'盈亏明细','oddslog.oddslog':'调赔记录',
        'oddslog.dialog_oddslog':'调赔弹窗','result':'开奖结果','setting.basic':'基本设置',
        'setting.odds':'赔率设置','setting.betlimit':'限红设置','setting.oddsdrop':'降赔设置',
        'setting.oddsreduce':'赔率降低','setting.oddsreduce2':'分公司降赔','setting.sell':'卖注设置',
        'setting.other':'其他设置','setting.oddslog':'赔率日志','setting.blank':'空白设置页',
        'rule':'游戏规则','info':'个人资讯','securityInfo':'安全设置','betpackagelist':'套投注单',
    }
}

def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))

def game_type(gid):
    return int(sim.game_config(int(gid))['GameType'])

def norm_path(p):
    if not p:
        return p
    return re.sub(r'^/\(S\([^)]*\)\)', '', p)

def template_status(end, gid, path):
    if not path:
        return {'state': 'none', 'path': None, 'bytes': 0}
    p = norm_path(path)
    if p.startswith('/App/'):
        return {'state': 'route', 'path': p, 'bytes': 0}
    rel = p.lstrip('/')
    candidates = []
    if gid:
        candidates.append(ROOT / ('daxin-%s/webroot/game-assets/type%d' % (end, game_type(gid))) / rel)
    candidates += [ROOT / ('daxin-%s/webroot/g' % end) / rel, ROOT / ('daxin-%s/webroot' % end) / rel]
    for fp in candidates:
        if fp.is_file():
            data = fp.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            if len(data) == 934 and sha == PLACEHOLDER_SHA:
                return {'state': 'placeholder', 'path': str(fp.relative_to(ROOT)), 'bytes': len(data)}
            return {'state': 'ok', 'path': str(fp.relative_to(ROOT)), 'bytes': len(data)}
    return {'state': 'missing', 'path': str(candidates[0].relative_to(ROOT)) if candidates else None, 'bytes': 0}

def api_probe(end, gid, path, param):
    if not path:
        return {'state': 'none', 'http': None, 'json_status': None, 'bytes': 0}
    p = norm_path(path)
    q = {}
    if isinstance(param, dict):
        q = {k: v for k, v in param.items() if v is not None}
    url = 'http://127.0.0.1:%d%s' % (PORTS[end], p)
    if q:
        url += '?' + urllib.parse.urlencode(q)
    req = urllib.request.Request(url, headers={
        'Cookie': 'daxin_game_id=%s' % gid if gid else '',
        'Referer': 'http://127.0.0.1:%d/g/App/Index?GameId=%s' % (PORTS[end], gid or '2001'),
        'X-Requested-With': 'XMLHttpRequest',
    })
    try:
        r = urllib.request.urlopen(req, timeout=3)
        body = r.read()
        js = None
        try:
            js = json.loads(body.decode('utf-8-sig')).get('Status')
        except Exception:
            pass
        return {'state': 'ok' if r.status == 200 else 'http_%d' % r.status,
                'http': r.status, 'json_status': js, 'bytes': len(body)}
    except urllib.error.HTTPError as e:
        return {'state': 'http_%d' % e.code, 'http': e.code, 'json_status': None, 'bytes': 0}
    except Exception as e:
        return {'state': 'error', 'http': None, 'json_status': None, 'bytes': 0, 'error': str(e)}

def evidence_index(dirname):
    out = []
    fp = ROOT / dirname / 'index.jsonl'
    if fp.exists():
        for line in fp.read_text(encoding='utf-8', errors='ignore').splitlines():
            try:
                x = json.loads(line)
                if x.get('kind') == 'response':
                    out.append(x)
            except Exception:
                pass
    return out

def evidence_hits(idx, path, gid=None):
    if not path:
        return []
    p = norm_path(path)
    hits = []
    for x in idx:
        u = urllib.parse.urlsplit(x.get('url', ''))
        if gid and not u.netloc.startswith(str(gid)):
            continue
        if norm_path(u.path) == p or norm_path(u.path).endswith(p):
            hits.append({'url': x.get('url'), 'status': x.get('status'), 'bytes': x.get('bytes')})
    return hits[-3:]

def visual_status(end, gid, key=None):
    local = []
    if gid and key:
        local = list((ROOT / 'capture-evidence/local-verification' / end / str(gid)).glob(key + '*.png'))
    elif key:
        local = list((ROOT / 'capture-evidence/local-verification' / end / 'shell').glob(key + '*.png'))
    if local:
        return {'state': 'page_shot', 'files': [str(p.relative_to(ROOT)) for p in local[:3]]}
    pats = []
    if end == 'member':
        pats = list((ROOT / 'capture-evidence/member-pc/shots').glob('pc-game%s-open.png' % gid))
    else:
        pats = list((ROOT / 'capture-evidence').glob('agent*/shots/*%s*.png' % gid))
    return {'state': 'game_shot' if pats else 'none', 'files': [str(p.relative_to(ROOT)) for p in pats[:3]]}

def verification_map():
    fp = OUT / 'verification-status.json'
    if not fp.exists():
        return {}
    try:
        return load('docs/daxin-map/verification-status.json')
    except Exception:
        return {}



def upstream_404_faithful(r):
    ev = r.get('real_template_evidence') or []
    lt = r.get('local_template') or {}
    if lt.get('state') != 'placeholder':
        return False
    for e in ev:
        if e.get('status') == 404 and e.get('bytes') == lt.get('bytes'):
            return True
    # 代理 shell 的 add/edit 模板在 grab.log 中明确记录为真实 404/934，
    # 但静态抓取器没有保存 body；同 hash 的上游通用 404 已在代理静态证据池中存在。
    if r.get('end') == 'agent' and lt.get('bytes') == 934:
        log = ROOT / 'daxin-agent' / 'capture' / 'grab3' / 'grab.log'
        try:
            txt = log.read_text(encoding='utf-8', errors='ignore')
            if ('tpl 404 934 ' + (r.get('template') or '')) in txt:
                return True
        except Exception:
            pass
        # 动态补抓证据也可能记录同一模板的真实 404/934。
        try:
            import json as _json
            tpl = r.get('template') or ''
            for idx in (ROOT / 'capture-evidence').glob('*/index.jsonl'):
                for line in idx.open(errors='ignore'):
                    try:
                        e = _json.loads(line)
                    except Exception:
                        continue
                    if e.get('kind') == 'response' and e.get('status') == 404 and e.get('bytes') == 934 and tpl in e.get('url', ''):
                        return True
        except Exception:
            pass
    return False

def upstream_api_404_faithful(r):
    la = r.get('local_api') or {}
    if la.get('http') != 404:
        return False
    api = (r.get('api') or '').split('?')[0]
    if not api:
        return False
    try:
        import json as _json
        for idx in (ROOT / 'capture-evidence').glob('*/index.jsonl'):
            for line in idx.open(errors='ignore'):
                try:
                    e = _json.loads(line)
                except Exception:
                    continue
                if e.get('kind') == 'response' and e.get('status') == 404 and e.get('bytes') == 934 and api in e.get('url', ''):
                    return True
    except Exception:
        pass
    return False

def entry_verification(end, text):
    fp = OUT / 'entry-verification.json'
    if not fp.exists():
        return {'state': 'untested'}
    try:
        d = json.loads(fp.read_text(encoding='utf-8'))
        want = ' '.join(text.split())
        for x in d.get(end, {}).get('nav', []):
            if ' '.join(str(x.get('text') or '').split()) == want:
                hard = []
                for e in x.get('pageerrors') or []:
                    msg = e.get('message') if isinstance(e, dict) else str(e)
                    if 'ERR_NAME_NOT_RESOLVED' not in msg:
                        hard.append(msg)
                for e in x.get('console_errors') or []:
                    loc = (e.get('location') or {}).get('url', '')
                    if 'hinet.net' in loc or 'baidu.com' in loc:
                        continue
                    hard.append(e.get('text', ''))
                for e in x.get('bad') or []:
                    if 'hinet.net' in e.get('url', '') or 'baidu.com' in e.get('url', ''):
                        continue
                    hard.append(str(e.get('status')))
                return {'state': 'passed' if x.get('clicked') and not hard else 'failed', 'hard_errors': hard, 'shot': x.get('shot')}
    except Exception:
        pass
    return {'state': 'untested'}

def game_switch_summary(end):
    fp = OUT / 'game-switch-verification.json'
    if not fp.exists():
        return {'state': 'untested', 'passed': 0, 'total': 9}
    try:
        rows = json.loads(fp.read_text(encoding='utf-8')).get(end, {}).get('games', [])
        total = len(rows)
        passed = 0
        for x in rows:
            fr = x.get('frames', {}).get('ifr_main', {})
            errs = len(x.get('pageerrors') or []) + len(x.get('console_errors') or []) + len(x.get('bad') or [])
            if x.get('clicked') and not errs and fr.get('textlen', 0) > 0 and ('GameId=' + x.get('gameid')) in fr.get('url', ''):
                passed += 1
        return {'state': 'passed' if total == 9 and passed == 9 else 'failed', 'passed': passed, 'total': total}
    except Exception:
        return {'state': 'untested', 'passed': 0, 'total': 9}

def page_row(end, gid, key, tmpl, api, param, idx, category=None):
    label = LABELS.get(end, {}).get(key, key)
    te = evidence_hits(idx, tmpl, gid)
    ae = evidence_hits(idx, api, gid)
    ts = template_status(end, gid, tmpl)
    aps = api_probe(end, gid, api, param)
    vs = visual_status(end, gid, key)
    return {
        'id': '%s-%s-%s' % (end, gid or 'shell', key),
        'end': end, 'game_id': gid, 'key': key, 'label': label, 'category': category or key.split('.')[0],
        'template': tmpl, 'api': api, 'param': param,
        'real_template_evidence': te, 'real_api_evidence': ae,
        'local_template': ts, 'local_api': aps, 'visual': vs,
        'browser': verification_map().get('%s-%s-%s' % (end, gid or 'shell', key), {'state': 'untested'}),
    }

def overall(row):
    tpl_required = bool(row.get('template'))
    api_required = bool(row.get('api'))
    tpl_ok = (not tpl_required) or row['local_template']['state'] in ('ok', 'route')
    api_ok = (not api_required) or row['local_api']['state'] == 'ok'
    real_tpl_ok = (not tpl_required) or bool(row['real_template_evidence'])
    real_api_ok = (not api_required) or bool(row['real_api_evidence'])
    ok = (real_tpl_ok and real_api_ok and tpl_ok and api_ok
          and row['visual']['state'] == 'page_shot'
          and row['browser']['state'] == 'passed')
    return 'closed' if ok else ('partial' if tpl_ok or api_ok else 'missing')

def main():
    member_pages = load('docs/daxin-map/member-pc-pages.json')['pages']
    member_idx = evidence_index('capture-evidence/member-pc')
    member_rows = []
    for p in member_pages:
        member_rows.append(page_row('member', p['game_id'], p['key'], p['template'], p['api'], p.get('param'), member_idx, p.get('category')))

    agent_shell_map = load('daxin-agent/capture/frame0-map.json')
    agent_shell_idx = evidence_index(AGENT_SHELL_EVIDENCE)
    for extra_shell_evidence in AGENT_SHELL_EXTRA_EVIDENCE:
        agent_shell_idx += evidence_index(extra_shell_evidence)
    agent_shell_rows = []
    for key, v in sorted(agent_shell_map.items()):
        agent_shell_rows.append(page_row('agent', None, key, v.get('html'), v.get('json'), v.get('param'), agent_shell_idx, 'shell'))

    agent_rows = []
    for gid, dirname in AGENT_GAME_EVIDENCE.items():
        gm_files = list((ROOT / dirname / 'maps').glob('*game%s-gmap.json' % gid))
        if not gm_files:
            continue
        gm = load(str(gm_files[0].relative_to(ROOT)))
        idx = evidence_index(dirname)
        for key, v in sorted(gm.items()):
            agent_rows.append(page_row('agent', gid, key, v.get('html'), v.get('json'), v.get('param'), idx))

    for r in member_rows + agent_shell_rows + agent_rows:
        r['overall'] = overall(r)

    inv = {
        'generated_by': 'tools/build_alignment_checklist.py',
        'rules': {
            'real': 'capture-evidence 中有真实响应证据',
            'local': '本地模板存在且不是 934 占位，API 本地返回 200',
            'visual': '游戏级真实截图；不代表逐页视觉已验收',
            'browser': 'verification-status.json 中显式 passed 才算',
        },
        'entry_tree': {
            'member': {
                'entry_chain': ['入口页 entry', '测速 testspeed', '登录 login', '协议 agreement', 'shell'],
                'shell_nav': MEMBER_SHELL_NAV,
                'games': load('capture-evidence/member-pc/maps/pc-games.json'),
                'bet_tabs': MEMBER_BET_TABS,
            },
            'agent': {
                'entry_chain': ['入口页 entry', '测速 testspeed', '登录 login', 'shell'],
                'shell_nav': AGENT_SHELL_NAV,
                'games': [{'id': str(g), 'name': sim.game_config(g)['GameName']} for g in sorted(sim.GAME_CONFIGS)],
            },
        },
        'summary': {},
        'pages': member_rows + agent_shell_rows + agent_rows,
    }
    for end in ('member','agent'):
        rows = [r for r in inv['pages'] if r['end'] == end]
        inv['summary'][end] = {
            'total': len(rows),
            'closed': sum(r['overall']=='closed' for r in rows),
            'partial': sum(r['overall']=='partial' for r in rows),
            'missing': sum(r['overall']=='missing' for r in rows),
            'local_template_ok': sum(r['local_template']['state'] in ('ok','route') for r in rows),
            'local_api_ok': sum(r['local_api']['state']=='ok' for r in rows),
            'real_template_evidence': sum(bool(r['real_template_evidence']) for r in rows),
            'real_api_evidence': sum(bool(r['real_api_evidence']) for r in rows),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'alignment-inventory.json').write_text(json.dumps(inv, ensure_ascii=False, indent=2), encoding='utf-8')

    def mark(state):
        return {'ok':'✅','route':'✅','game_shot':'🟡','partial':'🟡','missing':'❌','placeholder':'❌','none':'—','error':'❌','untested':'⬜','passed':'✅','runtime_passed':'🟡','failed':'❌','runtime_hard_error':'❌','not_in_shell_map':'—','context_required':'🟡','upstream404_expected':'✅','upstream_business_error_expected':'✅','api_only':'—','dialog_only':'—','fragment_only':'—','skipped_with_reason':'🟡'}.get(state, '🟡')
    lines = ['# 会员 / 代理 对齐总清单', '', '来源：真实 capture-evidence + 真实 G.map + 本地运行探测。', '', '## 总览', '']
    for end in ('member','agent'):
        s = inv['summary'][end]
        lines.append('- **%s**：总 %d，闭合 %d，部分 %d，缺失 %d；本地模板 %d，本地 API %d，真实模板证据 %d，真实 API 证据 %d' % (
            end, s['total'], s['closed'], s['partial'], s['missing'], s['local_template_ok'], s['local_api_ok'], s['real_template_evidence'], s['real_api_evidence']))
    lines += ['', '> `✅`=真实/本地/视觉/浏览器均通过；`🟡`=有部分证据但未闭合；`❌`=缺失；`⬜`=未做浏览器验收。', '']

    lines += ['## 一、入口链路', '', '### 会员端', '']
    for name, href, target in MEMBER_SHELL_NAV:
        ev = entry_verification('member', name)
        box = 'x' if ev['state'] == 'passed' else ' '
        lines.append('- [%s] `%s` → `%s` %s 浏览器:%s' % (box, name, href, ('target='+target) if target else '', ev['state']))
    lines += ['', '### 代理端', '']
    for name, href, target in AGENT_SHELL_NAV:
        ev = entry_verification('agent', name)
        box = 'x' if ev['state'] == 'passed' else ' '
        lines.append('- [%s] `%s` → `%s` %s 浏览器:%s' % (box, name, href, ('target='+target) if target else '', ev['state']))
    gm = game_switch_summary('member'); ga = game_switch_summary('agent')
    lines += ['', '## 二、游戏切换', '',
        '- [%s] 会员 9 个游戏入口与 G.map 一一对应（真实点击 %s/%s）' % ('x' if gm['state']=='passed' else ' ', gm['passed'], gm['total']),
        '- [%s] 代理 9 个游戏入口与 G.map 一一对应（真实点击 %s/%s）' % ('x' if ga['state']=='passed' else ' ', ga['passed'], ga['total']), '']
    gaps = []
    for r in inv['pages']:
        if upstream_404_faithful(r) or upstream_api_404_faithful(r):
            continue
        if r['overall'] == 'missing':
            gaps.append('- ❌ `%s` %s：本地模板=%s，本地接口=%s' % (r['id'], r['label'], r['local_template']['state'], r['local_api']['state']))
        elif r['overall'] == 'partial' and (r['local_template']['state'] in ('missing','placeholder') or r['local_api']['state'] not in ('ok','none')):
            gaps.append('- 🟡 `%s` %s：本地模板=%s，本地接口=%s' % (r['id'], r['label'], r['local_template']['state'], r['local_api']['state']))
    lines += ['## 三、当前明确缺口（优先处理）', '', '> 真实站 404 且本地同字节 934 占位的模板/接口不计为本地缺口，视为上游 404 忠实复刻。', ''] + (gaps[:100] if gaps else ['- 无'])
    lines += ['', '## 四、功能树逐项对照', '']
    for end, title in (('member','会员端'),('agent','代理端')):
        rows = [r for r in inv['pages'] if r['end']==end]
        lines += ['### '+title, '']
        groups = {}
        for r in rows:
            groups.setdefault(r['game_id'] or 'shell', []).append(r)
        for gid in sorted(groups, key=lambda x: (x!='shell', x)):
            lines += ['#### %s' % (('游戏 '+gid) if gid!='shell' else 'Shell 管理功能'), '']
            lines += ['| 勾选 | 入口 | 模板 | 接口 | 真实模板 | 真实接口 | 本地模板 | 本地接口 | 视觉 | 浏览器 |', '|---|---|---|---|---|---|---|---|---|---|']
            for r in groups[gid]:
                rt = '✅' if r['real_template_evidence'] else '❌'
                ra = '✅' if r['real_api_evidence'] else '❌'
                lt = mark(r['local_template']['state'])
                la = mark(r['local_api']['state'])
                vi = mark(r['visual']['state'])
                br = mark(r['browser']['state'])
                box = 'x' if r['overall']=='closed' else ' '
                lines.append('| [%s] | `%s` %s | `%s` | `%s` | %s | %s | %s | %s | %s | %s |' % (
                    box, r['key'], r['label'], r['template'] or '-', r['api'] or '-', rt, ra, lt, la, vi, br))
            lines.append('')
    (OUT/'alignment-checklist.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'json': str(OUT/'alignment-inventory.json'), 'md': str(OUT/'alignment-checklist.md'), 'summary': inv['summary']}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
