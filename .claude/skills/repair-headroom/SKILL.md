---
name: repair-headroom
description: >-
  Measures how much of a design's reg2reg period repair_timing left on the table and in which
  move (useful clock skew, threshold voltage, wires) against the one-flop-loop floors no skew or
  retiming can pass: the odb-debug headroom tools for one stage, orfs_headroom across a parent
  and its hardened blocks. Also finds why repair_timing stopped. Use before tuning or blaming
  repair_timing, before choosing between skew, VT, sizing, a floorplan change or surgery, and
  when a hierarchical design's period will not come down.
---

## The question

`repair_timing` stops with WNS negative. Is that the best any repair could
do, or is there more on the table, and where? The tools here bound it from
both sides: what a move would win if done perfectly (skew, VT, wire, wire
and skew together), and what no skew or retiming can pass (the one-flop
loop, with wires as built and at zero wire). The next section says which
move each bound stops. Every number is a
**reg2reg period**: the clock period minus the worst register-to-register
slack. IO paths are left out; ORFS SDCs constrain them as optimization
targets, not as the design's period (`macro-constraints`).

## The bounds, and which move each one stops

A reg2reg period is set by its worst path. Each measurement moves one
thing and keeps the rest, so each bounds a different move, in two chains
each above its own floor:

    wires as built:  period >= vt, skew >= floor_retime >= floor_cycles
    wires removed:   period >= floor_wire >= floor_wire_skew >= floor_cycles_nowire

| measure | moves | bounds |
|---|---|---|
| `vt` | the cones' data cells to the fastest VT loaded | what VT swapping can give |
| `skew` | each flop's clock arrival, hold kept | what useful skew can give, wires as they are |
| `floor_retime` | each flop's clock arrival, hold ignored | what retiming can give |
| `floor_cycles` | nothing: the worst loop from a flop back to itself, wires as built | what skew and retiming can never pass |
| `floor_wire` | every wire to near zero, clock arrivals as built | what wire can give at today's arrivals: not a floor |
| `floor_wire_skew` | every wire to near zero, then the arrivals by useful skew | what wire and skew together can give: the logic alone, clocked at its best |
| `floor_cycles_nowire` | nothing: the worst one-flop loop at zero wire | what skew, retiming and wire together can never pass |

**The one-flop loop.** A path that starts at a flop's output and comes
back to the same flop's input within one cycle: a state bit whose next
value depends on itself, `valid <= f(valid, ...)`. Launch and capture are
the same flop on the same clock pin, so shifting its clock arrival moves
both ends at once: useful skew cannot lend the loop time. Retiming moves
registers along paths, but a loop through one register keeps one
register: the loop's whole delay stays in one cycle. A loop through k
flops spreads over k cycles, so it bounds the period at its delay over k;
the one-flop loop is the tightest. `floor_cycles` is the worst one-flop
loop over every flop with the wires as built, `floor_cycles_nowire` the
same with the wires gone, the loop's logic alone.

**What can lower it** is the loop itself getting faster: repair on the
loop's own cells and wires (sizing, a faster VT, shorter wires: the gap
between the two floors), or a change to its logic, in the RTL or by
surgery. A floor far above the target says the loop has to change, not
the clock tree.

**A buffer on a loop is not by itself a mistake.** When the loop's net
also drives other paths, repair may buffer the loop to speed up a path
worse than the loop: taking the loop's sink ahead of the buffer then
loads the shared net and slows that path, and the period goes up. The
floor report says which: its second line gives the design period, whether
the floor binds, and the worst path through the loop's buffers. A buffer
that carries a path worse than the loop is a trade; only a buffer whose
worst path is the loop itself is one repair should take back, and only a
floor that binds is worth chasing. Dogfooded on `test/fanout_loop`: the
loop kept its buffer at 98.3 ps because the buffer carried a 101.9 ps
data path in a 104.6 ps design, and an isolation of the loop's sink
lowered the floor and raised the period. With the data paths given room,
stock repair took the buffer off by itself.

**Why zero wire is not a floor.** `floor_wire` times every path at the
clock arrivals as built, so it bounds a path's delay at today's skew
only. Useful skew lends a path time from its neighbours on the same flops
(launch earlier, capture later) and takes the period below it; around any
loop the borrowing sums to zero, which is why only a loop bounds it.
`floor_wire_skew` is the combination: neither wire nor skew can give more
than it does, and it never passes `floor_cycles_nowire`.

