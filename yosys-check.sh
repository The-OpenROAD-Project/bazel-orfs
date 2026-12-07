#!/usr/bin/env bash
#
# Test whether a bazel-vs-make difference in a design's results is
# yosys-environment drift or a real bazel-vs-make OpenROAD divergence.
#
# Usage: bazelisk run //:yosys-check //flow/designs/<plat>/<design>:<n>_final
#
# Yosys is sensitive to its build environment (abc version, cxxopts
# version, compile flags), so bazel-built yosys and make-built yosys
# produce different `1_2_yosys.v` for the same RTL.  Different netlists
# then push QoR metrics around even when OpenROAD is behaving
# identically.  This wrapper
# feeds bazel's pre-built netlist into a fresh make-flow run (via
# SYNTH_NETLIST_FILES) and SHA-compares .odb at every stage:
#
#   all MATCH    -> yosys-only false positive, ignore.
#   any DIFFER   -> real bazel-vs-make OpenROAD divergence, investigate.
#   any MISSING  -> a stage neither side wrote: nothing was compared, an
#                   error, never a MATCH.
#
# A failed `make finish` is an error too: the stages it did not write
# would read as DIFFER, which is not a divergence.

set -e -u -o pipefail

ODB_STAGES="1_synth.odb 2_floorplan.odb 3_place.odb 4_cts.odb 5_1_grt.odb 5_route.odb 6_final.odb"

# The .odb SHA table of two results directories. Returns 0 when every
# stage MATCHes, 1 when one DIFFERs, 3 when one is MISSING on both
# sides (a wrong results path, a flow that never ran).
compare_odbs() {
    local bazel_res=$1 make_res=$2 f bs ms tag status=0
    printf '%-22s  %-18s  %-18s  %s\n' stage bazel make outcome
    for f in $ODB_STAGES; do
        bs=$(sha256sum "$bazel_res/$f" 2>/dev/null | cut -c1-16 || true)
        ms=$(sha256sum "$make_res/$f"  2>/dev/null | cut -c1-16 || true)
        if [[ -z "$bs" && -z "$ms" ]]; then
            tag=MISSING
            status=3
        elif [[ "$bs" == "$ms" ]]; then
            tag=MATCH
        else
            tag=DIFFER
            [[ $status -eq 3 ]] || status=1
        fi
        printf '%-22s  %-18s  %-18s  %s\n' "$f" "${bs:--}" "${ms:--}" "$tag"
    done
    return $status
}

# Sourced by test/odb_compare_test.sh for compare_odbs alone.
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
    return 0
fi

