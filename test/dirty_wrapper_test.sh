#!/usr/bin/env bash
# //:dirty without building a stage: a stub 'bazelisk' on PATH records each
# call and fails every build, so the test sees which stage target and output
# group a command asks for, the refusals, and status on a hand-made tree.
set -uo pipefail

DIRTY="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
WS="$TEST_TMPDIR/ws"
STUB="$TEST_TMPDIR/bin"
CALLS="$TEST_TMPDIR/calls"
mkdir -p "$WS" "$STUB"
printf 'tmp/\n' >"$WS/.gitignore"
printf 'tmp\n' >"$WS/.bazelignore"
cat >"$STUB/bazelisk" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$CALLS"
# STUB_ROOT set: builds succeed, and cquery and info answer from a
# hand-made execroot and output base under it
[ -n "${STUB_ROOT:-}" ] || exit 1
case "$*" in
*"info execution_root"*) echo "$STUB_ROOT/execroot" ;;
*"info output_base"*) echo "$STUB_ROOT/ob" ;;
*cquery*) echo "bazel-out/bin/lb_deps_manifest.txt" ;;
esac
exit 0
EOF
chmod +x "$STUB/bazelisk"
export PATH="$STUB:$PATH" CALLS BUILD_WORKSPACE_DIRECTORY="$WS" BUILD_WORKING_DIRECTORY="$WS"

FAILS=0
run() {
    : >"$CALLS"
    OUT="$("$DIRTY" "$@" 2>&1)"
    RC=$?
}
check() {
    if eval "$2"; then
        echo "PASS: $1"
    else
        echo "FAIL: $1"
        echo "  output: $OUT"
        echo "  calls: $(cat "$CALLS")"
        FAILS=$((FAILS + 1))
    fi
}

run
check "no arguments prints usage and fails" '[ $RC -ne 0 ] && grep -q "start" <<<"$OUT"'

run start //test:lb place --qt
check "--qt is refused: there is no Qt GUI" '[ $RC -ne 0 ] && grep -q "unknown option --qt" <<<"$OUT"'

run frobnicate
check "an unknown command is named" '[ $RC -ne 0 ] && grep -q "unknown command .frobnicate." <<<"$OUT"'

run start //test:lb banana
check "a word that is not a stage is named" '[ $RC -ne 0 ] && grep -q "banana. is not a stage" <<<"$OUT"'

run start //test:lb place
check "start builds the stage target's deps_files group" \
    'grep -q -- "build --output_groups=deps_files //test:lb_place" "$CALLS"'
check "a failed build is reported, not a bare set -e abort" \
    '[ $RC -ne 0 ] && grep -q "bazelisk build --output_groups=deps_files //test:lb_place failed" <<<"$OUT"'

run start //test:lb_place
check "a stage target's label stands for <flow> <stage>" \
    'grep -q -- "--output_groups=deps_files //test:lb_place" "$CALLS"'

run start //p:blk grt --variant probe
check "--variant names the variant's stage target" \
    'grep -q -- "--output_groups=deps_files //p:blk_probe_grt" "$CALLS"'

DIRTY_STARTUP_OPTS="--output_base=/ob" DIRTY_BUILD_OPTS="--jobs=3" run start //test:lb place
check "DIRTY_STARTUP_OPTS and DIRTY_BUILD_OPTS reach the nested build" \
    'grep -q -- "--output_base=/ob build --jobs=3 --output_groups=deps_files" "$CALLS"'

mkdir -p "$WS/tmp/orfs/flow/designs/asap7/gcd/gcd"
echo keep >"$WS/tmp/orfs/flow/designs/asap7/gcd/gcd/mine"
run start @orfs//flow/designs/asap7/gcd:gcd final
check "a flow in another repository has its tree under tmp/<repo>/<package>/<flow>" \
    '[ $RC -ne 0 ] && grep -q "refusing to replace tmp/orfs/flow/designs/asap7/gcd/gcd" <<<"$OUT"'
