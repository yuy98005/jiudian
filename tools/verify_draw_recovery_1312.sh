#!/usr/bin/env bash
set -euo pipefail

if [[ ${1:-} == isolated-go-tests ]]; then
    /usr/bin/python3 -IB -c 'import sys; sys.path.insert(0, "/"); import guard; guard.require_guard("official", "go")'
fi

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
    for pid in "${go_pid:-}" "${redis_pid:-}"; do
        if [[ -n "$pid" ]]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
    "${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -m fast stop >/dev/null 2>&1 || true
    # This path is created by mktemp above and holds only this rehearsal's cluster.
    rm -r -- "$work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
source_root="$root"
if [[ "${1:-}" == isolated-ready || "${1:-}" == isolated-go-tests || "${1:-}" == isolated-heartbeat || "${1:-}" == isolated-submit-chain ]]; then
    revision="$(git -C "$root" rev-parse --verify "${2:-HEAD}^{commit}")"
    source_root="$work/source"
    mkdir "$source_root"
    git -C "$root" archive "$revision" daxin-server docs/data/game-catalog.json \
        docs/data/golden tools/import_catalog.py | tar -x -C "$source_root"
fi
if [[ "${1:-}" == isolated-heartbeat || "${1:-}" == isolated-submit-chain ]]; then
    python3 -c 'import socket, sys; sys.exit({n for _, n in socket.if_nameindex()} != {"lo"})'
    git -C "$root" archive "$revision" shared | tar -x -C "$source_root"
fi
if [[ "${1:-}" == isolated-heartbeat ]]; then
    git -C "$root" archive "$revision" tools/verify_member_heartbeat_1409.py | tar -x -C "$source_root"
fi
if [[ "${1:-}" == isolated-submit-chain ]]; then
    git -C "$root" archive "$revision" daxin-member \
        tools/riz1330_member_fixture.py tools/verify_submit_key_chain.py | tar -x -C "$source_root"
fi
"${as_owner[@]}" "$pg/initdb" -D "$work/data" -A trust --no-locale -E UTF8 >/dev/null
"${as_owner[@]}" "$pg/pg_ctl" -D "$work/data" -l "$work/postgres.log" \
    -o "-c listen_addresses='' -c unix_socket_directories='$work' -p 55432" -w start >/dev/null
"${as_owner[@]}" "$pg/createdb" -h "$work" -p 55432 riz1312
# Migrations may assign table ownership to the daxin role (shared-database
# requirement); the rehearsal cluster must provide it before applying them.
"${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 \
    -d riz1312 -c "CREATE ROLE daxin LOGIN" </dev/null
