#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读取证：同一自然日多期注单在代理报表会员汇总/明细中的真实口径。

使用既有授权代理账号登录；只调用报表查询接口，不做任何业务写操作。
默认样本是 huiyuan111（MemberId 4327489）2026-12-09 的 2002 跨期方式投：
已有证据显示同一天存在 202612090685/0686/0687 三期注单。
"""
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec  # noqa: E402

OUT = Path('/opt/workspaces/other-project/capture-evidence') / (
    'agent-report-member-periods-' + time.strftime('%Y%m%d-%H%M%S')
)
MEMBER_ID = 4327489
DAY = '2026-12-09'
GAME_ID = '2002'
PERIODS = ('202612090685', '202612090686', '202612090687')

GET = r'''async ({path,params}) => {
 const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{
   headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
 const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){}
 return {status:r.status,text:t.slice(0,1000),json:j};
}'''


def base_params(**extra):
    params = {
        'startDate': DAY,
        'endDate': DAY,
        'periodNo': '0',
        'reportType': '0',
        'settleStatus': '1',
        'start': DAY,
        'end': DAY,
        'gameIds': GAME_ID,
        'IsTradingBackendFieldsVisible': 'false',
        'IsEnabledOddsRecudeFieldsVisible': 'false',
        'pageindex': '1',
        'pagesize': '100',
        'parentid': str(MEMBER_ID),
        'childtype': '6',
        'childlevel': '11',
    }
    params.update({k: str(v) for k, v in extra.items()})
    return params


def compact_rows(data, kind):
    rows = (((data or {}).get('json') or {}).get('Data') or {}).get('DataList') or []
    if kind == 'summary':
        return [
            {k: row.get(k) for k in ('ReportDay', 'PeriodNo', 'BetCount', 'BetMoney', 'ChildType')}
            for row in rows
        ]
    return [
        {k: row.get(k) for k in ('BetId', 'PeriodNo', 'BetTime', 'BetMoney', 'GameId')}
        for row in rows
    ]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    store = rec.EvidenceStore(OUT)
    result = {'member_id': MEMBER_ID, 'day': DAY, 'game_id': int(GAME_ID), 'requests': []}
    with sync_playwright() as p:
        browser = page = None
        try:
            browser, _ctx, page = rec.login_flow(p, store, 'agent', 'pc')
            if '/App/Index' not in page.url:
                raise RuntimeError('agent login did not reach App/Index: ' + page.url[:80])

            def get(name, path, params):
                data = page.evaluate(GET, {'path': path, 'params': params})
                store.save_json(name, {'params': params, 'resp': data})
                result['requests'].append({
                    'name': name,
                    'status': data.get('status'),
                    'api_status': ((data.get('json') or {}).get('Status')),
                    'rows': compact_rows(data, 'summary' if 'member-summary' in name else 'detail')[:12],
                })
                time.sleep(2.5)
                return data

            common = base_params()
            get('member-summary-all-periods', '/Report/GetReportMemberSummary', common)

            detail_all = dict(common, childtype='5')
            get('bet-detail-all-periods', '/Report/GetReportBetDetail', detail_all)

            for period in PERIODS[:2]:
                get('member-summary-period-' + period[-4:], '/Report/GetReportMemberSummary',
                    base_params(periodNo=period))
                get('bet-detail-period-' + period[-4:], '/Report/GetReportBetDetail',
                    dict(common, childtype='5', periodNo=period))

            # 同期号过滤也影响上级汇总；用根视角单测一次，不逐层遍历账户树。
            root = dict(common)
            for key in ('parentid', 'childtype', 'childlevel'):
                root.pop(key, None)
            get('root-summary-period-' + PERIODS[0][-4:], '/Report/GetReportSummary',
                dict(root, periodNo=PERIODS[0]))

            result['passed'] = True
        except Exception as exc:
            result['exception'] = repr(exc)
        finally:
            try:
                if page is not None and '/App/Index' in page.url:
                    rec.logout(page, store)
            except Exception:
                pass
            try:
                if browser is not None:
                    browser.close()
            except Exception:
                pass
    store.save_json('period-probe-result', result)
    print(json.dumps(result, ensure_ascii=False)[:5000])
    print('OUT', OUT)


if __name__ == '__main__':
    main()
