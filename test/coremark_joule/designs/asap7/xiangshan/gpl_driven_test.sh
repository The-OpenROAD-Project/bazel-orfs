#!/bin/sh
# gpl_driven_test.sh GATE PARENT NO_ROUTABILITY NO_TIMING: the
# placement-driver gate on three logs cut from global placement's. PARENT
# is the carve toy's Top (//test/parent_macro) on OpenROAD 19d21ae: both
# drivers on, two timing-driven iterations and five routability steps, none
# of which inflated a cell; it passes. NO_ROUTABILITY is the same log
# without its routability lines (GPL-0041, GPL-0043, GPL-1005), NO_TIMING
# without its timing-driven ones (GPL-0100, GPL-0101, GPL-0106): both fail.
set -u
gate=$1
out=${TEST_TMPDIR:-.}/gpl_driven.txt
status=0

check() {
  log=$1
  want=$2
  line=$3
  if "$gate" part "$log" "$out" >/dev/null 2>&1; then got=pass; else got=fail; fi
  if [ "$got" != "$want" ]; then
    echo "FAIL: $log should $want, it did $got"
    status=1
  elif [ "$(cat "$out")" != "$line" ]; then
    echo "FAIL: $log: '$(cat "$out")', expected '$line'"
    status=1
  else
    echo "ok: $log $got"
  fi
}

check "$2" pass "part: 2 timing-driven iterations, 5 routability steps"
check "$3" fail "part: 2 timing-driven iterations, 0 routability steps"
check "$4" fail "part: 0 timing-driven iterations, 5 routability steps"
exit $status
