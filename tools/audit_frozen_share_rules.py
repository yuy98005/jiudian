#!/usr/bin/env python3
"""冻结批次的牵头补充分账审计：用 fixture 独立输入复核量化、快照与报表映射。

这不是替代 DBA 审计的 PASS 结论；它把“实现是否按已记录规则执行”与
“规则本身仍缺真实证据”分开，输出可追溯矩阵。
"""
import argparse
import csv
import json
import sys
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

GAMES = {2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301}
Q6 = D('0.000001')
HUNDRED = D('100')
TEN4 = D('10000')
COMPANY_TOTAL_HOLD_ASSUMED = D('95')


def dec(value):
    return D(str(value))


def q6(value):
    return value.quantize(Q6, rounding=ROUND_HALF_UP)


def load_json(path):
    return json.loads(Path(path).read_text())


def fixture_indexes(fixture):
    accounts = {a['member_level']: a for a in fixture['accounts']}
    line_hold = {r['member_id']: dec(r['total_hold_rate']) for r in fixture['line_hold']}
    parent_hold = {(r['child_member_id'], r['game_id']): dec(r['parent_hold_rate']) for r in fixture['parent_hold']}
    water = {(r['member_id'], r['game_id']): dec(r['water_rate']) for r in fixture['water']}
    return accounts, line_hold, parent_hold, water


def expected_shares(fixture, game_id):
    """按 settlement-spec 1.5 + 真实测试线黄金样本的两代理特例重建快照。"""
    accounts, line_hold, parent_hold, water = fixture_indexes(fixture)
    top = accounts[2]
    sub = accounts[3]
    member = accounts[11]
    top_id, sub_id, member_id = top['member_id'], sub['member_id'], member['member_id']
    t_top = line_hold[top_id]
    t_sub = line_hold[sub_id]
    p_sub = parent_hold[(sub_id, game_id)]       # top 在 sub 线上吃的上级占成
    p_member = parent_hold[(member_id, game_id)] # sub 在会员线上吃的上级占成
    # company_hold_left=false：各层剩余累计归一级。与真实测试线 h=[50,40,5,5] 同一规则。
    h_sub = p_member
    leftover_sub = t_sub - p_member
    leftover_top = t_top - p_sub - t_sub
    h_top = p_sub + leftover_sub + leftover_top
    company_hold = COMPANY_TOTAL_HOLD_ASSUMED - t_top
    control_hold = HUNDRED - COMPANY_TOTAL_HOLD_ASSUMED
    top_water = water[(top_id, game_id)]
    rows = [
        {'level': 0, 'member_id': 0, 'hold_rate': control_hold, 'upper_hold_sum': D('0'), 'water_rate': top_water, 'odds': None},
        {'level': 1, 'member_id': 0, 'hold_rate': company_hold, 'upper_hold_sum': control_hold, 'water_rate': top_water, 'odds': None},
        {'level': 2, 'member_id': top_id, 'hold_rate': h_top, 'upper_hold_sum': control_hold + company_hold, 'water_rate': top_water, 'odds': None},
        {'level': 3, 'member_id': sub_id, 'hold_rate': h_sub, 'upper_hold_sum': control_hold + company_hold + h_top, 'water_rate': water[(sub_id, game_id)], 'odds': None},
    ]
    if sum(r['hold_rate'] for r in rows) != HUNDRED:
        raise ValueError('expected share sum != 100')
    return rows


def expected_results(shares, stake, member_result, member_water_rate, member_win):
    rows = []
    ordered = sorted(shares, key=lambda r: r['level'])
    for idx, row in enumerate(ordered):
        if idx == len(ordered) - 1:
            child_water = member_water_rate
            child_u = HUNDRED
            child_odds = row['odds']
        else:
            child = ordered[idx + 1]
            child_water = child['water_rate']
            child_u = child['upper_hold_sum']
            child_odds = child['odds']
        result = -row['hold_rate'] / HUNDRED * member_result
        water = stake * (row['water_rate'] * row['upper_hold_sum'] - child_water * child_u) / TEN4
        commission = stake * (row['water_rate'] - child_water) * row['upper_hold_sum'] / TEN4
        odds_diff = D('0')
        if member_win and row['odds'] is not None and child_odds is not None:
            odds_diff = stake * (row['odds'] - child_odds) * row['upper_hold_sum'] / HUNDRED
        profit = result + water
        rows.append({
            'level': row['level'], 'result_money': result, 'water_money': water,
            'commission_diff': commission, 'odds_diff': odds_diff, 'profit': profit,
            'total_profit': profit + odds_diff,
            'hold_turnover': stake * row['upper_hold_sum'] / HUNDRED,
            'profit_turnover': row['upper_hold_sum'] / HUNDRED * (member_result + stake * row['water_rate'] / HUNDRED),
        })
    return rows


