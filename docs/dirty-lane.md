# The dirty lane

Solved problems are hermetic and never change; unsolved problems need a
workbench. Everything here runs an ORFS stage *outside* the Bazel
sandbox, in a plain directory under `tmp/`, with ORFS's own `make`, the
`.tcl` scripts and the `openroad` executable: edit Tcl, re-run one
substep, pull an `.odb` or `.sdc` out of a run and test a downstream
stage on it, or point the flow at a locally built ORFS or OpenROAD.
Once you know the answer, put it in the flow's BUILD file, a script or
a carried patch and build it hermetically. The
[README](../README.md) says why.

Start from a working `bazelisk build` of the stage you want to poke at.
Command lines use `//test:...` targets from a clone of this repository;
substitute your own design's targets.

## Use the local flow

The local flow lets you build with a locally compiled [ORFS](https://openroad-flow-scripts.readthedocs.io/en/latest/user/UserGuide.html) instead of the pre-built ORFS image.

1. Source `env.sh` of your local ORFS installation or set the `FLOW_HOME` environment variable:

   ```bash
   source <ORFS_path>/env.sh
   # Or
   export FLOW_HOME=<ORFS_path>/flow
   ```

2. Initialize dependencies and run the stage:

   ```bash
   # Install the synthesis stage's inputs and scripts
   bazelisk run //:dirty -- start //test:L1MetadataArray synth

   # Build synthesis using local ORFS (start prints this line)
   tmp/test/L1MetadataArray/make do-yosys-canonicalize do-yosys <results>/1_2_yosys.sdc do-1_synth

   # Carry on into floorplan in the same tree, on the synthesis just run
   bazelisk run //:dirty -- next floorplan

   # Build floorplan
   tmp/test/L1MetadataArray/make do-floorplan
   ```

> **NOTE:** The synthesis stage requires `do-yosys-canonicalize` and `do-yosys` to be completed before `do-1_synth`. These steps generate the required `.rtlil` file. `start` prints the exact line, with the results directory filled in.

> **NOTE:** If `FLOW_HOME` is not set and `env.sh` is not sourced, `make do-<stage>` uses the ORFS from [MODULE.bazel](../MODULE.bazel) by default.

> **NOTE:** There is one tree per flow, by default `tmp/<package>/<flow>[_<variant>]/` under the workspace root (e.g. `tmp/sram/sdq_17x64/` for `//sram:sdq_17x64`); `tmp/` must be in `.gitignore` and `.bazelignore`. `start` refuses to replace an existing tree unless given `--fresh`.
>
> To choose the directory, pass `--dir`:
>
> ```bash
> bazelisk run //:dirty -- start <flow> <stage> --dir tmp/my_tree
> ```
>
> A relative directory is relative to where you ran `bazelisk run`.
>
> This is useful on systems where `/tmp` is small or when you want to place the build artifacts in a specific location.

The four commands of `//:dirty`:

```bash
bazelisk run //:dirty -- start   <flow> <stage> [--dir D] [--variant V] [--fresh]
bazelisk run //:dirty -- next    <stage>        [--dir D]
bazelisk run //:dirty -- status                 [--dir D]
bazelisk run //:dirty -- archive <flow> <stage> <file.tar.gz> [--variant V]
bazelisk run //:dirty -- gui     <flow> <stage> <file.odb>    [--dir D] [VAR=value ...]
```

`<flow>` is the flow's label (`//test:lb_32x128`); a stage target's label
(`//test:lb_32x128_place`) is accepted in place of `<flow> <stage>`.

- `start` builds everything the stage needs (every earlier stage) and
  installs it, with the stage's scripts, in the tree, then prints the
  command that runs the stage.
- `next <stage>` adds that stage's scripts and `config.mk` to the same
  tree and never overwrites the earlier results already there, so a stage
  run by hand carries on into the next. It builds no stage, and refuses
  if the earlier stage's results are not in the tree yet.
- `status` says which stages' results came from Bazel and which were run
  by hand, and which `config.mk` settings were edited.
- `archive` writes a self-contained reproducer `.tar.gz` (the stage
  target's `deps` output group).
- `gui` serves an ODB from anywhere, its `.sdc` beside it, in the
  odb-debug daemon with the stage's environment, building no stage
  (the `deps_env` output group) in a tree of its own,
  `tmp/<package>/<flow>_<stage>_gui`: for a stage whose results are not
  cached here ([tools/odb_debug/README.md](../tools/odb_debug/README.md)).

Building `//:dirty` itself is instant; `start` builds only output groups
of the stage target, the same actions a plain build caches, so after a
finished build nothing re-runs. Iterating stage by stage this way is the
dirty lane: [`.claude/skills/dirty-lane/SKILL.md`](../.claude/skills/dirty-lane/SKILL.md).

## A deployed tree runs its own stage, and only that

After `start <flow> floorplan`, `tmp/.../<flow>/make do-floorplan` is the
tree's purpose. `make do-place` in the same tree is refused (exit 2), as
are the place sub-steps (`do-3_3_place_gp`, ...) and any other stage's
targets; the message names the stage the tree was deployed for. To move
on, `bazelisk run //:dirty -- next place` installs place's scripts and
`config.mk` in the tree, and its `make` then runs place. Bare stage names
(`place`, `floorplan`) were already refused, because they let ORFS rebuild
upstream stages from inputs bazel never gave the tree.

Why the tree cannot simply carry every stage's variables, so this is not
relitigated: bazel scopes a stage's `config.mk` to that stage's variables
because the file is an input of the stage's action and therefore part of
its cache key; a CTS knob must not re-run the floorplan. The deployed tree
ships that same config, so a later stage run in it gets ORFS defaults for
every variable the design set for that stage, silently. Shipping the
union instead does not work in general: a stage's config is built from the
previous stage's argument set plus its own `orfs_arguments`, and an
`orfs_arguments` target can be generated by an action from an earlier
stage's outputs. Those variables exist only after the earlier stages have
run in bazel; a union taken at deploy time carries the static ones and
drops the generated ones without a word. It works for a simple flow and
fails in exactly the complicated flows where the shortcut is most
tempting.

Two ORFS make-target facts that bite in a deployed tree: `do-<stage>`
(`do-place`, `do-cts`, ...) runs every sub-step of the stage again,
unconditionally, so after a hand-run `do-3_5_place_dp` the way to assemble
`3_place.odb` is `do-3_place`, not `do-place`; and a `do-<sub-step>` never
checks that its inputs are current, which is the point of it.

`ORFS_DEPLOY_ANY_STAGE=1` in the environment turns the refusal into a
warning, for the caller who accepts that the log, not the tree, records
what ran.

The tree carries what it can of that later stage's configuration: the
values the build gives it that are literal strings. The hatch applies
them, prints which it applied and which of yours it kept, and
`ORFS_DEPLOY_LATER_VARS=0` turns them off. This is not the union the
fence above refuses. A value naming a file resolves against the build's
directories, and one an earlier stage produces does not exist until that
stage runs, so both of those stay yours to supply
(`./make DETAIL_PLACEMENT_ARGS=... do-place`). It is the part that can
travel, and without it the hatch ran later stages on the platform's
defaults: a study routed to M7 with a 0.25 layer adjustment for a week
because the flow said M9 and 0.18 and the tree never heard.

Any make target of the tree's stage runs through the tree's `make`:

```bash
bazelisk run //:dirty -- start <flow> <stage>
tmp/<pkg>/<flow>/make <make args...>
```

## Parallel local builds

Trees of different flows are independent and can run in parallel:

```bash
# Deploy and build two independent designs in parallel
bazelisk run //:dirty -- start //test:tag_array_64x184 synth
bazelisk run //:dirty -- start //test:lb_32x128 synth

# Run synthesis in parallel (each in its own directory)
tmp/test/tag_array_64x184/make do-yosys-canonicalize do-yosys <results>/1_2_yosys.sdc do-1_synth &
tmp/test/lb_32x128/make do-yosys-canonicalize do-yosys <results>/1_2_yosys.sdc do-1_synth &
wait
```

To have Bazel's results for several stages of one design side by side,
give each its own `--dir`:

```bash
for stage in floorplan place; do
  bazelisk run //:dirty -- start //test:L1MetadataArray $stage --dir tmp/L1_$stage
done

# Now iterate on either stage without re-deploying
tmp/L1_floorplan/make do-floorplan
tmp/L1_place/make do-place
```

> **NOTE:** `start` runs Bazel, so run the `start` commands one after another;
> the `make` commands in different trees can run in parallel.

## Substep targets

Each ORFS stage runs multiple substeps internally — e.g., the `place` stage
runs global placement, IO placement, resizing, and detailed placement as a
single Bazel action via `do-place`. You can run individual substeps by
passing the substep name to the tree's `make`:

```bash
# Deploy place artifacts and run only the resizing substep
bazelisk run //:dirty -- start //coralnpu:CoreMiniAxi place
tmp/coralnpu/CoreMiniAxi/make do-3_4_place_resized

# Open the GUI (the web viewer) to inspect: it prints a link
tmp/coralnpu/CoreMiniAxi/make gui_place

# After editing BUILD, re-deploy and re-run
bazelisk run //:dirty -- start //coralnpu:CoreMiniAxi place --fresh
tmp/coralnpu/CoreMiniAxi/make do-3_4_place_resized
```

`start` builds all preceding stages (synth, floorplan, place)
automatically, so you never need to manually build the dependency chain.

### Available substeps per stage

| Stage | Substeps |
|-------|----------|
| floorplan | `2_1_floorplan`, `2_2_floorplan_macro`, `2_3_floorplan_tapcell`, `2_4_floorplan_pdn` |
| place | `3_1_place_gp_skip_io`, `3_2_place_iop`, `3_3_place_gp`, `3_4_place_resized`, `3_5_place_dp` |
| cts | `4_1_cts` |
| grt | `5_1_grt` |
| route | `5_2_route`, `5_3_fillcell` |
| final | `6_1_merge`, `6_report` |

Substep names are defined once in `STAGE_SUBSTEPS` in `private/stages.bzl` —
the single source of truth from which log and JSON file names in stage rules
are derived.

> **NOTE:** The synth stage is not listed above because it uses a different
> execution model (Yosys, not OpenROAD). Synth has two internal operations
> (`1_1_yosys_canonicalize` and `1_2_yosys`) but they are handled as a
> single Bazel action with built-in dependency checking via `.rtlil`
> canonicalization.

### Caching substep intermediates (`substeps = True`)

By default, stage actions only declare the final `.odb` as a Bazel output.
Intermediate substep `.odb` files are produced by make but not captured —
they vanish with the sandbox.

With `substeps = True`, each intermediate `.odb` is declared as an
additional action output in a per-substep output group (e.g.
`substep_2_1_floorplan`, `substep_3_4_place_resized`). This means:

- **Shared cache**: one developer (or CI) builds the stage, all
  intermediates go to the remote cache. Another developer can pull a
  specific substep's `.odb` instantly.
- **On-demand access**: `bazel build --output_groups=substep_3_3_place_gp //target`
  fetches just that intermediate from cache.
- **No target explosion**: all intermediates are output groups on the
  existing stage target, not separate targets.

```python
orfs_flow(
    name = "MyDesign",
    verilog_files = [...],
    substeps = True,  # capture intermediate .odb files
)
```

`substeps = False` (default) keeps the cache footprint minimal — enable it
for designs under active development where substep-level debugging benefits
from shared caching.

> **NOTE:** ORFS could grow a metadata file (beyond `variables.yaml`) that
> lists substep names, their scripts, and dependencies. This would make
> `STAGE_SUBSTEPS` truly derived from ORFS rather than maintained as a copy
> in bazel-orfs.

### Common `//:dirty` workflows

| I want to... | Command |
|---|---|
| Deploy a stage | `bazelisk run //:dirty -- start <flow> <stage>` |
| Run a single substep | `tmp/<pkg>/<flow>/make do-<substep>` |
| View result in the GUI (the web viewer, a token link over a VPN) | `tmp/<pkg>/<flow>/make gui_<stage>` |
| Run arbitrary make targets | `tmp/<pkg>/<flow>/make <make args...>` |
| Edit Tcl scripts and re-run without Bazel | `tmp/<pkg>/<flow>/make do-<substep>` |
| Carry a hand-run stage into the next | `bazelisk run //:dirty -- next <stage>` |
| See what in the tree was run by hand | `bazelisk run //:dirty -- status` |
| Create a reproducer archive | `bazelisk run //:dirty -- archive <flow> <stage> <file.tar.gz>` |
| Create a `make issue` archive | `start <flow> <stage>`, then `tmp/.../make <stage>_issue` |
| Use a local ORFS installation | `tmp/<pkg>/<flow>/make do-<stage>` with `FLOW_HOME` set |
| Use a locally built openroad | `OPENROAD_EXE=/path/to/openroad tmp/<pkg>/<flow>/make do-<stage>` |
| Run `make bash` for interactive debugging | `tmp/<pkg>/<flow>/make bash` |

## A parent without waiting for its blocks

A parent's stages read each macro's abstract, so a parent lane waits for
every block flow. `orfs_flow(macro_view = "mock")`, or
`DIRTY_BUILD_OPTS=--@bazel-orfs//:macro_view=mock` for one lane, reads
each `orfs_macro_tiers` macro as its ports instead
(`private/macro_views.bzl`).

- Synthesis needs only a macro's ports; a yosys blackbox
  (`SYNTH_BLACKBOXES`) would do there.
- From floorplan on, OpenROAD links and places every instance: each macro
  needs a master with an outline and pins (the planned LEF) and a liberty
  cell, which may have no arcs, for STA to link. A blackbox gives neither,
  and the flow stops at floorplan.
- The ports-only liberty on the planned LEF is the smallest view that takes
  the parent through floorplan, place, CTS and global route without
  waiting for any block.
- What it cannot tell: boundary timing, unconstrained without arcs, and
  each block's clock insertion latency. Those need the `synth` or `real`
  tier.
- Mock is also the faster build wherever that loss does not change a
  decision, while the parent is still far from its target period, say: a
  real liberty's boundary timing would not change what is being decided.
  Use mock while the parent's problems are bigger than its blocks'
  boundary timing, `synth` or `real` once they are not.

## Use remote caching for instant reverts

If remote caching is enabled for Bazel, reverting a change and rebuilding completes instantaneously because the artifact already exists:

```bash
# Revert the change
git restore test/BUILD

# Rebuild — instant cache hit
bazel run //test:tag_array_64x184_floorplan gui_floorplan
```