rm -rf "$WS/tmp/orfs"

mkdir -p "$WS/tmp/test/lb"
echo keep >"$WS/tmp/test/lb/mine"
run start //test:lb place
check "start refuses to replace a tree" \
    '[ $RC -ne 0 ] && grep -q "refusing to replace" <<<"$OUT" && [ -f "$WS/tmp/test/lb/mine" ] && [ ! -s "$CALLS" ]'

run next place --dir "$WS/tmp/nowhere"
check "next without a tree refuses" '[ $RC -ne 0 ] && grep -q "no tree" <<<"$OUT"'

run next banana
check "next names a word that is not a stage" '[ $RC -ne 0 ] && grep -q "banana. is not a stage" <<<"$OUT"'

T="$WS/tmp/test/lb"
mkdir -p "$T/_main"
cat >"$T/.dirty" <<'EOF'
flow //test:lb
variant base
tree 0123 dirty
stage floorplan scripts, earlier stages' results from bazel (2026-10-06 08:00)
ran do-floorplan 2026-10-06 08:01 exit 0
EOF
echo "export A?=1" >"$T/.config.mk.installed"
printf 'export A?=1\nexport PLACE_DENSITY = 0.5\n' >"$T/_main/config.mk"
run status --dir "$T"
check "status shows the history" 'grep -q "ran do-floorplan" <<<"$OUT"'
check "status shows an edited setting" 'grep -q "PLACE_DENSITY = 0.5" <<<"$OUT"'
check "status says a number from the tree needs the caveat" 'grep -q "from the dirty lane, not a clean build" <<<"$OUT"'

mkdir -p "$WS/tmp/old"
touch "$WS/tmp/old/.deps"
run status --dir "$WS/tmp/old"
check "a tree //:deps installed is named, with the move that carries it on" \
    '[ $RC -ne 0 ] && grep -q "installed by //:deps, now //:dirty" <<<"$OUT" && grep -q "mv tmp/old/.deps tmp/old/.dirty" <<<"$OUT"'

run next place --dir "$T"
check "next asks Bazel for the stage's scripts, not the stages before it" \
    'grep -q -- "--output_groups=deps_scripts //test:lb_place" "$CALLS" && ! grep -q -- "deps_inputs" "$CALLS"'

# an install whose execroot lacks another repository's link (a build for
# another tree in between planted a different set): the file is in the
# output base, which is where the tree's link goes
R="$TEST_TMPDIR/stub"
mkdir -p "$R/execroot/bazel-out/bin" "$R/ob/external/repo+/flow"
echo script >"$R/ob/external/repo+/flow/s.tcl"
printf '#!/bin/sh\n' >"$R/execroot/bazel-out/bin/make"
mkdir -p "$R/execroot/bazel-out/bin/pythonwrapper"
printf '#!/bin/sh\n' >"$R/execroot/bazel-out/bin/pythonwrapper/python3"
printf 'external/repo+/flow/s.tcl\trepo+/flow/s.tcl\tscript\nbazel-out/bin/make\tmake\ttool\nbazel-out/bin/pythonwrapper/python3\t_main/pythonwrapper/python3\ttool\n' \
    >"$R/execroot/bazel-out/bin/lb_deps_manifest.txt"
STUB_ROOT="$R" run start //test:lb2 place
check "another repository's file is installed from the output base" \
    '! grep -q "is not built" <<<"$OUT" && [ "$(readlink "$WS/tmp/test/lb2/repo+/flow/s.tcl")" = "$R/ob/external/repo+/flow/s.tcl" ]'
check "the python wrapper finds its runfiles at the tree's root without RUNFILES_DIR" \
    '[ "$(readlink "$WS/tmp/test/lb2/_main/pythonwrapper/python3.runfiles")" = ../.. ]'