for migration in "$source_root"/daxin-server/migrations/*.sql; do
    # The dispatcher uses umask 077. Keep its checkout private from the database user.
    "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 \
        -d riz1312 < "$migration"
done
if [[ "${1:-}" == isolated-submit-chain ]]; then
    cd "$source_root"
    python3 tools/import_catalog.py --sql-only "$work/catalog.sql" >&2
    "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 \
        -d riz1312 < "$work/catalog.sql"
    cd "$root"
fi
cd "$root/daxin-server"
export DAXIN_RUN_DB_TESTS=1
export DAXIN_DATABASE_URL="host=$work port=55432 user=$owner dbname=riz1312 sslmode=disable"
if [[ "${1:-}" == isolated-go-tests ]]; then
    cd "$source_root"
    python3 tools/import_catalog.py --sql-only "$work/catalog.sql" >&2
    "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 \
        -d riz1312 < "$work/catalog.sql"
    cd "$source_root/daxin-server"
    cache="$(env -u DAXIN_DATABASE_URL "$go" env GOCACHE)"
    modules="$(env -u DAXIN_DATABASE_URL "$go" env GOMODCACHE)"
    env -i PATH="$PATH" HOME="$work" GOCACHE="$cache" GOMODCACHE="$modules" GOPROXY=off GOTOOLCHAIN=local \
        TZ=Asia/Shanghai GOMAXPROCS=2 \
        DAXIN_RUN_DB_TESTS=1 DAXIN_DATABASE_URL="$DAXIN_DATABASE_URL" \
        DAXIN_DRAW_SOURCE=local timeout --kill-after=5s 200s "$go" test -p 1 -json -count=1 ./internal/...
    exit
fi
if [[ "${1:-}" == isolated-ready || "${1:-}" == isolated-heartbeat || "${1:-}" == isolated-submit-chain ]]; then
    cd "$source_root/daxin-server"
    "$go" build -o "$work/server" ./cmd/server
    read -r http_port redis_port < <(python3 -c '
import socket
with socket.socket() as http, socket.socket() as redis:
    for sock in (http, redis):
        sock.bind(("127.0.0.1", 0))
    print(http.getsockname()[1], redis.getsockname()[1])
')
    redis-server --bind 127.0.0.1 --port "$redis_port" --save '' \
        --appendonly no --dir "$work" >"$work/redis.log" 2>&1 &
    redis_pid=$!
    for _ in {1..50}; do
        kill -0 "$redis_pid"
        if grep -q 'Ready to accept connections' "$work/redis.log"; then
            break
        fi
        sleep 0.1
    done
    grep -q 'Ready to accept connections' "$work/redis.log"
    heartbeat_env=()
    bridge_secret=''
    if [[ "${1:-}" == isolated-heartbeat ]]; then
        heartbeat_env=("DAXIN_ADMIN_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')")
    fi
    if [[ "${1:-}" == isolated-submit-chain ]]; then
        heartbeat_env=("DAXIN_ADMIN_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')")
        bridge_secret="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
        printf '%s' '{"member_sessions":{}}' >"$work/bridge-state.json"
        heartbeat_env+=(
            "DAXIN_SESSION_BRIDGE_SECRET=$bridge_secret"
            "DAXIN_BRIDGE_STATE_FILE=$work/bridge-state.json"
        )
        "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 -d riz1312 <<'SQL'
INSERT INTO accounts (member_id, account, nickname, member_level, balance, credit, money_type)
VALUES (991330, 'riz1330fixture', 'riz1330fixture', 11, 100, 100, 1);
SQL
    fi
    env -i PATH="$PATH" HOME="$work" "${heartbeat_env[@]}" \
        DAXIN_ENV=dev DAXIN_DRAW_SOURCE=local DAXIN_AUTH_ALLOW_EMPTY_PASSWORD=false \
        DAXIN_DATABASE_URL="$DAXIN_DATABASE_URL" DAXIN_REDIS_ADDR="127.0.0.1:$redis_port" \
        DAXIN_PORT="$http_port" "$work/server" >"$work/server.log" 2>&1 &
    go_pid=$!
    for _ in {1..100}; do
        if ! kill -0 "$go_pid" 2>/dev/null; then
            echo 'isolated Go process exited before readiness' >&2
            exit 1
        fi
        if curl --noproxy '*' -fsS --max-time 2 "http://127.0.0.1:$http_port/readyz" >"$work/ready.json" 2>/dev/null; then
            if [[ "${1:-}" == isolated-submit-chain ]]; then
                env -i PATH="$PATH" HOME="$HOME" \
                    DAXIN_E2E_GO_BASE="http://127.0.0.1:$http_port" \
                    DAXIN_E2E_STATE_FILE="$work/bridge-state.json" \
                    DAXIN_E2E_BRIDGE_SECRET="$bridge_secret" \
                    DAXIN_E2E_PGHOST="$work" \
                    python3 -B "$source_root/tools/verify_submit_key_chain.py" || {
                        echo '--- isolated Go log tail ---' >&2
                        tail -80 "$work/server.log" >&2 || true
                        exit 1
                    }
            fi
            if [[ "${1:-}" == isolated-heartbeat ]]; then
                "${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 -d riz1312 <<'SQL'
WITH member AS (
    INSERT INTO accounts (account, nickname, member_level, balance, credit, money_type)
    VALUES ('loop1409', 'loop1409', 11, 94, 100, 2) RETURNING member_id
)
INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, bet_no_name,
                  odds, bet_money, unit_count, total_money, settle_status, created_at)
SELECT member_id, game, '20990101001', 201201, 2012, 'sample', 1.9827, 2, units, 2 * units, status,
       now() - age * interval '1 second'
FROM member CROSS JOIN (VALUES (2001,3,0,1), (2001,1,1,2), (2002,4,0,3)) AS fixture(game,units,status,age);
SQL
                env -i PATH="$PATH" PYTHONPATH="$source_root/shared" DAXIN_STATE_ISOLATION_DIR="$work" \
                    "${heartbeat_env[@]}" DAXIN_GO_LEDGER_BASE="http://127.0.0.1:$http_port" \
                    python3 -B "$source_root/tools/verify_member_heartbeat_1409.py"
            fi
            python3 - "$revision" "$work/ready.json" <<'PY'
import json
import sys
from pathlib import Path

ready = json.loads(Path(sys.argv[2]).read_text())
if ready.get("postgres") is not True or ready.get("redis") is not True:
    raise SystemExit("isolated Go readiness response did not confirm both dependencies")
print(json.dumps({"passed": True, "revision": sys.argv[1], "ready": ready,
                  "scope": "loopback Go, private PostgreSQL and Redis, local draw only"}))
PY
            exit
        fi
        sleep 0.1
    done
    echo 'isolated Go readiness timed out' >&2
    exit 1
fi
if [[ "${1:-}" == credit ]]; then
    "$go" test -v -count=1 ./internal/store -run '^TestCreditDailyResetInitializesThenResetsWithLedger$' \
        | tee "$work/test.log"
    grep -q '^--- PASS: TestCreditDailyResetInitializesThenResetsWithLedger ' "$work/test.log"
    exit
fi
# SettlementPaysWin places a fixture bet and requires the game's item mappings.
(
    cd "$source_root"
    python3 tools/import_catalog.py --sql-only "$work/catalog.sql"
)
"${as_owner[@]}" "$pg/psql" -X -q -v ON_ERROR_STOP=1 -h "$work" -p 55432 \
    -d riz1312 < "$work/catalog.sql"
"$go" test -v -count=1 ./internal/draw ./internal/bet \
    -run 'Test(OfficialDrawDrill|OfficialHistory|GormResultStore|SettleSkipsNotReady|SettlementPaysWin)' \
    | tee "$work/test.log"
grep -q '^--- PASS: TestOfficialDrawDrill ' "$work/test.log"
