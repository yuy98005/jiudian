#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A4：从真实只读证据提取 9 游戏期号/周期/封盘参数，并校验 sim.GAME_CONFIGS。

输出：
- capture-evidence/a4-period-parameters/period-parameter-evidence.json
- capture-evidence/a4-period-parameters/period-parameter-comparison.json
- docs/daxin-map/period-parameter-matrix.md
"""
import collections, datetime, json, os, re, sys, time
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
EVIDENCE = ROOT / 'capture-evidence' / 'a4-period-parameters'
DOC_OUT = ROOT / 'docs' / 'daxin-map' / 'period-parameter-matrix.md'
GAME_IDS = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]

sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402


def parse_dt(s):
    return datetime.datetime.strptime(s, '%Y-%m-%d %H:%M:%S')


def epoch_dt(s):
    return time.mktime(time.strptime(s, '%Y-%m-%d %H:%M:%S'))


def prefix_epoch(period_no):
    return time.mktime(time.strptime(str(period_no)[:8], '%Y%m%d'))


def load_json_body(fp):
    try:
        with open(fp, encoding='utf-8', errors='replace') as f:
            return json.load(f)
    except Exception:
        return None


def scan_evidence():
    index = EVIDENCE / 'index.jsonl'
    if not index.exists():
        raise SystemExit('缺少真实证据 index.jsonl：%s' % index)
    out = {str(g): {'draw': None, 'bet': None, 'latest': None} for g in GAME_IDS}
    for line in open(index, encoding='utf-8', errors='replace'):
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get('kind') != 'response' or rec.get('status') != 200 or not rec.get('sha256'):
            continue
        url = rec.get('url') or ''
        host = re.sub(r'^https?://', '', url).split('/')[0]
        gid = host[:4]
        if gid not in out:
            continue
        body = load_json_body(EVIDENCE / 'bodies' / rec['sha256'])
        if not isinstance(body, dict):
            continue
        data = body.get('Data')
        item = {'rec': rec, 'body': body, 'sha256': rec['sha256']}
        if 'GetDrawResults' in url and isinstance(data, dict) and isinstance(data.get('Details'), list):
            old = out[gid]['draw']
            if not old or len(data['Details']) > len((old['body'].get('Data') or {}).get('Details') or []):
                out[gid]['draw'] = item
        elif 'GetBetData' in url and isinstance(data, dict) and isinstance(data.get('RecentDraws'), list) and data['RecentDraws']:
            old = out[gid]['bet']
            if not old or int(rec.get('bytes') or 0) > int(old['rec'].get('bytes') or 0):
                out[gid]['bet'] = item
        elif 'GetLatestDrawResult' in url and isinstance(data, dict) and data.get('PeriodNo'):
            out[gid]['latest'] = item
    return out


def mode(values):
    return collections.Counter(values).most_common(1)[0][0]


def extract_one(gid, item):
    errors = []
    if not item.get('draw'):
        errors.append('缺 GetDrawResults 成功证据')
    if not item.get('bet'):
        errors.append('缺 GetBetData 成功证据')
    if not item.get('latest'):
        errors.append('缺 GetLatestDrawResult 成功证据')
    if errors:
        return {'game_id': int(gid), 'errors': errors}

    draw_rows = list(reversed(item['draw']['body']['Data']['Details']))
    draw_times = [parse_dt(x['DrawTime']) for x in draw_rows]
    deltas = [int((b - a).total_seconds()) for a, b in zip(draw_times, draw_times[1:])]
    period_seconds = mode(deltas)
    period_numbers = [str(x['PeriodNo']) for x in draw_rows]
    digits = len(period_numbers[0]) - 8
    phases = []
    for x in draw_rows:
        p = str(x['PeriodNo'])
        phases.append(int(epoch_dt(x['DrawTime']) - prefix_epoch(p) - int(p[8:]) * period_seconds))
    open_phase = mode(phases)

    recent = item['bet']['body']['Data']['RecentDraws']
    close_before = mode([int((parse_dt(x['DrawTime']) - parse_dt(x['CloseTime'])).total_seconds()) for x in recent])
    open_close = mode([int((parse_dt(x['CloseTime']) - parse_dt(x['OpenTime'])).total_seconds()) for x in recent])

    transition = None
    for i, (a, b) in enumerate(zip(draw_rows, draw_rows[1:])):
        if str(a['PeriodNo'])[:8] != str(b['PeriodNo'])[:8]:
            transition = {
                'before': {'PeriodNo': a['PeriodNo'], 'DrawTime': a['DrawTime']},
                'after': {'PeriodNo': b['PeriodNo'], 'DrawTime': b['DrawTime']},
            }
            break

    bet_data = item['bet']['body']['Data']
    rec_ts = item['bet']['rec'].get('ts')
    result = {
        'game_id': int(gid),
        'period_digits': digits,
        'period_format': 'yyyymmdd+%d位期序' % digits,
        'period_seconds': period_seconds,
        'open_phase': open_phase,
        'close_before_draw': close_before,
        'open_to_close_seconds': open_close,
        'periods_per_day': int(86400 // period_seconds) if 86400 % period_seconds == 0 else None,
        'business_day_rows': len(draw_rows),
        'business_first': {'PeriodNo': draw_rows[0]['PeriodNo'], 'DrawTime': draw_rows[0]['DrawTime']},
        'business_last': {'PeriodNo': draw_rows[-1]['PeriodNo'], 'DrawTime': draw_rows[-1]['DrawTime']},
        'midnight_transition': transition,
        'latest_period_no': (item['latest']['body']['Data'] or {}).get('PeriodNo'),
        'current_sample': {
            'captured_at': datetime.datetime.fromtimestamp(rec_ts).strftime('%Y-%m-%d %H:%M:%S') if rec_ts else '',
            'PeriodNo': bet_data.get('PeriodNo'),
            'PrevPeriodNo': bet_data.get('PrevPeriodNo'),
            'ActualCloseTime': bet_data.get('ActualCloseTime'),
            'CloseTime': bet_data.get('CloseTime'),
            'IsPaused': bet_data.get('IsPaused'),
        },
        'evidence': {
            'draw_sha256': item['draw']['sha256'],
            'bet_sha256': item['bet']['sha256'],
            'latest_sha256': item['latest']['sha256'],
            'draw_rows': len(draw_rows),
            'bet_recent_rows': len(recent),
        },
        'errors': errors,
    }
    return result


def compare_with_sim(real):
    cfg = sim.game_config(real['game_id'])
    mapping = [
        ('PeriodSeconds', 'period_seconds'),
        ('OpenPhase', 'open_phase'),
        ('CloseBeforeDraw', 'close_before_draw'),
        ('PeriodDigits', 'period_digits'),
        ('PeriodsPerDay', 'periods_per_day'),
        ('BusinessDayPeriods', 'business_day_rows'),
    ]
    comp = {}
    ok = True
    for sk, rk in mapping:
        sv = cfg.get(sk)
        rv = real.get(rk)
        same = int(sv) == int(rv) if sv is not None and rv is not None else False
        comp[sk] = {'sim': sv, 'real': rv, 'match': same}
        ok = ok and same
    return cfg, comp, ok


def md_table(rows, comparisons):
    lines = []
    lines.append('# A4 · 9 游戏期号/周期/封盘参数对照表')
    lines.append('')
    lines.append('证据来源：`capture-evidence/a4-period-parameters/`（2026-12-08 23:21-23:23 会员端单会话低频只读抓取；未执行写操作，抓完已登出）。')
    lines.append('')
    lines.append('口径说明：`OpenPhase` 是“期号前缀日 00:00 起，第 1 期开盘偏移秒”。极速游戏为负数，表示第 1 期在上一自然日最后几十秒开盘、跨午夜开奖；这是真实站期号编号口径，不是本地推断。`期号序列上限`是期序编号每天的理论上限；`营业日实际开奖期数`来自真实 `GetDrawResults?date=2026-12-07` 完整营业日响应（09:00 前后至次日 04:00 前后，跨两个期号日期前缀）。')
    lines.append('')
    lines.append('| 游戏 | 期号格式 | 周期秒 | OpenPhase | 封盘提前秒 | 开盘可投秒 | 期号序列上限 | 营业日实际开奖期数 | 首个真实开奖 | 最后真实开奖 | sim |')
    lines.append('|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|')
    for r in rows:
        gid = r['game_id']
        cfg, comp, ok = comparisons[str(gid)]
        lines.append('| %s %s | %s | %s | %s | %s | %s | %s | %s | %s `%s` | %s `%s` | %s |' % (
            gid, cfg.get('GameName'), r['period_format'], r['period_seconds'], r['open_phase'],
            r['close_before_draw'], r['open_to_close_seconds'], r['periods_per_day'], r['business_day_rows'],
            r['business_first']['PeriodNo'], r['business_first']['DrawTime'][11:],
            r['business_last']['PeriodNo'], r['business_last']['DrawTime'][11:],
            '一致' if ok else '不一致'))
    lines.append('')
    lines.append('## 跨午夜期号滚动证据')
    lines.append('')
    lines.append('| 游戏 | 旧日期最后一期 | 新日期第一期 | 结论 |')
    lines.append('|---|---|---|---|')
    for r in rows:
        tr = r.get('midnight_transition') or {}
        before = tr.get('before') or {}
        after = tr.get('after') or {}
        lines.append('| %s | `%s` %s | `%s` %s | 期序到上限后跨午夜重置为 1，期号前缀切换 |' % (
            r['game_id'], before.get('PeriodNo', ''), before.get('DrawTime', ''), after.get('PeriodNo', ''), after.get('DrawTime', '')))
    lines.append('')
    lines.append('## 实时封盘窗口样本')
    lines.append('')
    lines.append('| 游戏 | 抓取时间 | 当前期 | ActualCloseTime(距封盘) | CloseTime(距开奖) | 本地重算 |')
    lines.append('|---|---|---:|---:|---:|---|')
    for r in rows:
        c = r['current_sample']
        try:
            ts = time.mktime(time.strptime(c['captured_at'], '%Y-%m-%d %H:%M:%S'))
            pi = sim.period_info(ts, r['game_id'])
            local = '期号%s/距封盘%ss/距开奖%ss' % (pi['period_no'], pi['close_cd'], pi['draw_cd'])
        except Exception as e:
            local = '重算失败:%s' % e
        lines.append('| %s | %s | `%s` | %s | %s | %s |' % (
            r['game_id'], c['captured_at'], c['PeriodNo'], c['ActualCloseTime'], c['CloseTime'], local))
    lines.append('')
    lines.append('## 结论')
    lines.append('')
    bad = []
    for r in rows:
        cfg, comp, ok = comparisons[str(r['game_id'])]
        if not ok:
            fields = [k for k, v in comp.items() if not v['match']]
            bad.append('%s(%s)' % (r['game_id'], ','.join(fields)))
    if bad:
        lines.append('当前 sim 与真实证据不一致：' + '、'.join(bad))
    else:
        lines.append('9/9 游戏的期号位数、周期秒数、OpenPhase、封盘提前量、期号序列上限均与真实只读证据一致。')
    lines.append('')
    lines.append('备注：营业日实际开奖期数（380/912/229）是 09:00 至次日 04:00 营业窗口的事实记录；开奖/封盘状态机与 04:00-09:00 营业限制属于后续 F3 工单范围。')
    lines.append('')
    return '\n'.join(lines)


def main():
    evidence = scan_evidence()
    rows = [extract_one(str(g), evidence[str(g)]) for g in GAME_IDS]
    comparisons = {}
    all_ok = True
    for r in rows:
        if r.get('errors'):
            all_ok = False
            comparisons[str(r['game_id'])] = ({}, {}, False)
            continue
        cfg, comp, ok = compare_with_sim(r)
        comparisons[str(r['game_id'])] = (cfg, comp, ok)
        all_ok = all_ok and ok

    payload = {'generated_at': datetime.datetime.now().isoformat(timespec='seconds'), 'games': rows}
    (EVIDENCE / 'period-parameter-evidence.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    comp_payload = {
        'generated_at': payload['generated_at'],
        'all_match': all_ok,
        'games': {gid: {'match': ok, 'fields': comp} for gid, (cfg, comp, ok) in comparisons.items()},
    }
    (EVIDENCE / 'period-parameter-comparison.json').write_text(json.dumps(comp_payload, ensure_ascii=False, indent=2), encoding='utf-8')
    DOC_OUT.write_text(md_table(rows, comparisons), encoding='utf-8')
    print(json.dumps({'all_match': all_ok, 'matrix': str(DOC_OUT), 'evidence': str(EVIDENCE / 'period-parameter-evidence.json')}, ensure_ascii=False))
    return 0 if all_ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
