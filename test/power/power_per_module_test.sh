#!/usr/bin/env bash
set -euo pipefail
exec "$TCLSH" "$POWER_TEST_TCL" "$POWER_PER_MODULE_TCL"
