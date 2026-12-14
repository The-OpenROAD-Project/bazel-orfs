---
name: check-setup
description: >-
  Finds the registers a design's timing never sees with OpenSTA's check_setup: what each warning
  means, how to get the pins and their modules through odb-debug's check_setup tool, which
  warnings a set_max_delay SDC produces by design, and how to trace an unconstrained endpoint in
  a parent of hardened blocks. Use before quoting a period on a new or changed design, when an
  expected path is "No paths found", when a clock gate or tie cell sits in a clock path, or when
  someone says "check_setup is clean".
---

A register that no clock reaches is a register the timer never checks. Its paths are not slow, they are absent, and a period measured with them absent is a lower bound. `check_setup` is how OpenSTA says so, if you read it right.

## What it reports

From OpenSTA's `search/CheckTiming.cc`; a bare `check_setup` runs every check, each printing `Warning: There are N ...`, and `-verbose` adds the pins:

| warning | what it means |
|---|---|
| unclocked register/latch pin | a register clock pin with no clock. Since OpenSTA #455, also one no clock reaches on the edge it launches on |
| register/latch pin with multiple clocks | more than one clock reaches a register clock pin |
| unconstrained endpoint | an output port with neither a clocked output delay nor a `set_max_delay -to` it, or a setup check whose clock side is not a clock or whose data has no clocked arrival |
| combinational loop | a loop with its cut points under `-verbose` |
| input port missing set_input_delay, output port missing set_output_delay | a port with no port delay; a port a `set_max_delay` names is not one (OpenSTA 8dd7ba8) |
| generated clock not connected to a clock source | as it says |

## The count in the floorplan log is not enough

ORFS's `floorplan.tcl` runs a bare `check_setup` right after reading the netlist and the SDC, so `logs/.../2_1_floorplan.log` has one line per warning and no pins. To learn which pins, and which modules they sit in, ask the floorplan's database (`odb-debug`): start the daemon on `2_1_floorplan.odb` with timing, then the `check_setup` tool (`od_check_setup`). It returns each warning with its count, example pins and the module paths the pins cluster in, and, for unconstrained endpoints, how many have only input ports in their fan-in. `out` writes every line to a file; never read a 100k-line list into context.

A dirty lane at floorplan (the `dirty-lane` skill) gets the database for a design nobody has built: synthesis and the floorplan, minutes on a block.

## A set_max_delay is a constraint, not a missing one

`macro-constraints` explains why this flow writes no `set_input_delay` or `set_output_delay`: the platform's `constraints.sdc` budgets every port with `set_max_delay`. Stock `check_setup` names **every** input port as missing `set_input_delay`, every output port as missing `set_output_delay`, and every register fed only from inputs as an unconstrained endpoint, though `report_checks` times each against its `set_max_delay`. On XSTile those are 687 + 952 + 520 lines of warnings that bury the 280 that matter.

Stock already counts an output port named by `set_max_delay -to` as constrained in the unconstrained-endpoint check (`hasMaxDelay`). OpenSTA 8dd7ba8 follows that precedent and extends it to `set_max_delay` generally: an input port named by `-from`, an output port named by `-to`, and a setup endpoint whose arrival a `set_max_delay` constrains are not reported. The port warnings keep their stock wording, `missing set_input_delay` and `missing set_output_delay` (f3114b7).

`//test/check_setup:max_delay_test` checks it, and that a port and a register with no constraint at all are still named. On an OpenROAD whose OpenSTA has 8dd7ba8, every warning under this SDC style is a finding: unclocked register pins, multiple clocks, loops, an unconstrained port, an unconstrained endpoint.

## check_setup was blind to the case that matters most

Stock OpenSTA calls a register unclocked only when its clock network misses it, and that network is found without regard to rise and fall. A register whose clock pin sees only the edge it does not launch on is in the network: `check_setup` says nothing while `report_checks -to` its D says `No paths found`. ASAP7's ICG with its enable tied high is one: its enabled `CLK->GCLK` arc set carries only the falling edge, and Sim disabled the rising default arc with it (parallaxsw/OpenSTA#532). The library is what is broken; OpenSTA tolerates it since parallaxsw/OpenSTA@fdb00f48.

Each has its own test in `test/check_setup`:

- fdb00f48 (resolves #532): the flop behind the gate is clocked and timed (`icg_tied_enable_test`).
- OpenSTA #455: `check_setup` counts a register no clock reaches on its launch edge as unclocked (`launch_edge_test`, a clock through a cell that carries only the falling edge).

The `set_max_delay` handling (above, OpenSTA 8dd7ba8) is a third concern.

So "check_setup is clean" means something only on an OpenROAD with #455. To find what an older tree silently left untimed, run the check with a binary that has #455 and not fdb00f48 (`/byo-openroad`, `OPENROAD_EXE`): the unclocked pins it reports are the registers the older timer skipped.

## Worked example

[reference-xiangshan-audit.md](reference-xiangshan-audit.md) has the audit of XiangShan's blocks and of the `XSTile` parent, binary by binary: read it for what each fix removes from the report, and for the two tied-enable clock gates whose 20,878 register clock pins stock `check_setup` passed over in silence.

## Reading what is left in a parent

In a parent of hardened blocks, an unconstrained endpoint whose fan-in has a register is usually fed by a block output with no timing arc in the block's model. Nothing arrives there, so nothing downstream is timed. Read it one hop at a time:

1. `get_fanin -to <endpoint> -startpoints_only -flat` in the parent: the single startpoint is the block output pin.
2. Does that pin have a `timing()` group in the block's model? The parent's floorplan and place read the place-stage model (`<variant>_pre_layout/<block>_typ.lib`); from the parent's CTS on, the CTS one.
3. If not, open the block's own floorplan and follow the output's driver back to its source.

On XSTile's floorplan, all 280 traced:

| endpoints | the block output is driven by | fix |
|---|---|---|
| 128 | `FpRegFile`, an AUTO_MEMORIES macro whose `.lib` the place-stage model never read | bazel-orfs #1224 |
| 151 | a constant: `TIELO`/`TIEHI` through a buffer, or an `AND2` of a register with a `TIELO` | `write_timing_model` writes it into the model as that constant (OpenSTA 3121ddf) |
| 1 | the `reset` port, passed straight through Frontend and false-pathed by design | none needed |

After CTS a block's model can lose arcs for another reason: a register CTS leaves off the clock in the hierarchical netlist, its pin on the flat clock net but not on the hierarchical one. `check_setup` on a block's `4_cts.odb` read back shows it as unclocked register pins. OpenROAD #11718 and #11719 fixed the two causes seen here, and OpenROAD's own tests guard them (`TestHconn.SameModuleLoadsJoinSourceModNet`, `openroad/cts/test/hier_dummy_load.tcl`).
