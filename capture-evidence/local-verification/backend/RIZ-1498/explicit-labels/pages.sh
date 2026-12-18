set -euo pipefail
o=$(realpath "$(dirname "$0")")
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git archive "$1" shared docs/data/game-catalog.json daxin-member daxin-agent/mock/data/Member/GetMemberQuickLimitWater.json | tar xf - -C "$tmp"
mkdir -p "$o/screens"
bash "$o/page.sh" "$tmp" "$2" override P11 H11 H21 &
pid=$!
bash "$o/page.sh" "$tmp" "$2" original P10 P11 H10 H11 H20 H21
wait "$pid"
