#!/usr/bin/env bash
# RIZ-1368 追溯回补隔离演练：私有 PostgreSQL（仅 Unix socket）+ httptest 官方夹具。
# 不访问共享库、真实第三方开奖站或任何外部网络；建议在 run_loopback 内执行。
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
pg="$(pg_config --bindir)"
go="${GO_BIN:-/usr/local/go/bin/go}"
work="$(mktemp -d /tmp/daxin-riz1368-XXXXXXXX)"
outdir="${1:-$root/capture-evidence/local-verification/coordinator/RIZ-1368}"
# 证据文件前缀按轮次区分，避免后续轮覆盖首轮基线证据。
prefix="${2:-owner-local-delivery}"
owner="$(id -un)"
as_owner=()
if [[ "$(id -u)" == 0 ]]; then
    owner=postgres
    chown postgres "$work"
    runuser_bin="$(command -v runuser || echo /sbin/runuser)"
    as_owner=("$runuser_bin" -u postgres --)
fi
cleanup() {
    "${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -m fast stop >/dev/null 2>&1 || true
    # This path is created by mktemp above and holds only this rehearsal's cluster.
    rm -r -- "$work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"${as_owner[@]}" "$pg/initdb" -D "$work/data" -A trust --no-locale -E UTF8 >/dev/null
"${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -l "$work/postgres.log" \
    -o "-c listen_addresses='' -c unix_socket_directories='$work' -p 55433" -w start >/dev/null
"${as_owner[@]}" "$pg/createdb" -h "$work" -p 55433 riz1368
# 共享库迁移假定 daxin 角色已存在；私有集群先补角色再应用迁移，属演练环境准备而非业务变更。
"${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55433 -d riz1368     -c "CREATE ROLE daxin LOGIN" </dev/null
for migration in "$root"/daxin-server/migrations/*.sql; do
    # The dispatcher uses umask 077. Keep its checkout private from the database user.
    "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55433 \
        -d riz1368 < "$migration"
done

# 迁移台账必须记录 0016，且回补任务表归属 daxin（AGENTS.md 踩坑条目）。
"${as_owner[@]}" "$pg/psql" -X -q -t -A -v ON_ERROR_STOP=1 -h "$work" -p 55433 -d riz1368 \
    -c "SELECT version FROM schema_migrations WHERE version='0016_draw_backfill.sql'" \
    | grep -q '^0016_draw_backfill.sql$'
"${as_owner[@]}" "$pg/psql" -X -q -t -A -v ON_ERROR_STOP=1 -h "$work" -p 55433 -d riz1368 \
    -c "SELECT tableowner FROM pg_tables WHERE tablename='draw_backfill_tasks'" \
    | grep -q '^daxin$'

mkdir -p "$outdir"
cd "$root/daxin-server"
export DAXIN_RUN_DB_TESTS=1
export DAXIN_DATABASE_URL="host=$work port=55433 user=$owner dbname=riz1368 sslmode=disable"

set +e
GOPROXY=off "$go" test -v -count=1 ./internal/draw -run 'Backfill|GormResultStore' 2>&1 | tee "$work/backfill-test.log"
test_status=${PIPESTATUS[0]}
set -e
cp "$work/backfill-test.log" "$outdir/$prefix.backfill-test.log"

python3 - "$outdir" "$work/backfill-test.log" "$test_status" "$prefix" <<'PY'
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
                  if 'outage window' in line or 'official-missing' in line
                  or 'placeholder row filled' in line or 'restart preserved' in line]
summary = {
    "ticket": "RIZ-1368",
    "scope": "draw backfill rehearsal: private PostgreSQL on unix socket, httptest official fixture, no shared data",
    "go_test_exit": test_status,
    "passed": passed,
    "failed": failed,
    "pass_count": len(passed),
    "fail_count": len(failed),
    "evidence_lines": evidence_lines,
    "log_sha256": hashlib.sha256(text.encode()).hexdigest(),
    "log_path": "capture-evidence/local-verification/coordinator/RIZ-1368/" + prefix + ".backfill-test.log",
}
(outdir / (prefix + ".backfill-result.json")).write_text(
    json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"pass": len(passed), "fail": len(failed), "exit": test_status}))
if failed or test_status != 0:
    raise SystemExit(1)
PY
