# OpenSTA (dbSta): the timer under every stage

OpenSTA is OpenROAD's `openroad/sta` submodule (The-OpenROAD-Project/OpenSTA,
a fork of parallaxsw/OpenSTA, which is upstream of it). Every repair,
timing-driven gpl, timing-driven grt and CTS balancing is an STA
workload: when a stage is slow, the timer is the first suspect.

Contents: How it scales; Where the time goes; One module in its context (hierarchical database); Silent wrong answers; History.

## How it scales

- **Threads** (`BfsIterator::visitParallel`): one level at a time with a
  barrier; a level with fewer vertices than threads runs serially.
  Deep, narrow graphs (carry chains, clock trees) and incremental
  updates touching a few vertices per level do not scale.
  `write_timing_model` stops scaling at 8 threads on lock contention
  (OpenROAD #11999 open).
- **Delay calculator**: `dmp_ceff_elmore` by default, cheap. ORFS switches
  to **prima** only with `LIB_MODEL=CCS` (asap7): a transient simulation
  per arc with a sparse LU over the net's RC nodes, much slower on big
  RC nets.
- **Memory**: a vertex per pin, an edge per arc, arrivals per tag group
  (clock x rise/fall x min/max x exception state): many clocks or
  exceptions multiply it. CRPR on large propagated clocks grows
  superlinearly (OpenSTA #452 open). A timing daemon on the XSTile
  parent's CTS .odb was OOM-killed at 56 GB plus 118 GB swap.

## Where the time goes

- `write_timing_model`: per input port and edge, set an input delay,
  propagate the fanout cone, delete. O(inputs x cone); explodes on blocks
  with hundreds of thousands of ports. The O(I x O) output scan is fixed
  upstream; dense overlapping cones are still O(I x cone). Eight carried
  patches (0145-0152) give 2.8x at 32 threads and 1.6x at 1 thread
  (bazel-orfs #1412), not upstreamed.
- Exception `-to` matched linearly: 17-22 % of `repair_timing` (OpenROAD
  #11933, carried 0145).
- `read_sdc`/`write_sdc` of a generated SDC: `write_sdc` wrote an
  exception over `[all_registers]` one `get_cells` per register, 154 MB
  and 1.65 M lines on XiangShan's MemBlock, read again by every step
  (37 s, 10 s to write). Carried 0249 writes the standard collection back
  when the set is exactly it (1.5 KB, 25 s, 1.4 s; bazel-orfs #1672).
  `read_sdc` called at Tcl's global scope (odb-debug's load, a hand
  script) compared the command being assembled with `""` once per line
  and took over 15 min on that SDC; carried 0248 uses a flag. Through
  ORFS's `log_cmd` it was never slow, so a hand-run `read_sdc` that
  grinds while the flow's did not is this.
- ORFS's `report_metrics` at each stage end (up to 4x in grt with
  `DETAILED_METRICS`): full reports, skew, power. bazel-orfs skips it by
  default (`metrics_arguments()`, `private/flow.bzl`) and builds `<stage>_report` on demand (#1543).

## One module in its context (hierarchical database)

- `orfs_module_context` (tools/module_sta) times one module of a
  synthesised design with the rest of the design around it: the context is
  cut once from a `link_design -hier` database (real cells only: the fanin
  of M's inputs, the fanout of its outputs and its whole fanin, the clock
  trees, side loads), an iteration loads it with `read_db -hier` and swaps
  the new M in. Exact against flat timing on all eight Frontend modules
  tried; an iteration takes 11-84 s against 96 s for Frontend flat.
- `read_verilog` after `read_db -hier` parses a module but links nothing:
  OpenROAD's `link_hier_module` links it. `replace_hier_module` copied only
  a module's leaf cells (odb's "TODO: handle hierarchical child
  instances") and, saving the module swapped out, merged two nets of one
  base name. Net naming is fixed upstream (OpenROAD#12897); child
  instances are OpenROAD#12922, carried as 0223.
- Cutting a context: `get_fanin` stops at a register's clock pin, so clock
  trees through clock gates are walked on the database's flat nets; a
  memory macro's clock pin is `all_registers -clock_pins` but need not be
  `is_clock`; the timer escapes `[ ]` in hierarchical names, the database
  does not, so cells are matched by database id.
- OpenSTA takes its time unit from the first liberty read: a macro's in ns
  first turns a `-period 2000` meant as ps into 2 us, silently.
  `set_cmd_units -time ps` after reading.

## Silent wrong answers

- **check_setup**: the count in `2_1_floorplan.log` is not enough; a
  register clocked only on the edge it does not launch on was invisible
  (OpenSTA #455, merged; in OpenROAD since the 2026-11-07 bump). An ICG with its
  enable tied high left flops untimed (fixed upstream). `check-setup`
  skill.
- **WNS is often set by the SDC, not the logic**: of 51 ORFS designs, an
  I/O budget or clock choice sets WNS in 22 (bazel-orfs #1386).
  `timing__fmax` includes virtual clocks (OpenROAD #11668 open).
- `write_spef` wrote hierarchical cells under names that do not exist;
  over 1,000 XSTile nets read back unconnected (fixed, OpenROAD #12205).
- A deleted net left dangling exceptions `-through` it (fixed, OpenSTA
  a8c6e82459);
  `write_sdc` crashes after deleting an instance from a merged false path
  (OpenSTA #444 open).
- `report_power` weighed a leakage `when` that names the output pin as
  if the output were independent of the inputs: asap7's INV, BUF and
  AO/AOI/OA/OAI write their states as "(A * !Y)", so at duty 0.5 an
  inverter got half its leakage (vectorless asap7/gcd: leakage 43 %
  low). Input internal power `when`s naming the output were off the same
  way, by tenths of a percent. Carried as patch 0247, not upstreamed.
- An abstract written at grt was timed with placement parasitics (fixed,
  ORFS #4688). A cts abstract is ~28 % pessimistic vs grt with the same
  worst paths.

## History

- Sharding the ConcreteParasitics lock (`find_delays` 60.4 -> 21.5 s,
  parallaxsw/OpenSTA #522) was closed for the maintainer's lock-free
  rewrite, which then needed OpenROAD-side entry creation.
- The maintainer prefers algorithmic fixes in his own design over
  constant-factor rewrites: a short body, a pasteable smoke test and a
  scaling table is the shape that lands.
