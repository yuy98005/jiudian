#!/bin/bash
# Fixed replacement for generated next.sh lane switches. Never source a round's scripts.
set -euo pipefail
umask 077
ulimit -c 0
tools="$(dirname "$(dirname "$(realpath "$0")")")"
exec /usr/bin/python3 -IB "$tools/verify_owner_integration.py" "$@"
