#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 B9 setting 九游戏浏览器验收结果合并进中央 verification-status。"""
import json
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
STATUS = ROOT / 'docs/daxin-map/verification-status.json'
SUMMARY = ROOT / 'capture-evidence/local-verification/agent-settings-b9/summary.json'
DATE = '2026-12-08'

def main():
    result = json.loads(SUMMARY.read_text(encoding='utf-8'))
    status = json.loads(STATUS.read_text(encoding='utf-8')) if STATUS.exists() else {}
    merged = 0
    for gid, game in sorted(result.get('games', {}).items(), key=lambda x: int(x[0])):
        for module in ('oddsreduce2', 'sell'):
            row = game.get(module) or {}
            if not row.get('passed'):
                continue
            key = 'agent-%s-setting.%s' % (gid, module)
            item = dict(status.get(key, {}))
            item['state'] = 'passed'
            item['date'] = DATE
            item['context_result'] = 'browser_business_validation'
            item['context_evidence'] = 'capture-evidence/local-verification/agent-settings-b9/summary.json'
            item['note'] = 'B9 本地浏览器验收：真实切换 9 游戏，API 精确命中 game 级真实成功 mock，模板渲染成功；Level=2 菜单仅显示自动跳水设置，补货菜单保持隐藏。'
            status[key] = item
            merged += 1
    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'merged': merged}, ensure_ascii=False))

if __name__ == '__main__':
    main()
