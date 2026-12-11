#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
pg="$(pg_config --bindir)"
go="${GO_BIN:-/usr/local/go/bin/go}"
work="$(mktemp -d /tmp/daxin-riz1312-XXXXXXXX)"
owner="$(id -un)"
as_owner=()
if [[ "$(id -u)" == 0 ]]; then
    owner=postgres
    chown postgres "$work"
    as_owner=(runuser -u postgres --)
fi
cleanup() {
    "${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -m fast stop >/dev/null 2>&1 || true
    # This path is created by mktemp above and holds only this rehearsal's cluster.
    rm -r -- "$work"
}
trap cleanup EXIT
"${as_owner[@]}" "$pg/initdb" -D "$work/data" -A trust --no-locale -E UTF8 >/dev/null
"${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -l "$work/postgres.log" \
    -o "-c listen_addresses='' -c unix_socket_directories='$work' -p 55432" -w start >/dev/null
"${as_owner[@]}" "$pg/createdb" -h "$work" -p 55432 riz1312
for migration in "$root"/daxin-server/migrations/*.sql; do
    "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 \
        -d riz1312 -f "$migration"
done
cd "$root/daxin-server"
export DAXIN_RUN_DB_TESTS=1
export DAXIN_DATABASE_URL="host=$work port=55432 user=$owner dbname=riz1312 sslmode=disable"
if [[ "${1:-}" == credit ]]; then
    "$go" test -v -count=1 ./internal/store -run '^TestCreditDailyResetInitializesThenResetsWithLedger$' \
        | tee "$work/test.log"
    grep -q '^--- PASS: TestCreditDailyResetInitializesThenResetsWithLedger ' "$work/test.log"
    exit
fi
"$go" test -v -count=1 ./internal/draw ./internal/bet \
    -run 'Test(OfficialDrawDrill|OfficialHistory|GormResultStore|SettleSkipsNotReady|SettlementPaysWin)' \
    | tee "$work/test.log"
grep -q '^--- PASS: TestOfficialDrawDrill ' "$work/test.log"