# a workspace that depends on bazel-orfs: the wrapper is in bazel-orfs+
mkdir -p "$R/execroot/bazel-out/bin/external/bazel-orfs+/pythonwrapper"
printf '#!/bin/sh\n' >"$R/execroot/bazel-out/bin/external/bazel-orfs+/pythonwrapper/python3"
printf 'bazel-out/bin/make\tmake\ttool\nbazel-out/bin/external/bazel-orfs+/pythonwrapper/python3\tbazel-orfs+/pythonwrapper/python3\ttool\n' \
    >"$R/execroot/bazel-out/bin/lb_deps_manifest.txt"
STUB_ROOT="$R" run start //test:lb4 place
check "the python wrapper of a workspace that depends on bazel-orfs finds its runfiles" \
    '[ "$(readlink "$WS/tmp/test/lb4/bazel-orfs+/pythonwrapper/python3.runfiles")" = ../.. ]'

# next after a stage run by hand: its log is in the tree but not in Bazel's
# output tree, as Bazel never ran that stage; next keeps the tree's copy and
# does not ask Bazel to build the stages before it
T3="$WS/tmp/test/lb3"
mkdir -p "$T3/_main/results" "$T3/_main/logs" "$R/execroot/bazel-out/bin/flow"
printf 'flow //test:lb3\nvariant base\ntree 0123 dirty\n' >"$T3/.dirty"
echo odb >"$T3/_main/results/2_floorplan.odb"
echo by-hand >"$T3/_main/logs/2_floorplan.json"
echo place >"$R/execroot/bazel-out/bin/flow/place.tcl"
echo "export A?=1" >"$R/execroot/bazel-out/bin/config.mk"
printf 'bazel-out/bin/config.mk\t_main/config.mk\tinput\nbazel-out/bin/flow/place.tcl\t_main/flow/place.tcl\tinput\nbazel-out/bin/logs/2_floorplan.json\t_main/logs/2_floorplan.json\tinput\nbazel-out/bin/results/2_floorplan.odb\t_main/results/2_floorplan.odb\tresult\nbazel-out/bin/make\tmake\ttool\n' \
    >"$R/execroot/bazel-out/bin/lb_deps_manifest.txt"
STUB_ROOT="$R" run next place --dir "$T3"
check "next after a hand-run stage installs the scripts and keeps the tree's files" \
    '[ $RC -eq 0 ] && ! grep -q -- "deps_inputs" "$CALLS" && [ "$(cat "$T3/_main/logs/2_floorplan.json")" = by-hand ] && [ -f "$T3/_main/flow/place.tcl" ]'

rm "$T3/_main/logs/2_floorplan.json"
STUB_ROOT="$R" run next place --dir "$T3"
check "next asks for the stage's inputs when the tree lacks one" \
    'grep -q -- "--output_groups=deps_inputs //test:lb3_place" "$CALLS"'

# gui: an ODB from elsewhere, on the stage's environment, no stage built
G="$TEST_TMPDIR/kept"
mkdir -p "$G"
echo odb >"$G/5_1_grt.odb"
run gui //test:lb grt "$G/nothing/5_1_grt.odb"
check "gui names a missing ODB" '[ $RC -ne 0 ] && grep -q "no ODB at" <<<"$OUT" && [ ! -s "$CALLS" ]'
cp "$G/5_1_grt.odb" "$G/grt.odb"
run gui //test:lb grt "$G/grt.odb"
check "gui wants ORFS's name for the copy: open.tcl reads the stage from it" \
    '[ $RC -ne 0 ] && grep -q "keep ORFS.s name" <<<"$OUT" && [ ! -s "$CALLS" ]'
run gui //test:lb_grt "$G/5_1_grt.odb"
check "gui wants the SDC beside the ODB when timing loads" \
    '[ $RC -ne 0 ] && grep -q "no 5_1_grt.sdc beside the ODB" <<<"$OUT" && [ ! -s "$CALLS" ]'
