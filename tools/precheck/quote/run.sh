set -euo pipefail
python3 -IB -c 'import sys; sys.path.insert(0, "/"); import guard; guard.require_guard()'
D=$(realpath "$(dirname "$0")")
export M=/member
export PATH=/usr/lib/postgresql/14/bin:/usr/local/go/bin:$PATH
export PYTHONPATH=$PWD/tests TZ=Asia/Shanghai GOPROXY=off
cp "$D/clock.go" daxin-server/internal/draw/review_clock.go
cp "$D/review.go" daxin-server/
(cd daxin-server; go build -o ../probe review.go)
export PGHOST=$(mktemp -d /tmp/pg1502.XXXXXXXX) PGUSER=postgres PGDATABASE=review PGPORT=$(shuf -i 30000-59500 -n1)
pg(){ "$@"; }
pg initdb -D "$PGHOST/data" -A trust --no-locale -E UTF8 >/dev/null
pg pg_ctl -D "$PGHOST/data" -o "-h '' -k $PGHOST -p $PGPORT" -l "$PGHOST/log" -w start >/dev/null
trap 'pg pg_ctl -D "$PGHOST/data" -m fast -w stop >/dev/null; python3 -c "import shutil,os;shutil.rmtree(os.environ[\"PGHOST\"])"' EXIT
createdb review
createuser daxin
for f in daxin-server/migrations/*.sql;do psql -Xq -v ON_ERROR_STOP=1 -f "$f";done
python3 tools/import_catalog.py --sql-only catalog.sql
psql -Xq -v ON_ERROR_STOP=1 -f catalog.sql
psql -Xq -v ON_ERROR_STOP=1 -c "insert into accounts(member_id,account,handicap_id) values(1502,'huiyuan1111',2)"
psql -XAt -c 'select game_id,bet_no,bet_market_id,setting_market_id from bet_item_setting_map order by 1,2' > db.txt
rc=0; python3 "$D/check_$1.py" || rc=$?
test "$(psql -XAt -c "select count(*) from bets")" = 0
exit "$rc"
