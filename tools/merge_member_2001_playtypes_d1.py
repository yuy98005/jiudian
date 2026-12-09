#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 D1 会员 2001 五投注玩法浏览器验收结果合并进中央 verification-status。"""
import json
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
STATUS = ROOT / 'docs/daxin-map/verification-status.json'
RESULT = ROOT / 'capture-evidence/local-verification/member-2001-playtypes/result.json'
DATE = '2026-12-09'


def main():
    result = json.loads(RESULT.read_text(encoding='utf-8'))
    if not result.get('passed'):
        raise SystemExit('D1 result.json 未通过，拒绝合并 central verification-status')
    status = json.loads(STATUS.read_text(encoding='utf-8')) if STATUS.exists() else {}
    evidence = str(RESULT.relative_to(ROOT))
    merged = 0
    aux = []
    if (result.get('bettype') or {}).get('passed'):
        aux.append('快捷/一般')
    if (result.get('history_filter') or {}).get('passed'):
        aux.append('历史号码/大小/单双/亚冠龙虎筛选')
    if (result.get('quickselects') or {}).get('passed'):
        aux.append('快选 1-14 与长龙追同/追反')
    aux_text = '；'.join(aux) if aux else '附属控件未全量通过'
    for row in result.get('tabs') or []:
        if not row.get('passed'):
            continue
        key = 'member-2001-%s' % row['tab']
        item = dict(status.get(key, {}))
        old_evidence = item.get('context_evidence')
        if old_evidence and old_evidence != evidence:
            prior = list(item.get('prior_context_evidence') or [])
            if old_evidence not in prior:
                prior.append(old_evidence)
            item['prior_context_evidence'] = prior
        item['state'] = 'passed'
        item['date'] = DATE
        item['context_result'] = 'browser_business_validation'
        item['business_state'] = 'playtype_rows_markettypes_odds_validated'
        item['context_evidence'] = evidence
        item['note'] = 'D1 真实点击验收：%s 精确 %s 行，Link/MarketTypeIds 顺序、API/DOM BetNo 集合、蓝图赔率、MarketType 归属、分组顺序、跨玩法残留与 pageerror 均通过；%s。' % (
            row.get('name') or row.get('tab'), row.get('actual_row_count'), aux_text)
        item['d1_playtype_checks'] = {
            'rows': row.get('actual_row_count'),
            'api_call_count': row.get('api_call_count'),
            'group_lengths': row.get('group_lengths'),
            'evidence': evidence,
        }
        status[key] = item
        merged += 1
    STATUS.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'merged': merged, 'evidence': evidence}, ensure_ascii=False))


if __name__ == '__main__':
    main()
