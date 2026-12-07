#!/usr/bin/env bash
set -euo pipefail
exec "$TCLSH" "$SLACK_MARGIN_TEST_TCL" "$COMPUTE_SLACK_MARGIN_TCL"
