# Shrinking a reproducer: whittle.py, DEF, minimal LEF and liberty

Steps to take a failing `.odb` and `bug.tcl` down to text files of tens of
lines. For a hang or a race, read the `openroad-debug` skill's
`reference-reproducer.md` (§7) first: a timeout is not an error string,
and a pure race does not whittle.

## 1. Whittle the .odb

`whittle.py` (OpenROAD's `etc/whittle.py`) cuts instances, then nets,
keeping each cut after which the error still appears:

```bash
set -o pipefail
python3 tmp/OpenROAD/etc/whittle.py \
  --base_db_path input.odb \
  --error_string "<ERROR_STRING>" \
  --step "bash -o pipefail -c '<OPENROAD_PATH> -no_init -threads 1 -exit bug.tcl 2>&1 | tee step.log'" \
  --persistence 4 \
  --use_stdout \
  --dump_def 2>&1 | tee whittle.log
```

Follow it with `tail -f whittle.log`, or `tail -f step.log` for one step.

- `openroad` must be on `PATH` (whittle reads ODB counts with it):
  `PATH="$(realpath tmp/OpenROAD/bazel-bin):$PATH"`. Never install it
  under `~/.local/bin/`.
- Absolute paths for `--base_db_path` and inside `--step`: whittle
  changes directory.
- The `--step` command must exit nonzero and print the error string;
  `--use_stdout` when the error goes to stdout.
- `chmod u+w *.odb` first: bazel outputs are read-only.
- Whittle renames the input to `whittle_base_original_<name>.odb` and
  leaves the result in `whittle_base_result_<name>.odb`; `--dump_def`
  writes a DEF beside the ODB at each step.
- Do not pipe whittle through `tail`; `tee` with `pipefail`.
- Persistence follows the design: 3 to 4 to start, 6 pays on a 1 M-cell
  design, a 1 K-cell design needs no more than 3. Hundreds of iterations
  with no reduction mean the remaining instances are all needed: stop and
  move on to the LEF and liberty. A second pass over the result sometimes
  finds more.

Keep the intent of the bug. The goal is not the smallest case that prints
the error string but the smallest that reproduces the idiomatic problem:
if the bug is "OBS covers pin at die edge", the whittled case still has
that OBS and pin geometry. Check afterwards that the root cause is the
same.

## 2. Convert the .odb to DEF

DEF is text and can go in the patch:

```tcl
read_lef platform.lef
read_db whittled.odb
write_def whittled.def
```

## 3. Minimise the LEF and liberty

Read the OpenROAD source for what the failing command actually parses
rather than guessing which LEF sections are required.

1. List the cells left in the whittled DEF.
2. Keep only those `MACRO` definitions from the cell LEF.
3. Keep only the `LAYER`, `VIA` and `VIARULE` sections that are used.
4. Drop the liberty entirely if the failing command needs no timing.
5. Test after each removal; binary-search for what is needed.

## 4. Rebuild bug.tcl on the text files

```tcl
read_lef platform_minimal.lef
read_lef macro_minimal.lef  ;# if needed
read_def whittled.def
# ... the command(s) that trigger the error
```

Verify the error still reproduces.

## Under gdb

Worth it only when the affected module recompiles in under 5 minutes:

```bash
cd tmp/OpenROAD
bazelisk build //:openroad
gdb --args bazel-bin/openroad -no_init -threads 1 -exit bug.tcl
```