**The loop floors are exact, and cheap by a bound.** A flop's loop is
one of the paths into its own data pin, so the flop's endpoint period is
at least its loop. `floor_cycles` visits the endpoints worst first, a loop
search each, and stops at the first endpoint whose period is below the
worst loop found; `visited` and `stop` say how far it went. On XiangShan's
FltRegionModule at grt that is 1,421 of 18,207 endpoints, 4 min 47 s,
where searching every flop took 71 minutes, for the same 762.2 ps
(`issuePipes/is0_valid`). The headroom runs always take the floors exact,
whatever `ends` scopes the moves to. `floor_cycles ends=N` searches the
flops of the N worst endpoints only, without the bound: a lower bound of
the floor, labelled `scope: lower bound`, conclusive only above a target.
On the same block it said 213 ps: the worst loop's flop is not on the
1,000 worst paths.

## Step 1 — make sure repair actually gave up

A design that meets timing measures nothing: repair stops at WNS = 0 and
there is no headroom to find. Repair must have stopped with WNS < 0 at the
stage you measure. The daemon's `headroom` tool lists each flow stage's
ending setup WNS, TNS and violation count from the stage metrics; in a log
the sign is `[WARNING RSZ-0062] Unable to repair all setup violations`.

If the stage closed, tighten the clock (an SDC variant, 10 % at a time)
until repair leaves violations, and measure there. With every VT loaded,
aes-block closed at 405 ps and stalled at 365; riscv32i closed down to
770 ps and stalled at 620.

The opposite case is a design whose SDC asks far less than anyone hopes to
reach, so that nearly every endpoint violates: XiangShan's tile with a
473 ps SDC against a 2,000 ps goal. Its violating count and TNS say nothing;
the period alone says where one path went. Give a **target** (`period` and
`headroom` take `target`, `orfs_headroom` takes `target = 2000`): every
measurement then also counts the reg2reg endpoints at or over it and their
total excess over it, the mass a move has to shift, and that is what to
compare.

## Step 2 — one stage, through the odb-debug daemon

Load the stage (`odb-debug`, `warm-gui`) and ask:

| MCP tool | Answers |
|---|---|
| `period` | the reg2reg period, violating endpoints, TNS |
| `floor_wire` | zero-wire bound: every wire's R and C near zero, clock wires too, at the clock arrivals as built; useful skew can beat it |
| `floor_cycles` | one-flop-loop floor, wires as built: the worst path from a flop back to itself |
| `floor_cycles_nowire` | the same at zero wire: the loop's logic alone |
| `floor_wire_skew` | zero wire, then useful skew on it, hold kept |
| `skew_headroom` | useful skew in timing only, hold kept |
| `floor_retime` | retiming floor: useful skew with hold ignored, and the instances whose flops it moves |
| `vt_headroom` | the data cells of the cones at the fastest VT loaded, and its leakage cost |
| `headroom` | all of them in one table, each with its gain in percent, and how each stage ended |

Each tool undoes its what-if and reports `restored`, the period measured
again: it must equal the start. The scope (`ends`) defaults to every
endpoint; limit it only when a very large design does not answer
otherwise, and say so with the number; the loop floors stay exact (above) (skew needs the flops around the
violations free to move: riscv32i scoped to its 1,000 worst endpoints gave
613.8 ps instead of 562.2).

The daemon holds one ODB. On a hierarchical design that is the parent
with each block as its abstract: the parent's own flops and cells are
measured, a path through a block is a fixed arc. That misses what sits
inside the blocks.

## Step 3 — across the parent and its blocks: `orfs_headroom`

```starlark
load("@bazel-orfs//:openroad.bzl", "orfs_headroom")

orfs_headroom(
    name = "cpu_headroom",
    parent = "cpu",                    # the parent's module name
    parent_stage = ":cpu_grt",
    blocks = {"alu": ":alu_grt", "regfile": ":regfile_grt"},
    target = 2000,                     # optional: count the mass over it
)
```

