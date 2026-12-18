set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git archive HEAD | tar xf - -C "$tmp"
cp "$PWD/tests/test_member_settings_write_flow.py" "$tmp/tests/"
ref=daxin-agent/capture/static/shell/Htmls/net-test.html
install -D -m644 "/opt/workspaces/other-project/$ref" "$tmp/$ref"
cd "$tmp"
env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME="$tmp" LC_ALL=C.UTF-8 DAXIN_GO_CONFIG_SYNC=0 DAXIN_GO_READ_SOURCE=0 unshare -n bash -ec 'ip link set lo up; PYTHONPATH=tests python3 -B -m unittest -v "$@"' bash "$@"
