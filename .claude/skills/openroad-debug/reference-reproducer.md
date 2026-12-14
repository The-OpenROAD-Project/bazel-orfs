# Reproducer shape, and whittling a hang or a race

Section numbers (§) are `SKILL.md`'s.

## 6. Reproducer shape: self-contained tcl + bring-your-own-openroad

Do **not** make the reproducer drive the `make` wrapper or depend on exported
env vars — the maintainer won't have that, and they want to run it under a
debugger. Instead:

- **`repro.tcl` locates its own inputs**, so `openroad repro.tcl` works from
  anywhere with no setup:
  ```tcl
  set RF [file dirname [file normalize [info script]]]   ;# the @bazel-orfs//:dirty tree (or untarred archive) root
  sta::set_thread_count 32   ;# the one knob; edit to change (some bugs need many threads)
  read_liberty $RF/.../*.lib ; read_db -hier $RF/.../<prev>.odb ; read_sdc $RF/.../*.sdc
  source $RF/.../setRC.tcl ; estimate_parasitics -placement ; sta::find_timing
  ```
  List the `read_liberty` lines explicitly (the exact set from the failing
  log) — don't glob a whole NLDM dir or you'll pull duplicate date-stamped
  corners. Bundle the staged files (libs, ODB, SDC, setRC) from the
  `@bazel-orfs//:dirty` tree; the maintainer supplies the binary.
- **`run.sh` is short and readable** — takes the openroad path, loops,
  reports the first hang (this is where the reproducer supplies the timeout
  the harness used to own, §1):
  ```bash
  #!/usr/bin/env bash
  set -u
  openroad=${1:?usage: ./run.sh /path/to/openroad}
  [ -x "$openroad" ] || { echo "not executable: $openroad"; exit 2; }
  cd "$(dirname "$0")"; mkdir -p logs
  for i in $(seq 1 10); do
    echo "run $i ..."
    timeout 420 "$openroad" -exit -no_init -no_splash repro.tcl >"logs/run_$i.log" 2>&1
    [ $? -eq 124 ] && { echo "HANG on run $i (log: logs/run_$i.log)"; exit 0; }
  done
  echo "no hang in 10 runs — intermittent, run again"; exit 1
  ```
- `chmod +x run.sh` **before** packaging. Tarball as `.tar.gz`.
- **Do NOT ship the openroad binary in a bring-your-own reproducer.** A
  `@bazel-orfs//:dirty` tree or archive ships the pinned openroad (§3, for local staging), so when you
  package a bundle from one **strip `openroad+/openroad`
  first**: it's hundreds of MB of dead weight and muddies which binary is
  under test. Make `run.sh` take the openroad path as a *required* arg — no
  bundled default. (When the bundle drives the ORFS `make` wrapper, pass it as
  `OPENROAD_EXE=<path>` — §4.)
- Include a `diagnostics/` dir (perf data + a short writeup) so the deep
  evidence travels with the tarball, keeping the issue body lean.

## 7. Minimize with whittle.py — carefully for intermittent bugs

`whittle.py` (in the OpenROAD tree, `etc/whittle.py`) delta-debugs an `.odb`
by cutting instances then nets, re-running `--step` and keeping cuts where
`--error_string` still appears in the output. See `/openroad-issue` step 4
for the standard flow and flags. The nuances that matter for a *hang* or a
*race*:

- **A timeout does NOT count as the error** (whittle just breaks and returns
  "not found"). For a hang, the step must turn the hang into the string
  itself — run openroad under an internal `timeout` and `echo` a sentinel on
  exit 124; pass `--error_string SENTINEL --use_stdout`:
  ```bash
  # whittle_step.sh — emit sentinel when openroad hangs
  timeout 180 "$OPENROAD_EXE" -no_init -threads 32 -exit repro_whittle.tcl 2>&1
  [ $? -eq 124 ] && echo "WHITTLE_HANG_DETECTED"
  ```
  ```bash
  python3 etc/whittle.py --base_db_path <prev>.odb --error_string WHITTLE_HANG_DETECTED \
    --step ./whittle_step.sh --persistence 1 --multiplier 1 --use_stdout --timeout 700
  ```
- **A missed reproduction only makes whittle keep *more* of the design** (the
  safe direction).
- **A pure parallel race usually will not whittle at all.** If the `-threads 1`
  test (§2) showed a livelock/race (single-threaded completes, only the
  threaded run hangs), whittle has no deterministic per-cut signal: cuts that
  keep the bug fail to hang within the repeat budget and get reverted, so it
  oscillates and never reduces. Don't burn hours on it. Ship the full-size
  ODB reproducer — for a flaky bug a large *reliable* repro beats a tiny one
  that fires 1-in-20 — and let the `-threads 1`-vs-`N` contrast + perf hotspot
  + a TSAN pointer do the work in the issue. Whittle only when the failure is
  *deterministic* (crash/assert/`-threads 1` hang with a stable
  `--error_string`): then use coarse settings and stop the moment the hit rate
  drops.
