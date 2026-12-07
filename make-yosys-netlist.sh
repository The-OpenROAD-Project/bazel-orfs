#!/usr/bin/env bash
#
# Symmetric companion to //:yosys-check.  Feeds make's pre-built yosys
# netlist into a fresh bazel run and SHA-compares the resulting .odb at
# every stage against make's own .odb.  When MATCH, the bazel-test
# build of OpenROAD is bit-identical to tools/install OpenROAD given
# the same starting netlist — a one-command proof that any bazel-vs-make
# QoR difference on this design is yosys-environment drift, not a
# bazel-orfs / OpenROAD bug.
#
# Usage:
#   bazelisk run //:make-yosys-netlist //flow/designs/<plat>/<design>:<n>_final
#
# Output: a 7-row × 3-column SHA table covering 1_synth.odb through
# 6_final.odb.  Two comparison columns:
#   1. bazel-natural vs make            -> usually DIFFER (yosys-env drift)
#   2. bazel-with-make-netlist vs make  -> expected MATCH (the proof)
# A stage neither the second bazel run nor make wrote is MISSING: nothing
# was compared, an error, never a MATCH. A failed `make finish` is an
# error too: the stages it did not write would read as DIFFER, which is
# not a divergence.

set -e -u -o pipefail

ODB_STAGES="1_synth.odb 2_floorplan.odb 3_place.odb 4_cts.odb 5_1_grt.odb 5_route.odb 6_final.odb"

# The .odb SHA table: bazel-natural, make and bazel-with-make-netlist.
# Returns 0 when every stage of the last column MATCHes make's, 1 when
# one DIFFERs, 3 when one is MISSING on both sides.
compare_odbs() {
    local natural=$1 make_res=$2 overlay=$3 f bs ms os tag status=0
    printf '%-22s  %-18s  %-18s  %-18s  %s\n' \
        stage bazel-natural make 'bazel+make-netlist' outcome
    for f in $ODB_STAGES; do
        bs=$(sha256sum "$natural/$f"  2>/dev/null | cut -c1-16 || true)
        ms=$(sha256sum "$make_res/$f" 2>/dev/null | cut -c1-16 || true)
        os=$(sha256sum "$overlay/$f"  2>/dev/null | cut -c1-16 || true)
        if [[ -z "$os" && -z "$ms" ]]; then
            tag=MISSING
            status=3
        elif [[ "$os" == "$ms" ]]; then
            tag=MATCH
        else
            tag=DIFFER
            [[ $status -eq 3 ]] || status=1
        fi
        printf '%-22s  %-18s  %-18s  %-18s  %s\n' \
            "$f" "${bs:--}" "${ms:--}" "${os:--}" "$tag"
    done
    return $status
}

# Sourced by test/odb_compare_test.sh for compare_odbs alone.
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
    return 0
fi

