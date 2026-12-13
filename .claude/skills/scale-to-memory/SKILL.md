---
name: scale-to-memory
description: >-
  Build a design's macros and parent scaled to this machine's memory with orfs_schedule()
  (bazelisk run //<pkg>:build), the bazel-orfs scheduler at home: write the first
  resources.json from a qualitative reading of the design and a fast (minutes) per-instance
  estimate, show the waves with --plan-only, run under a memory scope with swap as a
  backstop, and commit the measured refreshes; or run one stage of several units side by
  side in dirty-lane trees within the budget (--dirty STAGE). Use when a design has more than one hardened
  macro, when a build would run several large flows at once, when resources.json is missing
  or a run says it was updated, or before any multi-hour build on a shared workstation.
---

# scale-to-memory

`orfs_schedule()` (docs/schedule.md) packs a design's macro flows into
waves that fit free memory and runs the parent alone, last. It reads
`resources.json` beside the design's `BUILD` file. You write the first
one; runs measure and refresh it.

## No resources.json: write it, in minutes

The runner stops without one. Do not run a serial measuring build to
make it: assess.

1. **Qualitative (seconds).** Read the `orfs_schedule()` call and the
   flows it names. Which units are macros, which the parent, what nests
   (a register-file macro is built before the block that reads it: list
   it as its own schedule or build it first), what is already cached
   (`cache-miss` skill: a cached unit costs nothing to "build").
2. **Quantitative (minutes).** Get each unit's instance count from the
   cheapest artifact that exists: the synthesis report
   (`reports/<platform>/<unit>/<variant>/synth_stat.txt`, the cell
   count) or a floorplan's instance count. Build `<unit>_synth` if
   nothing is cached; synthesis is the cheapest stage. Multiply by the
   factors below, per stage.
3. **Write** each entry with `"source": "estimated"` and a `basis`
   ("1.1 M cells x 33 kB at grt"), the commit and the date.
4. **Show** `bazelisk run //<pkg>:build -- --plan-only` and check the
   waves make sense before building.

### Per-instance factors (asap7, ORFS defaults)

Calibrated on XiangShan's XSTile parent (about 3.6 M instances, 2026-10):

| stage | peak memory per instance | wall time |
|---|---|---|
| synth | (partitioned: the largest partition) | 20-40 min per M cells |
| floorplan | ~2.5 kB | ~25 min per M instances |
| place | ~8 kB | 0.5-2 h per M instances (timing-driven placement is the long tail) |
| cts | ~23 kB | ~25 min per M instances |
| grt (route-0, repair) | ~33 kB | 15-60 min per M instances, repair-bound |

A quicker proxy when stage databases already exist: about 20 GB of peak
per GB of the stage's `.odb` (XSTile's grt, Frontend's CTS). It
underestimates small blocks: FltRegionModule's placement took 10 GB
against 6 estimated from its 0.3 GB db; pad blocks under 1 GB by 2x.

These come from one large parent. Blocks of a few hundred thousand
instances fit them loosely: Frontend's CTS peaked at 20 GB. When a
`:build` run measures a block, replace the estimate (the run does it) and
correct this table when a measurement is more than 30 % off a factor.

## Run

```sh
bazelisk shutdown
systemd-run --user --scope -q -p MemoryMax=<budget>G -p MemorySwapMax=64G \
  bazelisk run //<pkg>:build
```

- `bazelisk shutdown` first: the actions run in the Bazel server, and a
  server keeps the cgroup it was started in. One started earlier,
  outside the scope, builds uncapped.

- The scope keeps the build to the budget; swap lets an underestimate
  page instead of the kernel killing it. After the run, check
  `journalctl -k | grep "Killed process"`.
- One parent at a time, ever, and nothing heavy beside it.
- Stop a runaway job by its recorded PID, never by a pattern
  (`pgrep -f` matches your own shell).
- A dirty-lane run (`dirty-lane` skill) is outside the scheduler: it
  holds memory the budget does not see. Lower `--budget` while one runs.

## One long stage on a shared machine

Other jobs on the same machine can take most of its RAM, and tens of GB
of disk an hour. Before an hours-long XSTile stage (CTS ~12 h, ~100 GB;
a grt ODB alone ~12 GB):

- Check free RAM, swap and disk (`free -g`, `df -h .`), and other Bazel
  servers holding memory (`ps -C java -o pid,rss,args`).
- Run it as a systemd unit, not a scope, so it outlives the shell that
  started it: `systemd-run --user --unit=<name> -p MemoryMax=<budget>G
  -p MemorySwapMax=64G ...`, with swap as the backstop.
- Chain stages behind a free-disk check that stops the chain, not
  behind the previous stage's exit status alone: a full disk fails the
  next `write_db` hours in.
- A runtime A/B needs a quiet machine; an arm that ran beside other
  builds or in swap has a QoR result, not a runtime.

## In the dirty lane

To hack one stage across several units, let the schedule lay out the
dirty-lane trees: `bazelisk run //<pkg>:build -- --dirty <stage>
[--units A,B]`. Waves pack by the stage's own recorded peak; the trees
land in `tmp/schedule/<unit>`, where `make do-<stage>` (after an edited
`config.mk` or script, or with your own `openroad`) runs again by hand.
Once the answer is known it goes in as a setting, a script or a carried
patch, and `:build` makes it hermetic. A stage the record lacks packs by
the unit's largest. Run it inside the same memory scope as a build,
after `bazelisk shutdown`.

## After a run

The run prints `resources.json updated for [...]` when a unit was
estimated or measured more than 20 % off. Commit it with the change that
moved it, or on its own when it is materially out of date: a new unit, a
new stage, a peak that moved. A run that paged says the record is low:
rerun with a lower `--budget`.
