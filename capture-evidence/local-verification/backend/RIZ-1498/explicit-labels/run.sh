#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
rev=${1:-38d0b713d5fb4f741c3fb3a7038221e7cad65570}
[[ $rev =~ ^[0-9a-f]{40}$ ]] || exit 2
exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 GIT_NO_LAZY_FETCH=1 \
  unshare --net bash -eu -c '
    ip link set lo up
    umask 077
    tmp=$(mktemp -d)
    trap "rm -rf -- $tmp" EXIT
    export HOME="$tmp" DAXIN_STATE_FILE="$tmp/state" DAXIN_BETS_FILE="$tmp/bets"
    export DAXIN_ISOLATE_STATE=1 DAXIN_GO_CONFIG_SYNC=0 DAXIN_GO_READ_SOURCE=0
    python3 -IB "$1/probe.py" "$2"
  ' bash "$here" "$rev"
