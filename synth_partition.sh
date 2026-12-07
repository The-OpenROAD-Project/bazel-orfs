#!/usr/bin/env bash
# Per-partition parallel synthesis.
# Synthesizes the kept module SYNTH_PARTITION_MODULE names, or reads
# kept_modules.json and picks the modules where index % N == partition_id. With a pinned SYNTH_KEEP_MODULES the source is
# the module's dedicated per-module RTLIL slice (produced by
# synth_canonicalize_module.tcl, all other kept modules blackboxed);
# with a discovered list it is the global keep checkpoint plus
# the blackbox list. See the comment above the module loop.
#
# The blackbox list goes to synth.tcl in a file, SYNTH_BLACKBOXES_FILE,
# one name per line, not in the SYNTH_BLACKBOXES environment variable:
# Linux caps one environment string at 128 KiB (MAX_ARG_STRLEN), and
# XSTile_flat's 2,250 kept modules are 206 KB of names, so execve of
# synth.sh failed with "Argument list too long" on every partition.
#
# When SYNTH_PARTITION_ID=top, synthesizes the top module (DESIGN_NAME)
# with all kept modules blackboxed against the global checkpoint, or with
# SYNTH_TOP_SLICE=1 against the top's own canonicalized Verilog slice,
# RESULTS_DIR/partition_<top>_slice.rtlil.
#
# Environment:
#   SYNTH_PARTITION_MODULE - the one kept module this partition synthesizes
#                            (pinned SYNTH_KEEP_MODULES only); else
#   SYNTH_PARTITION_ID     - this partition's index (0..N-1) or "top"
#   SYNTH_NUM_PARTITIONS   - total number of partitions
#   SYNTH_SLICE_MEMORIES   - 1: each module reads its slice's memories,
#                            RESULTS_DIR/partition_<module>_memories
#   SYNTH_TOP_SLICE        - 1: the top partition reads the top's slice
#   SYNTH_PARTITION_STAT   - file to append each module's timing, its
#                            searches (synth_searches.py) and
#                            synth_stat.txt to (stat_section), for
#                            keep_report.py
#   SYNTH_SEARCHES_PY      - synth_searches.py, with SYNTH_PARTITION_STAT
#   SYNTH_PARTITION_LOG    - file to append each module's yosys log to,
#                            so the log is an output of the action
#   RESULTS_DIR, SCRIPTS_DIR, etc. - standard ORFS env
set -euo pipefail

BLACKBOXES_FILE="$OBJECTS_DIR/synth_partition_blackboxes.txt"

# Sanitise a module name into a filename component. Must stay in lockstep
# with rules.bzl's per-module artifact naming and parallel_synth.mk's
# do-yosys-canonicalize-module log path.
sanitize() {
  printf '%s' "$1" | tr '$.[]' '____'
}

# A partition log's file name, the module given: past 200 characters its
# first 180 and the whole name's checksum, so the file system takes it
# (255 bytes) and two long names stay apart. A pinned keep list names a
# partition after its module, so the name holds the module twice.
log_name() {
  local n="1_2_yosys_partition_${PARTITION_ID}_$1"
  if [ "${#n}" -gt 200 ]; then
    n="${n:0:180}_$(printf '%s' "$n" | cksum | cut -d' ' -f1)"
  fi
  printf '%s.log' "$n"
}

SEARCHES_FILE="$OBJECTS_DIR/synth_partition_searches.txt"
SEARCHES_FIFO="$OBJECTS_DIR/synth_partition_searches.fifo"
# The full log's lines synth_searches.py reads: headers, extract_fa's
# adders and share's candidates and merges.
SEARCHES_LINES='^([0-9.]+\. Executing |  [23]-Input XOR/XNOR |      Created \$fa cell |Found [0-9]+ cells in module |      New cell: )'

