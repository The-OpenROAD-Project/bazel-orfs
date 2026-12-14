---
name: dirty-lane
description: >-
  Iterates on an unsolved flow problem in a plain tree with ORFS's make, the .tcl scripts and
  the openroad executable (`bazelisk run @bazel-orfs//:dirty -- start <flow> <stage>`, `next`,
  `status`, `archive`): minutes per change, at the price of untracked dependencies and results
  that never reach the Bazel cache. Says when a number from the lane is usable. Use when
  iterating on a stage's settings or scripts, when deploying a stage to debug or profile it, or
  before quoting a number from a deployed tree.
---

Solved problems are hermetic and never change; unsolved problems need a workbench. The dirty lane is the workbench: a flow's stages in one tree, run by hand with ORFS's own `make`, the `.tcl` scripts and the `openroad` executable. Hack, look at things directly, get an `.odb` or `.sdc` however you can, run a downstream stage on it, re-run, borrow pieces from anywhere, swap in your own OpenROAD, and get through the flow by any means necessary. Once you know the answer, plug it in as a setting, a script or a carried patch and build it hermetically; git records it as if it had been right the first time.

During bring-up the lane turns an hour of rebuilds per change into minutes, because nothing downstream is rebuilt behind your back. It also gives up what Bazel guarantees, and this skill says what it gives up and when that matters.

## First, which machine does the work

Remote execution builds; the lane looks. Before choosing between a lane and a Bazel target, look at where the work will run and what the question needs. A lane runs every stage by hand on this machine; a Bazel action runs wherever the user's configuration sends it.

```sh
# Is remote execution configured (~/.bazelrc, a workspace .bazelrc, ...)?
# Prints the flag names only; the values are the user's and stay local.
bazelisk info --announce_rc release 2>&1 \
  | grep -o -- '--remote_executor[^ ]*' | sed 's/=.*//' | sort -u
```

- **Remote execution is for results.** A stage target, a flow variant, a `manual` target a study builds: the actions run on the executor, not on a laptop or a weak workstation that a few OpenROAD runs would swamp, and the results land in the cache, where the next arm, the next machine and the next session reuse them.
- **Remote execution cannot be observed.** No `perf record`, no gdb on the live process, no `/proc`, no look at the tree or the log while the action runs. Do not instrument remote actions to get that view (a wrapper, an extra output, a `perf` baked into the action, a round trip per question): it is cruft in the build and a long turnaround for every look, and the lane gives the view for free.
- **The lane is local, and is for two things:** examining the running process in detail (`perf record --call-graph dwarf -p <pid>`, `perf top`, gdb, the log as it grows), and cutting turnaround by ignoring dependencies (re-run one stage on frozen inputs without re-keying everything downstream).
- **Combine them.** With remote execution configured, `start` and `next` build every input the lane needs (synthesis, earlier stages, generated files) on the executor; only the stages run by hand run here.
- **Keep the local load small.** Prefer a toy version of the problem: the smallest design that still shows the behaviour, so a local run takes minutes and fits in memory (`fixed-turnaround`, `scale-to-memory`). Sometimes there is nothing for it and only the full design shows the behaviour; then a powerful local machine is required. Say so, and do not swamp a weak one.

## The lane

```sh
# Bazel builds everything floorplan needs (synthesis) and installs it,
# with floorplan's scripts, in one tree per flow: tmp/<package>/<flow>.
bazelisk run @bazel-orfs//:dirty -- start //test:lb_32x128 floorplan
#   next: tmp/test/lb_32x128/make do-floorplan

tmp/test/lb_32x128/make do-floorplan     # edit _main/config.mk or scripts, re-run

# Carry on in the same tree: place's scripts and config, and the
# floorplan you made, untouched.
bazelisk run @bazel-orfs//:dirty -- next place
tmp/test/lb_32x128/make do-place

# Where each result came from, and which settings were edited.
bazelisk run @bazel-orfs//:dirty -- status
```

- `start <flow> <stage>` refuses to replace a tree; `--fresh` replaces it, `--dir` puts a second one beside it, `--variant` picks a flow variant. A stage target's label (`//test:lb_32x128_place`) works in place of `<flow> <stage>`.
- `next <stage>` never overwrites an earlier stage's result in the tree. It refuses when the tree lacks one (`results/` only: an earlier stage's logs and reports are not installed, since Bazel's would describe a different run). It installs the stage's own `config.mk`, keeping an edited one as `config.mk.<stage>`: each stage runs with its own variables, as in the build (the deployed-tree guard in `make.tpl` says why).
- The tree's `make` runs only its current stage's targets; synthesis is `do-yosys-canonicalize do-yosys <RESULTS_DIR>/1_2_yosys.sdc do-1_synth`, which `start` prints. A design that Bazel synthesises on its parallel path (`SYNTH_NUM_PARTITIONS`) gets a serial synthesis in the tree, which can differ or fail; start such a lane at floorplan.
- `OPENROAD_EXE=/path/to/openroad <tree>/make do-<stage>` runs a binary of your own (`/byo-openroad`).
- `archive <flow> <stage> <file.tar.gz>` is the self-contained reproducer (`/untar-and-run-report`).
- Building `@bazel-orfs//:dirty` is instant, and `start` builds only the stage target's output groups: the same actions, keys and cache entries as a plain `bazel build`, so after a finished build nothing re-runs.

## What the lane gives up

- **Dependencies are not respected.** An edit to floorplan's settings does not invalidate the place you already ran; re-running it is your job. A workspace script edited in the tree is a copy; `next` refreshes the stage's scripts from the workspace. Another repository's files, ORFS's `flow/scripts` among them, are symlinks into Bazel's shared repository cache: an edit in place changes them for every tree and every later build. Replace the link with a copy first (`cp --remove-destination "$(readlink -f f)" f`).
- **A later stage's inputs come from Bazel's view of the flow.** When `next <stage>` needs something generated from an earlier stage (a planner's `MACRO_PLACEMENT_TCL`, an `orfs_arguments` file), Bazel builds it from its own earlier stages, not from the ones you ran by hand.
- **Nothing in the tree reaches the Bazel cache.** There is no way to inject a lane result into it; a clean build recomputes every stage.

## Using a number from the lane

Perfection is the enemy of the good. When a clean build takes hours, a lane number with its caveat can be worth more than no number:

- when there is no time to re-run; or
- when the risk that the lane's shortcuts moved the result is judged low;
- and a fresh build from scratch will come soon enough anyway as the project proceeds.

Write the caveat beside the number, in the same words wherever it goes (PR, README, `kpi.json` note): *from a dirty lane, not a clean build*, and which stages were run by hand. `status` prints both. The next clean build confirms or replaces the number.

## When the lane is not enough

- Two arms of an A/B, unless both ran in the lane the same way.
- A number a decision rests on, that the next clean build will not revisit soon.
- When the tree's history (which stages ran with what) is no longer certain: `status` is the record, and a hand edit outside `make` is not in it.
- When a setting has settled: it moves into the BUILD file.

## Leaving the lane: wrap it up

Move the settled edits into the flow's BUILD file and sources, then `bazel build`. The tree is not reused; `start --fresh` makes a new one from the build.

## Beside a scheduled build

A dirty-lane run holds memory that `orfs_schedule()`'s budget does not see, and the schedule can lay out a tree per unit to hack one stage of several units at once (`bazelisk run //<pkg>:build -- --dirty <stage>`): `scale-to-memory`.
