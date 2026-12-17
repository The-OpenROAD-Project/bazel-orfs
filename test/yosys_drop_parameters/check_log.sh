#!/bin/sh
# The genrule ran yosys and appended its exit status to the log, and
# wrote u_sram's cell to the dump. Synthesis must pass, and the dump
# must hold no parameter.
log="$1"
dump="$2"
fail=0
status=$(tail -n 1 "$log")
if [ "$status" != "yosys exit 0" ]; then
    echo "FAIL: $status"
    grep "ERROR" "$log"
    fail=1
fi
if grep -q "^ *parameter " "$dump"; then
    echo "FAIL: a parameter is left on u_sram:"
    grep "^ *parameter " "$dump"
    fail=1
fi
if ! grep -q "cell .*sram.* .*u_sram" "$dump"; then
    echo "FAIL: no u_sram cell in the dump, so it checked nothing:"
    cat "$dump"
    fail=1
fi
exit $fail
