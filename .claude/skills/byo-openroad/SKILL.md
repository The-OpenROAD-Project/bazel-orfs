---
name: byo-openroad
description: >-
  Tests a local OpenROAD source change through a bazel-orfs flow stage with a bring-your-own
  (BYO) binary: build the checkout with `-c opt`, inject it via OPENROAD_EXE into a dirty-lane
  tree, and prove the swap took. Use when developing or debugging an OpenROAD C++/Tcl change
  against a real stage (place, cts, grt, route), when profiling a stage with perf, or when a
  change "isn't taking effect".
---

## Goal

When you are changing OpenROAD source and need to see the effect through a
bazel-orfs flow stage, run the flow against a binary you built directly from
your OpenROAD checkout — **bring your own OpenROAD** — rather than routing the
change through the module-graph patch mechanism.

## The two mechanisms, and why BYO wins for a debug loop

There are two ways to get a local OpenROAD change into a flow run:

1. **Patch the archive_override** — encode your `git diff` (often base64) and
   splice it into the OpenROAD `archive_override` / `git_override` in
   `MODULE.bazel` so bazel applies it at fetch time with `patch -p1`.
2. **BYO** — build openroad straight from the checkout and hand the flow that
   binary via an `OPENROAD_EXE=` override.

The patch mechanism is the right thing for the **final, carried** change (it is
reproducible and hermetic). It is the wrong thing for an **iteration loop**:

- `patch -p1` **silently rejects hunks** on context drift. The build keeps
  going, and you end up debugging a binary that does not contain your change —
  the single most expensive failure mode, because nothing tells you.
- The regenerate-diff → re-encode → swap → re-fetch → rebuild cycle is applied
  on every fetch and taxes every iteration.

BYO removes both: the working tree **is** the source, so there is nothing to
re-encode and nothing to silently reject.

## Prove the swap before you trust it

BYO removes the silent-reject failure, it does not remove the *silently wrong
binary* failure — a stale build, a wrong path, or a rebuild that did not happen
all leave you measuring one binary twice. Before any long run, execute a cheap
in-tree regression whose goldens your change moves, once per binary, and diff
the two outputs:

```bash
cd openroad/<tool>/test
for arm in a b; do "$ARM_A_OR_B/openroad" -no_init -exit <test>.tcl > $arm.log; done
diff a.log b.log     # identical output means the swap did not take
```

Seconds of work, and it converts the most expensive failure mode into an
immediate one.

## A `.odb` freezes the cell masters — a library change cannot be a runtime override

`load_design` on a `.odb` calls `read_db`, **not** `read_lef`: the master set
was fixed when the design was floorplanned. So handing a later stage a different
library selection does not give the tools new cells to use.

The failure is completely silent. Setting `ASAP7_USE_VT="RVT LVT SLVT"` on a run
over a pre-built ODB reads all fifteen liberty files without complaint and adds
**zero** masters — measured as RVT 202 liberty cells / 212 db masters, LVT 202 /
**0**, SLVT 202 / **0**. The resizer cannot instantiate a cell with no master,
so `hasVtSwapCells()` stays false, `VtSwapMove` never enters the sequence, and
the run finishes with bit-identical results and no diagnostic of any kind.

**Count masters, not liberty cells**, when checking whether a library actually
arrived:

```tcl
foreach lib [[ord::get_db] getLibs] { foreach m [$lib getMasters] { ... } }
```

A library variant is a whole flow from synthesis onward — in ORFS, a sibling
design directory.

## The BYO loop

The openroad binary is a tool input to every ORFS stage action, so a
change routed through the flow rebuilds every stage per edit. Hold the
inputs fixed and swap the binary instead:

```bash
# 1. Freeze the stage's inputs once, from a cached build made with the
#    unpatched binary (dirty-lane skill): a cache hit, minutes.
bazelisk run @bazel-orfs//:dirty -- start //<project>:<module> <stage>

# 2. Build openroad from your checkout (the working tree is the source),
#    optimized. Only the changed module recompiles.
cd /path/to/OpenROAD
bazelisk build -c opt //:openroad   # bazel only -- see below

# 3. Run just that stage with your binary. Point at the binary where it
#    was built: it needs the adjacent .runfiles, so do not copy the ELF.
export OPENROAD_EXE="$(readlink -f bazel-out/k8-opt/bin/openroad)"
tmp/<project>/<module>/make do-<substep> NUM_CORES=<N>
```

