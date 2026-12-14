# XiangShan XSTile on asap7

The tile of XiangShan's Kunminghu generation, the core and its L2, as a
reference frame: something that reproduces, that anyone can look at,
and that we improve one concern at a time.

The flows are `tags = ["manual"]` and run by hand. CI runs the unit
tests beside them: `kpi_test`, `gpl_driven_test`, the kit's and the
arrays' tests.

## XSTile on OpenROAD: what was built and what it achieved

XSTile, XiangShan's Kunminghu core with its L2, is built here on asap7
with OpenROAD through global route, in two ways: with five blocks
hardened as macros under a parent (KPI runs 1 to 21 and 31 to 40; runs
22 to 30 carved it into more blocks under a top level instead), and
flat, the whole tile as one flow (the `XSTile_flat*` flows). The best result is
`XSTile_flat_c75`: a register-to-register minimum clock period of
**1,898 ps** at global route (worst slack -98 ps at the 1,800 ps SDC),
on a 1,739 x 1,474 um die, built 2026-12-08. The best hardened-block
result is run 39, 1,937 ps with the tile timed flat. No flow here runs
detailed route. Every number is in `kpi.json`; the tables between
`<!-- kpi-... -->` markers are written from it by `kpi.py`.

Which run to set beside another tool's result:

