#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 B9 代理端 setting.* 权限边界账（只读本地证据，不访问真实站）。"""
import json
import time
from pathlib import Path
import sys

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map'
sys.path.insert(0, str(ROOT / 'tools'))
import install_agent_setting_evidence as inst

GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
NEW_DIRS = [
    ROOT / 'capture-evidence/agent-setting-oddsreduce2-9games-b9',
    ROOT / 'capture-evidence/agent-setting-sell-9games-b9',
]
MODULES = {
    'setting.basic': {
        'endpoint': '/SettingBasic/GetBasicSetting', 'menu_visible': False,
        'menu_rule': 'Level == 1（Level == 0 的 basic 入口在真实模板中注释掉）',
        'boundary': 'permission_boundary_level1_or_hidden',
        'b9_action': '未重复扫描；既有可读证据为业务错误，无真实成功 schema',
    },
    'setting.betlimit': {
        'endpoint': '/SettingBetLimit/GetSetting', 'menu_visible': False,
        'menu_rule': 'Level == 0 或 Level == 1',
        'boundary': 'permission_boundary_level0_or_level1',
        'b9_action': '未扫描；当前 Level=2 菜单不渲染该入口',
    },
    'setting.odds': {
        'endpoint': '/SettingOddsWater/GetSettingOdds', 'menu_visible': False,
        'menu_rule': 'Level == 0 或 Level == 1',
        'boundary': 'permission_boundary_level0_or_level1',
        'b9_action': '未扫描；当前 Level=2 菜单不渲染该入口',
    },
    'setting.oddsdrop': {
        'endpoint': '/SettingOddsReduce/GetSettingOddsAutoReduce', 'menu_visible': False,
        'menu_rule': 'Level == 1',
        'boundary': 'permission_boundary_level1',
        'b9_action': '未扫描；当前 Level=2 菜单不渲染该入口',
    },
    'setting.oddsreduce': {
        'endpoint': '/SettingOddsReduce/GetSettingOddsReduce', 'menu_visible': False,
        'menu_rule': 'Level == 1',
        'boundary': 'permission_boundary_level1',
        'b9_action': '未扫描；当前 Level=2 菜单不渲染该入口',
    },
    'setting.other': {
        'endpoint': '/SettingExtra/GetExtraSetting', 'menu_visible': False,
        'menu_rule': 'Level == 1，或 Level == 0 且 IsAllowExtraMenu == 1',
        'boundary': 'permission_boundary_level1_or_level0_extra_menu',
        'b9_action': '未重复扫描；既有 type4 可读证据为业务错误，无真实成功 schema',
    },
    'setting.oddsreduce2': {
        'endpoint': '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce', 'menu_visible': True,
        'menu_rule': 'Level == 2 且 IsAllowAutoReduceOdds == 1 且 Privileges.SystemSettingView',
        'boundary': 'authorized_for_current_persona',
        'b9_action': 'B9 已按单模块/单会话低频扫描 9 游戏，全部返回真实成功 schema',
    },
    'setting.sell': {
        'endpoint': '/SettingSell/GetSettingSellData', 'menu_visible': False,
        'menu_rule': 'Level > 1 且 IsAllowSell == 1；当前账号 IsAllowSell=0，所以菜单不渲染',
        'boundary': 'menu_hidden_but_read_api_success',
        'b9_action': 'B9 为裁决“菜单隐藏但服务端可读”的矛盾，按单模块/单会话低频扫描 9 游戏；全部返回真实成功 schema。结论是补货入口隐藏不等于 GET 权限拒绝。',
    },
}


