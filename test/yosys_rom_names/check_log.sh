#!/bin/sh
# The genrule ran yosys on the script and appended its exit status to the
# log. A select -assert-count that does not hold stops yosys with an ERROR
# and a non-zero exit.
log="$1"
status=$(tail -n 1 "$log")
if [ "$status" = "yosys exit 0" ]; then
    exit 0
fi
echo "FAIL: $status"
grep "ERROR" "$log"
exit 1
