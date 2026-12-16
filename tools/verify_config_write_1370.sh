#!/usr/bin/env bash
# RIZ-1370 账户配置三表写入口隔离演练：私有 PostgreSQL（仅 Unix socket），不访问共享库或外部网络；
# 建议在 run_loopback 内执行。验证 account_water/account_bet_limit/account_parent_hold 写入口、
# 校验约束、越权拒绝与写入后下注读取路径即时生效。
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
pg="$(pg_config --bindir)"
go="${GO_BIN:-/usr/local/go/bin/go}"
work="$(mktemp -d /tmp/daxin-riz1370-XXXXXXXX)"
outdir="${1:-$root/capture-evidence/local-verification/coordinator/RIZ-1370}"
prefix="${2:-owner-local-delivery}"
case "$outdir" in /*) ;; *) outdir="$(cd "$(dirname "$outdir")" 2>/dev/null && pwd)/$(basename "$outdir")" ; esac
owner="$(id -un)"
as_owner=()
if [[ "$(id -u)" == 0 ]]; then
    owner=postgres
    chown postgres "$work"
    runuser_bin="$(command -v runuser || echo /sbin/runuser)"
    as_owner=("$runuser_bin" -u postgres --)
fi
go_pid=
cleanup() {
    if [[ -n "${go_pid:-}" ]]; then
        kill "$go_pid" >/dev/null 2>&1 || true
    fi
    "${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -m fast stop >/dev/null 2>&1 || true
    # This path is created by mktemp above and holds only this rehearsal's cluster.
    rm -r -- "$work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"${as_owner[@]}" "$pg/initdb" -D "$work/data" -A trust --no-locale -E UTF8 >/dev/null
"${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -l "$work/postgres.log" \
    -o "-c listen_addresses='' -c unix_socket_directories='$work' -p 55434" -w start >/dev/null
"${as_owner[@]}" "$pg/createdb" -h "$work" -p 55434 riz1370
# 共享库迁移假定 daxin 角色已存在；私有集群先补角色再应用迁移，属演练环境准备而非业务变更。
"${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55434 -d riz1370 \
    -c "CREATE ROLE daxin LOGIN" </dev/null
for migration in "$root"/daxin-server/migrations/*.sql; do
    # The dispatcher uses umask 077. Keep its checkout private from the database user.
    "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55434 \
        -d riz1370 < "$migration"
done

mkdir -p "$outdir"
cd "$root/daxin-server"
export DAXIN_RUN_DB_TESTS=1
export DAXIN_DATABASE_URL="host=$work port=55434 user=$owner dbname=riz1370 sslmode=disable"

set +e
GOPROXY=off "$go" test -v -count=1 ./internal/bet -run 'ConfigWrite' 2>&1 | tee "$work/config-write-test.log"
test_status=${PIPESTATUS[0]}
set -e
cp "$work/config-write-test.log" "$outdir/$prefix.config-write-test.log"


# ===== 第二阶段：真实 Go 二进制端到端写穿（sim 同步函数 -> 运行中 Go -> 私有 PG 行核验）=====
GOPROXY=off "$go" build -o "$work/daxin-srv" ./cmd/server
cd /

# 账户树/矩阵/玩法映射/游戏注册种子（与集成测试夹具同形，固定 member_id 便于写穿寻址）。
"${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55434 -d riz1370 <<'SQL'
INSERT INTO accounts (member_id, account, member_level, parent_id, balance, handicap_id) VALUES
  (900010, 'cw-e2e-lv1', 2, 0, 0, 1),
  (900011, 'cw-e2e-agent', 3, 900010, 0, 1),
  (900001, 'cw-e2e-member', 11, 900011, 1000, 3);
INSERT INTO account_hold_line (member_id, balance_group, total_hold_rate) VALUES (900010, 1, 90), (900011, 1, 50);
INSERT INTO bet_item_setting_map (game_id, bet_no, bet_market_id, bet_market_name, item_name, setting_market_id)
  VALUES (2001, 201302, 2002, '两面', '冠军-双', 21002);
INSERT INTO game_settings (game_id, name, family) VALUES (2001, 'cw游戏', 'racing'), (2002, 'cw游戏2', 'racing') ON CONFLICT (game_id) DO NOTHING;
INSERT INTO odds_matrix (game_id, setting_market_id, handicap_id, group_name, a_odds, gap, full_water, max_odds, backend_max_odds, one_bet_min, one_bet_max, one_item_max, updated_by)
  SELECT 2001, 21002, h, '两面', 1.9, 0, 3.865, 10, 0, 2, 50000, 300000, 'cw-e2e' FROM generate_series(1, 9) h;
INSERT INTO odds_matrix (game_id, setting_market_id, handicap_id, group_name, a_odds, gap, full_water, max_odds, backend_max_odds, one_bet_min, one_bet_max, one_item_max, updated_by)
  SELECT 2001, 21003, h, '龙虎', 1.9, 0, 3.865, 10, 0, 2, 50000, 300000, 'cw-e2e' FROM generate_series(1, 9) h;
SQL

export DAXIN_PORT=19199
export DAXIN_ADMIN_TOKEN='cw-rehearsal-token'
export DAXIN_DRAW_SOURCE=local
export DAXIN_JWT_SECRET='cw-rehearsal-jwt'
"$work/daxin-srv" >"$work/go-server.log" 2>&1 &
go_pid=$!
for _ in $(seq 1 50); do
    if curl -sf "http://127.0.0.1:19199/healthz" >/dev/null 2>&1; then break; fi
    sleep 0.2
done
curl -sf "http://127.0.0.1:19199/healthz" >/dev/null

python3 - "$root" <<'PYE2E'
import json
import os
import sys

root = sys.argv[1]
sys.path.insert(0, os.path.join(root, 'tests'))
sys.path.insert(0, os.path.join(root, 'shared'))
import daxin_test_isolation  # noqa: F401

os.environ['DAXIN_GO_BASE_URL'] = 'http://127.0.0.1:19199'
os.environ['DAXIN_ADMIN_TOKEN'] = 'cw-rehearsal-token'
import sim  # noqa: E402

def seed_synthetic_account_mapping():
    fixtures = [
        {'MemberId': 900010, 'ParentId': 0, 'ParentLevel': 0, 'MoneyType': 1,
         'Account': 'cw-e2e-lv1', 'CustomAccount': '', 'IsCustomAccount': False,
         'Nickname': 'cw-e2e-lv1', 'AccountMemo': '', 'MemberLevel': 2,
         'Amount': 0, 'Balance': 0, 'TotalHoldRate': 90, 'GoMemberId': 900010,
         'IsDisabled': False, 'IsPaused': False, 'IsLocked': False},
        {'MemberId': 900011, 'ParentId': 900010, 'ParentLevel': 2, 'MoneyType': 1,
         'Account': 'cw-e2e-agent', 'CustomAccount': '', 'IsCustomAccount': False,
         'Nickname': 'cw-e2e-agent', 'AccountMemo': '', 'MemberLevel': 3,
         'Amount': 0, 'Balance': 0, 'TotalHoldRate': 50, 'GoMemberId': 900011,
         'SafeCodeSkipped': True,
         'IsDisabled': False, 'IsPaused': False, 'IsLocked': False},
        {'MemberId': 900001, 'ParentId': 900011, 'ParentLevel': 3, 'MoneyType': 1,
         'Account': 'cw-e2e-member', 'CustomAccount': '', 'IsCustomAccount': False,
         'Nickname': 'cw-e2e', 'AccountMemo': '', 'MemberLevel': 11,
         'Amount': 1000, 'Balance': 1000, 'TotalHoldRate': 7, 'GoMemberId': 900001,
         'IsDisabled': False, 'IsPaused': False, 'IsLocked': False},
    ]
    rows = sim._agent_account_rows()
    by_id = {int(x.get('MemberId') or 0): x for x in rows}
    changed = False
    for fixture in fixtures:
        existing = by_id.get(fixture['MemberId'])
        if existing is None:
            rows.append(dict(fixture))
            changed = True
            continue
        for key, value in fixture.items():
            if existing.get(key) != value:
                existing[key] = value
                changed = True
    if changed:
        sim._agent_account_save(rows)
    mapped = sim._agent_account_find(900001) or {}
    assert mapped.get('Account') == 'cw-e2e-member' and int(mapped.get('GoMemberId') or 0) == 900001
    print('e2e synthetic account mapping: sim member 900001 bound to Go member 900001')

seed_synthetic_account_mapping()

def full_grid(rates):
    return [{'HandicapId': h, 'WaterRate': rates.get(h, 1.0)} for h in range(1, 10)]

def lw_payload(rates, mtid=21002):
    return {
        'MemberId': 900001, 'GameId': 2001,
        'LimitWaterSetting': [{
            'MarketTypeId': mtid, 'MarketTypeName': 'm%d' % mtid,
            'OneBetMin': 5, 'OneBetMax': 100, 'OneItemMax': 150,
            'WaterSetting': full_grid(rates),
        }],
    }

payload = lw_payload({1: 2.0, 3: 1.5})
attempted, ok, err = sim._go_limit_water_sync(900001, 2001, payload)
assert attempted and ok, 'limit-water sync failed: %s' % err
print('e2e limit-water sync: attempted=True ok=True')

holds = [{'GameId': 2001, 'HoldRate': 25, 'InterceptHoldRate': 0, 'IsInterceptHold': False}]
attempted, ok, err = sim._go_hold_sync(900001, holds)
assert attempted and ok, 'hold sync failed: %s' % err
print('e2e hold sync: attempted=True ok=True')

# 负面对照：写不存在的会员必须显式失败（错误串非空），不得静默成功。
attempted, ok, err = sim._go_limit_water_sync(999999, 2001, payload)
assert attempted and not ok and err, 'nonexistent member sync should explicitly fail, got ok=%s err=%s' % (ok, err)
print('e2e negative sync: explicit failure err=%s' % err[:80])

# owner-review-1 缺陷回归：经真实 sim api 连续两次整盘保存，两侧逐格一致；缺格提交显式拒绝且双侧不变。
def body(x):
    return {'Data': json.dumps(x, ensure_ascii=False)}

def agent_save(path, payload):
    return sim.handle(path, {'_local_memberid': ['900011']}, body(payload), end='agent')

limit_path = '/Member/UpdateMemberLimitWater'
hold_path = '/Member/UpdateMemberSetting'
r1 = agent_save(limit_path, lw_payload({1: 2.0, 3: 1.5}))
assert r1 == {'Status': 1, 'Data': None}, 'first save failed: %s' % r1
r2 = agent_save(limit_path, lw_payload({1: 2.0, 3: 1.25}))
assert r2 == {'Status': 1, 'Data': None}, 'second save failed: %s' % r2
sim_h1 = sim._finance_limit_water_rate_percent(sim._agent_account_find(900001), 2001, 21002, 1)
sim_h3 = sim._finance_limit_water_rate_percent(sim._agent_account_find(900001), 2001, 21002, 3)
print('e2e consecutive saves accepted; sim reads h1=%s h3=%s' % (sim_h1, sim_h3))
assert (sim_h1, sim_h3) == (2.0, 1.25), 'sim reads unexpected: %s %s' % (sim_h1, sim_h3)

# 缺格提交必须显式失败（写穿被 Go 拒绝），且 sim 本地不得保存。
partial = lw_payload({1: 2.0, 3: 1.9})
partial['LimitWaterSetting'][0]['WaterSetting'] = [
    {'HandicapId': 1, 'WaterRate': 2.0}, {'HandicapId': 3, 'WaterRate': 1.9}]
r3 = agent_save(limit_path, partial)
assert r3.get('Status') == 2 and '写穿' in (r3.get('Data') or ''), 'partial save should explicitly fail: %s' % r3
sim_h3_after = sim._finance_limit_water_rate_percent(sim._agent_account_find(900001), 2001, 21002, 3)
assert sim_h3_after == 1.25, 'sim state mutated by rejected partial save: %s' % sim_h3_after
print('e2e partial save explicitly rejected; sim state unchanged h3=%s' % sim_h3_after)

# 玩法级合并回归：第三次保存新玩法 21003，旧玩法 21002 在 sim 侧必须保留（整游戏替换会将其抹掉而与 Go 分歧）。
r4 = agent_save(limit_path, lw_payload({1: 1.8, 3: 1.8}, mtid=21003))
assert r4 == {'Status': 1, 'Data': None}, 'third save (new market) failed: %s' % r4
sim_m2_h3 = sim._finance_limit_water_rate_percent(sim._agent_account_find(900001), 2001, 21002, 3)
assert sim_m2_h3 == 1.25, 'market-level merge broken: 21002 h3=%s after saving 21003' % sim_m2_h3
print('e2e market-level merge: 21002 retained in sim after 21003 save, h3=%s' % sim_m2_h3)

# owner-review-2 缺陷回归：占成逐游戏合并——保存 [2001:25, 2002:30] 后只保存 [2002:40]，
# 未提交的 2001 在 sim 不得回退 TotalHoldRate=7，且须与 Go 最新生效版本一致。
def hold_rows(spec):
    return [{'GameId': gid, 'GameName': 'g%d' % gid, 'BalanceGroup': 1,
             'HoldRate': rate, 'InterceptHoldRate': 0, 'IsInterceptHold': False}
            for gid, rate in spec.items()]

h1 = agent_save(hold_path, {'MemberId': 900001, 'HoldSetting': hold_rows({2001: 25, 2002: 30})})
assert h1 == {'Status': 1, 'Data': None}, 'first hold save failed: %s' % h1
h2 = agent_save(hold_path, {'MemberId': 900001, 'HoldSetting': hold_rows({2002: 40})})
assert h2 == {'Status': 1, 'Data': None}, 'second hold save failed: %s' % h2
member_row = sim._agent_account_find(900001)
sim_hold_2001 = sim._finance_hold_rate_percent(member_row, 2001)
sim_hold_2002 = sim._finance_hold_rate_percent(member_row, 2002)
print('e2e hold consecutive saves accepted; sim reads 2001=%s 2002=%s' % (sim_hold_2001, sim_hold_2002))
assert (sim_hold_2001, sim_hold_2002) == (25.0, 40.0), \
    'hold divergence: sim reads %s/%s (unsubmitted game must not fall back to TotalHoldRate=7)' % (sim_hold_2001, sim_hold_2002)

# owner-review-3 缺陷回归：非数值占成经真实 sim api 必须显式拒绝——Status:2、sim 不落盘、
# Go 不写穿（有效 40 保留、不追加零值版本）。
bad = dict(hold_rows({2002: 40})[0])
bad['HoldRate'] = 'not-a-rate'
sim_state_before = json.dumps(sim._agent_account_find(900001).get('HoldSetting'), sort_keys=True)
h3 = agent_save(hold_path, {'MemberId': 900001, 'HoldSetting': [bad]})
assert h3.get('Status') == 2, 'non-numeric hold must be rejected, got: %s' % h3
assert u'数值' in h3.get('Data', ''), 'rejection must be explicit about numeric requirement: %s' % h3
sim_state_after = json.dumps(sim._agent_account_find(900001).get('HoldSetting'), sort_keys=True)
assert sim_state_before == sim_state_after, 'sim hold config must be unchanged after rejection'
member_row = sim._agent_account_find(900001)
assert sim._finance_hold_rate_percent(member_row, 2002) == 40.0, \
    'rejected save must not alter effective hold: %s' % sim._finance_hold_rate_percent(member_row, 2002)
print('e2e non-numeric hold rejected: Status=2 explicit, sim unchanged, effective 2002 stays 40.0')
PYE2E

# PG 行级核验：sim 载荷逐格落到三表。
water_rows="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT handicap_id || ':' || water_rate FROM account_water WHERE member_id = 900001 AND game_id = 2001 AND setting_market_id = 21002 ORDER BY handicap_id")"
[ "$water_rows" = "1:2.0000
2:1.0000
3:1.2500
4:1.0000
5:1.0000
6:1.0000
7:1.0000
8:1.0000
9:1.0000" ] || { echo "unexpected water rows: $water_rows"; exit 1; }
# 连续保存回归终态：Go 侧盘 1 保留 2.0、盘 3 为第二次的 1.25，与 sim 读取逐格一致。
go_h1="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT water_rate FROM account_water WHERE member_id = 900001 AND game_id = 2001 AND setting_market_id = 21002 AND handicap_id = 1")"
go_h3="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT water_rate FROM account_water WHERE member_id = 900001 AND game_id = 2001 AND setting_market_id = 21002 AND handicap_id = 3")"
[ "$go_h1" = "2.0000" ] && [ "$go_h3" = "1.2500" ] || { echo "divergence guard failed: go h1=$go_h1 h3=$go_h3"; exit 1; }
echo "e2e consecutive-save consistency: sim h1=2.0 h3=1.25 == go h1=2.0000 h3=1.2500"
m3_rows="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT count(*) FROM account_water WHERE member_id = 900001 AND game_id = 2001 AND setting_market_id = 21003")"
m2_rows="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT count(*) FROM account_water WHERE member_id = 900001 AND game_id = 2001 AND setting_market_id = 21002")"
[ "$m3_rows" = "9" ] && [ "$m2_rows" = "9" ] || { echo "market merge pg check failed: 21002=$m2_rows 21003=$m3_rows"; exit 1; }
echo "e2e market-level merge pg: 21002 and 21003 both present (9 rows each)"
hold_pairs="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT game_id || ':' || parent_hold_rate FROM (SELECT DISTINCT ON (game_id) game_id, parent_hold_rate FROM account_parent_hold WHERE child_member_id = 900001 AND effective_from <= now() ORDER BY game_id, effective_from DESC, id DESC) t ORDER BY game_id")"
[ "$hold_pairs" = "2001:25.0000
2002:40.0000" ] || { echo "hold divergence pg check failed: $hold_pairs"; exit 1; }
echo "e2e hold consecutive-save consistency: sim 2001=25 2002=40 == pg 2001:25.0000 2002:40.0000"
v2002="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT count(*) FROM account_parent_hold WHERE child_member_id = 900001 AND game_id = 2002")"
[ "$v2002" = "2" ] || { echo "non-numeric rejection pg check failed: game 2002 has $v2002 versions (expect 2: 30 then 40, no zero version)"; exit 1; }
echo "e2e non-numeric hold rejection pg: game 2002 still exactly 2 versions, no zero-value row appended"
limit_row="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT one_bet_min || '/' || one_bet_max || '/' || one_item_max FROM account_bet_limit WHERE member_id = 900001 AND game_id = 2001 AND setting_market_id = 21002")"
[ "$limit_row" = "5.000000/100.000000/150.000000" ] || { echo "unexpected limit row: $limit_row"; exit 1; }
hold_row="$("${as_owner[@]}" "$pg/psql" -X -q -t -A -h "$work" -p 55434 -d riz1370     -c "SELECT parent_hold_rate FROM account_parent_hold WHERE child_member_id = 900001 AND game_id = 2001 AND effective_from <= now() ORDER BY effective_from DESC, id DESC LIMIT 1")"
[ "$hold_row" = "25.0000" ] || { echo "unexpected hold row: $hold_row"; exit 1; }
echo "e2e pg verification: water/limit/hold rows match sim payload"

kill "$go_pid" >/dev/null 2>&1 || true
go_pid=

python3 - "$outdir" "$work/config-write-test.log" "$test_status" "$prefix" <<'PY'
import hashlib
import json
import re
import sys
from pathlib import Path

outdir, log_path, test_status, prefix = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
text = log_path.read_text()
passed = sorted(set(re.findall(r'^--- PASS: (Test\w+)', text, re.M)))
failed = sorted(set(re.findall(r'^--- FAIL: (Test\w+)', text, re.M)))
evidence_lines = [line.split('] ', 1)[-1].strip() for line in text.splitlines()
                  if 'write-then-bet' in line or 'invalid-value rejection' in line
                  or 'parent-cap chain' in line or 'authorization:' in line
                  or 'parent-hold versioning' in line]
normalized = re.sub(r'^\s*ok\s+', 'ok ', text, flags=re.M)
normalized = re.sub(r'\(\d+\.\d+s\)', '(Xs)', normalized)
normalized = re.sub(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?', '<ts>', normalized)
summary = {
    "ticket": "RIZ-1370",
    "scope": "account config write entries rehearsal: private PostgreSQL on unix socket, no shared data, no external network",
    "go_test_exit": test_status,
    "passed": passed,
    "failed": failed,
    "pass_count": len(passed),
    "fail_count": len(failed),
    "evidence_lines": evidence_lines,
    "log_sha256_normalized": hashlib.sha256(normalized.encode()).hexdigest(),
}
dest = outdir / ("%s.config-write-result.json" % prefix)
dest.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
print(json.dumps({k: summary[k] for k in ("go_test_exit", "pass_count", "fail_count")}, ensure_ascii=False))
if failed or test_status != 0:
    sys.exit(1)
PY
