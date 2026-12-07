#!/usr/bin/env bash
set -euo pipefail
exec "$TCLSH" "$AF_TEST_TCL" "$AF_CANDIDATE_TCL"
