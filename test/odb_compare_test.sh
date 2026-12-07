#!/usr/bin/env bash
# compare_odbs of //:yosys-check and //:make-yosys-netlist: a stage that
# neither side wrote is MISSING and fails the comparison; before, it was
# a "skip" that counted as a MATCH, so two empty results directories (a
# wrong results path, a make run that never got going) reported
# "all stages MATCH".
set -u -o pipefail

fail=0
check() {
    local what=$1 want=$2 got=$3
    if [[ "$got" != "$want" ]]; then
        echo "FAIL: $what: status $got, want $want"
        fail=1
    else
        echo "ok: $what"
    fi
}

dir="${TEST_TMPDIR:?}/odb"
mkdir -p "$dir/empty_a" "$dir/empty_b" "$dir/a" "$dir/b" "$dir/c"
for f in 1_synth.odb 2_floorplan.odb 3_place.odb 4_cts.odb 5_1_grt.odb 5_route.odb 6_final.odb; do
    echo "$f" > "$dir/a/$f"
    echo "$f" > "$dir/b/$f"
    echo "other $f" > "$dir/c/$f"
done

for script in yosys-check.sh make-yosys-netlist.sh; do
    (
        # shellcheck disable=SC1090
        source "$script"
        if [[ $script == yosys-check.sh ]]; then
            run() { compare_odbs "$1" "$2"; }
        else
            run() { compare_odbs "$1" "$2" "$1"; }
        fi
        s=0; out=$(run "$dir/a" "$dir/b") || s=$?
        check "$script: same .odb files" 0 $s
        s=0; out=$(run "$dir/a" "$dir/c") || s=$?
        check "$script: different .odb files" 1 $s
        s=0; out=$(run "$dir/empty_a" "$dir/empty_b") || s=$?
        check "$script: no .odb on either side" 3 $s
        grep -q MISSING <<<"$out" || { echo "FAIL: $script: no MISSING row"; exit 1; }
        exit $fail
    ) || fail=1
done
exit $fail