if [[ $# -ne 1 ]]; then
    echo "usage: bazelisk run //:yosys-check <test-label>" >&2
    echo "       e.g.  bazelisk run //:yosys-check //flow/designs/asap7/uart:uart_final" >&2
    exit 2
fi

cd "${BUILD_WORKSPACE_DIRECTORY:?must be invoked via bazelisk run}"

LABEL="$1"

# Parse //flow/designs/<plat>/<design>:<name>_final
case "$LABEL" in
    //flow/designs/*/*:*_final) ;;
    *)
        echo "yosys-check: expected //flow/designs/<plat>/<design>:<name>_final, got $LABEL" >&2
        exit 2
        ;;
esac

PKG="${LABEL#//}"; PKG="${PKG%:*}"      # flow/designs/asap7/uart
NAME="${LABEL##*:}"                     # uart_final
DESIGN_DIR="${PKG#flow/designs/}"       # asap7/uart
PLAT="${DESIGN_DIR%%/*}"                # asap7
DESIGN="${DESIGN_DIR#*/}"               # uart
SYNTH_TARGET="//$PKG:${NAME%_final}_synth"

# BLOCKS= designs don't pass clean bazel-vs-make comparisons because
# bazel-orfs's hierarchical-block plumbing differs from make's
# (sub-block .lef/.lib aren't staged into the parent synth action).
# See aes-block.  Refuse rather than emit a misleading DIFFER table.
# Matches make-yosys-netlist.sh.
if grep -qE '^[[:space:]]*export[[:space:]]+BLOCKS[[:space:]]*[?:]?=' \
     "flow/designs/$PLAT/$DESIGN/config.mk"; then
    echo "yosys-check: $DESIGN sets BLOCKS=… (hierarchical design)." >&2
    echo "  bazel-orfs's BLOCKS handling diverges from make's at the parent" >&2
    echo "  synth step (sub-block abstracts not staged into the parent action)" >&2
    echo "  so a per-stage .odb comparison won't be apples-to-apples." >&2
    echo "  Skipping; this is a known bazel-orfs gap, not an OpenROAD-determinism" >&2
    echo "  question." >&2
    exit 2
fi

# bazel-orfs and classic make disagree on which design-config var to
# put in the results path: bazel uses DESIGN_NAME (the module/top),
# make uses DESIGN_NICKNAME (the user-friendly tag).  For most designs
# they're equal; aes-block is the canonical exception
# (DESIGN_NAME=aes_cipher_top vs DESIGN_NICKNAME=aes-block).
echo "==> Building $SYNTH_TARGET (need bazel's 1_2_yosys.v and the results subdir)"
bazelisk build "$SYNTH_TARGET"

# Bazel side: glob the single subdir under bazel-bin/<pkg>/results/<plat>/.
BAZEL_PLAT_DIR="bazel-bin/$PKG/results/$PLAT"
BAZEL_NICK=$(basename "$(ls -d "$BAZEL_PLAT_DIR"/*/ 2>/dev/null | head -1)" 2>/dev/null)
BAZEL_NICK="${BAZEL_NICK:-$DESIGN}"

# Make side: parse DESIGN_NICKNAME out of the design's config.mk.
MAKE_NICK=$(awk '
    /^[[:space:]]*export[[:space:]]+DESIGN_NICKNAME[[:space:]]*=/ {
        n = index($0, "="); v = substr($0, n + 1)
        gsub(/^[[:space:]]+|[[:space:]]+$/, "", v); print v; exit
    }
' "flow/designs/$PLAT/$DESIGN/config.mk")
MAKE_NICK="${MAKE_NICK:-$DESIGN}"
echo "==> bazel subdir=$BAZEL_NICK   make subdir=$MAKE_NICK"

BAZEL_RES="bazel-bin/$PKG/results/$PLAT/$BAZEL_NICK/base"
MAKE_RES="flow/results/$PLAT/$MAKE_NICK/base"

echo "==> Building $LABEL (so we have bazel's downstream .odb to compare)"
bazelisk build "$LABEL"

echo "==> Installing OpenROAD into tools/install/ (idempotent)"
( cd tools/OpenROAD && bazelisk run //:install )

BAZEL_NETLIST_RO="$(pwd)/$BAZEL_RES/1_2_yosys.v"
if [[ ! -f "$BAZEL_NETLIST_RO" ]]; then
    echo "yosys-check: bazel netlist not at $BAZEL_NETLIST_RO" >&2
    exit 1
fi

# synth_preamble.tcl copies SYNTH_NETLIST_FILES with `cp -p`, which
# carries over the source's perms.  bazel-out files are read-only, so
# the second copy (do-yosys after do-yosys-canonicalize) hits
# "Permission denied" on the read-only destination.  Stage the netlist
# in a writable temp path so both copies succeed.
BAZEL_NETLIST="$(mktemp --suffix=-1_2_yosys.v)"
trap 'rm -f "$BAZEL_NETLIST"' EXIT
cp --no-preserve=mode "$BAZEL_NETLIST_RO" "$BAZEL_NETLIST"

echo "==> make clean_all + finish with bazel netlist (SYNTH_NETLIST_FILES)"
( cd flow \
  && make clean_all DESIGN_CONFIG="designs/$PLAT/$DESIGN/config.mk" )
# A failed make still leaves the stages it wrote to compare, so the table
# is printed; the verdict below is then an error, not a divergence.
make_status=0
( cd flow \
  && make finish DESIGN_CONFIG="designs/$PLAT/$DESIGN/config.mk" \
                 SYNTH_NETLIST_FILES="$BAZEL_NETLIST" ) || make_status=$?

echo ""
echo "==> .odb SHA matrix (bazel vs make, same netlist)"
compare_status=0
compare_odbs "$BAZEL_RES" "$MAKE_RES" || compare_status=$?

echo ""
if [[ $make_status -ne 0 ]]; then
    echo "yosys-check: make finish failed (exit $make_status); the stages it did" >&2
    echo "             not write are not a divergence. Fix the make run first." >&2
    exit 1
fi
case $compare_status in
    0)
        echo "yosys-check: all stages MATCH -> a bazel-vs-make difference (if any) is"
        echo "             yosys-environment drift; OpenROAD is deterministic."
        exit 0
        ;;
    3)
        echo "yosys-check: a stage is MISSING on both sides -> nothing was compared" >&2
        echo "             there; check $BAZEL_RES and $MAKE_RES." >&2
        exit 1
        ;;
    *)
        echo "yosys-check: some stages DIFFER -> bazel-vs-make OpenROAD divergence."
        echo "             Investigate compile flags, abc version, etc."
        exit 1
        ;;
esac
