#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把逐路由 runtime audit 合并进 verification-status.json。

口径：
- 人工/真实用户路径已经 passed 的记录不降级；
- audit passed 只写 runtime_passed，表示“无硬运行时错误”，不代表视觉/业务验收；
- upstream/context/api-only/dialog/fragment 保留准确分类；
- 每条记录附 runtime_classification，供后续缺口分级使用。
"""
import json
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map'
DATE = '2026-12-08'
STATE_MAP = {
    'passed': 'runtime_passed',
    'upstream404_expected': 'upstream404_expected',
    'upstream_business_error_expected': 'upstream_business_error_expected',
    'context_required': 'context_required',
    'api_only': 'api_only',
    'dialog_only': 'dialog_only',
    'fragment_only': 'fragment_only',
    'failed': 'failed',
    'inconclusive_blank_frame': 'inconclusive_blank_frame',
}
NOTE_MAP = {
    'passed': '逐路由 smoke audit：无模板错误、无 pageerror、无本地坏响应；不代表视觉/业务数据已验收',
    'upstream404_expected': '上游真实站该模板或接口为 404，本地按 934 字节 body 忠实复刻',
    'upstream_business_error_expected': '上游真实接口返回 Status:2 业务/权限/参数错误，前端不渲染目标页属忠实行为',
    'context_required': '必须带业务上下文或从列表/行内入口进入，裸开不作为失败证据',
    'api_only': '真实 G.map html=null，属于数据/编辑接口路由，不是页面',
    'dialog_only': '真实前端为行内按钮打开的 dialog，不是独立 hash 页面',
    'fragment_only': '模板片段/容器页，不是可独立验收的业务页面',
    'failed': '逐路由 smoke audit 存在硬错误',
    'inconclusive_blank_frame': 'frame 读取为空，不能算通过',
}

def main():
    fp = OUT / 'verification-status.json'
    status = json.loads(fp.read_text(encoding='utf-8')) if fp.exists() else {}
    merged = 0
    preserved = 0
    for audit in sorted(OUT.glob('page-runtime-audit-game*.json')):
        data = json.loads(audit.read_text(encoding='utf-8'))
        for end, rows in data.items():
            for row in rows:
                key = '%s-%s-%s' % (end, audit.stem.split('game')[-1], row['key'])
                cls = row.get('classification') or 'failed'
                old = status.get(key, {})
                item = dict(old)
                item['runtime_classification'] = cls
                item['runtime_date'] = DATE
                item['runtime_note'] = row.get('note') or NOTE_MAP.get(cls, '')
                if old.get('state') == 'passed' or old.get('context_evidence') or old.get('state') == 'skipped_with_reason':
                    # 人工/真实路径验收优先，不用 smoke 分类覆盖。
                    preserved += 1
                else:
                    item['state'] = STATE_MAP.get(cls, cls)
                    item['date'] = DATE
                    item['note'] = row.get('note') or NOTE_MAP.get(cls, '')
                if row.get('textlen') is not None:
                    item['runtime_textlen'] = row.get('textlen')
                status[key] = item
                merged += 1
    fp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    summary = {}
    for item in status.values():
        summary[item.get('state', 'unknown')] = summary.get(item.get('state', 'unknown'), 0) + 1
    print(json.dumps({'merged_rows': merged, 'preserved_manual_passed': preserved, 'states': summary}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
