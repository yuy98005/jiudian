set -eu
o=$(realpath "$(dirname "$0")")
cd "$1"
shift
exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright unshare -n bash -eu -c '
ip link set lo up
umask 077
export HOME=$(mktemp -d)
trap "rm -rf -- $HOME" EXIT
export TMPDIR=$HOME
python3 -IBu "$1/page.py" "$1/machine/$2/$3" "${@:3}"
' bash "$o" "$@"