def main():
    rows = inst.scan_dirs(NEW_DIRS)
    by_module = {}
    for row in rows.values():
        by_module.setdefault(row['module'], {})[str(row['game_id'])] = {
            'classification': row['classification'],
            'http_status': row['http_status'],
            'sha256': row['sha256'],
            'bytes': row['body_bytes'],
            'capture_dir': row['capture_name'],
        }
    modules = {}
    for key, meta in MODULES.items():
        item = dict(meta)
        scans = by_module.get(key, {})
        item['game_results'] = {str(g): scans.get(str(g), {'classification': 'not_scanned_in_b9'}) for g in GAMES}
        if key in ('setting.oddsreduce2', 'setting.sell'):
            item['real_success_games'] = sorted(int(g) for g, r in scans.items() if r['classification'] == 'success_schema')
            item['real_success_count'] = len(item['real_success_games'])
        modules[key] = item
    out = {
        'generated_by': 'tools/build_agent_setting_permission_boundary_b9.py',
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'persona': {
            'account_role': '一级代理/中間商',
            'Level': 2,
            'IsAllowAutoReduceOdds': 1,
            'IsAllowSell': 0,
            'IsAllowExtraMenu': 1,
            'evidence': 'capture-evidence/agent-setting-oddsreduce2-9games-b9/pages/agent-game2001-setting_oddsreduce2-rendered.html（Global 初始值；其余游戏同次取证渲染页可复核）',
        },
        'capture_policy': {
            'readonly': True,
            'write_like_requests_observed': 0,
            'session_policy': '一次登录只扫一个敏感 setting 模块；游戏间 25 秒冷却；失败不重试；结束登出 shell',
            'evidence_dirs': [str(p.relative_to(ROOT)) for p in NEW_DIRS],
        },
        'permission_model_source': [
            'daxin-agent/webroot/game-assets/type1/Htmls/Setting/menu.html',
            'daxin-agent/webroot/game-assets/type2/Htmls/Setting/menu.html',
            'daxin-agent/webroot/game-assets/type3/Htmls/Setting/menu.html',
            'daxin-agent/webroot/game-assets/type4/Htmls/Setting/menu.html',
        ],
        'modules': modules,
        'notes': [
            'menu_visible=False 是真实前端权限边界；不等于已证明服务端 GET 会拒绝。type1/type2 的多个旧响应只是登录失效/锁定噪音，不能当权限结论。',
            'setting.sell 是特例：当前 persona 菜单隐藏，但 B9 真实页面流程 GET 在 9 游戏均成功；本地因此回写成功 schema，同时保持菜单隐藏。',
            'basic/betlimit/odds/oddsdrop/oddsreduce/other 没有当前 persona 的真实成功 schema；这些页面在历史 mock 中的成功数据一律不得当作真实证据。basic 已按真实业务错误回写；其余五项的 type1/type2 通用 mock 仍是历史占位，因菜单不渲染不属于当前 persona 正常路径，待取得服务端边界证据后再替换。',
        ],
    }
    (OUT / 'agent-setting-permission-boundary-b9.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = [
        '# B9 代理端 setting.* 权限边界账', '',
        '生成：`tools/build_agent_setting_permission_boundary_b9.py`', '',
        '当前 persona：一级代理/中間商 `Level=2`、`IsAllowAutoReduceOdds=1`、`IsAllowSell=0`。', '',
        '| 模块 | 菜单可见 | 边界/结论 | B9 取证结果 |', '|---|---:|---|---|',
    ]
    for key in sorted(modules, reverse=False):
        m = modules[key]
        if key in ('setting.oddsreduce2', 'setting.sell'):
            result = '真实成功 %d/9' % m.get('real_success_count', 0)
        else:
            result = m['b9_action']
        lines.append('| `%s` | %s | `%s` | %s |' % (key, '是' if m['menu_visible'] else '否', m['boundary'], result))
    lines += [
        '',
        '## 关键裁决', '',
        '- `oddsreduce2` 是当前 Level=2 persona 唯一菜单可见且已九游戏真实成功的设置页。',
        '- `sell` 菜单因 `IsAllowSell=0` 隐藏，但真实页面流程 GET 九游戏均成功；菜单隐藏不能冒充服务端权限拒绝。',
        '- 其余六项无当前 persona 真实成功 schema；旧的“账号已退出/锁定”响应只是风控噪音，不作为权限结论。basic 已回写真实业务错误；betlimit/odds/oddsdrop/oddsreduce/other 的 type1/type2 通用 mock 仍是历史占位，不能当作真实成功证据。',
        '',
        '机器可读明细见 `agent-setting-permission-boundary-b9.json`。', '',
    ]
    (OUT / 'agent-setting-permission-boundary-b9.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'json': str(OUT / 'agent-setting-permission-boundary-b9.json'), 'md': str(OUT / 'agent-setting-permission-boundary-b9.md')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