if [[ $# -ne 1 ]]; then
    echo "usage: bazelisk run //:make-yosys-netlist <final-label>" >&2
    echo "       e.g.  bazelisk run //:make-yosys-netlist //flow/designs/asap7/jpeg_lvt:jpeg_encoder_final" >&2
    exit 2
fi

cd "${BUILD_WORKSPACE_DIRECTORY:?must be invoked via bazelisk run}"

LABEL="$1"

case "$LABEL" in
    //flow/designs/*/*:*_final) ;;
    *)
        echo "make-yosys-netlist: expected //flow/designs/<plat>/<design>:<name>_final, got $LABEL" >&2
        exit 2
        ;;
esac

PKG="${LABEL#//}"; PKG="${PKG%:*}"
NAME="${LABEL##*:}"
DESIGN_DIR="${PKG#flow/designs/}"
PLAT="${DESIGN_DIR%%/*}"
DESIGN="${DESIGN_DIR#*/}"
BASE="${NAME%_final}"
SYNTH_TARGET="//$PKG:${BASE}_synth"
FINAL_TARGET="//$PKG:${BASE}_final"

# BLOCKS= designs don't pass clean bazel-vs-make comparisons because
# bazel-orfs's hierarchical-block plumbing differs from make's
# (sub-block .lef/.lib aren't staged into the parent synth action).
# See aes-block.  Refuse rather than emit a misleading DIFFER table.
if grep -qE '^[[:space:]]*export[[:space:]]+BLOCKS[[:space:]]*[?:]?=' \
     "flow/designs/$PLAT/$DESIGN/config.mk"; then
    echo "make-yosys-netlist: $DESIGN sets BLOCKS=… (hierarchical design)." >&2
    echo "  bazel-orfs's BLOCKS handling diverges from make's at the parent" >&2
    echo "  synth step (sub-block abstracts not staged into the parent action)" >&2
    echo "  so a per-stage .odb comparison won't be apples-to-apples." >&2
    echo "  Skipping; this is a known bazel-orfs gap, not an OpenROAD-determinism" >&2
    echo "  question." >&2
    exit 2
fi

echo "==> Building $FINAL_TARGET (bazel-natural baseline; produces the full .odb chain)"
bazelisk build "$FINAL_TARGET"

# Bazel-side results subdir glob (bazel uses DESIGN_NAME for the path).
BAZEL_PLAT_DIR="bazel-bin/$PKG/results/$PLAT"
BAZEL_NICK=$(basename "$(ls -d "$BAZEL_PLAT_DIR"/*/ 2>/dev/null | head -1)" 2>/dev/null)
BAZEL_NICK="${BAZEL_NICK:-$DESIGN}"

# Make-side results subdir (make uses DESIGN_NICKNAME).
MAKE_NICK=$(awk '
    /^[[:space:]]*export[[:space:]]+DESIGN_NICKNAME[[:space:]]*=/ {
        n = index($0, "="); v = substr($0, n + 1)
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", v); print v; exit
    }
' "flow/designs/$PLAT/$DESIGN/config.mk")
MAKE_NICK="${MAKE_NICK:-$DESIGN}"
echo "==> bazel subdir=$BAZEL_NICK   make subdir=$MAKE_NICK"

BAZEL_NATURAL="bazel-bin/$PKG/results/$PLAT/$BAZEL_NICK/base"
MAKE_RES="flow/results/$PLAT/$MAKE_NICK/base"

echo "==> Installing OpenROAD into tools/install/ (idempotent)"
( cd tools/OpenROAD && bazelisk run //:install )

echo "==> Running full make flow (yields make's 1_2_yosys.v and full .odb chain)"
( cd flow && make clean_all DESIGN_CONFIG="designs/$PLAT/$DESIGN/config.mk" )
# A failed make still leaves the stages it wrote to compare, so the table
# is printed; the verdict below is then an error, not a divergence.
make_status=0
( cd flow && make finish DESIGN_CONFIG="designs/$PLAT/$DESIGN/config.mk" ) || make_status=$?

MAKE_NETLIST_RO="$MAKE_RES/1_2_yosys.v"
if [[ ! -f "$MAKE_NETLIST_RO" ]]; then
    echo "make-yosys-netlist: make's 1_2_yosys.v not at $MAKE_NETLIST_RO" >&2
    echo "  (the 'make finish' run above failed before yosys; nothing to feed bazel)" >&2
    exit 1
fi

# synth_preamble.tcl copies SYNTH_NETLIST_FILES with `cp -p`; the
# canonicalize step then the synth step each copy.  The second cp
# fails on a read-only dest, so stage to a writable temp.
# Stage the bazel-natural .odb files into a temp dir BEFORE the second
# bazel run overwrites them in bazel-bin/.
MAKE_NETLIST="$(mktemp --suffix=-make-1_2_yosys.v)"
NATURAL_STAGED="$(mktemp -d --suffix=-bazel-natural)"
trap 'rm -f "$MAKE_NETLIST"; rm -rf "$NATURAL_STAGED"' EXIT
cp --no-preserve=mode "$MAKE_NETLIST_RO" "$MAKE_NETLIST"
echo "==> Snapshotting bazel-natural .odb to $NATURAL_STAGED"
for f in $ODB_STAGES; do
    [[ -f "$BAZEL_NATURAL/$f" ]] && cp "$BAZEL_NATURAL/$f" "$NATURAL_STAGED/$f"
done

echo "==> Re-running bazel flow with make's netlist injected via SYNTH_NETLIST_FILES"
# bazel-orfs supports positional KEY=VAL args after `bazel run` (see
# bazel-orfs/README.md:354-368).  The override propagates to make on
# the command line where it wins over the design config.
#
# Also override VERILOG_FILES= to clear it. When SYNTH_NETLIST_FILES is
# set, synth_preamble.tcl just `cp -p`s the netlist and exits without
# reading any .v file. But flow/Makefile's
#   YOSYS_DEPENDENCIES = $(LIB_FILES) ... $(VERILOG_FILES) ...
# is unconditional, so make insists the .v files exist as targets.
# They aren't in _final's runfiles (synth is the upstream-stage that
# bundled them), so make errors with "No rule to make target ...uart.v".
# Empty VERILOG_FILES sidesteps that — yosys doesn't need them in this
# code path anyway.
bazelisk run "$FINAL_TARGET" -- \
    SYNTH_NETLIST_FILES="$MAKE_NETLIST" \
    VERILOG_FILES=

# The second run wrote fresh .odb to the same bazel-bin path.
BAZEL_OVERLAY="$BAZEL_NATURAL"

echo ""
echo "==> .odb SHA matrix"
compare_status=0
compare_odbs "$NATURAL_STAGED" "$MAKE_RES" "$BAZEL_OVERLAY" || compare_status=$?

echo ""
if [[ $make_status -ne 0 ]]; then
    echo "make-yosys-netlist: make finish failed (exit $make_status); the stages it" >&2
    echo "  did not write are not a divergence. Fix the make run first." >&2
    exit 1
fi
case $compare_status in
    0)
        echo "make-yosys-netlist: every stage MATCHes in the 'bazel-with-make-netlist'"
        echo "  column -> bazel-test OpenROAD is bit-identical to tools/install"
        echo "  OpenROAD given the same yosys netlist.  Any bazel-vs-make QoR"
        echo "  difference on this design is yosys-environment drift, not a"
        echo "  bazel-orfs or OpenROAD bug."
        exit 0
        ;;
    3)
        echo "make-yosys-netlist: a stage is MISSING on both sides -> nothing was" >&2
        echo "  compared there; check $BAZEL_OVERLAY and $MAKE_RES." >&2
        exit 1
        ;;
    *)
        echo "make-yosys-netlist: some stages DIFFER even with the same netlist ->"
        echo "  real bazel-vs-make OpenROAD divergence on this design.  Worth"
        echo "  filing the per-stage SHA matrix as an issue."
        exit 1
        ;;
esac