run gui //test:lb_grt "$G/5_1_grt.odb" GUI_TIMING=0 banana
check "gui takes make variables only" '[ $RC -ne 0 ] && grep -q "unexpected argument .banana." <<<"$OUT"'
run gui //test:lb_grt "$G/5_1_grt.odb" GUI_TIMING=0
check "gui builds the stage's environment, deps_env, and no stage" \
    'grep -q -- "build --output_groups=deps_env //test:lb_grt" "$CALLS" && ! grep -q -- "deps_files\|deps_inputs" "$CALLS"'
echo sdc >"$G/5_1_grt.sdc"
mkdir -p "$WS/tmp/lane"
printf 'flow //test:lb\nstage grt scripts\n' >"$WS/tmp/lane/.dirty"
run gui //test:lb_grt "$G/5_1_grt.odb" --dir "$WS/tmp/lane"
check "gui leaves a lane tree alone" '[ $RC -ne 0 ] && grep -q "is a lane tree" <<<"$OUT" && [ ! -s "$CALLS" ]'

R4="$TEST_TMPDIR/stub4"
mkdir -p "$R4/execroot/bazel-out/bin/tools/odb_debug" "$R4/ob"
printf '#!/bin/sh\nprintf "%%s\\n" "$@" >"%s/make.args"\n' "$R4" >"$R4/execroot/bazel-out/bin/make"
chmod +x "$R4/execroot/bazel-out/bin/make"
echo daemon >"$R4/execroot/bazel-out/bin/tools/odb_debug/daemon.tcl"
echo "export A?=1" >"$R4/execroot/bazel-out/bin/config.mk"
printf 'bazel-out/bin/config.mk\t_main/config.mk\tinput\nbazel-out/bin/tools/odb_debug/daemon.tcl\t_main/tools/odb_debug/daemon.tcl\tinput\nbazel-out/bin/logs/4_1_cts.json\t_main/logs/4_1_cts.json\tearlier\nbazel-out/bin/results/4_cts.odb\t_main/results/4_cts.odb\tresult\nbazel-out/bin/make\tmake\ttool\n' \
    >"$R4/execroot/bazel-out/bin/lb_deps_manifest.txt"
mkdir -p "$WS/sub"
BUILD_WORKING_DIRECTORY="$WS/sub" STUB_ROOT="$R4" run gui //test:lb_grt "$G/5_1_grt.odb" ODB_DEBUG_DIR=od GUI_TIMING=0
T4="$WS/tmp/test/lb_grt_gui"
check "gui installs the environment in its own tree, without the earlier stages' outputs" \
    '[ $RC -eq 0 ] && [ -f "$T4/_main/tools/odb_debug/daemon.tcl" ] && [ ! -e "$T4/_main/results/4_cts.odb" ] && [ ! -e "$T4/_main/logs/4_1_cts.json" ] && grep -q "^gui grt" "$T4/.dirty"'
check "gui runs the daemon on the ODB through the tree's make" \
    '[ "$(head -1 "$R4/make.args")" = run ] && grep -qxF "RUN_SCRIPT=$T4/_main/tools/odb_debug/daemon.tcl" "$R4/make.args" && grep -qxF "ODB_FILE=$G/5_1_grt.odb" "$R4/make.args" && grep -qxF GUI_TIMING=0 "$R4/make.args"'
check "gui reads a relative ODB_DEBUG_DIR from where bazelisk ran" \
    'grep -qxF "ODB_DEBUG_DIR=$WS/sub/od" "$R4/make.args"'
STUB_ROOT="$R4" run gui //test:lb_grt "$G/5_1_grt.odb"
check "gui serves again from its own tree, by default into the workspace's tmp/odb-debug" \
    '[ $RC -eq 0 ] && grep -qxF "ODB_DEBUG_DIR=$WS/tmp/odb-debug" "$R4/make.args"'

if [ "$FAILS" -gt 0 ]; then
    echo "$FAILS failed"
    exit 1
fi
echo "all passed"