A caller-supplied `OPENROAD_EXE` wins over the pinned binary. With the
change carried in `MODULE.bazel` instead, build `@openroad//:openroad`
here; the binary is then `bazel-out/k8-opt/bin/external/openroad+/openroad`.

**Build it with `-c opt`.** A flow stage runs OpenROAD from the exec
configuration, which compiles optimized (`--host_compilation_mode`
defaults to `opt`). A plain `bazelisk build //:openroad` builds in the
target configuration, `fastbuild` by default: unoptimized, several times
slower, and free to round floating point differently (FMA contraction),
so the stage it runs is neither as fast nor quite the same as the flow's.
An XSTile global placement on such a binary took 16 h where the flow's
took 4.6 h, and the difference was first read as the cost of the change
under test. The path says which you have: `k8-opt`, not `k8-fastbuild`.
Do not put `-c opt` in `.bazelrc` instead: the compilation mode is in
every target-configuration output path, so it would re-key every flow
stage of every design.

**Time one stage before trusting a runtime difference.** Run the same
stage on the same input with the flow's own binary and with yours, the
change switched off; the two should take about the same time. Minutes of
checking against hours of misreading.

**Building with CMake is VERBOTEN, and the guard blocks it.** Not a style
preference: a cmake build uses whatever compiler, flags and system libraries
the machine happens to have, while the flow's binary comes from the pinned
hermetic bazel toolchain. Swap one for the other and the binary under test is
no longer the binary the flow builds, so every number measured with it is
measuring the toolchain as much as the change -- silently, because it still
runs and still produces plausible output. `bazelisk build -c opt //:openroad`
in the checkout, or `bazelisk build -c opt @openroad//:openroad` here.

A raw `git clone` of OpenROAD will NOT build: the GitHub tarball and a
blobless clone both arrive without `openroad/sta` and `third-party/abc`. bazel-orfs
vendors those in the `@openroad` `archive_override`'s `patch_cmds`, which is
the other reason to build through this repository rather than beside it.

The ODB is compatible across the two binaries as long as your checkout and the
flow's pinned OpenROAD share a base revision. A newer binary reads an older
ODB, so upstream's tip can run on the pinned flow's checkpoint; an older one
stops with "incompatible database schema revision".

## Where the time goes: `perf` on one stage

The same loop answers "where does this stage spend its time", on the flow's
exact inputs:

```bash
cd tmp/<package>/<module>            # the @bazel-orfs//:dirty tree
perf record -F 99 --call-graph dwarf -o perf.data -- ./make do-<substep>
perf report -i perf.data --stdio --no-children | head -60
```

`perf record` follows the child processes, so it profiles the openroad that
`make` starts. A `-c opt` binary keeps its symbols; `--call-graph dwarf`
unwinds it without frame pointers, at the cost of a large `perf.data`, so
profile one substep, not a whole stage chain. Profile the flow's own binary
the same way before reading a hot spot as the cost of a change.

## Three-tier test loop — climb only as far as you must

Pick the cheapest tier that can reproduce what you are chasing; escalate only
when it cannot:

1. **Pure unit gtest (sub-second).** A dependency-free kernel test on the
   algorithm/math you changed. No STA, no ODB, no relink of the tool library.
   This catches most logic errors in milliseconds.
2. **In-checkout regression test (seconds).** OpenROAD ships `//openroad/<tool>/test:*`
   targets — real STA on a tiny design. These are maintained and need **no**
   `OPENROAD_EXE` plumbing, so for anything they cover, prefer them over BYO.
3. **Flow-level BYO run (minutes+).** The full ORFS stage on a real design with
   your BYO binary — the final confirm. BYO earns its setup cost only here, for
   loops the wired tests in tiers 1–2 cannot reach (e.g. a specific placed ODB).

## The real fix: make a rejected patch LOUD

The root hazard is that `patch -p1` returns nonzero on a reject but the build
swallows it. Whatever your carry mechanism, make a mis-applied patch **fail the
build hard** rather than masquerade as a working binary:

- check the `patch` exit status and abort the build on nonzero, **or**
- add a post-patch sentinel: grep the patched file for a known unique line from
  your patch and fail if it is absent.

A loud patch failure turns the worst BYO-motivating failure mode (a silent
no-op binary) into an immediate, obvious build error — at which point the patch
path is safe for iteration too.