# Runs synth.sh on synth.tcl, logging to $1. With SYNTH_PARTITION_STAT
# set, yosys also writes its full log (-l) into a FIFO, which
# synth_searches.py reads to time the searches and count what they found
# into SEARCHES_FILE. The log ORFS keeps has headers only (-v 3).
run_synth() {
  if [ -z "${SYNTH_PARTITION_STAT:-}" ]; then
    "$SCRIPTS_DIR/synth.sh" "$SYNTH_TCL" "$1"
    return
  fi
  mkdir -p "$OBJECTS_DIR"
  rm -f "$SEARCHES_FILE" "$SEARCHES_FIFO"
  mkfifo "$SEARCHES_FIFO"
  LC_ALL=C grep --line-buffered -aE "$SEARCHES_LINES" < "$SEARCHES_FIFO" |
    "$PYTHON_EXE" "$SYNTH_SEARCHES_PY" "$SEARCHES_FILE" &
  local searches=$! status=0 fifo
  YOSYS_FLAGS="${YOSYS_FLAGS:-} -l $SEARCHES_FIFO" \
    "$SCRIPTS_DIR/synth.sh" "$SYNTH_TCL" "$1" || status=$?
  # Opening read-write never blocks: it ends the reader's wait on a
  # FIFO yosys never opened, and is a no-op once yosys closed it.
  exec {fifo}<>"$SEARCHES_FIFO"
  exec {fifo}>&-
  wait "$searches" || echo "WARNING: synth_searches.py failed; no searches for $1" >&2
  rm -f "$SEARCHES_FIFO"
  return "$status"
}

# Appends "=== partition <module>", the yosys log's timing lines and ABC
# script, the searches and synth.tcl's synth_stat.txt to
# SYNTH_PARTITION_STAT, when it is set, and the yosys log to
# SYNTH_PARTITION_LOG, when it is set.
stat_section() {
  if [ -n "${SYNTH_PARTITION_LOG:-}" ]; then
    cat "$2" >> "$SYNTH_PARTITION_LOG"
  fi
  [ -n "${SYNTH_PARTITION_STAT:-}" ] || return 0
  {
    printf '=== partition %s\n' "$1"
    grep -E 'End of script\.|Time spent:|Elapsed time:|^Using ABC .*script' "$2" || true
    cat "$SEARCHES_FILE" 2>/dev/null || true
    cat "$REPORTS_DIR/synth_stat.txt" 2>/dev/null || true
  } >> "$SYNTH_PARTITION_STAT"
}

if [ -n "${SYNTH_PARTITION_STAT:-}" ]; then
  mkdir -p "$(dirname "$SYNTH_PARTITION_STAT")"
  : > "$SYNTH_PARTITION_STAT"
fi
if [ -n "${SYNTH_PARTITION_LOG:-}" ]; then
  mkdir -p "$(dirname "$SYNTH_PARTITION_LOG")"
  : > "$SYNTH_PARTITION_LOG"
fi

if [ -n "${SYNTH_PARTITION_MODULE:-}" ]; then
  # The partition is named by its module, not by an index into the kept
  # list, so nothing about the list reaches its action key.
  if [ "${SYNTH_SKIP_KEEP:-0}" != "1" ]; then
    echo "ERROR: SYNTH_PARTITION_MODULE needs a pinned SYNTH_KEEP_MODULES (SYNTH_SKIP_KEEP=1)." >&2
    exit 1
  fi
  PARTITION_ID=$(sanitize "$SYNTH_PARTITION_MODULE")
  OUTPUT="$RESULTS_DIR/partition_${PARTITION_ID}.v"
  MY_MODULES=("$SYNTH_PARTITION_MODULE")
