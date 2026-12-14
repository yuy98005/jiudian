#!/usr/bin/env python3
"""把 verify_four_end_consistency 的已结算注单冻结成可复用 batch manifest。"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_four_end_consistency as base  # noqa: E402


def sql_rows(statement):
    out = base.sql('daxin_dev', statement)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def id_list(ids, quoted=False):
    if quoted:
        return ','.join("'%d'" % int(x) for x in sorted(ids))
    return ','.join(str(int(x)) for x in sorted(ids))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--result', type=Path, required=True)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    result_path = args.result.resolve()
    source = json.loads(result_path.read_text())
    report = (source.get('checks') or {}).get('report') or {}
    bet_ids = sorted(int(row['bet_id']) for row in report.values() if row.get('bet_id'))
    if not bet_ids:
        raise SystemExit('结果里没有可冻结的 bet_id')
    ids = id_list(bet_ids)
    bets = sql_rows('SELECT row_to_json(b) FROM bets b WHERE id IN (%s) ORDER BY id' % ids)
    if len(bets) != len(bet_ids):
        raise SystemExit('冻结失败：bets 行数 %d != %d' % (len(bets), len(bet_ids)))
    unsettled = [int(row['id']) for row in bets if int(row.get('settle_status') or 0) != 1]
    if unsettled:
        raise SystemExit('冻结失败：存在未结算注单 %r' % unsettled)
    shares = sql_rows('SELECT row_to_json(s) FROM bet_shares s WHERE bet_id IN (%s) ORDER BY bet_id, level' % ids)
    share_results = sql_rows('SELECT row_to_json(s) FROM bet_share_results s WHERE bet_id IN (%s) ORDER BY bet_id, level' % ids)
    logs = sql_rows('SELECT row_to_json(l) FROM balance_logs l WHERE ref_id IN (%s) ORDER BY id' % id_list(bet_ids, quoted=True))
    values = ','.join("(%d,'%s')" % (int(row['game_id']), str(row['period_no'])) for row in bets)
    draws = sql_rows('SELECT row_to_json(d) FROM draws d JOIN (VALUES %s) p(g,pno) ON d.game_id=p.g AND d.period_no=p.pno ORDER BY d.game_id' % values)
    member_ids = sorted({int(row['member_id']) for row in bets})
    mids = id_list(member_ids)
    accounts = sql_rows(
        'WITH RECURSIVE anc AS ('
        'SELECT member_id, parent_id, 1 AS depth FROM accounts WHERE member_id IN (%s) '
        'UNION ALL SELECT a.member_id, a.parent_id, anc.depth + 1 FROM accounts a '
        'JOIN anc ON a.member_id = anc.parent_id WHERE anc.depth < 12) '
        'SELECT row_to_json(a) FROM accounts a JOIN (SELECT DISTINCT member_id FROM anc) x USING (member_id) '
        'ORDER BY member_id' % mids)
    out_path = args.out or (result_path.parent / 'batch-manifest.json')
    manifest = {
        'schema': 'daxin-four-end-batch-v1',
        'frozen_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'),
        'source_result': result_path.name,
        'environment': {'database': 'daxin_dev', 'go_base': base.GO_BASE, 'sim': base.SIM},
        'member': {'member_id': base.MEMBER_ID, 'account': base.MEMBER_ACCOUNT},
        'agent': {'member_id': base.AGENT_ID, 'account': base.AGENT_ACCOUNT},
        'bet_ids': bet_ids,
        'bets': bets,
        'draws': draws,
        'bet_shares': shares,
        'bet_share_results': share_results,
        'balance_logs': logs,
        'accounts': accounts,
        'notes': ['冻结自 dev 合成九款普通单批次；用于快速复核报表/浏览器读回，不代表重新下注或重新开奖。'],
    }
    out_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'out': str(out_path), 'bets': len(bets), 'shares': len(shares),
                      'share_results': len(share_results), 'logs': len(logs), 'draws': len(draws)},
                     ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