| question | run | period | where |
|---|---|---:|---|
| The same die and macro placement as the kit's planned floorplan (`kit/EXPORT.md`, `floorplan/flat/XSTile.def`) | `XSTile_flat_kit` | 2,423 ps | [The flat flow](#the-flat-flow) |
| The best period reached | `XSTile_flat_c75` | 1,898 ps | [XSTile_flat_c75](#xstile_flat_c75-the-best-flat-configuration-so-far) |
| A flat synthesis, no hierarchy kept | `XSTile_flat_c75_flatten` | 2,293 ps | [On a flat synthesis](#on-a-flat-synthesis-xstile_flat_c75_flatten) |
| Blocks hardened as macros under a parent | run 39 (and the runs before it) | 1,937 ps timed flat | [The KPI](#the-kpi) |
| OpenROAD placing the macros itself (rtl_macro_placer) | `XSTile_flat` | 2,601 ps | [The flat flow](#the-flat-flow) |

Where things are:

- [Definitions](#definitions): what "period" and an instance count mean
  here, and [every period this project has published](#every-period-published),
  each with its run, flow, stage, SDC and date.
- [Comparing against another tool: questions and answers](#comparing-against-another-tool-questions-and-answers):
  SDC, what each stage is tuned for, instance counts, register files,
  corner and clocks, DRC, flat synthesis, netlists, equivalence,
  reproduction.
- [Not measured](#not-measured): every gap, each with the command that
  would fill it.
- [The flat flow](#the-flat-flow) and [the flat runs as data](#the-flat-runs-as-data):
  every flat variant, its die, period, endpoints, instance counts, and
  time, memory and CPU per step.
- [XSTile_flat_c75](#xstile_flat_c75-the-best-flat-configuration-so-far):
  the best run in full, with [how to reproduce it](#reproduce-it-yourself).
- [The KPI](#the-kpi): the hardened-block flow, run by run, with
  [what remains](#what-remains) and [where the period is](#where-the-period-is).
- [The 333 ps goal](#the-333-ps-goal): XiangShan's target, why the SDC
  asks for 1,800 ps, and the RTL's logic depth.
- [The arrays](#the-arrays) and [the branch units' compares](#the-branch-units-compares):
  the function-preserving changes to the RTL, and their proofs.
- [What is deliberately broken](#what-is-deliberately-broken), [Running it](#running-it),
  [Power](#power), and for OpenROAD developers the
  [dirty lane](#tldr-for-openroad-maintainers-xiangshan-in-the-dirty-lane).
- [What to expect from upcoming OpenROAD, yosys and SYN work](#what-to-expect-from-upcoming-openroad-yosys-and-syn-work):
  the trajectory so far and the levers in progress, from existing data only.

## Definitions

**Period.** The minimum clock period of a run is its SDC period minus
the worst slack (WNS) of its `reg2reg` path group, register to register:
1,800 - (-98) = 1,898 ps. Paths from an input or to an output (`in2reg`,
`reg2out`, `in2out`) are not in it: they are `set_max_delay`
optimisation targets, reported for information
(`.claude/skills/macro-constraints`). It is read at a named stage, global
route (`5_1_grt`) unless a row says otherwise, by OpenSTA inside
OpenROAD, with the clock tree built and propagated and with
global route's estimated parasitics: wire resistance and capacitance
from the global route's guides and the platform's per-layer values. It
is not a sign-off number: there is no detailed route, no extraction
from routed wires and no SPEF, and the global route it is estimated on
runs with congestion allowed and overflows.

**Timed flat** (runs 31 and 37 to 40 of the hardened-block flow). The parent's
netlist and parasitics at global route with each block's interface
logic in place of its abstract, linked in OpenSTA (`XSTile_ilm_sta`,
[What remains](#what-remains)). "Parent alone" is the parent's own
`reg2reg` group with the blocks as abstracts; it does not see paths
inside a block.

**Instance counts.** A count depends on the stage and on what is
counted, and the tables say which:

- *Standard cells at synthesis* (`synth__design__instance__count__stdcell`
  in `1_synth.json`): every standard cell yosys wrote, flip-flops, clock
  gates (ICG cells), buffers, inverters and tie cells included; no tap
  cell, no macro. 8,602,726 for the hierarchical synthesis, 6,872,843
  for the flat one.
- *Macros* are counted apart: 338, of them 329 SRAMs and 9 register
  files. A register file is one instance here although it is built of
  standard cells: the nine hold 2,368,942 cells, 140,754 of them
  flip-flops, that are in no standard-cell count of the tile
  ([register files](#how-are-register-files-modelled)).
- *Instances at global placement* (GPL-0006) adds what the floorplan
  inserted, tap cells and endcaps (115,813 and 18,970 on c75's die), and
  the macros, and global placement's own dummy instances.
- *Cells legalized* ("Total cells" of the detailed placer) is the
  movable standard cells at that point: after `repair_design`'s buffers
  at placement, after CTS's clock buffers and its setup and hold
  buffers, after global route's repair. Tap cells, endcaps and macros
  are fixed and not in it.
- No filler cells exist at any stage here: fill is a step after
  detailed route.
- *Ports*: 1,640 signal ports.
- *Endpoints* are timing endpoints of the `reg2reg` group, flip-flop
  data pins and macro input pins, not instances: 719,233 on the
  hierarchical netlist.

**Memory** is peak resident memory of one ORFS step as its log prints
it, kilobytes over 10^6, in GB. **CPU** is user plus system time over
wall-clock time: 100 % is one busy thread. **Utilization** is standard
cells plus macros over the core area, as the floorplan reports it
(IFP-0104).

### Every period published

Every period this project has stated as a headline result, with what it
was measured on; the design period of each of the 40 runs, these among
them, is in [the KPI table](#the-kpi). All are reg2reg, at global route, on asap7 at the FF
corner; the hardened-block rows are the KPI table's, the flat rows the
flat-flow table's.

| period | run | flow | read on | SDC | date |
|---:|---|---|---|---:|---|
| 1,898 ps | `XSTile_flat_c75` | flat, the kit's floorplan compacted to 0.75, hierarchical synthesis | the tile, one flow | 1,800 | 2026-12-08 |
| 2,293 ps | `XSTile_flat_c75_flatten` | flat, the same floorplan, flat synthesis | the tile, one flow | 1,800 | 2026-12-11 |
| 2,423 ps | `XSTile_flat_kit` | flat, the kit's floorplan on the planned die | the tile, one flow | 1,800 | 2026-12-09 |
| 2,601 ps | `XSTile_flat` | flat, rtl_macro_placer on a 0.18 die | the tile, one flow | 1,800 | 2026-12-07 |
| 1,937 ps | run 39 | five hardened blocks and the parent | the tile timed flat | 1,800 | 2026-12-05 |
| 1,964 ps | run 39 | the same build | the parent alone | 1,800 | 2026-12-05 |
| 2,009 ps | run 40 | run 39 with the SDC at 1,400 ps, reverted | the tile timed flat (parent alone 2,049) | 1,400 | 2026-12-05 |
| 2,128 ps | run 38 | hardened blocks, reg2reg repaired first | the tile timed flat (parent alone 2,114) | 1,800 | 2026-12-04 |
| 2,434 ps | run 37 | hardened blocks, the baseline of the 1,800 ps SDC | the tile timed flat (parent alone 2,425) | 1,800 | 2026-12-04 |
| 2,377 ps | run 36 | hardened blocks, first build at 1,800 ps | the parent alone | 1,800 | 2026-11-21 |
| 1,822 ps | run 35 | hardened blocks, a clean build | the parent alone, not timed flat | 473 | 2026-11-21 |
| 2,024 ps | run 34 | hardened blocks, a clean build; the kit's reference (`kit/snapshot`) | the parent alone | 473 | 2026-11-18 |
| 1,992 ps | run 33 | hardened blocks, stages run by hand in a dirty lane | the parent alone | 473 | 2026-11-17 |
| 2,206 ps | runs 21 and 31 | hardened blocks | the parent alone (2,223 timed flat in run 31) | 473 | 2026-10-31, 2026-11-15 |
| 3,949 ps | runs 28 to 30 | the carve: six blocks and a parent macro under a top level | the parent macro (the top level's crossings 3,043 in run 30) | 473 | 2026-11-12 to 14 |

Rows at different SDCs are not the same measurement: repair works
toward the SDC, so 1,822 ps at a 473 ps SDC and 1,964 ps at 1,800 ps are
the same RTL under different repair ([The 333 ps goal](#the-333-ps-goal)).
The numbers that are not results: 333 ps is XiangShan's published
target, 591 ps the same target in fanouts of four on this library,
2,000 ps this project's goal at global route, 1,800 ps the SDC.

## TL;DR for OpenROAD maintainers: XiangShan in the dirty lane

How to get a stage of XiangShan in front of a locally built `openroad`,
for example to see what a resizer change does, without Bazel in the
loop once it is set up. The skills named here are in `.claude/skills/`.

**1. Pick the size.** The parent, `XSTile`, is the real case; a block is
the small one, with real repair work in it. Measured per stage at
`25f75524` (`resources.json`), minutes and peak GB:

| flow | place | cts | grt |
|---|---|---|---|
| XSTile, the parent | 225, 47 | 45, 42 | 42, 85 |
| Frontend | 43, 17 | 30, 21 | 43, 31 |
| FltRegionModule | 18, 6 | 2, 5 | 4, 9 |

The parent needs a machine with 128 GB. FltRegionModule builds on a
32 GB machine: measured on 16 cores and 30 GB, from nothing to its CTS
in 1 h 49 min with OpenROAD and Yosys from a remote cache (building
them from source adds 30 to 60 minutes), about 50 of it its register
file `FpRegFile`, a macro of its own; then its global route in the
dirty lane in 5 min 23 s at 9.4 GB, ending with `RSZ-0062 Unable to
repair all setup violations`: repair gave up, so there is something to
study.

**2. Build up to the stage before yours, in Bazel.** Nothing of
XiangShan is in a cache you can reach (`/cache-miss` asks), so the first
build is cold: OpenROAD and Yosys from source, the RTL from XiangShan's
Chisel sources, then the flow.

```sh
git clone https://github.com/The-OpenROAD-Project/bazel-orfs && cd bazel-orfs
# a block:
bazelisk build //test/coremark_joule/designs/asap7/xiangshan:FltRegionModule_cts
# the parent: its blocks first, in waves that fit free memory, then the parent
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:build -- \
    --units CoupledL2,FltRegionModule,Frontend,MemBlock,VecRegionModule
bazelisk build //test/coremark_joule/designs/asap7/xiangshan:XSTile_cts
```

`:build -- ... --plan-only` prints the waves and builds nothing; on a
machine without the memory it says which block is over budget, and when
systemd-oomd would kill it.

**3. Open the stage in the dirty lane** (`dirty-lane`), and run it with
ORFS's make, as often as you like:

```sh
bazelisk run //:dirty -- start //test/coremark_joule/designs/asap7/xiangshan:FltRegionModule grt
tmp/test/coremark_joule/designs/asap7/xiangshan/FltRegionModule/make do-grt
```

`start` builds every stage before `grt` and lays out a plain tree: the
`.odb` and `.sdc` it starts from, ORFS's scripts with bazel-orfs's
carried patches, and the openroad Bazel built. Your own openroad
(`byo-openroad`):

```sh
OPENROAD_EXE=~/OpenROAD/build/bin/openroad \
    tmp/test/coremark_joule/designs/asap7/xiangshan/FltRegionModule/make do-grt
```

**4. Where the resizer runs in this flow**, and what steers it
(`xiangshan.bzl`):

- Floorplan (`2_1_floorplan`): `repair_timing -setup` with the moves
  `unbuffer,sizeup,swap,vt_swap` on yosys's buffers (no
  `SKIP_FLOORPLAN_REPAIR_TIMING`).
- Placement (`3_4_place_resized`): `repair_design`; `repair_timing` only
  with `ENABLE_PLACE_REPAIR_TIMING`, which this flow does not set.
- CTS (`4_1_cts`): `repair_timing`, setup and hold.
- Global route (`5_1_grt`): `repair_design`, then `repair_timing` with
  the route's parasitics (`repair-timing-grt`), setup only: hold is left
  to CTS (`HOLD_SLACK_MARGIN=-1000` at grt). On the parent it took 84 min
  in KPI run 15, 45 in run 17.
- Every flow repairs setup at every violating endpoint
  (`TNS_END_PERCENT=100`) with `SETUP_REPAIR_PHASES=PARALLEL_EVAL` at
  `SETUP_REPAIR_EFFORT=high`, and skips the last-gasp pass
  (`SKIP_LAST_GASP=1`). Global route repairs one path group at a time,
  reg2reg first (`SETUP_REPAIR_REG2REG_FIRST=1`); in the parent the
  set_max_delay boundary groups after it stay at 1 %
  (`grt_reg2reg_scope.tcl`), optimisation targets that must not crowd
  out reg2reg. KPI run 39: 1,937 ps timed flat, from 2,434 at 1 %.

**5. How far repair got, and what is left** (`repair-headroom`): load the
stage in the odb-debug daemon and ask `headroom` for the reg2reg period
against what useful skew, the fastest VT and zero wire would give, and
the one-flop-loop floor no repair can beat.

**6. Share it.** `bazelisk run //:dirty -- archive <flow> <stage>
<file.tar.gz>` packs a stage as an untar-and-run reproducer for an
issue.

## The KPI

![minimum clock period](kpi.png)

`floor` is the parent's one-flop-loop floor at global route
(`tools/headroom/report_floor_cycles.tcl`): the worst path from a register
back to itself, which no clock skew or retiming passes. Run 17's 2,151 ps,
at `core/backend/inner_ctrlBlock/decodeBufValid_3`, is above the 2,000 ps
target: that loop's wire, cells or logic must get faster before any
clocking can reach it.

<!-- kpi-table begin: written by kpi.py -->
| # | date | SDC | design | Top | parent | parent WNS | floor | Frontend | MemBlock | CoupledL2 | VecRegionModule | FltRegionModule | Region_1 | Bpu | DCacheWrapper | Ftq | ICache | L2TLBWrapper | LoadQueueRAR | LoadQueueRAW | LoadQueueReplay | MemCtrl | PhysicalStoreQueue | PrefetcherWrapper | Rob | Sbuffer | Uncache | VirtualLoadQueue | VirtualStoreQueue | XSTile_parent | peak GB | change |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| not drawn | 2026-09-22 | 800 | ≥ 47,401 |  | 47,401 | -46,601 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | first clock tree of the planned parent |
| not drawn | 2026-09-23 | 800 | ≥ 45,607 |  | 45,607 | -44,807 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | blocks' band soft-blocked, density 0.5, M9 at adjustment 0.18 |
| not drawn | 2026-09-24 | 800 | 45,985 |  | 45,985 | -45,185 |  | 14,114 | 4,870 |  | 2,364 |  | 2,186 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | the baseline; 43715 ps of it is the clock reaching MemBlock's pin, and each block alone is 3 to 20 times faster |
| not drawn | 2026-09-24 | 800 | 14,114 |  | 13,527 | -12,727 |  | 14,114 | 4,870 |  | 2,364 |  | 2,186 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | blocks abstracted at cts; the worst reg2reg path is Frontend's own 12534 ps setup to a falling-edge element, the clock no longer |
| 1 | 2026-09-26 | 800 | 6,186 |  | 5,543 | -4,743 |  | 6,186 | 5,527 | 2,820 | 2,471 |  | 1,990 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | XSTile, the tile with its L2, at density 0.2 and layer adjustment 0.1; global route at zero iterations with congestion allowed (total 37180, worst edge 31/42) |
| 2 | 2026-09-26 | 473 | 6,186 |  | 5,543 | -5,070 |  | 6,186 | 5,527 | 2,820 | 2,471 |  | 1,990 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | SDC at 473 ps, 333 ps on 7 nm in FO4; the period of the 800 ps run to the picosecond: with timing repair skipped and ABC mapping for area the netlist does not depend on the SDC |
| 3 | 2026-09-27 | 473 | 6,186 |  | 5,143 | -4,670 |  | 6,186 | 5,527 | 2,820 | 2,471 |  | 1,990 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | block abstracts carry their ports' max_transition and max_capacitance (OpenSTA patch 0008), so the parent's repair_design buffers the nets between blocks |
| 4 | 2026-09-28 | 473 | 4,991 |  | 4,991 | -4,518 |  | 4,854 | 4,446 | 2,954 | 2,665 |  | 1,642 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | synthesis maps with ABC's speed script in every flow instead of the area script |
| 5 | 2026-09-28 | 473 | 5,681 |  | 5,188 | -4,715 |  | 5,681 | 3,741 | 3,464 | 2,301 | 1,826 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | XiangShan kunminghu-v3 aa6b520, re-planned (Region_1 is now FltRegionModule); a different RTL, not comparable with the rows before |
| 6 | 2026-09-29 | 473 | 5,118 |  | 4,325 | -3,852 |  | 5,118 | 2,725 | 2,698 | 2,375 | 1,831 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | REMOVE_ABC_BUFFERS dropped (deprecated in ORFS) and the planned blocks' kept modules stated with OpenROAD hierarchical: one repair_design call no longer leaves about 46,000 slew violators on Frontend; measured in the same build by xs_pathology's probe |
| 7 | 2026-10-01 | 473 | 5,402 |  | 5,402 | -4,929 |  | 2,259 | 2,057 | 2,222 | 1,247 | 814 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | timing- and routability-driven global placement, ORFS's default, and RVT, LVT and SLVT from synthesis: every block faster, the parent slower and now the design's period |
| 8 | 2026-10-02 | 473 | 3,860 |  | 3,860 | -3,387 |  | 1,541 | 2,057 | 2,222 | 1,247 | 814 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | the parent keeps no global-placement repair (GPL_KEEP_OVERFLOW 0) and repairs timing after CTS; the ORFS bump to ecb3cfdeb1ca between the rows |
| 9 | 2026-10-04 | 473 | 3,330 |  | 3,330 | -2,857 |  | 2,170 | 1,870 | 1,591 | 1,386 | 900 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | AUTO_MEMORIES reaches every stage (#1157): from floorplan on, the flow times and optimizes against the generated memories' views, which earlier rows' later stages never loaded, so their paths through a memory went untimed; also the parent's CTS balancing the blocks' clock trees (#1150) and the bumps to ORFS d2b74aa79e98 |
| 10 | 2026-10-05 | 473 | 3,264 |  | 3,264 | -2,791 |  | 2,170 | 1,870 | 1,591 | 1,386 | 900 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 93 | the blocks repair timing after CTS, where their abstracts are cut: the parent 3,330 to 3,264 ps on an identical placement (its stages before CTS unchanged); the blocks' place-stage periods cannot move; Frontend's CTS 46 min |
| 11 | 2026-10-05 | 473 | 3,256 |  | 3,256 | -2,783 |  | 2,170 | 1,870 | 1,591 | 1,386 | 900 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 81 | the parent planned with each block mocked to density 0.6 (#1170): its die 2025 x 2666 um against 2377 x 3043, a quarter smaller, the period 3,256 against 3,264 ps; global route 81 GB against 93, congestion 21.2 % against 17.9 % |
| 12 | 2026-10-06 | 473 | 3,162 |  | 3,162 | -2,689 |  | 2,170 | 1,870 | 1,572 | 1,479 | 895 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | the generated register files read as the RTL does (#1181): the false 1,161 ps read path through FltRegionModule is gone; the parent's worst path is now its own CtrlBlock logic; VecRegionModule slower with its real read-address registers |
| 13 | 2026-10-07 | 473 | 3,386 |  | 3,386 | -2,913 |  | 2,170 | 1,870 | 1,572 | 1,479 | 895 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | in flight, to show where it stands: #1187 builds the register files with OpenROAD's generate_regfile through ORFS's AUTO_MEMORIES_REGFILES (OpenROAD#11669, OpenROAD-flow-scripts#4651) in place of bazel-orfs's structured_gen; the blocks unchanged, the parent 224 ps slower, its worst path CtrlBlock's own (rob/vtypeBuffer state to decodeBufBits ftqOffset), cause not diagnosed; measured at #1187's commit of that day, which has moved since |
| 14 | 2026-10-08 | 473 | 3,276 |  | 3,276 | -2,803 |  | 1,792 | 1,870 | 1,572 | 1,278 | 951 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 83 | in flight, #1187 a day on: generate_regfile's AOI22/NAND2/NOR2 read tree makes the blocks with register files faster, Frontend 2,170 to 1,792 ps and VecRegionModule 1,479 to 1,278, FltRegionModule 895 to 951 (its worst path ends at the register file's write port); the parent 3,276 ps, 110 below run 13 and 114 above run 12, its worst paths a mass of CtrlBlock control: the same CtrlBlock built alone closes at 1,200 ps, so the parent's gap is its placement and repair; global route 18.7 min, 83 GB, 21.5 % |
| 15 | 2026-10-09 | 473 | 2,406 |  | 2,406 | -1,933 |  | 1,792 | 1,870 | 1,572 | 1,278 | 951 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 102 | the parent repairs setup at global route with the route's parasitics (SKIP_INCREMENTAL_REPAIR dropped, hold repair off there): 3,276 to 2,406 ps on row 14's build, its worst path now CtrlBlock's flush redirect into Frontend; 1,525 VT swaps, 74 buffers; global route 84 min against 19, 102 GB against 83; the blocks unchanged |
| 16 | 2026-10-14 | 473 | 9,431 |  | 9,431 | -8,958 |  | 6,998 | 1,815 | 1,982 | 1,351 | 1,406 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 119.9 | the parent's worst path, intRegion's pipeToBJU2 into Frontend's io_backend_toFtq_resolve_2_bits_mispredict; global route's setup repair 9,628 to 9,431 ps (197 ps, flat after iteration 869 of ~1,000), and 5,835 endpoints violate hold past the flow's -1,000 ps margin, the worst by 6,412 ps; CTS latency balancing inserts 2,502 delay buffers (518 at ffe02d5d) and 6,995 hold buffers. Frontend's worst path is the BPU's meta valid into the Ftq's generate_ram queue (metaQueueResolve.ram/addr_w); Flt's and Vec's end at their generate_ram register files' write address. Global route 209 min, 119.9 GB peak; the parent's placement 7 h. Earlier rows predate OpenSTA #532 and may leave gated-clock paths untimed |
| 17 | 2026-10-16 | 473 | 2,504 |  | 2,504 | -2,031 | 2,151 | 1,355 | 1,449 | 978 | 992 | 1,067 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 98 | the parent's worst path, intRegion's io_toMemExu_2_0 lqIdx through MemBlock into intRegion's load issue queue wakeup; 5,259 of the parent's 156,690 reg2reg endpoints are above 2,000 ps, none of any block's. Patch 0135 times a global-route abstract with the route's parasitics: MemBlock's lqIdx-to-pdest arc was 6.9 ns with placement parasitics and is 1.84 ns, as MemBlock times itself; the parent was 7,855 ps without it. The register files are macros with their own clock trees (#1257, #1265), and the parent's CTS takes 40 min where run 16's took about 10 h. Every earlier row's block abstracts carry placement parasitics. Parent place 3.9 h, global route 45 min at 98 GB |
| 18 | 2026-10-23 | 473 | 2,383 |  | 2,383 | -1,910 |  | 1,193 | 1,410 | 906 | 1,075 | 1,023 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | the base flow of #1351's pin plan A/B. The parent's worst path, intRegion's flushCopyRegVec robIdx into vecRegion's gpWbWakeUp; no floor or flat run measured for this row |
| 19 | 2026-10-23 | 473 | 2,250 |  | 2,250 | -1,777 |  | 1,296 | 1,410 | 906 | 1,083 | 922 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | pins facing away from their logic over the parent's macros 3,407 to 2,959; one run per arm. Frontend rose (1,193 to 1,296 ps): the plan takes a pin net's centre, which after repair is the repeater at the pin, so its worst register-file pin stayed while its flop moved. The parent's worst path, Frontend's cfVec instruction into ctrlBlock's decode buffer |
| 20 | 2026-10-29 | 473 | 2,212 |  | 2,212 | -1,739 | 1,984 | 1,283 | 1,236 | 815 | 1,048 | 951 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | main since run 18: three OpenROAD/ORFS bumps, and MemBlock and the parent on the extracted modules (b33b28ea, da6e9aa5); one run, the causes not separated. The parent's worst path, intRegion's pipeToALU0 fuType into vecRegion's gpWbWakeUp; the one-flop-loop floor 1,984 ps (2,151 at run 17), on the same decode-buffer valid register, below the target; no flat run measured for this row |
| 21 | 2026-10-31 | 473 | 2,206 |  | 2,206 | -1,733 |  | 1,283 | 1,158 | 815 | 1,048 | 951 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | main since run 20: OpenROAD 9ddb60d to bf0feec (two bumps) and ORFS 0fcc418 to 75cd896b; one run, the causes not separated, and 6 ps on the parent is within reach of noise. MemBlock 1,236 to 1,158 ps. The parent's worst path as in run 20, intRegion's pipeToALU0 fuType into vecRegion's gpWbWakeUp; no floor or flat run measured for this row |
| 22 | 2026-11-01 | 473 | ≥ 2,488 |  |  |  |  |  |  | 1,601 | 1,960 | 1,687 |  | 1,791 | 1,801 | 1,553 | 1,072 | 1,699 | 643 | 778 | 1,327 | 656 | 1,330 | 698 | 1,939 | 846 | 778 | 600 | 813 | 2,488 | 91.5 | the carve as a baseline: the parent macro (XSTile_parent, IntRegFile at its readers, ctrlBlock and the load TLB in placement regions) sets the period at 2,488 ps; every block at or under 1,960 ps. The Top's crossings were not measured (28 sets, about 22 h; stopped). A false minimum of this partitioning: the parent's logic is a 533 um strip between two rows of blocks. |
| 23 | 2026-11-02 | 473 | ≥ 2,470 |  |  |  |  |  |  | 1,601 | 1,960 | 1,687 |  | 1,791 | 1,801 | 1,553 | 1,072 | 1,699 | 643 | 778 | 1,327 | 656 | 1,330 | 698 | 1,939 | 846 | 778 | 600 | 813 | 2,470 |  | #1501: the three load units in placement regions beside the uncache buffer and the parent macro placed at density 0.8 instead of 0.6. The parent macro 2,488 to 2,470 ps, its endpoints over 2,000 ps 9,766 to 6,832 and their excess 1,689 to 1,148 ns; every block as in run 22. No memory per stage for this row: the build's logs were overwritten by later builds in the same tree before they were read |
| 24 | 2026-11-03 | 473 | 3,108 | 3,108 |  |  |  | 1,997 | 1,861 | 1,559 | 1,978 | 1,760 |  |  |  |  |  |  |  |  |  |  |  |  | 2,117 |  |  |  |  | 2,111 | 61 | XSTile carved along XiangShan's hierarchy into six blocks, pins on the edge facing each neighbour; the first run with the Top measured. XSTile 3,108 ps, set by the Top: 42,962 crossing paths over 2,000 ps, nearly all from a handful of broadcast registers: ctrlBlock's flush redirect valid into all of VecRegion (3,108 ps), FltRegion and Rob, the redirect valid and BJU1's redirect data into all of Frontend (2,750 ps, 20,808 paths), Rob's state into the parent (2,542 ps). The Top skips timing repair. Inside the parts: Rob 2,117 and the parent macro 2,111 ps (its endpoints over 2,000 ps 6,832 to 117, excess 1,148 to 3 ns), both a broadcast net's critical sink at the end of a long buffer tree; Frontend 1,997, VecRegion 1,978, MemBlock 1,861, FltRegion 1,760, CoupledL2 1,559 ps |
| 25 | 2026-11-04 | 473 | 3,099 | 3,099 |  |  |  | 1,997 | 1,861 | 1,559 | 1,978 | 1,760 |  |  |  |  |  |  |  |  |  |  |  |  | 1,810 |  |  |  |  | 2,111 | 61 | Rob's two register files 20 um apart instead of 4.7 (#1510): its clock tree had run up and down the slit between them (445 ps of skew, 11,271 hold buffers); Rob 2,117 to 1,810 ps and Rob into the parent's crossings 2,542 to 2,461 ps. XSTile 3,108 to 3,099 ps, still set by ctrlBlock's flush redirect valid into all of VecRegion, a broadcast across a macro boundary; the parent macro, Frontend, VecRegion, MemBlock, FltRegion and CoupledL2 as in run 24 |
| 26 | 2026-11-05 | 473 | 3,136 | 3,136 |  |  |  | 2,041 | 1,842 | 1,827 | 1,813 | 1,775 |  |  |  |  |  |  |  |  |  |  |  |  | 1,910 |  |  |  |  | 2,370 | 60.4 | First run on main after the OpenROAD/ORFS bump, with #1522's seed search choosing every annealed block's memory placement. XSTile 3,099 to 3,136 ps, still the flush redirect valid into all of VecRegion; Rob into the parent 2,461 to 2,962 ps. The parent macro 2,111 to 2,370 ps: its issue-queue wakeup paths gained about 260 ps of cell delay at equal or shorter wire, and the flush register is now its own worst path too. CoupledL2 1,559 to 1,827 and Vec 1,978 to 1,813 ps moved most, both with annealed memory banks: the bump and the seed search are not separated in this row |
| 27 | 2026-11-11 | 473 | 4,356 | 4,356 |  |  |  | 1,800 | 1,742 | 1,799 | 1,809 | 1,714 |  |  |  |  |  |  |  |  |  |  |  |  | 1,680 |  |  |  |  | 3,949 | 61.6 | First run with timing- and routability-driven global placement on in every part, and with the broadcast registers copied into the blocks that read them (ten copies, surgery/sinks.txt). XSTile 3,136 to 4,356 ps, set by the Top: the parent into Frontend (9,800 paths, the worst from BJU1's pipe register); 35,097 crossing paths over 2,000 ps (run 26: 47,033), Rob into the parent 2,962 to 3,849 ps. The six blocks are all under 2,000 ps: Frontend 2,041 to 1,800, MemBlock 1,842 to 1,742, CoupledL2 1,827 to 1,799, Vec 1,813 to 1,809, Flt 1,775 to 1,714, Rob 1,910 to 1,680 ps. The parent macro 2,370 to 3,949 ps, its worst path from a copied floating-point issue-queue entry valid, now inside the parent, into ctrlBlock's decode buffer. The drivers and the copies are not separated in this row |
| 28 | 2026-11-12 | 473 | 3,949 | 3,627 |  |  |  | 1,800 | 1,742 | 1,799 | 1,809 | 1,714 |  |  |  |  |  |  |  |  |  |  |  |  | 1,680 |  |  |  |  | 3,949 | 61.6 | The Top in two passes, from a dirty lane, not a clean build, the second pass's stages run by hand. The second pass unfirms, in the Top's floorplan, the cells of every crossing path into the 39,103 end pins of the first pass's crossing paths over 2,000 ps, failing or not, an upper bound on those paths' cells (550,721 of 8,347,575 cells: 57,678 registers, 493,043 logic; no register deeper), places them with both placement drivers on and repairs them with repair_design, then tree, legaliser and global route as the first; no timing repair after CTS in either pass. Crossing paths over 2,000 ps 35,097 to 27,895 (-20.5 %; pairs by name, a floor; the histogram's 27,896 counts one at exactly 2,000.0 ps), the worst 4,356 to 3,627 ps, now Rob's state into ctrlBlock's decode buffer in the parent. XSTile 4,356 to 3,949 ps, now set by XSTile_parent, whose period and the blocks' are run 27's, measured before the second pass moved their cells. Left: the parent into Frontend 9,771 paths, 3,200 ps (9,800, 4,356); the parent into CoupledL2 8,166, 2,314 ps, more and worse than the first pass's 6,708, 2,201; Rob into the parent 6,863, 3,627 ps (11,746, 3,849). Global placement took 103 minutes; its seven routability passes took the weighted congestion from 3.63 to 2.09, 2.00 final, against a target of 1.01; the place step's 60-minute timer was removed by hand at 56 minutes and it ended by itself at 1 h 59 min 25 s; global route left no net unrouted |
| 29 | 2026-11-13 | 473 | 3,949 | 3,070 |  |  |  | 1,800 | 1,742 | 1,799 | 1,809 | 1,714 |  |  |  |  |  |  |  |  |  |  |  |  | 1,680 |  |  |  |  | 3,949 | 61.6 | Row 28's second pass with global placement's timing-driven pin pull and CTS's coincident-sink fix, from a dirty lane, not a clean build, the second pass's stages run by hand. The same 550,721 of 8,347,575 cells as row 28 (57,678 registers, 493,043 logic; no register deeper), placed with both placement drivers and the pull on and repaired with repair_design; no timing repair after CTS. Crossing paths over 2,000 ps 27,895 to 26,157 (-6.2 %; pairs by name, a floor; the histogram's 26,163 counts six at exactly 2,000.0 ps), the worst 3,627 to 3,070 ps, now the parent's BJU operand register (pipeToBJU0) into a branch target in Frontend. XSTile stays 3,949 ps, set by XSTile_parent, whose period and the blocks' are run 27's, measured before either second pass moved their cells. By group: the parent into Frontend 9,771 paths, 3,200 to 3,070 ps; the parent into CoupledL2 8,166 to 7,221, 2,314 to 2,248 ps; Rob into the parent 6,863 to 5,747, 3,627 to 2,798 ps; the parent into VecRegionModule 1,268 to 468, 2,892 to 2,276 ps; MemBlock into the parent through FltRegionModule 1,527 to 1,560, 2,554 to 2,683 ps; 736 in three groups that had none, MemBlock into the parent (255), FltRegionModule into VecRegionModule through the parent (249) and MemBlock into VecRegionModule through the parent (232). Global placement took 144 minutes (row 28: 103); its seven routability passes took the weighted congestion from 5.51 to 2.54, 2.05 final (row 28: 3.63, 2.09, 2.00), against a target of 1.01; repair_design inserted 18,070 buffers (row 28: 12,007); global route left no net unrouted |
| 30 | 2026-11-14 | 473 | 3,949 | 3,043 |  |  |  | 1,800 | 1,742 | 1,799 | 1,809 | 1,714 |  |  |  |  |  |  |  |  |  |  |  |  | 1,680 |  |  |  |  | 3,949 | 61.6 | Run 29 with a crossing repair, from a dirty lane, not a clean build: repair_timing on the crossing paths whose end needs 1,900 to 2,300 ps, scoped to the 17,858 registers that reach those ends from another block, resized 1,008 cells (780 VT swaps, 228 upsized) and inserted 36 buffers; then the legaliser, global route and the crossing judge as run 29. Crossing paths over 2,000 ps 26,157 to 21,268 (-18.7 %; pairs by name, a floor; the histogram's 21,270 counts two at exactly 2,000.0 ps), the worst 3,070 to 3,043 ps, still the parent's BJU operand register (pipeToBJU0) into a branch target in Frontend. XSTile stays 3,949 ps, set by XSTile_parent, whose period and the blocks' are run 27's. By group: Rob into the parent 5,747 to 1,586 paths, 2,798 to 2,592 ps; MemBlock into the parent through FltRegionModule 1,560 to 1,315, 2,683 to 2,394 ps; the parent into VecRegionModule 468 to 293, 2,276 to 2,161 ps; MemBlock into the parent 255 to none; the parent into Frontend 9,771 to 9,768, 3,070 to 3,043 ps; the parent into CoupledL2 7,221 to 7,610, 2,248 to 2,259 ps, which the repair, spending its iterations on the worst ends first, did not reach |
| 31 | 2026-11-15 | 473 | 2,206 |  | 2,206 | -1,733 |  | 1,283 | 1,158 | 815 | 1,048 | 951 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | The single top again, after the carve (runs 22 to 30): run 21 rebuilt, every block and the parent to the picosecond, the parent's worst path as run 21's, intRegion's pipeToALU0 fuType into vecRegion's gpWbWakeUp, with CTS's coincident-sink fix added. XSTile 3,949 ps in run 30 (its parent; the Top's crossings 3,043) to 2,206 ps. Timed flat, the tile's worst is 2,223 ps, the parent into VecRegionModule; the crossings have 1,282 endpoints over 2,000 ps (70.0 ns over), the parent's own paths 1,028 (95.9 ns, worst 2,143 ps); with no wire the tile's worst is 1,415 ps |
| 32 | 2026-11-17 | 473 | 2,113 |  | 2,113 | -1,640 |  | 1,260 | 1,158 | 814 | 1,039 | 1,025 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | The parent at 2,113 ps, from a dirty lane, not a clean build (the parent's place, CTS and global route run by hand on main's cached floorplan and blocks), from 2,575 on main and 2,206 in run 31: 31 endpoints over 2,000 ps (1.0 ns over), from 5,074 (861 ns) and 1,377 (122.8 ns). Global placement no longer ends in a wirelength burst: the momentum restarts where the HPWL rises near the end (0227) and placement ends on its iterate (0226); the parent's global placement ends at 32.3 M um against main's 60.3 M, global route overflow 231,541 against 462,384. VecRegionModule's clock reaches its pin on time: its abstract had max_clock_tree_path 216 ps below a min of 501 ps (OpenSTA wrote a nested register file's pin arrival without its own tree), and the parent's CTS clocked the block 245 ps late. The worst path is run 31's, intRegion's pipeToALU0 into vecRegion's wake-up |
| 33 | 2026-11-17 | 473 | 1,992 |  | 1,992 | -1,519 |  | 1,260 | 1,158 | 814 | 1,039 | 1,025 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | The parent at 1,992 ps, from a dirty lane, not a clean build, from 2,113 in run 32: no endpoint over 2,000 ps (31 in run 32), 1,096 at or over 1,900 (1,294). Global placement pulls eight groups of the parent's cells toward their own centres: dispatch, decode, rename, memCtrl, the integer issue queues, fusionDecoder, ALU0 with its CSR, and the decode buffer's 712 flops. The control block's paths, 61 % of run 32's mass at or over 1,900 ps with wire four times their register distance, leave the tail (178 endpoints at or over 1,700, worst 1,937). Global placement ends at 37.6 M um against 32.3 M, and global route overflow falls from 231,541 to 45,132. The worst path is now inside intRegion, its memory issue port's load-queue index into its op-type register; Frontend into the parent has the most endpoints at or over 1,900 ps (899) |
| 34 | 2026-11-18 | 473 | 2,024 |  | 2,024 | -1,551 |  | 1,032 | 1,172 | 864 | 1,023 | 1,033 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | The parent at 2,024 ps from a clean build, against 1,992 ps for the same settings in run 33's dirty lane: 44 endpoints over 2,000 ps (none in run 33), 1,241 over 1,900 (1,096). The parent's synthesis is new since run 33, cut into Verilog slices (9cd9bc9e, #1627), and the blocks were rebuilt: Frontend 1,032 ps (1,260), MemBlock 1,172 (1,158), CoupledL2 864 (814), VecRegionModule 1,023 (1,039), FltRegionModule 1,033 (1,025). The worst path is MemBlock's load-cancel output into intRegion's store-data issue queue. The campaign ends here; ideas/xiangshan-timing.md entry 63 lists the work below 2,000 ps |
| 35 | 2026-11-21 | 473 | 1,822 |  | 1,822 | -1,349 |  | 1,062 | 1,066 | 864 | 975 | 1,027 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | The parent at 1,822 ps from a clean build of main with the SDC at 473 ps, from 2,024 in run 34. The blocks: Frontend 1,062 ps (1,032), MemBlock 1,066 (1,172), CoupledL2 864 (864), VecRegionModule 975 (1,023), FltRegionModule 1,027 (1,033). The last row at the 473 ps SDC |
| 36 | 2026-11-21 | 1,800 | 2,377 |  | 2,377 | -577 |  | 1,858 | 1,752 | 1,559 | 1,353 | 1,268 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | The same tile, built clean with the SDC at 1,800 ps instead of run 35's 473 ps, reaches 2,377 ps where run 35 reaches 1,822: the parent's period follows the period repair is asked for. The parent's reg2reg worst slack is -577 ps (in2reg -755, reg2out -1,039), with 1,555 endpoints over 2,000 ps and 6,316 over 1,800. The blocks follow the SDC too: Frontend 1,858 ps (1,062 at 473 ps; worst slack -58), MemBlock 1,752 (1,066; +48), CoupledL2 1,559 (864; +241), VecRegionModule 1,353 (975; +447), FltRegionModule 1,268 (1,027; +532). The worst path is the control block's ROB-flush redirect valid into the floating-point region block's read-address enable from the vector region |
| 37 | 2026-12-04 | 1,800 | 2,425 |  | 2,425 | -625 |  | 1,865 | 1,780 | 1,626 | 1,365 | 1,322 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | 42 | The fresh baseline, tool fixes only: the reference later arms are ranked against. Timed flat, the tile's reg2reg period is 2,434 ps (worst slack -634 ps at the 1,800 ps SDC), the KPI; the parent alone 2,425 ps, from run 36's 2,377 on the bumps since. The blocks: Frontend 1,865 ps (1,858 in run 36), MemBlock 1,780 (1,752), CoupledL2 1,626 (1,559), VecRegionModule 1,365 (1,353), FltRegionModule 1,322 (1,268). The worst path is in the L2 top's inner buffer, the C channel's dequeue pointer into the L2 cache's release buffer |
| 38 | 2026-12-04 | 1,800 | 2,114 |  | 2,114 | -314 |  | 1,865 | 1,780 | 1,626 | 1,365 | 1,322 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | Repair scope: reg2reg first, all of it. Timed flat, the tile's reg2reg period is 2,128 ps (worst slack -328 ps at the 1,800 ps SDC), from run 37's 2,434 (-306); the parent alone 2,114 ps from 2,425. The blocks are run 37's. Dirty-lane arms on run 37's CTS ranked it: the same repair without the tiers 2,327, LEGACY with them 2,200, effort medium 2,123 and low 2,182. The worst path is still the L2 top's inner buffer, the C channel's dequeue pointer into the L2 cache's release buffer |
| 39 | 2026-12-05 | 1,800 | 1,964 |  | 1,964 | -164 |  | 1,794 | 1,778 | 1,614 | 1,308 | 1,302 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | Repair scope: every violating endpoint, at every stage, in every part. Timed flat, the tile's reg2reg period is 1,937 ps (worst slack -137 ps at the 1,800 ps SDC), from run 38's 2,128 (-191) and run 37's 2,434 (-497); the parent alone 1,964 ps from 2,114. Every block improved a little (Frontend 1,865 to 1,794). Under 2,000 ps for the first time at the 1,800 ps SDC. The worst path is no longer the L2 top's inner buffer: it is the control block's flush-redirect valid into the BPU's TAGE SRAM address, through Frontend's redirect input |
| 40 | 2026-12-05 | 1,400 | 2,049 |  | 2,049 | -649 |  | 1,444 | 1,385 | 1,347 | 1,242 | 1,215 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | Study arm: the SDC at 1,400 ps under run 39's repair, to ask whether the period still follows the SDC once repair covers every endpoint. The blocks do: Frontend 1,444 ps (1,794 at 1,800 ps), MemBlock 1,385 (1,778), CoupledL2 1,347 (1,614), VecRegionModule 1,242 (1,308), FltRegionModule 1,215 (1,302). The parent does not: timed flat, the tile's reg2reg period is 2,009 ps (worst slack -609 ps at 1,400 ps), worse than run 39's 1,937; the parent alone 2,049 ps from run 39's 1,964 and run 35's 1,822 (473 ps SDC, 1 % repair, not timed flat). The zero-wire flat floor fell to 1,447 ps from 1,502. The build took 2 h 10 min longer, mostly in Frontend's grt and the parent's CTS and grt. The SDC goes back to 1,800 ps, the best-known flow. 28 endpoints are over 2,000 ps timed flat, none in run 39. The worst path is a new one through a block: the integer region's memory-issue load-queue index register, out through MemBlock and back into the integer region's memory-issue PC data register |
<!-- kpi-table end -->

Periods are in picoseconds; `≥` marks a run that did not measure the
blocks, a lower bound. The chart starts at the first run below the
Frontend block's 14,114 ps, and the runs before it are in the table only.
`kpi.json` is the series, and `kpi.py` (`bazelisk run :kpi`) draws the
chart and writes this table. When a change moves the number, add a row and re-run it.

### Memory

The lower panel of the chart is each run's memory: every stage's peak
in its heaviest part, and the peak over all of them, black, the memory a
machine needs to build it (`kpi.py --memory resources.json`, from what
`orfs_schedule` measured). Below, the same for the changes that moved it
between KPI runs: the Top's steps as the patches that cut them landed,
and the parent macro. A step measured alone, in its own process, has no
peak.

![peak memory per stage](kpi_memory.png)

<!-- kpi-memory begin: written by kpi.py -->
| # | date | part | synth | floorplan | place | cts | legaliser | grt | peak | change |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-10-30 | Top |  |  |  | 117 |  | 196.3 | 196.3 | XSTile's Top in one process, floorplan through global route, RAM plus swap: the 'before' of #1474 and #1494 |
| 2 | 2026-10-31 | Top |  |  |  |  |  | 57.4 |  | global route alone, its grid in a backing file, the same routes (#1474) |
| 3 | 2026-10-31 | Top |  |  |  | 51.5 |  |  |  | CTS alone: latency balancing times the clock network without CRPR (#1494) |
| 4 | 2026-10-31 | Top |  |  |  |  |  | 94.3 |  | the legaliser through global route in one process: detailed placement frees its pixel grid (#1495) |
| 5 | 2026-11-01 | Top |  |  |  | 49.5 | 56.5 | 96 | 96 | one process again, read with a backing file, CTS's timing data freed, global route -no_incremental (measured on #1425, open) |
| 6 | 2026-11-01 | parent macro |  | 42.3 | 48.7 | 55.8 |  | 113.4 | 113.4 | XSTile_parent through global route with the reg2reg repair (#1497's clean build): resident, global route about 34 GB more in swap |
| 7 | 2026-11-01 | parent macro | 5.2 | 42.3 | 48.6 | 51.4 |  | 91.5 | 91.5 | the same on origin/main with #1425, #1469 and #1497: main's CTS, legaliser and global route memory patches, swap about 6 GB |
| 8 | 2026-11-03 | parent macro | 4.9 | 27.7 | 33 | 34.7 |  | 61 | 61 | the six-block carve: MemBlock's and Frontend's logic left the parent with their blocks |
<!-- kpi-memory end -->

### What remains

![reg2reg endpoints by period, stacked by where the path starts and ends](kpi_hist.png)

The tables and the chart here are the latest run's, run 40, the 1,400 ps
study arm that was reverted; run 39, the best, has no endpoint class
over 2,000 ps timed flat. Every register-to-register endpoint of the
latest run, by its period (the SDC period minus its slack), timed flat: the parent with every block's
interface logic in place of the block's abstract (`XSTile_ilm_sta`,
below). Stacked by where the endpoint's worst path
starts and ends: in the parent, inside one block, or across a block's
boundary. The endpoints right of 2,000 ps are what remains.

<!-- kpi-flat begin: written by kpi.py -->
| class | endpoints above 2,000 | worst | logic only | worst path | what it is |
|---|---|---|---|---|---|
| parent → via:MemBlock → parent | 28 of 664 | 2,009 | 1,200 | `core/backend/inner_intRegion/io_toMemExu_0_0_bits_lqIdx_value[0]$_DFFE_PP_/QN` → `core/backend/inner_intRegion/io_toMemExu_0_0_bits_data_pc[39]$_DFFE_PP_/D` | The integer region's memory-issue load-queue index register, out through MemBlock's pins and back, into the integer region's memory-issue PC data register: a parent path through a hardened block. |
<!-- kpi-flat end -->

*Logic only* is the same path timed without wires (`XSTile_ilm_sta_nowire`):
the cells and the repeaters already placed, at their pin loads. No
endpoint of any class is above 2,000 ps without wires, so what remains is
distance: on each worst path 40 to 80 percent of the delay is in
repeaters. It is a placement and floorplan problem, not logic too deep for
the period.

**Timed flat.** `XSTile_ilm_sta` is `orfs_flow`'s `<parent>_ilm_sta`
(docs/customize.md, "Time a parent with its blocks' interface logic"): the
parent's netlist and parasitics at global route, with each block's
interface logic model, read at the block's global route, in place of its
abstract, linked and timed in OpenSTA. A path that crosses a block's
boundary times as in the whole block; a path inside a block is the block's
own KPI.

Each part alone, at its own global route with its abstracts (`<part>_kpi`):

<!-- kpi-worst begin: written by kpi.py -->
| part | period | worst reg2reg path | what it is |
|---|---|---|---|
| parent | 2,049 | `core/backend/inner_intRegion/io_toMemExu_0_0_bits_lqIdx_value[0]$_DFFE_PP_/QN` → `core/backend/inner_intRegion/io_toMemExu_0_0_bits_data_pc[39]$_DFFE_PP_/D` | The integer region's memory-issue load-queue index register, out through MemBlock's pins and back, into the integer region's memory-issue PC data register: a parent path through a hardened block. |
| Frontend | 1,444 | `inner_bpu/abtb/s2_valid$_DFF_PP0_/QN` → `inner_bpu/tage/tables_0.tage_entry_sram_bank0_way0.array.array_ext/RW0_addr[3]` | The ahead BTB's stage-2 valid into the address of TAGE table 0's SRAM. |
| MemBlock | 1,385 | `inner_dcache/dcache.mainPipe/s1_req_vaddr[30]$_DFFE_PP_/QN` → `inner_dcache/dcache.cacheCtrlOpt.counterRegs_0[34]$_DFFE_PP0P_/D` | The DCache main pipe's stage-1 virtual address into a cache control unit counter register. |
| CoupledL2 | 1,347 | `slices_0/directory/metaAll_s3_0_state[0]$_DFFE_PP0P_/QN` → `slices_0/sinkC/r_0[182]$_DFFE_PP_/D` | A directory metadata state register into sink C's request register, in slice 0. |
| VecRegionModule | 1,242 | `issuePipes/exu.Vfmac/a0_0_fpA[62]$_DFFE_PP_/QN` → `issuePipes/exu.Vfmac/vfalus_0.VectorFALUtoS1Reg_arithS0ToS1Fp64_fracS0[48]$_DFFE_PP_/D` | A vector FMA operand register into vector FALU 0's stage-0-to-1 fp64 fraction register. |
| FltRegionModule | 1,215 | `fpWbM2WakeupOBeforeArbiter_REG_3_wen$_DFF_P_/QN` → `issuePipes_1/is0_valid$_DFF_PP0_/D` | A delayed FP write-back wake-up enable into issue pipe 1's issue-stage valid. |
<!-- kpi-worst end -->

`kpi_run.tcl` writes each part's histogram in 10 ps bins, and
`kpi.py --histograms parent=XSTile_kpi.txt Frontend=Frontend_kpi.txt ...`
records them and the worst paths in the latest row; `kpi.py --flat
XSTile_ilm_sta.txt XSTile_ilm_sta_nowire.txt` records the flat timing's
classes; `kpi.py --hist-only --bin 20 --log` redraws the chart alone, from
the json.

The KPI is the design's minimum clock period, the red line: the largest
of the parent's period and each block's, since the design is only as
fast as its slowest part. The parent is one of those parts, like any
block, and each of them is drawn dashed beneath the red line, a period
that has to be at or below it. Runs 22 to 30 carved the tile into a
parent macro under a top level, whose crossings are the Top column; the
flow here is the single top of runs 1 to 21 again, five blocks and the
parent, from run 31 on. Its best build is run 39: the parent alone
**1,964 ps**, the tile timed flat **1,937 ps**.

Each part's period is its SDC period minus the worst slack of its
`reg2reg` group, which is the only group that can fail timing closure.
Ask a checkout for it with `.claude/skills/odb-debug/SKILL.md`, and read
`.claude/skills/macro-constraints` before quoting any other group. Ask
for the group by name and not for the worst slack: on VecRegionModule the
overall worst slack is -2,006 ps and belongs to another group, while
`reg2reg` is -1,564 ps, and only the second one is a period.

The parent, XSTile with its clock tree, is timed at global route with
the route's own parasitics; its `reg2reg` group does not see the paths
inside a block's abstract. Each block is measured alone, likewise at its
global route with its clock tree (`<block>_kpi`, the table above).

XiangShan's `ClockGate` is mapped onto ASAP7's ICG cell (`xs_icg.ys`) in
every flow, the parent's and every block's.

Synthesis maps with ABC's speed script, ORFS's default, in every flow;
`synth_config_test` checks each flow's synthesis configuration once it
is built. ABC gets no delay target: ORFS passes the SDC period as `-D`
with a script file, and Yosys hands `-D` to ABC only through the `{D}`
placeholder of its built-in and inline scripts (ORFS #4585).

The blocks are implemented through a route-0 global route and abstracted
there, as a macro is: the parent's paths through a block are timed
against the block's clock tree and its timing as repaired with the
route's parasitics. Abstracted at `cts`, as they were before, Frontend's
period was 28 percent pessimistic against its route-0 global route and
`repair_design` on the same checkpoint, with the same worst paths
(`ideas/xiangshan-timing.md`, entry 25).

## The 333 ps goal

XiangShan's published goal for Kunminghu is 3 GHz on an advanced node,
7 nm: a 333 ps cycle. It is a target, not a silicon result. The team's
HPCA'25 tutorial lists Kunminghu as "Advanced-node, 3GHz, 1.5x IPC of
NH" ([slides](https://tutorial.xiangshan.cc/hpca25/slides/20250302-HPCA25-1-Introduction-XiangShan.pdf)),
Hot Chips 2024 reported 7 nm and 3 GHz
([report](https://riscv.org/ecosystem-news/2024/08/xiangshan-high-performance-risc-v-processors-at-hot-chips-2024/)),
and at RISC-V Summit Europe 2025 "KMHv2" was "ready to tape-out" with
SPEC scores estimated at 3 GHz
([keynote](https://riscv-europe.org/summit/2025/media/proceedings/2025-05-14-RISC-V-Summit-Europe-09h30-BAO-slides.pdf),
[poster](https://riscv-europe.org/summit/2025/media/proceedings/2025-05-13-RISC-V-Summit-Europe-P2.1.06-TANG-poster.pdf)).
No measured frequency is published and no corner is stated for the core;
the same keynote quotes XiangShan's NoC at "7nm_SS". The previous
generation came close to its goal: Nanhu targeted 2 GHz on 14 nm, its
GDSII was delivered at 2 GHz, and the keynote lists its second tape-out
at 2.5 GHz. What we build is kunminghu-v3 at aa6b520, integer-only with
a small last-level cache.

In fanouts of four, 333 ps is 41.1 FO4 at the published ASAP7 RVT FO4 of
8.1 ps, which the ASAP7 authors call realistic for industrial 7 nm. On
the library this flow times with (RVT at the FF corner, FO4 14.37 ps)
that is 591 ps at global route, `kpi.json`'s `target_ps`
(`period_fo4_test`). A cycle leaves about 38 FO4 of logic: the
flops on the paths below take 31 ps clock-to-output and 6 to 13 ps setup.

The SDC asks for 1,800 ps, just under what the tile reaches: built
with the SDC at 473 ps, the parent's reg2reg period at global route was
1,822 ps (MemBlock 1,066, Frontend 1,062, FltRegionModule 1,027,
VecRegionModule 975, CoupledL2 864). The study sets every core's SDC to
the period it reaches (`test/coremark_joule/README.md`, §5.7); just
under it, repair works right up to the limit and the build ends with a
slightly negative WNS, tens of ps, instead of stopping early with slack,
so power is measured near timing closure. Asked for 1,400 ps under
the same repair (run 40), the blocks follow it and the parent gets
slower, 2,049 ps against 1,964, so the SDC stays at 1,800 ps. The goal
at global route is
2,000 ps (`kpi.py`'s `GOAL_PS`, the headroom target), on the way to the
591 ps above. A block times its half of every path across its
boundary against a fixed budget (`set_max_delay`,
`.claude/skills/macro-constraints`): 378.4 ps with a register at one
end, 283.8 ps straight through, the values the tile's crossings were
measured with, not a fraction of the period. Two block sides at 0.8 of
1,800 ps would sum to 2,880 ps, and the parent cannot repair inside a
block's abstract. The parent's repair at global route works worst-first
through everything above 1,800 ps.

Is the Chisel RTL congruent with that? Read at the source, the worst path
of each block and of the top level is 6 to 30 gate levels, which at about
1.5 FO4 per level (logical effort for fanout-of-four stages) is 9 to 45
FO4. Measured, the same paths are 138 to 430 FO4:

| worst `reg2reg` path | construct in the RTL | gate levels, read | FO4, estimated | FO4, measured |
|---|---|---|---|---|
| Frontend: `mbtb.t1_startPcVec` to a bank's write `setIdx` | 8-bit equality and 16-bit zero detect into a flop enable, one bit fanning out to 4 banks of 4 ways | 6 to 8 | 9 to 12, plus the fanout tree | 430 |
| MemBlock: redirect `robIdx` to `loadQueueReplay` vaddr | 10-bit age compare, pop count, free-slot mux, 7-to-120 decode, write mux into a 120 by 50-bit flop array | about 15 | about 22, plus the array's fanout | 385 |
| CoupledL2: directory state to the L1 hint queue | 8-way hit and one-hot mux, main-pipe control, an arbiter, a queue write | 15 to 20 | 23 to 30 | 196 |
| VecRegionModule: `Vfma` widen flag to its CSA stage | operand muxes, radix-4 Booth encoding, a 27-to-4 carry-save tree | 16 to 20 | 24 to 30 | 172 |
| Region_1: the FMA's fp64 flag to its shift mask | a 107-bit add with carry select, a 110-bit invert and AND-reduce compare | about 20 | about 30 | 138 |
| XSTile: vector issue queue's accept to the decode buffer | a ready chain back through six modules, a priority encode, an adder and an 8-to-1 index mux | 20 to 30 | 30 to 45 | 358, with clock trees |

The measured column is each block alone at its place stage against an
ideal clock, and for XSTile the parent's period; the read and estimated columns are
source reading, with files and lines in `ideas/xiangshan-timing.md`,
entry 27. The paths and the measured column are the area-mapped netlist's
of the RTL before aa6b520 (Region_1 is now FltRegionModule); with ABC's
speed script and the new RTL every block's worst path moved (the table in
"The KPI"), and those have not been read at the source yet.

By logic depth the RTL is congruent with the goal: every one of these
paths fits in 41 FO4, the deepest two, the FMA's wide add and the top
level's ready chain, at the edge of it, and XiangShan's own comments mark
the ready chain as a timing concern. The measured paths are 4 to 45 times
their logic, and the difference is ours to explain, not the RTL's. The
shallowest paths are the furthest off, which points at fanout and
buffering (Frontend's startPc, MemBlock's 120-entry array) before logic,
and at synthesis mapping for area (`ABC_AREA=1`). None of the six runs
through a memory XiangShan builds as SRAM: the replay queue, the write
buffer and the hint queue are flops in its RTL too.

What would make the RTL incongruent is a path whose logic alone exceeds
41 FO4 however it is mapped. None of the six does by reading; the
best-effort mapping of each cone, and the logic-only period of each
block with the wires taken out, are the measurements that would show one.

## The arrays

The Rob, the load and store queues and the load TLB are arrays the RTL
never wrote as arrays: one entry's registers and logic repeated, each
entry selected by comparing a broadcast index with its own. `arrays/`
finds them in the surgered core, writes each block as one entry cell
instanced per entry with the index comparisons decoded once in the
block, and proves the result equal to the block (`arrays/README.md`).

`arrays:xiangshan_extracted` is the surgered core with those blocks
swapped for their extractions. MemBlock and the parent, which holds the
Rob, read it (`XS_EXTRACTED` in `xiangshan.bzl`) and keep the entry
cells through synthesis: slang elaborates one module per instance, so
`fold_entries.tcl`, run before the canonical checkpoint, folds the
copies of each entry cell back onto one module, which synthesis then
maps once. Every other part reads the surgered core. TLBFA, the
instruction TLB, Uncache and VirtualLoadQueue are extracted too but stay
out of `xiangshan_extracted`.

## The branch units' compares

BranchUnit's mispredict and JumpUnit's target check compare the low 50
bits of a sum with the predicted target: pc + imm in BranchUnit, (jalr's
src_0 or the pc) + imm in JumpUnit. `surgery/xs_bju_surgery.py` writes
both compares without the adder, per bit the carry the sum needs against
the carry the bit makes (class 9 of the `surgery` skill); the adders
stay for the targets the units send on. It is the first edit of the
elaborated core (`surgery:xiangshan_bju`), so every part reads it,
whichever holds ExuBlock: here the parent. `surgery:bju_lec_tests`
proves each unit equal to firtool's at module size with kepler-formal,
and its negative control different. Post-synthesis, in ResolveQueue's
kit context, it takes the worst path from the parent into Frontend from
1,461.6 to 1,372.3 ps, and ResolveQueue's family from 1,135.7 to
908.4 ps, on a synthesis against a 2,000 ps SDC, near this flow's
1,800 ps.

## Running it

```
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:XSTile_grt gui_grt
```

The parent's global route peaks at 42 GB, its placement takes about
four hours (`resources.json`); a machine with 128 GB builds it. The
blocks first, in waves that fit free memory, then the parent alone:

```
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:build
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:build -- --plan-only
```

Global placement is timing- and routability-driven in every block and
in the parent, and neither driver says so in the exit status when it
does not run. `<part>_gpl_driven`, a target in each part's unit of the
schedule, fails a part whose global placement log (`3_3_place_gp.log`)
shows no timing-driven iteration (GPL-0100) or no routability-mode
iteration (GPL-1017), in the wave that placed it (`gpl_driven.sh`,
`gpl_driven_test`). GPL-0040 is not counted: the routability pass prints
it only when it inflates cells, and run 21's parent ran 62
routability-mode iterations without inflating any.

CTS clocks every register when two share a location: OpenROAD has
done so since OpenROAD#12351, which the pinned commit includes. The
OpenROAD build carries 28 patches (`MODULE.bazel`, `patches/`).

Earlier stages are their own targets (`XSTile_synth`, `_floorplan`,
`_place`, `_cts`), each with `gui_` and `open_` forms and a `//:dirty`
tree (`bazelisk run //:dirty -- start //test/coremark_joule/designs/asap7/xiangshan:XSTile <stage>`), and
`XSTile_cts_odb_debug` and `XSTile_grt_odb_debug` open a checkpoint for
questions.

`XSTile_flat_grt` is the same tile as one flow, with no hardened blocks:
ORFS's own hierarchical synthesis of the whole tile (its keep rule, not
the plan's), then macro and global placement over all of it, through
global route, the kept modules in the ODB (`OPENROAD_HIERARCHICAL`). The
register files are the planned flow's macros, the same targets. Its
numbers are in [the flat flow's](#the-flat-flow) table, not the KPI
table.

```
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:XSTile_flat_grt gui_grt
```

`/cache-miss` asks whether a target is cached without building it: a
capture never executes a flow action, a miss is killed as it appears and
the build carries on, so a laptop can ask in minutes.

## The flat flow

The same tile as one flow, no hardened block (`xiangshan_flat_flow`):
one synthesis of the whole tile (`XSTile_flat_synth`), every variant
below reusing it, then floorplan, timing- and routability-driven global
placement (`<flow>_gpl_driven` fails a placement that ran without
either), CTS and global route with run 39's repair. The period is the
reg2reg period at global route, the SDC (1,800 ps) minus the worst
reg2reg slack (`<flow>_kpi`), against run 39's hierarchical build.
Utilization is standard cells plus macros over the core (1.053 mm² of
standard cells and 0.859 mm² of macros, 338 of them).

The variants differ in the die and in who places the macros:

- `XSTile_flat`: ORFS's square die at `CORE_UTILIZATION` 18,
  rtl_macro_placer.
- `XSTile_flat_u30` .. `_u70`: square dies at 30 to 70 percent,
  rtl_macro_placer.
- `XSTile_flat_u60_loose`: 60 percent with rtl_macro_placer loosened:
  no minimum channel between macros, one level of physical hierarchy.
- `XSTile_flat_mpl_plan`: the planned parent's die and ports,
  rtl_macro_placer.
- `XSTile_flat_kit`: the kit's floorplan (kit/EXPORT.md, "Flat"): every
  block's macros where its own run put them, on the planned parent's
  die.
- `XSTile_flat_c50` .. `_c75`: the kit's floorplan compacted
  (`kit/compact.py`): each block's macros in their relative positions in
  a region of their area plus the block's standard cells at
  `PLACE_DENSITY`, the blocks abutting in the plan's two rows, the
  register files on the bottom row's skyline, the core from the
  utilization. `flat_kit_place.tcl` stops the floorplan unless every
  macro is placed once, FIXED, inside the core and overlapping none.
- `XSTile_flat_c75_flatten`: `XSTile_flat_c75`'s floorplan on a flat
  synthesis of its own (`SYNTH_HIERARCHICAL=0`, no partitions, no
  hierarchy in the ODB), the macros placed by instance name as in c75.

The synth column is a flow's own synthesis: `XSTile_flat`'s row carries
`XSTile_flat_synth`, which every other row but the flattened one reuses.
The endpoint column counts reg2reg endpoints at or over the SDC and at
or over 2,000 ps, where the flow's `<flow>_kpi.txt` histogram is
recorded.

<!-- kpi-flat-flow begin: written by kpi.py -->
| flow | date | die (um) | mm² | util | SDC | reg2reg period | WNS | macros | legal | synth h / GB | floorplan h / GB | place h / GB | cts h / GB | grt h / GB | endpoints over SDC / over 2,000 | worst reg2reg path | against |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `XSTile_flat` | 2026-12-07 | 3,263 x 3,263 | 10.65 | 0.18 | 1,800 | 2,601 | -801 | rtl_macro_placer | yes | 1.3 / 9.2 | 1.2 / 42.6 | 10.5 / 98 | 3.0 / 109.5 | 14.6 / 121.4 | 21,097 / 163 | `l2top/inner_l2cache/slices_0/directory/replacer_sram_opt.array/array_ext/RW0_rdata[6]` → `l2top/inner_l2cache/slices_0/directory/repl_state_s3[6]$_DFFE_PP0P_/D`: The L2 directory's replacement-state SRAM read into its stage-3 replacement-state register | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_u30` | 2026-12-07 | 2,529 x 2,529 | 6.39 | 0.30 | 1,800 | not reached: floorplan, MPL-0008 at core.frontend/inner_bpu/sc (16 macros) |  | rtl_macro_placer | no |  | 0.9 / 36.9 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_u40` | 2026-12-07 | 2,190 x 2,190 | 4.80 | 0.40 | 1,800 | not reached: floorplan, MPL-0008 at core.frontend/inner_bpu/sc (16 macros) |  | rtl_macro_placer | no |  | 1.0 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_u50` | 2026-12-06 | 1,960 x 1,960 | 3.84 | 0.50 | 1,800 | not reached: floorplan, MPL-0008 at core.frontend/inner_bpu/sc (16 macros) |  | rtl_macro_placer | no |  | 0.7 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_u60` | 2026-12-06 | 1,789 x 1,789 | 3.20 | 0.60 | 1,800 | not reached: floorplan, MPL-0008 at core.frontend/inner_bpu/sc (16 macros) |  | rtl_macro_placer | no |  | 0.8 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_u70` | 2026-12-07 | 1,657 x 1,657 | 2.74 | 0.70 | 1,800 | not reached: floorplan, MPL-0008 at core.frontend/inner_bpu/mbtb\|\|commonHR (40 macros) |  | rtl_macro_placer | no |  | 0.8 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_mpl_plan` | 2026-12-07 | 2,068 x 2,648 | 5.48 | 0.35 | 1,800 | not reached: floorplan, MPL-0008 at core.frontend/inner_bpu/sc (16 macros) |  | rtl_macro_placer | no |  | 0.7 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_c50` | 2026-12-07 | 1,967 x 1,952 | 3.84 | 0.50 | 1,800 | not reached: floorplan only (legal) |  | the kit's, compacted | yes |  | 0.6 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_c60` | 2026-12-07 | 1,790 x 1,789 | 3.20 | 0.60 | 1,800 | not reached: floorplan only (legal) |  | the kit's, compacted | yes |  | 0.6 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_c70` | 2026-12-07 | 1,608 x 1,708 | 2.75 | 0.70 | 1,800 | not reached: floorplan only (legal) |  | the kit's, compacted | yes |  | 0.6 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_u60_loose` | 2026-12-07 | 1,789 x 1,789 | 3.20 | 0.60 | 1,800 | not reached: floorplan, rtl_macro_placer reports success on an illegal placement: 5 macros 6 nm past the core, 2 SRAMs overlapping 0.744 um (OpenROAD#12680) |  | rtl_macro_placer, RTLMP_MAX_LEVEL 1, no minimum channel | no |  | 0.7 / 37.8 |  |  |  |  |  | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_c75` | 2026-12-08 | 1,739 x 1,474 | 2.56 | 0.75 | 1,800 | 1,898 | -98 | the kit's, compacted | yes |  | 0.6 / 37.8 | 5.8 / 80.6 | 11.7 / 98.6 | 6.8 / 107.9 | 48 / 0 | `core.memBlock/inner_ptw.ptw/cache/l0.array_0_0_4.array/array_ext/RW0_rdata[83]` → `core.memBlock/inner_ptw.ptw/cache/l0_ramDatas_1_entries_ppns_4[25]$_DFFE_PP_/D`: The page-table walker cache's L0 SRAM read into its L0 entry's physical page number register | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_kit` | 2026-12-09 | 2,068 x 2,648 | 5.48 | 0.35 | 1,800 | 2,423 | -623 | the kit's, on the planned die | yes |  | 0.6 / 37.8 | 6.0 / 93.7 | 3.3 / 111.8 | 5.9 / 113.9 | 1,657 / 71 | `l2top/inner_l2cache/slices_0/directory/metaAll_s3_3_state[0]$_DFFE_PP0P_/QN` → `l2top/inner_l2cache/slices_0/directory/req_s2_tag[12]$_DFFE_PP_/D`: The L2 directory's stage-3 metadata state register into its stage-2 request tag register | run 39: parent 1,964, timed flat 1,937 |
| `XSTile_flat_c75_flatten` | 2026-12-11 | 1,739 x 1,474 | 2.56 | 0.67 | 1,800 | 2,293 | -493 | the kit's, compacted; flat synthesis | yes | 17.3 / 40.5 | 0.3 / 27.8 | 4.0 / 61.7 | 3.6 / 74.2 | 4.8 / 97.2 | 15,869 / 1,218 | `core.backend.inner_intRegion.flushCopyRegVec_next_bits_r_2_robIdx_value[0]$_DFFE_PP_/QN` → `core.backend.inner_intRegion.io_wbDataPathToCtrlBlock_delayedOldestExuRedirect_bits_pc[38]$_DFFE_PP_/D`: The integer region's flush-copy ROB index register into its delayed oldest-redirect PC register | run 39: parent 1,964, timed flat 1,937 |
<!-- kpi-flat-flow end -->

rtl_macro_placer, as the flow sets it, places the 338 macros legally only
on the 0.18 die: on every smaller one, the planned die among them, it
stops with MPL-0008 in a small BPU cluster (`sc`, 16 macros; `mbtb`, 40
at 0.70), never in the big ones. With one level of physical hierarchy
and no minimum channel it finishes at 0.60 and reports success, but the
placement is illegal: 5 macros sit 6 nm past the core's top edge and two
page-table walker SRAMs overlap by 0.744 um, put there when the macros
are snapped to the tracks after placement (OpenROAD#12680). The kit's floorplan,
compacted, is legal at every utilization tried, up to 0.75: 2.55 mm² of
core, 47 % of the planned die and 24 % of `XSTile_flat`'s.

`XSTile_flat_c75` reaches 1,898 ps at global route (worst reg2reg slack
-98 ps at 1,800 ps), against `XSTile_flat`'s 2,601 on the 0.18 die and
run 39's 1,937 timed flat. Its worst path is the page-table walker
cache's L0 SRAM read into an L0 entry register. Global placement ran
routability-driven (2,596 iterations) and timing-driven, the latter only
twice. CTS took 11.7 h: hold repair, where each repaired hold endpoint
asks for the setup worst slack, which re-runs the arrival search over
the whole tile, and 3.6 h of legalization after it (the section on
`XSTile_flat_c75` below has the rest).

`XSTile_flat_kit`, the same macro positions uncompacted on the planned
die (0.355), reaches 2,423 ps (worst slack -623 ps), its worst path in
the L2 directory, the stage-3 metadata state into the stage-2 request
tag. Compacting the floorplan to 0.75 took 525 ps off it.

### The flat runs as data

The same rows of `kpi.json` (`flat_flow`), for the four flows that
reached global route: what each run was, its instance counts, and each
ORFS step's time, memory and CPU. `kpi.json`'s `_flat_flow_fields` says
what every field is and which log line or metrics file it comes from. An
empty cell is a number nobody recorded, not zero.

<!-- kpi-flat-facts begin: written by kpi.py -->
| flow | stage | SDC | period | WNS | corner | VT | synthesis | reg2reg endpoints | at or over SDC | at or over 2,000 | ORFS | OpenROAD | OpenSTA | yosys |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `XSTile_flat` | grt | 1,800 | 2,601 | -801 | FF | RVT LVT SLVT | hierarchical (`XSTile_flat_synth`) | 719,233 | 21,097 | 163 | 58710a4b | f2bd51d8 | dfe05bd3 | 0.68.bcr.3 |
| `XSTile_flat_c75` | grt | 1,800 | 1,898 | -98 | FF | RVT LVT SLVT | hierarchical (`XSTile_flat_synth`) | 719,233 | 48 | 0 | 58710a4b | f2bd51d8 | dfe05bd3 | 0.68.bcr.3 |
| `XSTile_flat_kit` | grt | 1,800 | 2,423 | -623 | FF | RVT LVT SLVT | hierarchical (`XSTile_flat_synth`) | 719,233 | 1,657 | 71 | 58710a4b | f2bd51d8 | dfe05bd3 | 0.68.bcr.3 |
| `XSTile_flat_c75_flatten` | grt | 1,800 | 2,293 | -493 | FF | RVT LVT SLVT | flat (`XSTile_flat_c75_flatten_synth`) | 693,288 | 15,869 | 1,218 | 58710a4b | f2bd51d8 | dfe05bd3 | 0.68.bcr.3 |
<!-- kpi-flat-facts end -->

The tool columns are the commits `MODULE.bazel` pinned where these
runs were built, bazel-orfs commit bfd805f3c, kept as branch
`xiangshan-flat-c75-measured`; the same for every flat run (no pin moved
between 2026-12-03 and 2026-12-11): ORFS with 20 carried patches,
OpenROAD with 28, OpenSTA as OpenROAD's submodule, yosys 0.68 from the
Bazel Central Registry with 8 (`patches/`, `orfs_source.bzl`). They are
not this branch's pins: this branch builds the same flows on newer
ORFS, OpenROAD, OpenSTA and yosys (its `MODULE.bazel`), and their
numbers will differ from these.

<!-- kpi-flat-instances begin: written by kpi.py -->
| count | `XSTile_flat` | `XSTile_flat_c75` | `XSTile_flat_kit` | `XSTile_flat_c75_flatten` |
|---|---:|---:|---:|---:|
| standard cells at synthesis | 8,602,726 | 8,602,726 | 8,602,726 | 6,872,843 |
| of them flip-flops |  |  |  | 664,045 |
| clock gates (ICG) |  |  |  | 263 |
| buffers |  |  |  | 840,055 |
| inverters |  |  |  | 295,081 |
| macros | 338 | 338 | 338 | 338 |
| ports | 1,640 | 1,640 | 1,640 | 1,640 |
| tap cells | 715,114 | 115,813 | 325,876 | 115,813 |
| endcaps | 36,998 | 18,970 | 19,468 | 18,970 |
| instances at global placement | 9,617,664 | 9,016,454 | 9,240,652 | 7,214,269 |
| of them movable | 8,852,524 | 8,852,524 | 8,852,524 | 7,050,339 |
| fixed | 764,592 | 163,343 | 387,538 | 163,343 |
| cells legalized at detailed placement | 8,339,055 | 8,334,434 | 8,292,167 | 6,609,835 |
| setup buffers in CTS | 195 | 171 | 593 | 364 |
| hold buffers in CTS | 41,613 | 262,650 | 38,675 | 130,561 |
| setup buffers at global route |  | 757 |  |  |
| cells legalized after global route's repair | 8,559,152 | 8,734,538 | 8,460,541 | 6,845,875 |
<!-- kpi-flat-instances end -->

The counts are defined in [Definitions](#definitions). The flip-flop,
clock-gate, buffer and inverter rows are filled for the flat synthesis
only: its `synth_stat.txt` lists cells by type, and the hierarchical
synthesis, made in 16 partitions, leaves that report empty
([Not measured](#not-measured)). "Fixed" at global placement is the 338
macros, the tap cells, the endcaps and 12,142 to 41,856 further fixed
instances the logs do not name; on `XSTile_flat_c75`, `report_cell_usage`
at global route counts them as tap cells.

<!-- kpi-flat-steps begin: written by kpi.py -->
| step | `XSTile_flat` min / GB / CPU % | `XSTile_flat_c75` min / GB / CPU % | `XSTile_flat_kit` min / GB / CPU % | `XSTile_flat_c75_flatten` min / GB / CPU % |
|---|---:|---:|---:|---:|
| 1_1_yosys_canonicalize |  |  |  | 1.8 / 9.7 / 99 |
| 1_2_yosys |  |  |  | 1040.0 / 40.5 / 99 |
| 1_synth |  |  |  | 2.9 / 24.9 / 99 |
| 2_1_floorplan | 14.6 / 37.8 / 363 | 14.5 / 37.8 / 339 | 13.5 / 37.8 / 395 | 3.9 / 27.8 / 588 |
| 2_2_floorplan_macro | 33.9 / 30.1 / 114 | 4.9 / 30.1 / 99 | 4.9 / 30.1 / 99 | 3.5 / 21.8 / 99 |
| 2_3_floorplan_tapcell | 4.2 / 29.5 / 99 | 4.3 / 29.4 / 99 | 4.2 / 29.5 / 99 | 3.0 / 21.4 / 99 |
| 2_4_floorplan_pdn | 16.4 / 42.6 / 99 | 10.5 / 30.2 / 99 | 13.0 / 32.0 / 99 | 7.8 / 22.1 / 99 |
| 3_1_place_gp_skip_io | 49.6 / 62.7 / 960 | 24.2 / 46.4 / 726 | 33.1 / 51.9 / 813 | 20.5 / 35.1 / 720 |
| 3_2_place_iop | 4.7 / 34.8 / 99 | 4.5 / 30.8 / 99 | 4.6 / 32.3 / 99 | 4.0 / 22.7 / 99 |
| 3_3_place_gp | 409.5 / 98.0 / 848 | 209.8 / 80.6 / 664 | 198.6 / 93.7 / 703 | 130.5 / 61.7 / 674 |
| 3_4_place_resized | 31.9 / 54.2 / 276 | 30.6 / 50.3 / 288 | 30.3 / 51.5 / 292 | 18.5 / 38.7 / 343 |
| 3_5_place_dp | 131.6 / 56.6 / 103 | 81.6 / 47.8 / 105 | 90.6 / 49.3 / 104 | 69.4 / 35.9 / 104 |
| 4_1_cts | 178.2 / 109.5 / 367 | 701.0 / 98.6 / 239 | 196.7 / 111.8 / 582 | 213.9 / 74.2 / 318 |
| 5_1_grt | 876.1 / 121.4 / 1,451 | 408.2 / 107.9 / 1,387 | 352.9 / 113.9 / 1,239 | 288.2 / 97.2 / 1,482 |
| kpi | 18.1 / 110.6 / 652 | 15.6 / 111.5 / 568 | 14.7 / 103.1 / 633 | 9.0 / 80.7 / 552 |
<!-- kpi-flat-steps end -->

`kpi` is the read of the period after global route (`<flow>_kpi`). The
three flows on the hierarchical synthesis share `XSTile_flat_synth`,
1.3 h and 9.2 GB as the scheduler recorded it (`resources.json`), its
steps not kept apart. Machine: an AMD Ryzen 9 7950X, 16 cores / 32
threads, 122 GiB of memory, 235 GiB of swap, one flow at a time.

## XSTile_flat_c75: the best flat configuration so far

The whole tile as one flow on the kit's floorplan compacted to a
utilization of 0.75: **1,898 ps** reg2reg at global route (worst slack
-98 ps at the 1,800 ps SDC), on a 1,739 x 1,474 um die. This section is
what was recorded when it was built (2026-12-07/08), for anyone who
wants to set it beside another tool's result. What is not here was not
measured; "Reproduce it yourself" below is how to get it.

### What was built

| | |
|---|---|
| Design | XiangShan Kunminghu `XSTile` (core and L2), the surgered RTL every flow here uses (`surgery/`), integer-only configuration with a small last-level cache ("What is deliberately broken") |
| Platform | asap7 (`asap7sc7p5t`), ORFS's default corner (FF), `ASAP7_USE_VT = RVT LVT SLVT` |
| Memories | 329 SRAM macros from `AUTO_MEMORIES` and 9 register-file macros from `generate_ram`: generated models, not foundry memories |
| SDC | `constraints.sdc`: one clock, 1,800 ps; boundary paths as `set_max_delay` targets (378.4 ps with a register at one end, 283.8 ps straight through); reset a false path; the L2 data SRAMs' read a two-cycle path, as the RTL states; `set_max_fanout 32` |
| Synthesis | `XSTile_flat_synth`: yosys with the slang frontend, ORFS's hierarchical synthesis (`SYNTH_HIERARCHICAL=1`, 16 partitions), kept modules in the ODB (`OPENROAD_HIERARCHICAL=1`) |
| Die / core | 1,739.396 x 1,473.5 um / 2,549,810 um² of core; utilization 0.750 at floorplan (IFP-0104) |
| Macros | 338, FIXED, from `XSTile_flat_c75_compact_macros.tcl` (`kit/compact.py`), checked by `flat_kit_place.tcl` |
| Placement | `PLACE_DENSITY=0.72`, timing- and routability-driven global placement, diamond legalizer (`-max_displacement {450 450}`), `ENABLE_DPO=0` |
| Repair | setup at floorplan, CTS and global route with `SETUP_REPAIR_PHASES=PARALLEL_EVAL`, `SETUP_REPAIR_EFFORT=high`, `TNS_END_PERCENT=100`, `SKIP_LAST_GASP=1`; at global route reg2reg first at every violating endpoint, the boundary groups after it at 1 % (`grt_reg2reg_scope.tcl`); hold repaired in CTS only (`HOLD_SLACK_MARGIN=-1000` at global route) |
| Routing | global route only, M2 to M9, `ROUTING_LAYER_ADJUSTMENT=0.1`, `-congestion_iterations 0 -allow_congestion`, pin access skipped (`SKIP_PIN_ACCESS=1`), antenna repair skipped. No detailed route. |
| PDN | the platform's `BLOCKS_grid_strategy.tcl` |
| Tools | at bazel-orfs bfd805f3c (branch `xiangshan-flat-c75-measured`), not this branch's newer pins: Bazel 9.1.1; OpenROAD f2bd51d8 with 28 carried patches, its OpenSTA at dfe05bd3; ORFS 58710a4b with 20 carried patches; yosys 0.68 with 8 carried patches, abc 0.68, sv-elab 2026-11-24 (`MODULE.bazel`, `orfs_source.bzl`, `patches/`) |
| Machine | AMD Ryzen 9 7950X, 16 cores / 32 threads, 122 GiB of memory, 235 GiB of swap |

Every variable of each stage is in the stage's generated
`results/asap7/XSTile/flat_c75/<stage>.short.mk` under `bazel-bin`, a
few kilobytes each.

### Size

| | |
|---|---:|
| Standard cells at synthesis (`1_synth.json`) | 8,602,726 |
| Standard-cell area at synthesis | 1,053,360 um² |
| Macros / macro area | 338 / 858,817 um² |
| Nets / ports at synthesis | 8,628,350 / 1,640 |
| Instances at global placement (GPL-0006) | 9,016,454: 8,852,524 movable, 163,343 fixed (338 macros, 115,813 tap cells, 18,970 endcaps, 28,222 the log does not name; `report_cell_usage` at global route counts all 163,005 non-macro ones as tap cells), 587 dummy |
| Instances at the start of the second global placement, 3_3 (GPL-0006) | 8,002,387 |
| Cells legalized at detailed placement ("Total cells") | 8,334,434 |
| Cells legalized after global route's repair ("Total cells") | 8,734,538 |
| reg2reg endpoints timed at global route | 719,233 |
| `5_1_grt.odb` | 11.6 GB |

At global route, `report_cell_usage` counts (`kpi.json`,
`grt_cell_usage`):

| cell class | count |
|---|---:|
| Sequential cells (flip-flops and latches) | 691,464 |
| Clock gates | 271 |
| Clock buffers / clock inverters | 102,272 / 2,698 |
| Timing-repair buffers (setup and hold) | 792,657 |
| Inverters | 588,256 |
| Tie cells | 252,265 |
| Tap cells | 163,005 |
| Multi-input combinational cells | 6,304,655 |
| Macros | 338 |
| **Total** (2,024,459 um²) | **8,897,881** |

A count by type at synthesis was not made. The flat synthesis of the
same RTL has 664,045 flip-flops at synthesis
([How many flip-flops are there?](#how-many-flip-flops-are-there)).

### Time and memory per stage

Wall-clock and peak resident memory of each ORFS step, from the build's
own log, one step at a time on the machine above; CPU is user+system
over wall-clock, the average number of busy threads.

| stage | step | wall-clock | peak memory | CPU |
|---|---|---:|---:|---:|
| synth | `XSTile_flat_synth` (shared, measured with `XSTile_flat`) | 1.3 h | 9.2 GB | not recorded |
| floorplan | 2_1 floorplan, with its setup repair (522 s) | 14.5 min | 37.8 GB | 339 % |
| | 2_2 macro placement from the kit | 4.9 min | 30.1 GB | 99 % |
| | 2_3 tap cells | 4.3 min | 29.4 GB | 99 % |
| | 2_4 PDN | 10.5 min | 30.2 GB | 99 % |
| place | 3_1 global placement without IOs (1,192 s in `global_placement`) | 24.2 min | 46.4 GB | 726 % |
| | 3_2 pin placement | 4.5 min | 30.8 GB | 99 % |
| | 3_3 global placement (12,119 s in `global_placement`) | 3.5 h | 80.6 GB | 664 % |
| | 3_4 `repair_design` (1,500 s) | 30.6 min | 50.3 GB | 288 % |
| | 3_5 detailed placement (4,030 s in `detailed_placement`) | 1.4 h | 47.8 GB | 105 % |
| cts | 4_1 clock tree, setup and hold repair, legalization | 11.7 h | 98.6 GB | 239 % |
| grt | 5_1 global route and repair | 6.8 h | 107.9 GB | 1,387 % |
| | reading the period afterwards (`XSTile_flat_c75_kpi`) | 15.6 min | 111.5 GB | 568 % |
| **floorplan to global route** | | **24.9 h** | **107.9 GB** (111.5 GB with the period read) | |

Inside global route: the first `global_route` 1,600 s, `repair_design`
2,148 s, its legalization 2,490 s, `repair_timing` on reg2reg at every
violating endpoint 12,089 s (3.4 h, half the stage), the four other
groups 865 s together, the `vt_swap`/reroute pass 999 s over the five
groups. Every step reads the SDC again: the nine reads the log shows
between macro placement and global route took 223 to 241 s each, 35
minutes together, and CTS's another 223 s.

Inside CTS, from its `4_1_cts.log` (each command's "Took" line, the
tools' runtime messages in brackets; `kpi.json`, `cts_phases`):

| step | wall-clock | what it did |
|---|---:|---|
| `read_sdc` | 223 s | |
| `clock_tree_synthesis` | 2,309 s (CTS-0500) | the tree, 877 latency-balancing delay buffers |
| `detailed_placement` | 895 s (DPL-0500 889 s) | 8,439,412 cells, 1,046,441 moves, displacement 1,044,640.5 um total, 235.9 um max, utilization 78.2 % |
| `estimate_parasitics` | 58 s | |
| `repair_timing`, setup | 1,092 s (RSZ-0505) | 171 buffers inserted, 32 removed, 7,559 instances resized; worst setup slack -5,537 to -5,382 ps, 198,015 to 180,695 violating endpoints; not every violation repaired (RSZ-0062) |
| `repair_timing`, hold | 22,899 s, 6.4 h (RSZ-0506) | 94,624 endpoints with hold violations at the start (RSZ-0046); worst hold slack -1,089.5 to -1,016.5 ps, hold TNS -18.2 to -4.9 million ps; 262,650 hold buffers, 828 instances resized; not every violation repaired (RSZ-0066) |
| `detailed_placement` | 13,137 s, 3.6 h (DPL-0500 13,074 s) | 8,702,201 cells, 391,331 moves, displacement 2,855,825.2 um total, 166.5 um max, utilization 79.0 % |
| `check_placement` | 146 s | |
| `estimate_parasitics` | 610 s | |
| `read_db`, `write_sdc`, `write_db` | 30 s | |
| the rest, untimed (start-up, reading the libraries) | 658 s | |
| **total** | **42,057 s, 11:40:57** | 98.6 GB peak |

Hold repair and the legalization of its buffers take 10.0 h of the
11.7 h. The hold violations at the start of hold repair, about 1 ns, are
far larger than any data path's own hold problem and match the clock
tree's 1,046 ps spread of insertion delay over the sinks (the clock tree
at global route, below): they come from clock skew. Three stack samples
taken while the stage ran were all in hold repair,
`RepairHold::repairEndHold` asking `Sta::worstSlack` for the setup worst
slack, which was running `Search::findAllArrivals` over the tile.

### Placement, clock tree and route

| | |
|---|---:|
| Global placement iterations (3_3) | 3,146, of them 2,596 in routability mode |
| Timing-driven passes | 2 (GPL-0100, both "virtual") |
| Routability inflation | 108,615 um², 9.8 % of the movable area |
| Final routability congestion (`gpl__routability__congestion`) | 0.92 |
| Utilization before detailed placement | 76.5 % |
| Detailed placement displacement, mean / max | 0.44 um / 237 um |
| Placement violations after detailed placement, CTS and global route | 0 |
| Setup buffers / hold buffers inserted in CTS | 171 / 262,650 |
| Setup buffers inserted at global route | 757 |
| Global-route wirelength, first route / after repair | 145,802,766 um / 148,599,251 um |
| Vias, first route / after repair | 79,037,482 / 92,980,284 |

Global route runs with congestion allowed and no congestion iterations,
so the first route's report is the demand as placed, not a converged
route (GRT-0096):

| layer | resource | demand | usage | max H / max V / total overflow |
|---|---:|---:|---:|---:|
| M2 | 58,199,341 | 39,839,215 | 68.45 % | 108 / 2 / 600,378 |
| M3 | 65,222,664 | 46,055,193 | 70.61 % | 2 / 59 / 590,395 |
| M4 | 50,146,159 | 30,377,977 | 60.58 % | 23 / 2 / 330,928 |
| M5 | 49,838,160 | 28,901,661 | 57.99 % | 2 / 19 / 185,155 |
| M6 | 45,084,724 | 22,183,506 | 49.20 % | 35 / 1 / 211,654 |
| M7 | 62,341,584 | 21,967,042 | 35.24 % | 1 / 18 / 153,527 |
| M8 | 48,290,650 | 18,505,758 | 38.32 % | 21 / 2 / 210,911 |
| M9 | 48,292,376 | 12,646,929 | 26.19 % | 1 / 15 / 106,488 |
| **total** | 427,415,658 | 220,477,281 | 51.58 % | 193 / 118 / 2,389,436 |

Half the routing resource is used and the route still overflows by 2.4
million: the period above is a global-route estimate on a route that
would not pass detailed route as it stands.

The clock tree at global route (`kpi.json`, `grt_clock_tree`):

| | |
|---|---:|
| Cells on the clock's fanout: clock buffers, clock inverters, clock gates | 105,241: 102,272, 2,698, 271 |
| Of the buffers, CTS's latency-balancing delay buffers | 618 |
| Sinks: sequential cells and macros | 691,802 |
| Cells between the clock port and a sink | 60 to 93; 82 for 461,630 sinks |
| Clock arrival where the port's buffered wire reaches the tree's root | 308 ps |
| Insertion delay, min / max (`report_clock_latency`, rise) | 1,308 ps / 2,355 ps |
| Latency spread over the sinks | 1,046 ps |
| Skew of the worst setup pair (`report_clock_skew`) | 807 ps |

The clock port is on the die's top-left corner (0, 1,471 um); 13
buffers carry the clock 1,480 um (Manhattan) to the root of the tree
near the core's centre.

![XSTile_flat_c75's macros, labelled](c75_macros.png)

![XSTile_flat_c75 at global route: placement density](c75_density.png)

![XSTile_flat_c75 at global route: routing congestion](c75_congestion.png)

![XSTile_flat_c75 at global route: pin density](c75_pins.png)

The macros as placed, then OpenROAD's placement-density, routing-congestion
and pin-density heat maps of the global-route ODB (`gui::dump_heatmap`,
plotted bin by bin; congestion is used over available routing capacity per
GCell, all layers). Routing is hottest in the narrow gap between the top of
the row of four SRAM arrays and the bottom of the tall macro above
their right end (y about 620 um, x 1,500 to 1,600 um), and along the die's right edge below that
macro (x over 1,620 um, y 150 to 400 um), both over 120 % of capacity;
the open logic between the macros is mostly at 60 to 100 %. Pictures of
the clock tree and the worst path were not made: `save_image -web`
draws the same frame whatever display options it is given, so it cannot
show one net or one path ([Not measured](#not-measured)).

### Timing

![reg2reg endpoints by period, the flat flows](kpi_flat_hist.png)

Every reg2reg endpoint's period (the SDC period minus its slack) in
10 ps bins, on a log scale; the dashed rule is the 1,800 ps SDC, the
dotted one the 2,000 ps goal.

| group | worst slack | period | worst path |
|---|---:|---:|---|
| reg2reg | -98 ps | **1,898 ps** | `core.memBlock/inner_ptw.ptw/cache/l0.array_0_0_4.array/array_ext/RW0_rdata[83]` → `core.memBlock/inner_ptw.ptw/cache/l0_ramDatas_1_entries_ppns_4[25]$_DFFE_PP_/D` |
| in2reg (`set_max_delay` 378.4 ps) | +357 ps | | `auto_l2top_inner_plic_int_in_0_0` → `intBuffer_1.auto_out_0_0$_DFF_PP0_/D` |
| reg2out (`set_max_delay` 378.4 ps) | +2 ps | | `l2top/inner_beu.global_interrupt_3$_DFFE_PP0P_/QN` → `auto_l2top_inner_beu_int_out_0` |

Of 719,233 reg2reg endpoints, 48 are at or over 1,800 ps and none is at
or over 2,000 ps. The period is one endpoint: the worst is alone in
the 1,890 ps bin, the next is under 1,840 ps, 34 are at or over
1,810 ps. That worst path is an SRAM read, the page-table walker
cache's L0 array into an L0 entry's physical-page-number register,
inside MemBlock's logic. `XSTile_flat_kit`, the same macros uncompacted,
has 1,657 endpoints at or over 1,800 ps and 71 at or over 2,000 ps.

The ten worst reg2reg endpoints are two paths (`kpi.json`,
`grt_worst_paths`, from `report_checks -format json`). A cell arc is a
cell's input to its output, its delay including the load it drives; a
wire arc is the wire from a driver to the next cell's input. Distances
are Manhattan.

| | the worst endpoint | the next nine |
|---|---:|---:|
| path | the L0 SRAM read above | intRegion's `pipeToALU0.io_out_bits_ctrl_fuType[23]` into vecRegion's write-back busy tables (`vpWbFuBusyTable`, `v0WbFuBusyTable`) |
| slack | -97.9 ps | -30.9 to -25.8 ps |
| clock latency, launch / capture | 1,845.5 / 1,662.4 ps | 1,708.3 / 1,662.3 ps |
| data path | 1,720.8 ps | 1,809.2 ps |
| cell arcs / wire arcs | 389.5 / 1,331.3 ps | 1,300.4 / 508.7 ps |
| cells on the path, of them buffers and inverters | 13, 10 | 83, 40 |
| start to end / along the path | 908 / 2,498 um | 576 / 4,682 um |

The next nine are given for the worst of them. The worst path is wire:
the SRAM's pins are 908 um from the register, three-quarters of the data path
is wire, and the launch clock arrives 183 ps after the capture clock.
The next nine are logic: 83 cells at 16 ps each.

Hold at global route (`kpi.json`, `grt_hold`): worst slack -404.1 ps,
total -595,422 ps, 10,605 endpoints negative. The worst is inside
intRegion's `exuALU2_AluI2f`, `i2f/result_r_1[14]` into
`io_out_bits_toFpRf_bits[14]`. Hold is repaired in CTS only (the table
above); nothing repairs it after global route's parasitics and setup
repair.

Power at global route (`kpi.json`, `grt_power_w`; `report_power` at
1,800 ps with OpenSTA's default activity, no simulation activity, so
not a CoreMark/Joule point, [Power](#power)):

| group | internal | switching | leakage | total |
|---|---:|---:|---:|---:|
| Sequential | 0.707 W | 0.038 W | 0.010 W | 0.755 W (27.7 %) |
| Combinational | 0.306 W | 0.445 W | 0.017 W | 0.767 W (28.1 %) |
| Clock | 0.739 W | 0.324 W | 0.000 W | 1.063 W (39.0 %) |
| Macro | 0.103 W | 0.003 W | 0.042 W | 0.149 W (5.5 %) |
| **Total** | 1.849 W | 0.808 W | 0.069 W | **2.726 W** |

The first `report_power` on the loaded ODB took over 30 minutes.

Not measured on this run ([Not measured](#not-measured) has the whole
list): the zero-wire floor, the one-flop-loop floors with and without
wire, and useful-skew and threshold-voltage headroom. `floor_wire` on
the loaded ODB took the odb-debug session past its memory limit, 90 GB
resident and 60 GB of swap at its peak, and the kernel stopped it; the
other floors need the same session and were not run after it.

### On a flat synthesis: XSTile_flat_c75_flatten

The same floorplan, macro positions and settings on a synthesis of the
whole tile with no hierarchy kept (`SYNTH_HIERARCHICAL=0`, no
partitions, `OPENROAD_HIERARCHICAL=0`), built 2026-12-09/11:

| | `XSTile_flat_c75` (hierarchical synthesis) | `XSTile_flat_c75_flatten` |
|---|---:|---:|
| **reg2reg period at global route** | **1,898 ps** | **2,293 ps** |
| reg2reg endpoints at or over 1,800 ps | 48 of 719,233 | 15,869 of 693,288 |
| reg2reg endpoints at or over 2,000 ps | 0 | 1,218 |
| Standard cells at synthesis | 8,602,726 | 6,872,843 |
| Flip-flops / clock gates at synthesis | not measured / not measured | 664,045 / 263 |
| Sequential cells / clock gates at global route | 691,464 / 271 | not measured |
| Utilization at floorplan (IFP-0104) | 0.750 | 0.674 |
| Standard-cell area at synthesis | 1,053,360 um² | 858,699 um² |
| Synthesis | 1.3 h / 9.2 GB | 17.3 h / 40.5 GB (9.8 h of it one `abc` run, by the step's log) |
| Floorplan | 0.6 h / 37.8 GB | 0.3 h / 27.8 GB |
| Place | 5.8 h / 80.6 GB | 4.0 h / 61.7 GB |
| CTS | 11.7 h / 98.6 GB | 3.6 h / 74.2 GB |
| Global route | 6.8 h / 107.9 GB | 4.8 h / 97.2 GB |
| Routability-mode placement iterations | 2,596 | 1,068 |
| Utilization before detailed placement | 76.5 % | 68.5 % |
| Hold buffers inserted in CTS | 262,650 | 130,561 |
| Global-route wirelength, first route | 145,802,766 um | 109,984,312 um |
| Total overflow, first route | 2,389,436 | 569,759 |
| Routing resource used, first route | 51.58 % | 38.81 % |

The flat synthesis has a fifth fewer cells and less area, a quarter less
wire and a quarter of the overflow, and its place, CTS and global route
take half the time; it is 395 ps slower, and not by a tail: 15,869
endpoints are over the SDC where the hierarchical netlist has 48. Its
worst path runs inside the backend's integer region, from a flush-copy
ROB index register to the delayed oldest-redirect PC register. Why the
smaller netlist is slower was not measured.

### Possible improvements to OpenROAD

What this run and its neighbours measured, each a place where the tools,
not the design, set the result or the time:

- **Hold repair in CTS.** 11.7 h here against 3.0 to 3.6 h for the same
  tile on the other dies and the flat synthesis. All three stack
  samples were hold repair asking for the setup worst slack and the
  timer finding all arrivals again; the legalization after it took
  3.6 h for 262,650 buffers.
- **rtl_macro_placer returns success on an illegal placement**
  (OpenROAD#12680): at 0.60 with one level of physical hierarchy and no
  minimum channel, 5 macros 6 nm past the core and two SRAMs overlapping
  by 0.744 um.
- **rtl_macro_placer stops with MPL-0008 where a legal placement
  exists** (OpenROAD#12681): it places these 338 macros only on the 0.18
  die, 10.65 mm²; the kit's compacted floorplan is legal at 0.75,
  2.56 mm², and 703 ps faster at global route.
- **Timing after hierarchical synthesis** (ORFS#4968): the hierarchical
  synthesis result reads 8,457 ps where the flat one reads 1,309 ps, the
  difference being fanout across kept modules; buffer trees built from
  the hierarchy bring it to 1,345 ps in 102 s.
- **Reading the SDC**: about four minutes at every step, 35 minutes
  over the nine reads logged.
- **Global route's setup repair**: 3.4 h on reg2reg for a result set by
  one endpoint; and the route it repairs on overflows by 2.4 million
  with half the resource used.
- **Flat synthesis**: 17.3 h, 9.8 h of it in a single-threaded `abc`
  run, for a netlist that routes 395 ps slower.

### Macros balanced on their own in CTS: OpenROAD #12711

CTS clusters macros within its macro diameter, by default twice the
largest macro (CTS-0029: 1,119.6 um here, 84 macro clusters), and
balances the macro tree to the register tree on its mean arrival only.
OpenROAD #12711 clusters macros within 50 um (129 clusters) and
balances each on its own. A/B on the same `3_place.odb` and the same
OpenROAD build, without and with #12711, CTS and global route in a
dirty lane, measured at global route:

| | without | with #12711 |
|---|---:|---:|
| reg2reg period | 1,897.9 ps | 1,893.0 ps |
| reg2reg endpoints over 1,800 ps / 2,000 ps | 48 / 0 | 31 / 0 |
| worst path | the L0 SRAM read (`l0.array_0_0_4` -> `l0_ramDatas_1_entries_ppns_4[25]`) | the same path |
| hold WNS / TNS / violators | -404.1 ps / -595,422 ps / 10,605 | -325.6 ps / -516,188 ps / 9,708 |
| hold violators at macro inputs (worst) | 6,000 (-161.6 ps) | 5,219 (-164.8 ps) |
| worst setup-pair skew | 807.1 ps | 711.3 ps |
| clock buffers / delay buffers | 88,833 / 618 | 89,189 / 535 |
| CTS hold repair: violators at its start / hold buffers | 94,624 / 262,650 | 88,798 / 251,881 |

Before setup repair in CTS, 13,805 of the 94,579 hold violators
(15 %) are at macro inputs (29,762 macro data pins); the rest are flop
to flop, so most of the clock skew hold repair pays for is the
register tree's, not the macros'. The 338 macro clock pins arrive
between 1,716 and 2,387 ps without #12711. The gain is modest: -4.9 ps
is 0.26 % of the period, and the run-to-run noise of XSTile at global
route was not measured. The runtimes are not comparable: the arm with
#12711 ran beside other jobs, partly in swap.

### Reproduce it yourself

No write-up answers every question. To reproduce the numbers here
exactly, check out branch `xiangshan-flat-c75-measured` (bazel-orfs
bfd805f3c), the tree they were built from. This pull request's branch,
or `main` once it is merged, builds the same flows on newer tools, and
its numbers will differ. Either way, with nothing installed but
bazelisk:

```
# what will run, in which order, and what it is expected to need
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:build_flat_c75 -- --plan-only
# synthesis to global route, then the period (XSTile_flat_c75_kpi)
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:build_flat_c75
# the result in OpenROAD's web viewer: the link is printed when the design has loaded
bazelisk run //test/coremark_joule/designs/asap7/xiangshan:XSTile_flat_c75_grt -- gui_grt
```

The other variants are `build_flat` (rtl_macro_placer on the 0.18 die),
`build_flat_kit`, `build_flat_c50` to `_c70`, `build_flat_u30` to
`_u70`, `build_flat_mpl_plan` and `build_flat_c75_flatten`; each stage
is also a target of its own (`XSTile_flat_c75_floorplan`, `_place`,
`_cts`, `_grt`), each with a `gui_<stage>` form. The period and the
endpoint histogram are in
`bazel-bin/test/coremark_joule/designs/asap7/xiangshan/XSTile_flat_c75_kpi.txt`.
For questions rather than pictures, the odb-debug daemon on the same
ODB answers them (`.claude/skills/odb-debug`, `tools/odb_debug/README.md`):
worst paths, the floors, pictures of any area without a display.

Plan the machine for about 27 hours and 128 GB of memory with swap
behind it: synthesis 1.3 h / 9 GB, floorplan 0.6 h / 38 GB, place
5.8 h / 81 GB, CTS 11.7 h / 99 GB, global route 6.8 h / 108 GB, the
period read 0.3 h / 111 GB. Before the floorplan come the register
files and the blocks' own synthesis and floorplans, which the
compaction reads; their time is not in these numbers, and `--plan-only`
lists them. Loading the result in the viewer with timing: the
flattened run's ODB, 7.0 M instances, took 337 s and about 60 GB, and
c75's is larger. One such job fits the machine at a time.

## Comparing against another tool: questions and answers

For anyone setting one of these runs beside a run of the same tile in
another tool. Each answer names the file or section its numbers come
from.

### What SDC period do the flows use, and is it the kit's?

Every flow reads `constraints.sdc`: one clock on port `clock` at
**1,800 ps**, boundary paths as `set_max_delay` targets (378.4 ps with a
register at one end, 283.8 ps straight through), reset a false path, the
L2 data SRAMs' read a two-cycle path as the RTL states, `set_max_fanout
32`. The kit ships that same file as `constraints/XSTile.sdc`
(`kit/kit.bzl`), so a kit exported from this commit asks for 1,800 ps
too. The file asked for 473 ps through run 35 (built 2026-11-21), and
the kit's reference snapshot (`kit/snapshot`, run 34, 2026-11-18) was
built at 473 ps: a kit exported before the change carries 473 ps. It was changed
because the result follows the period repair is asked for: the same
tile reached 1,822 ps at a 473 ps SDC under repair of 1 % of the
violating endpoints (run 35) and 1,937 ps at 1,800 ps under repair of
all of them (run 39), and at 1,400 ps the parent got slower (run 40).
1,800 ps is just under what the tile reaches, so the build ends near
timing closure ([The 333 ps goal](#the-333-ps-goal), the comment in
`constraints.sdc`). The boundary budgets are the same at both. A
comparison should state the SDC on both sides and use the same one.

### Was each stage tuned for runtime or for result quality?

Mostly for a run that finishes on a 128 GB machine in about a day; the
settings are `XS_PARENT` and `xiangshan_flat_flow` in `xiangshan.bzl`,
and each stage's `results/asap7/XSTile/<variant>/<stage>.short.mk`
lists what it ran with. For `XSTile_flat_c75`:

| stage | on | off, or reduced | trades result for time? |
|---|---|---|---|
| Synthesis | yosys with the slang frontend, ABC's speed script, clock gates mapped to ICG cells (`xs_icg.ys`) | hierarchical: ORFS's kept modules, in 16 partitions (`SYNTH_HIERARCHICAL=1`, `SYNTH_NUM_PARTITIONS=16`), so nothing is optimised across a kept module; ABC gets no delay target (ORFS #4585); `SKIP_EXTRACT_FA=1` | **yes**: 1.3 h against 17.3 h flat. On c75's floorplan the hierarchical netlist is also the faster one, 1,898 against 2,293 ps |
| Floorplan | `repair_timing -setup` on synthesis's buffers; macros fixed from the kit's floorplan | | no |
| Global placement | timing-driven and routability-driven, both (`<flow>_gpl_driven` fails a run without either); `GPL_KEEP_OVERFLOW=0`; `PLACE_DENSITY=0.72` | | no; the timing-driven pass ran twice in 3,146 iterations |
| Placement repair | `repair_design` (3_4) | `repair_timing` at placement (`ENABLE_PLACE_REPAIR_TIMING` not set) | **yes** |
| Detailed placement | diamond legalizer, `-max_displacement {450 450}` | detailed placement optimisation (`ENABLE_DPO=0`) | **yes** |
| CTS | clock tree, then `repair_timing` for setup and hold, at every violating endpoint (`TNS_END_PERCENT=100`, `SETUP_REPAIR_PHASES=PARALLEL_EVAL`, `SETUP_REPAIR_EFFORT=high`) | the last-gasp pass (`SKIP_LAST_GASP=1`) | the skip: **yes**; the effort is the highest there is |
| Global route | `repair_design`, then `repair_timing -setup` on reg2reg at every violating endpoint, effort high, then a `vt_swap`/reroute pass | congestion iterations (`-congestion_iterations 0 -allow_congestion`); the boundary groups repaired at 1 % of their endpoints; hold repair (`HOLD_SLACK_MARGIN=-1000`, left to CTS); the last-gasp pass; antenna repair (`SKIP_ANTENNA_REPAIR=1`, its wires set the stage's peak memory); pin access (`SKIP_PIN_ACCESS=1`, DRT-0073 on the generated macros' pins) | **yes**: the route is not converged and overflows, and the period is estimated on it |
| Detailed route, fill, extraction, final report | | all of it: the flows stop at global route; `SKIP_REPORT_METRICS=1` skips each stage's metrics report | **yes**: no routed-wire parasitics, no DRC |

So the result-for-time trades are: hierarchical synthesis in
partitions, no timing repair at placement, no detailed placement
optimisation, no last-gasp repair, a global route that is allowed to
overflow, and no detailed route. Where the flow spends time for result:
repair at the highest effort over every violating reg2reg endpoint at
floorplan, CTS and global route, 3.4 h of global route's 6.8 h, and
11.7 h of CTS (the three stack samples taken there were all in hold
repair; the split was not measured). Nothing was swept: one run per
configuration, no seeds, no tuning of `PLACE_DENSITY` or the fanout cap.

### Which run uses the same die and macro placement as the kit's planned floorplan?

`XSTile_flat_kit`: the planned parent's die, 2,067.726 x 2,648.47 um
with its ports, and every one of the 338 macros where the kit's
`floorplan/flat/XSTile.def` puts it (`kit/flat_macros.py`,
`flat_kit_place.tcl`, which stops the floorplan unless every macro is
placed once, fixed, inside the core and overlapping none). 2,423 ps,
utilization 0.355, 1,657 reg2reg endpoints at or over 1,800 ps and 71 at
or over 2,000 ps. `XSTile_flat_c75` is the same macro arrangement
compacted onto a die 47 % of that size (`kit/compact.py`): it is the
best period, not the kit's floorplan. Rows `XSTile_flat_kit` and
`XSTile_flat_c75` of [the flat flow's table](#the-flat-flow).

### Why might another tool's instance count be far lower, or higher?

Because the count depends on what is counted and when
([Definitions](#definitions), [the instance table](#the-flat-runs-as-data)).
For `XSTile_flat_c75`:

| | instances |
|---|---:|
| Standard cells at synthesis, hierarchical | 8,602,726 |
| The same RTL synthesised flat | 6,872,843, of them 664,045 flip-flops, 263 clock gates, 840,055 buffers, 295,081 inverters |
| Tap cells and endcaps the floorplan adds (they grow with the die: 345,344 on the kit's die, 752,112 on the 0.18 die) | 115,813 + 18,970 |
| Synthesis buffers removed by timing-driven global placement, then buffers `repair_design` inserted (3_4) | -1,015,621, +495,977 |
| Hold buffers inserted in CTS (38,675 on the kit's die, 130,561 on the flat synthesis) | 262,650 |
| Setup buffers inserted in CTS / at global route | 171 / 757 |
| Movable standard cells after global route's repair | 8,734,538 |
| Macros: 329 SRAMs and 9 register files | 338 |
| Cells inside the 9 register-file macros, counted in none of the above | 2,368,942, of them 140,754 flip-flops |

The rows are what the logs report, not a ledger: the clock tree's
buffers (105,241 cells on the clock at global route), what floorplan's repair changed (8,852,524 movable instances
at global placement against 8,602,726 cells at synthesis) and cells
repair removed are not itemised ([Not measured](#not-measured)). A
count can therefore differ by millions with the same design: flat
against hierarchical synthesis (a fifth), tap cells and endcaps (0.13 to
0.75 million with the die), hold buffers (0.04 to 0.26 million with the
floorplan, and none if hold is not repaired), how much buffering repair
leaves, and whether the register files are macros, compiled memories or
2.4 million flattened cells. Compare like with like: standard cells at
synthesis, without tap cells, with the register files stated.

### How many flip-flops are there?

The flat synthesis has 664,045 flip-flop cells and 263 clock gates
(`synth_stat.txt` of `XSTile_flat_c75_flatten`). The hierarchical
synthesis the other flat flows use was not counted by cell type
([Not measured](#not-measured)); after global route, `XSTile_flat_c75`
has 691,464 sequential cells (flip-flops and latches) and 271 clock
gates (`report_cell_usage`). It has 719,233 reg2reg endpoints, which
include macro pins, against the flat synthesis's 693,288. The kit's
netlist, a third synthesis of the same RTL with the plan's kept
modules, has 735,358 flip-flops among 7,943,526 cells
(`kit/pinned/facts.json`, 2026-11-18). On top of each, the nine register
files hold 140,754 flip-flops inside their macros (`kpi.json`,
`regfile_macros`), and every SRAM bit is in a macro.

### How are register files modelled?

As hard macros, at every stage. Each of the nine is generated by
OpenROAD's `generate_ram` from a `*.regfile` spec as a placed
standard-cell array (RVT cells: flip-flops, AND/OR/AO22/AOI22 read
multiplexers, write decode), implemented in a flow of its own through
global route, and abstracted there (`_regfile_macro` in `xiangshan.bzl`,
`abstract_stage = "grt"`): the tile sees a LEF and a `.lib`
(`results/asap7/<RegFile>/base/<RegFile>.lef`, `<RegFile>_typ.lib`).
The tile's stages before CTS time against the macro's pre-layout `.lib`
(`results/asap7/<RegFile>/pre_layout/`), CTS and global route against
the one written at the macro's own global route. They are never dissolved into
the tile's cells in these flows, so the tile's placement, CTS and
repair do not touch their insides, and their cells are in no count of
the tile.

| register file | words x bits | read / write ports | flip-flops | cells at its synthesis |
|---|---:|---:|---:|---:|
| IntRegFile | 224 x 64 | 12 / 9 | 14,560 | 424,707 |
| FpRegFile | 256 x 64 | 14 / 7 | 16,496 | 486,208 |
| VfRegFile | 128 x 128 | 14 / 7 | 16,482 | 461,476 |
| RobEntryFile | 352 x 21 | 16 / 8 | 7,392 | 312,024 |
| RenameBufferFile | 352 x 20 | 16 / 8 | 7,040 | 302,848 |
| FtqEntryQueue | 64 x 56 | 4 / 1 | 3,584 | 30,048 |
| FtqMetaQueueCommit | 64 x 10 | 1 / 1 | 640 | 3,866 |
| FtqMetaQueueRedirect | 64 x 211 | 2 / 1 | 13,504 | 76,715 |
| FtqMetaQueueResolve | 64 x 954 | 1 / 1 | 61,056 | 271,050 |
| **all nine** | 140,320 bits | | **140,754** | **2,368,942** |

(`kpi.json`, `regfile_macros`: the specs, and each macro's own
`synth_stat.txt`. IntRegFile's read ports are banked, four address and
data buses each.) The `.lib` read-arc delays, clock to read data, are
not tabulated here: the abstracts are 0.1 to 7.5 MB each
([Not measured](#not-measured)). They are generated models, written by ORFS's abstract step from the
FF libraries the flow loads (ORFS names every abstract `_typ.lib`), not
a memory compiler's. A comparison must treat them
the same way on both sides: the same `.lib` as a macro (the kit ships
them in `macros/lib/` and `macros/lef/`), or the same gate netlist
flattened (`macros/verilog/`), and say which; a register file
synthesised or compiled differently changes the instance count by
millions and the paths through it. The 329 SRAMs are `AUTO_MEMORIES`
macros from a model that is not characterised silicon, with a LEF and a
`.lib` each.

### Which library corner, threshold voltages and clock model?

asap7 `asap7sc7p5t`, ORFS's default corner for the platform, FF
(`*_FF_nldm_*.lib`), one corner for setup and hold; `constraints.sdc` sets no derating,
on-chip variation or clock uncertainty of its own. Threshold
voltages: RVT, LVT and SLVT, all three, from synthesis on
(`ASAP7_USE_VT = RVT LVT SLVT`); repair swaps between them. The clock is
ideal through floorplan and placement and propagated from CTS on, so the
period at global route includes the built clock tree's skew. Clock
gates are ASAP7's ICG cell, in the tree. Columns "corner" and "VT" of
[the facts table](#the-flat-runs-as-data); the same table has the tool
pins, where yosys is a Bazel Central Registry release and so a version,
not a commit.

### Why are there no DRC numbers, and what about the power grid and macro halos?

The flows stop at global route: there is no detailed route, so no
routed wires to check, and global route itself runs with congestion
allowed (on c75, 51.58 % of the routing resource used and a total
overflow of 2,389,436 on the first route). Placement is legal: zero
placement violations after detailed placement, CTS and global route.
The power grid is the platform's `BLOCKS_grid_strategy.tcl`, built in
the floorplan (2_4); the register files carry `BLOCK_grid_strategy.tcl`'s
grid inside. The design sets no macro halo (`MACRO_PLACE_HALO` and
`MACRO_BLOCKAGE_HALO` are the platform's defaults, which are in ORFS at
the pinned commit, not in this repository). In the flows on the kit's
floorplan the macros are fixed where the floorplan puts them, with no blockage around them;
`legalize_out_of_blocks.tcl` moves any
cell that repair or CTS left inside a macro out before each
legalization. The rtl_macro_placer runs keep `RTLMP_MIN_CHANNEL_SIZE`
"4 4" between macros. Tap cells and endcaps are the platform's
(115,813 and 18,970 on c75). Whether the grid and the macro channels
survive detailed route was not tested.

### Does flat synthesis help?

Not on this floorplan: `XSTile_flat_c75_flatten` reaches 2,293 ps where
the hierarchical synthesis reaches 1,898 ps, with 15,869 reg2reg
endpoints at or over 1,800 ps against 48, although it has a fifth fewer
cells, a quarter less wire and a quarter of the overflow; its synthesis
takes 17.3 h against 1.3 h. Why was not measured
([On a flat synthesis](#on-a-flat-synthesis-xstile_flat_c75_flatten)).
Before placement the picture is the opposite: timed right after
synthesis, the hierarchical netlist reads 8,457 ps and the flat one
1,309 ps, the difference being fanout across kept modules that
placement's repair later buffers (ORFS#4968; buffer trees built from
the hierarchy bring it to 1,345 ps in 102 s). A post-synthesis timing
number of a hierarchical netlist is therefore not comparable with a
flat one's.

### How do I get the netlists out of a build?

- **Synthesis netlist.** `bazelisk build
  //test/coremark_joule/designs/asap7/xiangshan:XSTile_flat_synth`
  writes `results/asap7/XSTile/flat/1_2_yosys.v` and `1_synth.odb`
  under `bazel-bin/test/coremark_joule/designs/asap7/xiangshan/`
  (`XSTile_flat_c75_flatten_synth` for the flat synthesis, under
  `XSTile/flat_c75_flatten/`). The kit packs its own:
  `bazelisk run //test/coremark_joule/designs/asap7/xiangshan:export -- <dir>`
  writes `xiangshan-xstile-asap7.tar.gz` with `netlist/XSTile.v`, the
  constraints, the libraries, the floorplan and the register files'
  gate netlists (`kit/EXPORT.md`).
- **After global route.** The result is
  `results/asap7/XSTile/flat_c75/5_1_grt.odb` (11.6 GB) of
  `XSTile_flat_c75_grt`: the netlist with every cell the flow added, the
  placement and the global route. No target writes it as Verilog, and
  there is no SPEF, since no extraction runs; `write_verilog` on the
  loaded ODB writes the netlist ([Not measured](#not-measured)).

### What is checked for equivalence?

The changes made to the RTL before synthesis, each at module size with a
negative control that must fail; nothing checks the placed tile against
the RTL.

- **Entry arrays** (`arrays/`, `arrays/README.md`): each extracted block
  against its original with a yosys miter and ABC (`<Block>_check_test`),
  every register a cut point; the control (`<Block>_control_test`) swaps
  the inputs of a multiplexer in front of a register and must come out
  different.
- **The branch units' compares** (`surgery:bju_lec_tests`): BranchUnit
  and JumpUnit after the surgery against firtool's, with kepler-formal;
  the controls drop BranchUnit's bit-0 check and turn JumpUnit's operand
  mux the wrong way round.
- **Constant folding across kept modules** (`surgery/xs_surgery.py`,
  `manifest.json`): no LEC; every precondition is checked exactly and
  yosys proves each tied output constant on every build.
- **Register files** (`//test/regfile_lec:all_lec_tests`):
  `generate_ram`'s netlist against yosys's synthesis of the RTL it
  replaces, with kepler-formal, in XiangShan's shapes at 8 or 16 words
  of 4 bits, with a control that must differ; `faithful_test` checks the
  fixture equals firtool's FpRegFile, VfRegFile and IntRegFile token for
  token at full size; `test/regfile/cores` simulates generated register
  files against their RTL with controls that must mismatch. The
  full-size XiangShan register files are not run through LEC.
- **The Ftq's gated read** (`//test/coremark_joule/xiangshan/ftq_lec:mini_lec_tests`):
  in miniature, with three controls.
- **Synthesis and place-and-route**: ORFS's own LEC step is off
  (`LEC_CHECK=0`), and no gate-level simulation or LEC of the XSTile
  netlist exists at any stage ([Not measured](#not-measured)).

### How do I reproduce a run, on what machine, and for how many hours?

From a checkout, with nothing installed but bazelisk. The runs recorded
here were built between 2026-12-06 and 2026-12-11 at bazel-orfs
bfd805f3c, at the tool pins in [the facts table](#the-flat-runs-as-data);
to reproduce them exactly, check out branch `xiangshan-flat-c75-measured`.
This pull request's branch, or `main` once it is merged, builds the same
flows on newer tools, and its numbers will differ:
`bazelisk run //test/coremark_joule/designs/asap7/xiangshan:build_flat_c75`
(`-- --plan-only` first prints what will run), and likewise
`build_flat_kit`, `build_flat_c75_flatten` and `build_flat`
([Reproduce it yourself](#reproduce-it-yourself)). Measured on an AMD
Ryzen 9 7950X, 16 cores and 32 threads, with 122 GiB of memory and 235 GiB of swap, one flow at a
time, floorplan to global route:

| flow | floorplan to global route | peak memory | synthesis |
|---|---:|---:|---|
| `XSTile_flat_c75` | 24.9 h | 107.9 GB (111.5 GB reading the period) | shared, 1.3 h |
| `XSTile_flat_kit` | 15.7 h | 113.9 GB | shared, 1.3 h |
| `XSTile_flat_c75_flatten` | 12.7 h | 97.2 GB | its own, 17.3 h |
| `XSTile_flat` | 29.2 h | 121.4 GB | shared, 1.3 h |

Before the first floorplan come the tools from source, the RTL from
XiangShan's Chisel, the nine register files and, for the kit's
floorplans, the five blocks' synthesis and floorplans; their time is not
in these numbers. A 128 GB machine with swap builds every one of them.
[The steps table](#the-flat-runs-as-data) has each step. Nothing of
XiangShan is in a public cache. The hardened-block flow (run 39) took
8 h 06 min from cached synthesis to the parent's global route.

## Not measured

Everything a comparison might ask for that no file here answers, each
with what would measure it. "Load the ODB" is: build the stage, then
open its `5_1_grt.odb` in the odb-debug daemon (the MCP server's `open`
tool on `XSTile_flat_c75_grt`; `.claude/skills/odb-debug`,
`tools/odb_debug/README.md`), which takes minutes and about 60 GB or
more. The tools named are that server's.

| not measured | on | what would measure it |
|---|---|---|
| What the worst paths are made of: logic levels, cell against wire delay, distance | every flat run but `XSTile_flat_c75` | load the ODB, `worst_paths`, and `report_checks -format json` |
| The floors: zero wire, the one-flop loop, useful skew, threshold voltage | every flat run; on `XSTile_flat_c75`, `floor_wire` took the odb-debug session past its memory limit (90 GB resident, 60 GB of swap) and the kernel stopped it | load the ODB on a machine with more memory, `floor_wire`, `floor_cycles`, `floor_cycles_nowire`, `skew_headroom`, `vt_headroom`, or all at once `headroom` (`.claude/skills/repair-headroom`) |
| Flip-flops, clock gates, buffers and inverters of the hierarchical synthesis, and of any run after global route | `XSTile_flat`, `_kit`, `_c75` at synthesis; every run but `_c75` after global route | load the ODB, `tcl` with `report_cell_usage` |
| Which the 12,142 to 41,856 unnamed fixed instances at global placement are | every flat run but `XSTile_flat_c75` (tap cells, by `report_cell_usage`) | load the ODB, `report_cell_usage` |
| Hold slack at global route | every flat run but `XSTile_flat_c75` | load the ODB, `tcl` with `report_worst_slack -min` |
| How many of CTS's hold buffers a different hold margin would need | every flat run | build CTS again with another `HOLD_SLACK_MARGIN` |
| Clock tree: levels, buffers, skew, insertion delay | every flat run but `XSTile_flat_c75` | load the ODB, `tcl` with `report_clock_skew` and `report_clock_latency` |
| Power | with activity, every flat run; with OpenSTA's default activity, every flat run but `XSTile_flat_c75` | load the ODB, `tcl` with `report_power`; with activity, the CoreMark/Joule point ([Power](#power)) on the flow |
| Registers the timer does not see (unclocked, unconstrained) | every flat run | load the ODB, `check_setup` (`.claude/skills/check-setup`) |
| Pictures: placement density, routing congestion, pin density | every flat run but `XSTile_flat_c75` | load the ODB, `tcl` with `gui::dump_heatmap Placement`, `Routing` or `Pin` to a CSV, and plot it |
| Where global route's first-pass overflow sits when density cannot explain it, and what global placement's routability estimate said there: `XSTile_flat` overflows by 103,766 with 10.1 % of the routing resource used, `XSTile_flat_kit` by 155,675 at 18.3 %; final routability congestion is recorded for `XSTile_flat_c75` only | every flat run but `XSTile_flat_c75` (its congestion map is above) | load the grt ODB, `tcl` with `gui::dump_heatmap Routing` to a CSV, and plot it; `gpl__routability__congestion` from the place stage's metrics |
| Pictures: the clock tree, the worst path | every flat run; `save_image -web` ignores its display options, so it cannot single out a net or a path | load the ODB, `gui` for the web viewer's link, and look; `bazelisk run ...:XSTile_flat_c75_grt -- gui_grt` |
| The register files' `.lib` read arcs, clock to read data | the nine register files | `bazelisk build //test/coremark_joule/designs/asap7/xiangshan:<RegFile>_generate_abstract`, then the `timing()` groups from `clock` to the read data pins in `results/asap7/<RegFile>/base/<RegFile>_typ.lib` |
| Why the flat synthesis routes 395 ps slower | `XSTile_flat_c75_flatten` | load both ODBs, `worst_paths` and `floor_wire` on each |
| The netlist after global route as Verilog; parasitics as SPEF | every flat run | load the ODB, `tcl` with `write_verilog`; no SPEF without an extraction, which no flow here runs |
| Equivalence of the synthesised or placed tile with the RTL | every run | nothing here: no LEC of the whole tile has been run (`test/lec` holds the kepler-formal rule, used at module size) |
| Detailed route: DRC, antenna violations, routed-wire parasitics, the period on them | every run | nothing here: pin access fails on the generated macros' pins (DRT-0073), which is why the flows stop at global route |
| Where the instance counts between stages go: the clock tree's buffers, floorplan repair's changes, cells repair removed | every flat run | load each stage's ODB, `tcl` with `report_cell_usage`, and difference them |
| The power grid's layers and pitches and the macro halo's value, as numbers | every flat run | they are ORFS's at the pinned commit: `flow/platforms/asap7/openRoad/pdn/BLOCKS_grid_strategy.tcl` and `flow/platforms/asap7/config.mk`; or load the ODB, `dump_geometry` |
| Run-to-run spread: seeds, a second build of the same configuration | every flat run | build the flow again; each configuration was built once |
| The flat flows at any SDC other than 1,800 ps | every flat run | change `clk_period` in `constraints.sdc` and build; run 40 did it for the hardened-block flow |
| `XSTile_flat_synth`'s time and memory by step | the hierarchical synthesis | `bazelisk build ...:XSTile_flat_synth` on a cold cache and the stage's log |

## What to expect from upcoming OpenROAD, yosys and SYN work

This section only reads what is already here: the runs above, their
`kpi.json` and public pull requests and issues. It builds nothing new
and computes no floor. The floors (zero wire, logic only, the
one-flop loop) would bound every expectation below; computing them on
`XSTile_flat_c75` is about a day of work and has not been done
([Not measured](#not-measured)).

**The trajectory.** The best period each step reached, from
[the KPI table](#the-kpi) and [every period published](#every-period-published):

| date | period | what changed |
|---|---:|---|
| 2026-09-26 | 6,186 ps | run 1: the tile with its L2, hardened blocks, global route with congestion allowed |
| 2026-10-09 | 2,406 ps | run 15: the parent repairs setup at global route with the route's parasitics |
| 2026-10-31 | 2,206 ps | run 21: OpenROAD and ORFS bumps |
| 2026-11-21 | 1,822 ps | run 35, the parent alone, at a 473 ps SDC |
| 2026-12-05 | 1,937 ps | run 39: repair at every violating endpoint, the tile timed flat, at the 1,800 ps SDC |
| 2026-12-08 | 1,898 ps | `XSTile_flat_c75`, one flat flow on the kit's floorplan compacted |

The rows are not one measurement (the SDC and what is timed differ, see
[every period published](#every-period-published)), but the direction
is: from 6,186 ps to under 1,900 ps in ten weeks.

**Where the period is today** ([Timing](#timing)): one endpoint, an
SRAM read that is three-quarters wire with its launch clock 183 ps
after the capture clock, alone in the 1,890 ps bin; the next nine are
logic, 83 cells at about 16 ps each, under 1,840 ps.

**What is in progress or identified**, each with where it is public.
None is measured on `XSTile_flat_c75` here.

| lever | where | what it would act on |
|---|---|---|
| ASAP7's half adder as plain logic: the adder map instantiates `HAxp5`, a half-drive cell the platform's `DONT_USE_CELLS` bans, and replacing it shortened asap7/cva6's placed period by 78 to 224 ps at three placement densities | ORFS#4982 | carry chains on the logic paths |
| Timing-driven resynthesis of the mapped netlist (`syn::acd_resynth`), its crash fixes, and where in the flow it belongs | OpenROAD#12744, OpenROAD#12745, ORFS#4982 | logic structure on the worst cones |
| Buffer trees after hierarchical synthesis | ORFS#4968 | timing read across kept modules |
| The macro placer: an illegal placement reported as success, and no placement found where a legal one exists (the compacted floorplan is 703 ps faster than `rtl_macro_placer`'s) | OpenROAD#12680, OpenROAD#12681 | distance, the worst path's wire |
| Macros balanced on their own in CTS: -4.9 ps and fewer hold buffers here | OpenROAD#12711 | clock skew at macro pins |
| Constants: 252,265 tie cells at global route in the integer-only configuration ([Size](#size)) | this README | registers and logic that hold a constant |
| The register files' read: generated by `generate_ram` from the `*.regfile` specs, their read multiplexers are standard cells this project can restructure | [How are register files modelled?](#how-are-register-files-modelled) | paths through the register files |
| Detailed route: pin access fails on the generated macros' pins (DRT-0073) | [Not measured](#not-measured) | a routed period and DRC count |
| Runtime: 17.3 h flat synthesis (9.8 h of it one single-threaded `abc`), 11.7 h hold repair in CTS | [Possible improvements to OpenROAD](#possible-improvements-to-openroad) | turnaround of every experiment above |

Some say that, beyond the levers above, a further 1.2x or so remains
in synthesis on designs like this.

## Where the period is

Run 39, the hardened-block flow's best build, is 1,937 ps timed flat at
global route (the parent alone 1,964 ps). Its worst path runs from the
control block's flush-redirect valid into the BPU's TAGE SRAM address,
through Frontend's redirect input. Every block is below 1,800 ps
(Frontend 1,794). Run 21, the last build before the carve, was
2,206 ps, set by the parent.

Timed flat (the table in "What remains", from the latest run that timed
it), every class above 2,000 ps is the parent's own logic or a path
across a block's boundary, and none is above 2,000 ps without wires:
what remains is distance. The one-flop-loop floor, 1,984 ps on run 20 at
`core/backend/inner_ctrlBlock/decodeBufValid_3`, does not set it.

What was tried, what is known and what is open:
`ideas/xiangshan-timing.md`. Each open question is a global-route arm
of about six hours, run only with a reason why it is new
(`.claude/skills/dogfooding`, rule 14).

## What is deliberately broken

Global route is skipped past pin access (OpenROAD DRT-0073) and does not
converge: it runs with congestion allowed, and the period is the number
tracked; the register files are generated rather than synthesised,
because yosys does not finish them at this size; the configuration is
integer-only with a small last-level cache. The carried patches in
`patches/` make it run at all.

`ideas/xiangshan-timing.md` has the inventory: each entry a
measurement and what it implies. That is where a question about this
design is usually already answered.

## The loop

Run the baseline. Find one measured thing wrong. Reproduce that thing in
the battery next door, which runs in seconds to minutes:
`test/structured_netlist`, `test/planned_parent`, `test/macro_select`.
Fix it where it belongs. Re-run, and add a row to `kpi.json`.

A day of this design costs what a minute of the small one does, so
nobody should be debugging against XSTile when a two-minute case
reproduces the same thing.

## Power

The CoreMark/Joule point, `//test/coremark_joule/sim:point_xiangshan_rv64gc`,
reads its frequency from `constraints.sdc`, and the gate-level SAIF capture
(`xiangshan_rv64gc_saif`) clocks at the same period: both follow the SDC.