else
  PARTITION_ID=${SYNTH_PARTITION_ID:?}
  NUM_PARTITIONS=${SYNTH_NUM_PARTITIONS:?}
  KEPT_JSON="$RESULTS_DIR/kept_modules.json"
  OUTPUT="$RESULTS_DIR/partition_${PARTITION_ID}.v"

  # Parse module list from JSON. Module names can contain '[' and ']'
  # (slang elaborates parameterized instances to names like
  # 'foo$bar.gen_tiles[0].i_tile.gen_banks[3]'), so a greedy sed regex is
  # unsafe. Module names cannot contain '"', so extracting all quoted
  # strings and skipping the first ("modules" key) is correct.
  ALL_MODULES=$(grep -oE '"[^"]+"' "$KEPT_JSON" | tail -n +2 | sed 's/"//g')

  if [ "$PARTITION_ID" = "top" ]; then
    # Top integration: synthesize the top module with every kept module
    # blackboxed.
    top_results="$RESULTS_DIR"
    # The global checkpoints hold the whole design, so every blackbox name
    # must be in them; the top's slice lacks the kept modules outside it.
    blackboxes_strict=1
    if [ "${SYNTH_TOP_SLICE:-0}" = "1" ]; then
      blackboxes_strict=0
      # The top's slice holds the kept modules it instantiates as black
      # boxes already, under the names the whole design gives them. The
      # bare names are listed only so synth.tcl takes the run for a
      # partition's; the ones the slice lacks are skipped there.
      sanitized=$(sanitize "$DESIGN_NAME")
      CHECKPOINT="$RESULTS_DIR/partition_${sanitized}_slice.rtlil"
      if [ "${SYNTH_SLICE_MEMORIES:-0}" = "1" ]; then
        memories_dir="$RESULTS_DIR/partition_${sanitized}_memories"
        if [ ! -d "$memories_dir/memories" ]; then
          echo "ERROR: no slice memories for the top $DESIGN_NAME: $memories_dir/memories" >&2
          exit 1
        fi
        top_results="$OBJECTS_DIR/partition_${sanitized}_results"
        mkdir -p "$top_results"
        ln -sfn "$(realpath "$memories_dir")/memories" "$top_results/memories"
      fi
    elif [ "${SYNTH_SKIP_KEEP:-0}" = "1" ]; then
      CHECKPOINT="$RESULTS_DIR/1_1_yosys_canonicalize.rtlil"
      # SYNTH_KEEP_MODULES carries bare names; resolve each to canonical for
      # blackboxing. Same algorithm as synth_canonicalize_module.tcl.
      # rtlil_names.py reads the checkpoint's module names, every spelling
      # yosys gives one, and stops naming any kept module it lacks.
      # shellcheck disable=SC2086
      ALL_MODULES=$("$PYTHON_EXE" "$RTLIL_NAMES_PY" "$CHECKPOINT" $ALL_MODULES)
    else
      CHECKPOINT="$RESULTS_DIR/1_1_yosys_keep.rtlil"
    fi
    mkdir -p "$OBJECTS_DIR"
    printf '%s\n' "$ALL_MODULES" > "$BLACKBOXES_FILE"
    echo "=== Synthesizing top module: $DESIGN_NAME (blackboxes: $(wc -l < "$BLACKBOXES_FILE") kept modules) ==="
    SYNTH_CHECKPOINT="$CHECKPOINT" \
    SYNTH_BLACKBOXES_FILE="$BLACKBOXES_FILE" \
    SYNTH_BLACKBOXES_STRICT="$blackboxes_strict" \
    RESULTS_DIR="$top_results" \
      run_synth "$LOG_DIR/1_2_yosys_partition_top.log"
    stat_section "$DESIGN_NAME" "$LOG_DIR/1_2_yosys_partition_top.log"
    cp "$top_results/1_2_yosys.v" "$OUTPUT"
    exit 0
  fi

  # Pick this partition's modules: index % N == partition_id. An empty
  # kept list is one empty line to `<<<`; skipped, or partition 0 ran
  # synth.sh with DESIGN_NAME="", synthesised the top, and the merge
  # wrote the top twice (once more from the top partition).
  MY_MODULES=()
  idx=0
  while IFS= read -r module; do
    [ -n "$module" ] || continue
    if (( idx % NUM_PARTITIONS == PARTITION_ID )); then
      MY_MODULES+=("$module")
    fi
    ((idx++)) || true
  done <<< "$ALL_MODULES"

  if [ ${#MY_MODULES[@]} -eq 0 ]; then
    # No modules assigned to this partition — produce empty output
    touch "$OUTPUT"
    exit 0
  fi
fi

echo "Partition $PARTITION_ID: synthesizing ${#MY_MODULES[@]} modules: ${MY_MODULES[*]}"

# Two modes, decided by whether SYNTH_KEEP_MODULES was pinned:
#
# Pinned (SYNTH_SKIP_KEEP=1): each module is synthesised from its
# dedicated per-module RTLIL slice, which has all other kept modules
# blackboxed. The slice keeps the target module under its canonical
# (slang-elaborated) name — the canonical name is in a sidecar .name
# file produced by synth_canonicalize_module.tcl, and we pass it to
# synth.tcl as DESIGN_NAME so the emitted 1_2_yosys.v keeps the
# canonical name that downstream OpenROAD parent placement expects.
# The slices exist because bazel could declare one action per name at
# analysis time.
#
# Discovered (no list): the kept modules were found by synth_keep.tcl
# inside a build action, so no per-module slice could be declared. Each
# module is synthesised from the global keep checkpoint with every other
# kept module blackboxed via SYNTH_BLACKBOXES_FILE. Names in kept_modules.json
# came out of the RTLIL, so they are already canonical. This is the
# original partition loop, before per-module slices (f3c5254) made the
# pinned mode cache-stable; it costs cache stability, not correctness.
> "$OUTPUT"  # truncate output file
for module in "${MY_MODULES[@]}"; do
  # Truncate module name in log filename to avoid filesystem limits
  log_module="${module:0:80}"
  if [ "${SYNTH_SKIP_KEEP:-0}" != "1" ]; then
    mkdir -p "$OBJECTS_DIR"
    while IFS= read -r m; do
      if [ "$m" != "$module" ]; then
        printf '%s\n' "$m"
      fi
    done <<< "$ALL_MODULES" > "$BLACKBOXES_FILE"
    echo "=== Synthesizing module: $module (from 1_1_yosys_keep.rtlil, blackboxes: $(wc -l < "$BLACKBOXES_FILE") other kept modules) ==="
    SYNTH_CHECKPOINT="$RESULTS_DIR/1_1_yosys_keep.rtlil" \
    SYNTH_BLACKBOXES_FILE="$BLACKBOXES_FILE" \
    SYNTH_BLACKBOXES_STRICT=1 \
    DESIGN_NAME="$module" \
      run_synth "$LOG_DIR/$(log_name "$log_module")"
    stat_section "$module" "$LOG_DIR/$(log_name "$log_module")"
    cat "$RESULTS_DIR/1_2_yosys.v" >> "$OUTPUT"
    continue
  fi

  sanitized=$(sanitize "$module")
  MODULE_CHECKPOINT="$RESULTS_DIR/partition_${sanitized}_canonical.rtlil"
  MODULE_NAME_FILE="$RESULTS_DIR/partition_${sanitized}_canonical.name"
  if [ ! -f "$MODULE_CHECKPOINT" ]; then
    echo "ERROR: per-module checkpoint missing: $MODULE_CHECKPOINT" >&2
    exit 1
  fi
  if [ ! -f "$MODULE_NAME_FILE" ]; then
    echo "ERROR: per-module canonical-name sidecar missing: $MODULE_NAME_FILE" >&2
    exit 1
  fi
  canonical_name=$(cat "$MODULE_NAME_FILE")
  echo "=== Synthesizing module: $module → $canonical_name (from $(basename "$MODULE_CHECKPOINT")) ==="
  # verilog_slices with AUTO_MEMORIES: synthesis reads the module's own
  # slice's memories, from the RESULTS_DIR it is given.
  module_results="$RESULTS_DIR"
  if [ "${SYNTH_SLICE_MEMORIES:-0}" = "1" ]; then
    memories_dir="$RESULTS_DIR/partition_${sanitized}_memories"
    if [ ! -d "$memories_dir/memories" ]; then
      echo "ERROR: no slice memories for kept module $module: $memories_dir/memories" >&2
      exit 1
    fi
    module_results="$OBJECTS_DIR/partition_${sanitized}_results"
    mkdir -p "$module_results"
    ln -sfn "$(realpath "$memories_dir")/memories" "$module_results/memories"
  fi
  # The module's own checkpoint lacks the design outside it, so a
  # SYNTH_BLACKBOXES name from elsewhere in the design is skipped.
  SYNTH_CHECKPOINT="$MODULE_CHECKPOINT" \
  SYNTH_BLACKBOXES_STRICT=0 \
  DESIGN_NAME="$canonical_name" \
  RESULTS_DIR="$module_results" \
    run_synth "$LOG_DIR/$(log_name "$log_module")"
  stat_section "$canonical_name" "$LOG_DIR/$(log_name "$log_module")"

  # Append this module's netlist to partition output
  cat "$module_results/1_2_yosys.v" >> "$OUTPUT"
done
