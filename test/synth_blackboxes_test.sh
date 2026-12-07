#!/usr/bin/env bash
set -euo pipefail
exec "$YOSYS" -Q -ql /dev/stderr -c "$TEST_TCL"