def add_row(rows, category, item, expected, observed, status, note='', tolerance=None):
    rows.append({
        'category': category, 'item': item, 'expected': str(expected), 'observed': str(observed),
        'delta': '' if expected in ('', None) or observed in ('', None) else str(dec(observed) - dec(expected)),
        'tolerance': '' if tolerance is None else str(tolerance), 'status': status, 'note': note,
    })


def audit(batch_dir):
    batch = Path(batch_dir).resolve()
    capture = load_json(batch / 'capture-status.json')
    fixture = load_json(batch / 'fixture.json')
    rows = []
    mismatches = []
    aggregate = []
    report_fields = ['BetMoney', 'MemberResultMoney', 'MemberWaterMoney', 'MemberProfitMoney',
                     'ChildHoldMoneyTurnOver', 'ChildProfitMoneyTurnOver', 'ParentHoldMoney',
                     'ParentHoldMoneyRate', 'ParentDiffWaterMoney', 'ParentProfitMoney',
                     'ParentTotalProfitMoney', 'ParentHoldMoneyTurnOver', 'ParentProfitMoneyTurnOver']
    roles = {'admin_company_view': (1, 2), 'top_agent': (2, 3), 'sub_agent': (3, 11)}

    if sorted(o['GameId'] for o in capture['orders']) != sorted(GAMES):
        raise SystemExit('batch does not contain the nine expected games')
    for order in sorted(capture['orders'], key=lambda o: o['GameId']):
        game = order['GameId']
        stake = dec(order['stake'])
        member_result = dec(order['settled']['profit_money'])
        member_water = dec(order['settled']['water_money'])
        member_water_rate = dec(order['settled']['water_rate'])
        member_win = order['settled']['result_status'] == '赢'
        exp_shares = expected_shares(fixture, game)
        got_shares = sorted(order['bet_shares'], key=lambda r: r['level'])
        for exp, got in zip(exp_shares, got_shares):
            for key in ('level', 'member_id', 'hold_rate', 'upper_hold_sum', 'water_rate'):
                ev = exp[key]
                gv = got[key]
                ok = ev == gv if key in ('level', 'member_id') else dec(gv) == ev
                add_row(rows, 'share_snapshot', f'g{game}/l{exp["level"]}/{key}', ev, gv,
                        'PASS' if ok else 'FAIL', 'fixture+golden test-line hold allocation')
                if not ok:
                    mismatches.append(('share_snapshot', game, exp['level'], key, str(ev), str(gv)))

        exp_results = {r['level']: r for r in expected_results(exp_shares, stake, member_result, member_water_rate, member_win)}
        for got in sorted(order['bet_share_results'], key=lambda r: r['level']):
            exp = exp_results[got['level']]
            for key in ('result_money', 'water_money', 'commission_diff', 'odds_diff', 'profit', 'total_profit',
                        'hold_turnover', 'profit_turnover'):
                ev = q6(exp[key])
                gv = dec(got[key])
                ok = gv == ev
                add_row(rows, 'share_result_cell', f'g{game}/l{got["level"]}/{key}', ev, gv,
                        'PASS' if ok else 'FAIL', 'exact formula quantized half-up to NUMERIC(18,6)')
                if not ok:
                    mismatches.append(('share_result_cell', game, got['level'], key, str(ev), str(gv)))

        exact_sum_result = sum(r['result_money'] for r in exp_results.values())
        exact_sum_water = sum(r['water_money'] for r in exp_results.values())
        exact_result_delta = exact_sum_result + member_result
        exact_water_delta = exact_sum_water + member_water
        stored_sum_result = sum(dec(r['result_money']) for r in order['bet_share_results'])
        stored_sum_water = sum(dec(r['water_money']) for r in order['bet_share_results'])
        stored_result_delta = stored_sum_result + member_result
        stored_water_delta = stored_sum_water + member_water
        aggregate.append({'game_id': game,
                          'exact_result_identity_delta': str(exact_result_delta),
                          'exact_water_identity_delta': str(exact_water_delta),
                          'stored_result_quantization_delta': str(stored_result_delta),
                          'stored_water_quantization_delta': str(stored_water_delta)})
        add_row(rows, 'aggregate_identity', f'g{game}/result', -member_result, exact_sum_result,
                'PASS' if exact_result_delta == 0 else 'FAIL', 'unrounded exact cross-level closure')
        add_row(rows, 'aggregate_identity', f'g{game}/water', -member_water, exact_sum_water,
                'PASS' if exact_water_delta == 0 else 'FAIL', 'unrounded exact cross-level closure')

        share_by_level = {r['level']: r for r in order['bet_shares']}
        result_by_level = {r['level']: r for r in order['bet_share_results']}
        member_profit = dec(order['settled']['net_profit_money'])
        for role, (parent_level, child_level) in roles.items():
            report_row = order['reports'][role]['GetReportSummary']['matched_rows'][0]
            parent_share = share_by_level[parent_level]
            parent_result = result_by_level[parent_level]
            expected = {
                'BetMoney': stake,
                'MemberResultMoney': member_result,
                'MemberWaterMoney': member_water,
                'MemberProfitMoney': member_profit,
                'ParentHoldMoney': stake * dec(parent_share['hold_rate']) / HUNDRED,
                'ParentHoldMoneyRate': dec(parent_share['hold_rate']) / HUNDRED,
                'ParentDiffWaterMoney': dec(parent_result['commission_diff']),
                'ParentProfitMoney': dec(parent_result['profit']),
                'ParentTotalProfitMoney': dec(parent_result['total_profit']),
                'ParentHoldMoneyTurnOver': dec(parent_result['hold_turnover']),
                'ParentProfitMoneyTurnOver': -dec(parent_result['profit_turnover']),
            }
            if child_level == 11:
                expected['ChildHoldMoneyTurnOver'] = stake
                expected['ChildProfitMoneyTurnOver'] = member_profit
            else:
                child_result = result_by_level[child_level]
                expected['ChildHoldMoneyTurnOver'] = dec(child_result['hold_turnover'])
                expected['ChildProfitMoneyTurnOver'] = dec(child_result['profit_turnover'])
            for field in report_fields:
                ev = expected[field]
                gv = dec(report_row[field])
                ok = gv == ev
                add_row(rows, 'report_summary_field', f'g{game}/{role}/{field}', ev, gv,
                        'PASS' if ok else 'FAIL', 'w4-report-notes golden field mapping')
                if not ok:
                    mismatches.append(('report_summary_field', game, role, field, str(ev), str(gv)))

    counts = {}
    for row in rows:
        counts[row['status']] = counts.get(row['status'], 0) + 1
    result = {
        'status': 'CONSISTENT_WITH_DOCUMENTED_RULES__FORMAL_GAPS_REMAIN' if not mismatches else 'FAIL',
        'batch_id': capture.get('batch_id'),
        'counts': counts,
        'cells_checked': len(rows),
        'mismatch_count': len(mismatches),
        'mismatches': mismatches[:100],
        'aggregate_identity': aggregate,
        'precision_disposition': {
            'row_cells': 'all exactly reproducible when the exact spec formula is quantized half-away-from-zero to 6 decimals',
            'cross_level_aggregate': 'unrounded exact formulas close exactly; stored row-level quantization residuals are informational only and are not pass/fail evidence',
            'not_a_product_defect_by_itself': True,
        },
        'evidence_support': [
            'docs/design/settlement-spec.md sec.1.5: real test line h=50/40/company5/top5',
            'docs/design/settlement-spec.md sec.2.4: real rows include 0.000005-scale tails; local contract uses exact unrounded closure plus strict row quantization',
            'docs/design/w4-report-notes.md: report Parent*/Child* field mapping and sign rules derived from real golden rows',
            'daxin-server/internal/bet/testline_integration_test.go and report_agg_golden_test.go: existing executable golden checks',
        ],
        'remaining_formal_gaps': [
            'real-station rounding residual ownership/chain remains unknown; stored residuals are recorded only as quantization noise',
            'Q7: h-vs-U commission_diff under distinct intermediate water rates still lacks real-station discriminating evidence',
            'Q2: no nonzero odds-diff sample in the frozen batch',
            'tie result, multiple sibling child denominator, same-game multi-period aggregation are not covered',
            'capture projection omitted Parents and YourResult* in GetReportBetDetail; artifact gap, not proof of API absence',
            'company/top virtual split assumes company total hold 95 and copied line water; default is supported by the test-line sample but was not independently frozen as a fixture input',
            'company_hold_left=true alternative residual allocation is not covered by this batch',
        ],
    }
    return result, rows


def write_outputs(result, rows, outdir):
    out = Path(outdir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    with (out / 'matrix.csv').open('w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=['category', 'item', 'expected', 'observed', 'delta', 'tolerance', 'status', 'note'])
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        '# frozen share rules supplemental audit', '',
        'status: `%s`' % result['status'],
        'cells: `%d`, mismatches: `%d`, counts: `%s`' % (result['cells_checked'], result['mismatch_count'], result['counts']), '',
        '## precision', '', result['precision_disposition']['row_cells'] + '.',
        result['precision_disposition']['cross_level_aggregate'] + '.', '',
        '## remaining formal gaps', '',
    ]
    lines += ['- ' + x for x in result['remaining_formal_gaps']]
    (out / 'report.md').write_text('\n'.join(lines) + '\n')
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    result, rows = audit(args.batch)
    out = write_outputs(result, rows, args.out)
    print(json.dumps({'status': result['status'], 'counts': result['counts'], 'cells_checked': result['cells_checked'],
                      'mismatch_count': result['mismatch_count'], 'out': str(out)}, ensure_ascii=False, indent=2))
    return 0 if result['status'].startswith('CONSISTENT') else 1


if __name__ == '__main__':
    sys.exit(main())