`bazelisk build //my:cpu_headroom //my:cpu_headroom_nowire` exports each part
at its stage, stitches them in OpenSTA with every block's real cells in
place of its abstract (a block used N times is placed N times), and runs
the same measurements (`tools/odb_debug/headroom.tcl`). `cpu_headroom.json`
has the period, `floor_cycles`, `skew` (its moves split `moved_parent` /
`moved_block`), `floor_retime` and `vt` / `vt_parent_only`, each with
`over_target` / `excess_target` when a target is given;
`cpu_headroom_nowire.json` the
same at zero wire: the period (`floor_wire`), `floor_cycles` (the loop
floor of the logic alone) and `skew` (`floor_wire_skew`). Measure at grt: the blocks' abstracts there carry their
clock trees and the route's parasitics.

On XiangShan this is a whole core in one OpenSTA session: the flat KPI that
does the same load took about ten minutes.
Run it on a machine with more than 128 GB, under a memory cap (`scale-to-memory`).

## Reading the answer

What each measure has found, and how to read it against a target:
[reference-reading-the-answer.md](reference-reading-the-answer.md), the
study behind this skill. Read it before drawing a conclusion from a
headroom table. In short: running repair harder finds a percent or two;
useful skew is the big missing move and lands near the one-flop-loop
floor, which is the hard limit for skew and retiming; retiming has room
only where `floor_retime` is below the period; VT left on the table sits
where a block was repaired against a looser SDC than its parent needs or
the flow loads one VT; zero wire is a bound at the clock arrivals as
built, not a floor; and skew does not finish on a stitched tile of
XSTile's size.

## Why repair stopped: grt-stage repair arms

`repair_timing` cannot be rerun in an ad-hoc session on a loaded grt ODB:
its incremental global-route update has no router state there
(`GRT-0228 ... usage=65534`) and OpenROAD may segfault. Rerun the flow's
own grt stage instead, as variants that change only its repair settings:

```starlark
orfs_flow(
    name = "cpu",
    ...,                              # the flow exactly as it is
    sources = {..., "PRE_GLOBAL_ROUTE_TCL": [":rsz_debug.tcl"]},
    stage_arguments = {"grt": {"SETUP_SLACK_MARGIN": "0"}},
    variant = "g_m0",
)
```

with `rsz_debug.tcl` holding `set_debug_level RSZ repair_setup 1`. The
stage log then says, per endpoint, why repair moved on ("No change
possible for endpoint", "stuck after N non-improving passes") and why it
quit ("Exiting due to no TNS progress for two opto cycles").

On riscv32i it visited 469 of 1,083 violating endpoints and quit on the
TNS-progress rule (`SetupLegacyBase::terminateProgress`: after iteration
1,000, every 100 iterations TNS must improve by a threshold that starts at
0.01 % of the initial TNS and doubles every 1,000 iterations; two misses in
a row end the repair). No ORFS variable reaches it. 316 of the 469 ended
"No change possible": one move on one endpoint's worst path does nothing
for a thousand register-file writes on near-identical paths. Margin,
critical-VT-swap and VT-only arms moved the period at most 0.4 %; swapping
the violating cones to SLVT met timing.

## Traps

- **"Hold kept" means no worse than the design started with.** A design
  that already misses hold (a grt without hold repair, a run on another
  machine) keeps its violation: skew pulls back only the moves that break
  hold, and reports `hold_start` beside `hold_slack` to compare against.

- **A swapped cell's nets lose their parasitics.** OpenSTA deletes the
  reduced parasitics of every net driving a replaced cell
  (`ConcreteParasitics::loadPinCapacitanceChanged`); such a net times as
  zero wire and flatters the swap. The tools re-estimate (daemon) or
  re-read SPEF (stitched) after swapping and after undoing. Any hand-made
  VT experiment must too: this study's first VT numbers were twice too
  good.
- **A net with no global route gets no parasitics** under
  `estimate_parasitics -global_routing` (`estimateGlobalRouteRC` skips
  it): clearing a moved net's guides makes it free, not re-estimated.
- **The single worst-path search wobbles**: `find_timing_paths
  -group_path_count 1` gave periods 4 ps apart on an unchanged design;
  `period` takes the worst over every endpoint, which repeats exactly.
- **Units**: periods are in the liberty's time unit (ps on asap7, ns on
  gf180 and ihp-sg13g2).
