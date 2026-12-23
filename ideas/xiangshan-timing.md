# XiangShan on OpenROAD: the timing inventory

The project's KPI is the minimum clock period at global route, f from
period minus WNS at a slightly negative WNS, on a floorplan that routes.
The target is congruent with a taped-out core: XiangShan's 333 ps on
7 nm is 41.1 fanouts of four, which is 591 ps at global route on the
asap7 library the flow times with (`kpi.json`'s `target_ps`,
`period_fo4_test`), and no pathologies. The SDC asks for 1,800 ps, just
under what the tile reaches (`constraints.sdc`). Entries up to 25 were
measured with the SDC at 800 ps, later ones through 2026-11-18 at
473 ps. Each entry
below is a well-studied problem that stands between the flow and that
number, with what commercial flows do about it, what OpenROAD or yosys
has, and where it shows in XiangShan. Ranked by how many of the worst
paths it owns; re-ranked after every fix. Data: the flat hierarchical
synthesis `XSCore_hier_synth` at 800 ps, probed through its odb-debug
target (`tmp/probe/`), then the takes.

## 1. Unbuffered high-fanout nets in the synthesis netlist

The worst synthesis-stage path is -7225 ps: two nets of fanout 1410 and
1056 (`enqRob_req_*` into 512 ROB entries) cost 2.6 and 4.5 ns as bare
INVx1 and NAND2x1 drivers. ABC does not buffer; ORFS buffers at the place
stage (`repair_design`), and its floorplan stage only removes buffers. So
synthesis-stage slack ranks nothing until the design is buffered. A
buffer tree for fanout 1400 is 5 to 6 levels, 150 to 200 ps of an 800 ps
budget, which is the real cost that stays.
Commercial: buffering and logic duplication during synthesis, fanout
limits driving restructuring. Here: run `repair_design` before judging;
measure the tree depth these nets end up with; broadcast nets with a
thousand loads are an RTL articulation question (duplicated valid bits,
staged enables) as much as a tool one.

## 2. Generated register files' timing models

`RenameBufferFile` (a structured memory, `tools/structured_gen`) shows a
library setup time of 292 ps at its write port, over a third of the
period, on the worst register-to-register path after the fanout net.
The .lib the generator writes is the question: whether that number is the
generator's model or the array's real requirement.

## 3. (placeholder) Clock gating and clock-as-data

To be confirmed from the buffered timing: whether any path timed against
the ideal clock starts at the `clock` port through gating logic.

## 4. `repair_design` on the whole core's synthesis netlist does not return

The time table wants the flat 138-module synthesis (`XSCore_hier_synth`,
about 8 M cells) buffered before its slacks are read (entry 1). In the
odb-debug session `repair_design` ran 6 h 34 min at 2.5 cores and was
killed unfinished on 2026-09-20; its memory fell from 34 to 19 GB over the
last two hours, so it was progressing, not stuck. A stage that the blocks
finish in minutes each (the planned blocks, 1 to 3 M cells, placed in 20
to 60 min including their own `repair_design`) takes the whole core past
a working day. The time table therefore comes from the blocks' own flows
(boundary slacks at their place stage, where the buffering has been done
by the flow) and from the parent's place, not from one flat session; a
flat `repair_design` on a core of this size is itself an entry for the
tool: which of its passes scales worse than linearly here.

Measured the same day on one block: `repair_design -pre_placement` (the
resizer's fanout-and-slew round without parasitics, under the SDC's
`set_max_fanout 32`) on the Frontend synthesis netlist, 1.5 M cells, took
575 s in the odb-debug session and moved WNS from -492 to -468 ps at
800 ps; the worst path stayed the same input-to-register crossing, from
the backend's redirect port through Ftq into the uBTB hit compare, 100
pins before and 140 after. A block synthesised alone has no fanout
phantom (no stage past 32 on any of its 11 391 worst path ends); the
phantom belonged to the whole-core netlist. So the per-block pass is
minutes and the whole-core full repair is the outlier; whether the
pre-placement pass alone scales to the core is untested and not needed.

**Amendment, take 23 (2026-09-22).** With the four blocks blackboxed and
the three arrays FIRM, `repair_design` on the planned parent returned:
1 714 s, 21 GB, 261 860 buffers into 57 541 nets, 29 453 instances
resized, against 56 301 slew, 23 081 fanout and 16 385 capacitance
violations. The netlist that did not return in a day was the flat core
with the blocks' logic in it. Entry 4 stands for that netlist only.

## 5. The legaliser after CTS is the parent's budget breaker

Take 19's planned parent (1.3 M own cells, four real blocks, no legaliser
window set): CTS stage past 2 h at 47 GB when sampled with `perf` for
15 s on 2026-09-20. Every hot frame is the negotiation legaliser: 13 %
`dpl::NegotiationLegalizer::negotiationCost`, then `odb::compare_by_id`
and `dbInst::getMaster` (19 % together: a sorted-set lookup per
candidate location), `Grid::gridEndY`, `PlacementDRC::checkBlockedLayers`,
`getSiteOrientation`, `isValidRow`, `paintPixel`. The place stage's
long single-threaded sub-step at 33 GB had the same profile shape. On
the dissolved die of take 17 the same legaliser finished the CTS stage
in 23 s at margin 1.5 and took 82 min at margin 2 without the channel
floor, so the cost is not the cell count: it is how many cells the
clock-tree insertion drops where there is no room, in channels and along
pin sides. Candidate fixes, cheapest first: keep the clock buffers out
of the channels (a placement blockage per channel at CTS, or wider
channels in the plan); `-use_diamond_legalizer` with the default window
for the CTS stage; the lookup cost in `negotiationCost` as a tool study
(profile saved next to the take). Profile: tmp/take19/cts_perf.txt.

Take 20 (2026-09-21, diamond search at its default 27 um window): the
place stage took 76 min in all, against take 19's 2 h 19 min with the
negotiation legalizer, and failed on one cell of 3 573 552, a repair
buffer (`wire323088`) that neither the diamond move nor rip-up could
seat; patch 0004's supply check did not fire, so the pocket is local, a
single cell with no free site within 27 um. Take 21 runs the diamond
with a 100 um window for that cell.

Take 21 (2026-09-21, diamond at a 100 um window): the place stage passed
in 80 min; the CTS stage's legalisation was at 1 h 30 min in the diamond
search, `perf` showing `diamondSearch`, `canBePlaced`, `checkPixels`,
when the take was stopped by decision. The placement's density map,
from the odb-debug dump at 45 um bins: the parent's 3.85 M cells in a
1.2 x 1.1 mm blob at 60 to 87 % between the blocks, and the 18 bins at
75 % or more owned half by the reorder buffer (256 copies of
`RobEntryCell(idx[8:0], in[3618:0]) -> entry[51:0]`, 3 619 nets of
fanout 256, 1.04 M cells for 13 000 flops of state), a quarter by
dispatch's tables, a quarter by the memory-control tables. That is not a
legaliser problem and not a density problem first: it is a structure
that belongs in a generated macro. The pivot is `ideas/structured-macros.md`.

**Take 23 (2026-09-22), pre-CTS.** `detailed_placement` on the planned
parent, 4.56 M one-row cells at 47 % utilisation, negotiation legaliser:
5 394 s, ending in "violations stuck at 8, diamond search for 4
remaining illegal cells". Then `improve_placement` ran because the
deploy tree of the floorplan stage does not carry the place stage's
`ENABLE_DPO=0`, and the two-hour budget went there. The legaliser's
90 minutes are the number to plan with; the arrays being FIRM took
1.28 M cells out of it.

## 6. Hierarchical `link_design` of the parent is string-keyed and serial

Building the parent's synthesis ODB (`link_design` with hierarchy kept,
3.7 M instances, 3.6 M nets, four macros) takes minutes: 7 on take 22
(10:05 to 10:12), single-threaded at 20 GB. An eight-second system-wide
`perf` sample on 2026-09-21 (tmp/take19/link_design_perf.txt): 13 %
`ord::Verilog2db::constructModNet`, 11 % tcmalloc, 4.7 % `memcmp`, 3.8 %
`Verilog2db::staToDb`, 3.4 % `sta::Network::pathName`, 3.0 %
`dbModule::findModInst(const char*)`, and hash and tree lookups keyed on
`std::string`: the linker resolves module nets through the name space,
building hierarchical names to look up objects it created a moment
before, and allocates and frees the temporaries.

Done right it is tens of seconds: about 20 M small objects, one
allocation and one hash insertion each, at memory bandwidth on one core,
plus the Verilog parse at 100 MB/s or more. The gap is a factor of ten,
and it is pointer identity and arena allocation in the linker, not
threads. A tool item; the study pays it once per parent synthesis.

## 7. Canonicalisation on yosys's Verilog frontend: seven minutes per synthesis

`Canonicalizing RTL for XSCore` took 400 s (take 22) and 457 s (take 23's
first attempt): yosys's own frontend reading the flat core, all 2 181
modules, single-threaded at a few MB/s, before `hierarchy`, `proc` and the
RTLIL write the partitions are cut from, and again after any change to a
synthesis input (the memories views included). None of XiangShan's flows
had set `SYNTH_HDL_FRONTEND`; only the pin-wall harness ran slang. Fixed
at the root on 2026-09-21: `orfs_flow` forces slang (a flow on another
frontend has to say why), so every design in the repo parses with slang
from here on. Take 23 is the first XiangShan synthesis on it.

## 8. Memory extraction: yosys indexes every module before asking if it has a memory

`Canonicalizing RTL for XSCore` on slang still took 15 minutes on take 23,
and 12 of them were `memory -nomap` in `extract_memories.tcl`. Each of
its passes walks every module: `memory_dff` builds its per-bit driver and
consumer index (`ModWalker::setup`, memory_dff.cc:225) for a module in
the worker's constructor and asks whether the module has a memory only in
`run()`; `opt_mem_priority` and `opt_mem_feedback` scan every module's
cells the same way. The flat core has 1 870 modules and 407 of them hold a
memory cell, each a small firtool `ram_*` module; the large modules are
the logic, and the index over them is the cost. Measured on the flat
XSCore read through slang (yosys 0.68), the memory passes alone:

| run | memory passes | memory_dff | `$mem_v2` |
|---|---|---|---|
| unscoped (`memory -nomap` as shipped) | 721 s | 462 s | 407 |
| scoped to the 407 modules with memory cells | 64 s | 24 s | 407 |

Carried as ORFS patch 0079: `memory_bmux2rom` first and unscoped (it is
what turns constant muxes into a memory), then the module list from the
memory cells' names and `memory -nomap` on those modules, and
`write_json -selected` for the detector, which reads nothing across
modules. The selection's own `%m` expansion is not usable here: with a
`$` in the module name, slang's uniquified names, it leaves the module
partially selected and every pass skips it. The proper fix is an early
return in yosys's `memory_dff` before the index is built; there is no
yosys patch channel in this repo, so it is a note for upstream.

## 9. Rob after the entry file: 6 417 pointer comparators in the glue

With `RobEntryFile` generated (352 × 21 bits) and `RobEntryCell` a kept
module (30 bits of state each, one 1 251-bit broadcast input, synthesised
once in three seconds), Rob's own body still took 995 s in take 23's
first launch, 724 s of it one ABC call. Its cells after `proc`
(`stat -width` on the module alone, tmp/take23/rob_stat_proc.txt):

| cell | count | what it is |
|---|---|---|
| `$eq` 9 bit | 6 417 | every entry's index against the deq, walk and enqueue pointers, about 18 compares per entry |
| `$and` / `$or` 1 bit | 5 475 / 3 911 | the 352-wide hit and select trees over those compares |
| `$mux` 4 to 6 bit | 3 574 | per-entry field selects |
| `$pmux` 352-way | 16 | eight commit ports, one 1-bit and one 5-bit read each |
| registers | 1 524 bits | pointers, commit state, perf counters |

The comparators are the duplication fork patch 0009 (`RobEntryCellHits`,
shared one-hot decode) removes; it is on the fork branch and not yet
registered in MODULE.bazel. The 352-wide trees and the eight-entry read
at a rotating pointer are the pointer-window read the generator should
own next, alongside the flag matrix (set, clear, clear-range) for the
per-entry state that the cells keep.

## 10. Re-canonicalisation: one whole-design read per kept module

47 sessions for the parent and 62 for the blocks, each reading the
4.9 GB checkpoint (84 s, 4.9 GB) to write one module's slice: 2.5 CPU
hours per synthesis and the memory wave that caps `--jobs` at 8 to 10
on 62 GB. The fence (per-partition byte-stable inputs, commit f3c52546)
survives a one-session slicer; plan and verified primitives in
`ideas/canonicalize-slicer.md`. Before the next synthesis from the top.

## 11. CTS on the planned parent: 50 k delay buffers for four macros

Take 23, the first CTS of the parent with the four blocks as macros and
the three arrays FIRM: `clock_tree_synthesis -sink_clustering_enable
-repair_clock_nets` took 982 s at 52 GB for 12 clock nets and 179 280
sinks, 8 383 leaf buffers and 308 clock-net repair buffers, and then
**49 736 delay buffers** for "Balancing latency for clock clk": every
parent path padded to the clock insertion delay of the four block macros'
liberty models. Six times the leaf buffers, and 86 percent of the cells
the post-CTS legaliser then had to seat: 66 k violations at its ninth
iteration, still 1.4 k at the 590th, an hour and a half in. Two knobs
follow: `-no_insertion_delay` in `CTS_ARGS` for a flow not yet asked for
skew against the blocks, and clock columns in the generator so the arrays'
27 712 flops are cheap sinks (their leaf buffers today compete for the
service columns). The legaliser is the CTS stage's floor, twice the
parent's 90 minutes when the buffer count is this high.

## 12. Global route stops in pin access on one pin per block

Take 23's first `do-grt` on the planned parent (2026-09-22) failed in
`pin_access`, before any routing, with DRT-0073 "No access point" on
exactly one pin per block: Frontend's `auto_inner_icache_client_out_a_
bits_address[0]`, VecRegionModule's `clock`, Region_1's
`cg_bore_10_cgen`, MemBlock's `auto_inner_beu_local_int_sink_in_0`. The
miniature planned parent (`test/planned_parent`) had shown the same an
hour earlier, one pin per block (`u_blockd/din[0]`), and its CTS ODB is
a five-second reproducer: read it, run `pin_access`. Probing it: the
failing pin fails wherever its shape is moved (one track left or right,
eight tracks right, into a gap between working pins), with the block's
obstruction rectangles moved off its edge, and with no power shape or
parent geometry near it; the pin next to it passes at the same spot. So
it is the pin object, not its geometry, and not the parent. Open; the
grt build_test of the miniature is manual until it is understood, and
ORFS's `global_route.tcl` runs `pin_access` unconditionally, so the
route cannot start until it is.

## 13. Route-0: the wall is the channel between Frontend and MemBlock

The zero-iteration global route on take 23's CTS ODB stopped on
FastRoute's capacity guard, GRT-0228 "Horizontal edge usage exceeds the
maximum allowed (1820, 1775) usage=3313 limit=3300": 3 313 wires on one
gcell edge at about (977, 953) um, which is inside the 11 um channel
between Frontend (x 10..965, top at 1037) and MemBlock (x 976..1972, top
at 1009), 60 um below the blocks' tops. The blocks' abstracts obstruct
M1 to M5, so between two blocks a wire either crosses on M6 and M7 or
runs the channel, and the Frontend-to-MemBlock traffic (1 198 pins, both
sides' pins on their top edges) took the channel. The plan's block gap
(`gap_um` 10.8) is a placement gap, not a routing channel. The route
map the campaign wanted is one number so far, and it names the
interface the planner should give adjacent sides, or the channel it
should widen to a routing channel, before the next raid.

## 14. Timing on the parent's CTS ODB needs more than the machine has

A timing daemon (`tools/odb_debug/daemon.tcl`, GUI_TIMING=1) on take 23's
`4_cts.odb` (4.3 M cells plus 49 736 CTS buffers, 51 GB peak in the CTS
stage itself) was OOM-killed after 25 min at 56 GB resident and 118 GB of
swap, so the parent's post-CTS worst slack has no measurement yet. The
CTS stage runs with `SKIP_CTS_REPAIR_TIMING=1` and reports no timing
metrics of its own. Chain 4 measures it with one short-lived openroad
(`tmp/take23/wns_once.tcl`: open.tcl, `report_wns`, `report_tns`,
`report_clock_min_period`, one path) under a 1 h budget; if that is
killed too, the flow-side answer is a `report_wns` in the CTS stage
itself, which already holds the timing graph. Fix candidates if the
one-shot also blows the machine: what `od_wns` or the daemon adds on top
of the stage's own footprint (a second `estimate_parasitics`?), or a
`report_checks -group_path_count` on a sample of endpoints instead of the
full sort.

## 15. The deployed tree's inputs are links into the bazel output tree

`XSCore_floorplan_deps --install` hands out a tree whose input files
(`1_synth.odb`, `1_2_yosys.v`, the structured memories directory, the
blocks' `.lib`/`.lef`) are symlinks into `bazel-out`, read-only. Writing
through one of them (chain 4's regenerated `.place` files: chmod, cp)
edits a bazel action output in place; bazel notices the changed output
metadata on the next build and re-runs the action, and until then the
build tree carries a hand-edited file. That is also a live hypothesis for
take 23's unexplained 15:05 churn (block canonicalise actions re-run with
"action changed since cached execution" and no input change): an earlier
workbench edit through such a link. Rule for the workbench: replace a
linked directory with a real copy before changing anything under it
(chain 4's `memories/` and `2_floorplan.analysis.json` are copies now);
a deploy option that copies instead of linking, or refuses a write
through the link, is the flow-side fix.

## 16. repair_design buffers an array's internal net and meets a dont_touch load

Chain 4 (2026-09-22, 14:22) failed 3_4 after 306 000 nets repaired:
`[WARNING ODB-1211] InsertBufferBeforeLoads: Load pin
.../renameBuffer/rd7_b9_f_o1_g/B is dont_touch. Cannot insert a buffer.`
then `[ERROR RSZ-3006] Failed to insert buffer before loads for net
.../renameBuffer/rd7_b9_k3_o86`. Both cells are RenameBufferFile's own
(read port 7, bit 9: the k3 mux stage's output into the final mux), so
0084's boundary-cell exception does not apply; the net is a read-mux
wire that runs across a 305 um array and the resizer wanted a buffer on
it. The resizer skips a dont_touch *net* outright
(`RepairDesign.cc`, `!resizer_->dontTouch(net)`), so 0084 now marks
every net whose terminals are all the array's own cells; nets that leave
the array (ports, clock) stay repairable, and a violation left inside is
the generator's to fix with a buffer of its own (structured_gen backlog).

Battery gap this exposed: the miniature's files are 30 um wide and never
grow a net the resizer wants to buffer. A real-size scaffold per spec
(RenameBufferFile, IntRegFile, RobEntryFile in a parent of flops, through
place) reproduces the parent's arrays in minutes and is the missing rung
below the parent for anything the resizer does to them.

## 17. Blocks abstracted at place hand the parent their whole clock net as pin capacitance

Chain 4c (2026-09-22, the first parent through CTS with `-no_insertion_delay`
and a measured post-CTS timing): worst slack **-46 601 ps** at the 800 ps
period, `period_min` 47 401 ps, TNS -949 ms. The worst path is one clock
leaf buffer, `clkbuf_leaf_7313_clock`, driving MemBlock's `clock` pin:
145 072 fF, 19 173 ps of delay, 82 061 ps of slew. The abstracts' liberty
files say why: the blocks are abstracted at their place stage, before
their own CTS, so the clock pin's capacitance is the block's entire
unbuffered clock net (MemBlock 145 pF, Frontend 61 pF, VecRegionModule
33 pF, Region_1 7 pF), and every clock-to-output arc inside is timed
through that net. The in2reg and reg2out paths through the blocks show
the same model: `io_outer_l2_flush_en` leaves MemBlock 3 522 ps after
its input with an 11 165 ps transition, so the parent's in2reg and
reg2out groups are thousands of ps negative as well. Chain 3's 49 736
delay buffers (entry 11) were CTS balancing to the insertion delay of
these same unbuffered nets. Fix: abstract the blocks at cts (or later),
so the clock pin is one buffer input and the internal arcs are timed on a
buffered tree; the parent's CTS then has real insertion delays to balance
and `-no_insertion_delay` becomes a choice rather than a bypass. The cost
is the blocks' own CTS legalisation, the miniature's block flows measure
it first (test/planned_parent, abstract_stage). Secondary: the unbuffered
feed-through inside MemBlock says the block's repair_design left it, to
be read from the block's own place log.

## 18. Route-0 on the 60 um channel: no guard trip, a third of the die's capacity, M6 the wall

Chain 4c's route-0 gate ran to its report in 22 min at 44 GB: usage
31 %, total congestion 100.8 M, max horizontal overflow 1 101 and
vertical 176. Per layer: M2 52 % used, max H overflow 225; M4 238; **M6
629**; the vertical layers 117 (M3), 27, 23. The 60 um channel removed
GRT-0228 (entry 13): FastRoute's guard did not trip, and the wall is now
where the abstracts predict it, on M6, the one horizontal layer over the
blocks, with M2 and M4 saturated where the parent's logic is. Wirelength
151 m on a 3.6 x 2.1 mm die. The five-iteration global route that
followed (`-congestion_iterations 5 -allow_congestion`) finished its
initial pass and was killed 3 h in during extra iteration 1 of 5 (entry
in [[xs-grt-matrix-take16]]: maze iterations on this grid are hours
each; the fix is code, not knobs). The flow is flushed to the route and
the route does not converge in hours; the campaign's central number is
unchanged, now on the planned parent with every earlier stopper fixed.

## 19. Chain 4 as run: the night's numbers

| stage | time | peak | note |
|---|---|---|---|
| floorplan (60 um plan) | 19 min | 16 GB | |
| 3_1 global placement | 38 min | 27 GB | 3_3 skipped by ORFS (pins placed in 3_1) |
| 3_4 repair_design | 33 min | 21 GB | 250 197 buffers, 29 998 resizes; first run RSZ-3006 (entry 16), second run a full disk at write_db |
| 3_5 legaliser | 2 h 13 | 40 GB | phase 2 stalled at 46, diamond seated 14 |
| CTS `-no_insertion_delay` | 2 h 19 | 37 GB | 0 delay buffers (chain 3: 49 736); legaliser still all 1 400 iterations, 35 left to the diamond |
| post-CTS timing, one-shot | 10 min | 33 GB | entry 17 |
| route-0 gate | 22 min | 44 GB | entry 18 |
| global route, 5 iterations | killed at 3 h | | in extra iteration 1 |

The CTS legaliser's 2.6 h in chain 3 were not the delay buffers' alone:
without them it still ran every iteration of both phases, on 21 k added
cells. The deterministic handover rule (entry 5's proposal) stands.

## 20. The floorplan deploy tree runs later stages on platform defaults

Chain 4 ran the parent's CTS, both routes and its pin placement from the
floorplan stage's deploy tree, whose `config.mk` is scoped to the
floorplan stage (the fence in docs/dirty-lane.md). Everything the bazel
flow sets for later stages was therefore the platform default:
`MAX_ROUTING_LAYER` M7 instead of M9, `ROUTING_LAYER_ADJUSTMENT` 0.25,
`PLACE_PINS_ARGS` without the annealer, `IO_PLACER_H/V` defaults,
`PLACE_DENSITY` the platform's. Route-0 on the same CTS checkpoint at M9
takes a fifth off the total congestion (100.8 M -> 81.4 M, worst edge
1 101 -> 971), so the chain 4 numbers in entry 18 are M7 numbers. The
workbench fix is `tmp/take23/stage_env.sh`, sourced by every chain: the
parent's later-stage arguments as exports. The flow-side fix is the
per-stage config as a bazel artefact the workbench can source, which the
fence allows when the arguments are static.

Related, seen when re-installing the tree for take 24: the regenerated
arrays (structured_gen with spare sites) are an input of the parent's
partition synthesis, so `--install` of the floorplan deps re-ran two hours
of synthesis before it reached the floorplan inputs. Copying the previous
tree and dropping the new plan files into it took two minutes and is the
right move when only floorplan inputs changed; the arrays' Verilog was
byte-identical, so the netlist is the same. Whether the synthesis stage
needs the .place and .netlist.json files at all (or only the .v) is a
bazel-orfs question worth a look: it is the difference between a
two-minute and a two-hour turnaround on a generator change.

## 21. Rows removed without a blockage: the legaliser carries every stray cell a millimetre

Take 24, chain 5 (2026-09-23): the plan removed the rows in the blocks'
band (entry 18's pockets and channels) and nothing else. Global
placement ignores rows, so it seated the parent's 4 309 port buffers
next to their ports on the die's bottom edge, in the band, and 624 other
cells with them; `detailed_placement` then sat 25 minutes in
`NegotiationLegalizer::initialSnap` with no output and no end in sight.
initialSnap moves every movable cell whose initial position is not
placeable to the nearest placeable site by an expanding ring search over
sites and rows: for a cell 1 000 um from the nearest row that is tens of
millions of `placeable()` checks, times 4 309. Killed by decision;
`tmp/take24/band_count.tcl` counted the strays in three minutes.

Fix (planner, commit e4dca003): the band is a placement blockage as well,
so the placer stays out, and a 20 um strip of rows stays between the
block row and the die edge for the port buffers.

Hard stops this asked for, on both sides of the fence:
- flow: after global placement, count the movable cells with no row
  under them and refuse above zero (or above a small number with the
  farthest distance printed); seconds, and it names the cause.
- OpenROAD dpl: initialSnap should count the cells with invalid initial
  positions and the farthest nearest-site distance before it searches,
  report both, and refuse (or fall back to a row index) beyond a
  threshold, instead of an unbounded ring walk with no message. A
  synthetic test: a design whose placement leaves a few thousand cells a
  millimetre from any row.
- the miniature did not catch it because its port buffers had rows within
  a few um; the battery needs a case where a block row sits on the die
  edge that carries the ports.

## 22. A block row should be one height, its widths from the areas (planner, for later)

The band of entry 21 exists because the blocks of a row are shaped
independently: each is about square, so their heights differ by up to
330 um and the shorter ones leave pockets under them. Fixing one height H
for the row and taking each width from the area removes the pockets
entirely; what is left of the band is the channels, which have rows
anyway (row cutting only removes what sits under a macro), so a stray
buffer always lands on a site and initialSnap has nothing to search.

| block | pins | today | at H = 950 um | pin side needs |
|---|---|---|---|---|
| Frontend | 3 294 | 955 x 955 | 958 x 950 | 237 um |
| MemBlock | 10 508 | 996 x 996 | 1042 x 950 | 757 um |
| VecRegionModule | 9 253 | 808 x 808 | 684 x 950 | 666 um |
| Region_1 | 5 099 | 665 x 665 | 463 x 950 | 367 um |

The row plus its three 60 um channels is 3 327 um, inside the present
3 624 um die. Pins on the bottom side are not the constraint: with H
fixed both sides of a block are the same length, so the binding side is
whichever carries more pins (MemBlock's top at 6 199, not its bottom at
4 309). The constraint is the block with the most pins per unit area:
VecRegionModule binds at H <= 976 um, and at 950 it has 684 um of side
for 666 um of pins, three percent of headroom. Take H from that block
with a margin (about 880 um) and refuse rather than squeeze. Costs:
Region_1 becomes 463 x 950, aspect 2.05 (cap 3), a different internal
shape to re-measure, and any outline change re-hardens all four blocks.

## 23. Take 24: the floorplan raid halves the route-0 congestion

Chain 5c (2026-09-23), the first raid with the band handled and the
parent's own later-stage arguments in force. Against chain 4c's M9
route-0 on the same design:

| route-0 at M9 | chain 4c | chain 5c |
|---|---|---|
| total congestion | 81 353 428 | 41 781 243 |
| worst horizontal edge | 971 | 426 |
| worst vertical edge | 181 | 120 |
| capacity used | 23.7 % | 20.6 % |
| wirelength | 151.9 m | 143.7 m |
| M6 / M8 worst edge | 460 / 196 | 166 / 35 |

Three changes together: the blocks' band as a soft placement blockage
with the rows kept (entry 21), PLACE_DENSITY 0.5, and
ROUTING_LAYER_ADJUSTMENT 0.18 with M9 actually in force (entry 20; the
0.18 is the value the asap7 tile flows settled on and adds the 8 percent
of resources in the table). The predictions written before launch were
40 to 60 M and 400 to 700; both held.

The stages came down with it: legaliser 2 h 13 -> 39 min (phase 1 stuck
at 6, phase 2 converged at its first iteration), CTS 2 h 19 -> 57 min,
the whole chain floorplan to route-0 in 3 h 45. Post-CTS worst slack
-44 807 ps against -46 601, a 4 percent move, which is all a floorplan
change can do while the abstracts still export an unbuffered clock net
(entry 17).

The gate for a five-iteration route (total under 10 M, no edge over 100)
did not open, as predicted. The worst edges are now M4 at 150 and M6 at
166, the two horizontal layers over the blocks, with M2 at 65: the
parent's own wiring above the block row, which entry 18 already named
and which the ROB glue's fanout-256 nets drive (entry 5). That is a
generator question, not a floorplan one.

## 24. Blocks abstracted at cts: the clock pin is a buffer, the tree is a period deep

Entry 17's fix, made (2026-09-24): the planned blocks are abstracted at
cts, and the flow's place-stage abstract beside it still feeds the
parent's synthesis, floorplan and place. The miniature
(`test/planned_parent`) first, with the same change:

| miniature block | clock pin at place | at cts | insertion delay |
|---|---|---|---|
| BlockA | 125.3 fF | 3.84 fF | 55 ps |
| BlockB | 175.4 fF | 7.15 fF | 69 ps |
| BlockC | 104.4 fF | 4.00 fF | 59 ps |
| BlockD | 83.5 fF | 4.14 fF | 59 ps |

The parent's CTS with insertion-delay balancing went from 7 delay
buffers to 0; with blocks a real tree deep there is nothing to pad. The
blocks' LEFs and the place-stage libs the parent's early stages read are
byte-identical to the place abstracts they replace, so only the parent's
CTS and later see a difference. `clock_pin_test` and
`cts_delay_buffers_test` pin both; same numbers on the batched
`write_timing_model` binary.

The four XSCore blocks, each through its own CTS (`SKIP_CTS_REPAIR_TIMING`,
as the parent):

| block | clock pin at place | at cts | insertion delay | register sinks | depth | block CTS |
|---|---|---|---|---|---|---|
| MemBlock | 145,071 fF | 21.2 fF | 944 ps | 285,964 | 24-27 | 14.7 min, 19.5 GB |
| Frontend | 60,906 fF | 21.2 fF | 871 ps | 123,283 | 23-25 | 16 min, 13.5 GB |
| VecRegionModule | 32,823 fF | 12.6 fF | 799 ps | 65,714 | 20-21 | 4 min, 9.5 GB |
| Region_1 | 7,186 fF | 22.3 fF | 477 ps | 14,460 | 10-11 | 1.4 min, 4.2 GB |

No block legaliser stalled; block CTS costs minutes against the hours of
the parent's. The clock pin fell by 300 to 6,800 times, which removes the
modelling artefact that owned 43,715 of the 45,985 ps.

What it exposes is the next entry's subject: the blocks' own trees are
20-27 levels deep and their insertion delays are 60 to 118 percent of the
800 ps period. With `-no_insertion_delay` the parent clocks its flops that
much earlier than the blocks', so every block-to-parent path loses it and
every parent-to-block path gains it; with balancing on, the parent pads
its own flops by up to 944 ps of delay buffers, entry 11's 49,736 again,
now against a real tree. A commercial flow would put a mesh or a spine
here. Which of the two the parent's `reg2reg` prefers is the measurement
still to make.

The parent was first unmeasurable: `MODULE.bazel` had lost XiangShan
patch `0008-xiangshan-rob-entry-file.patch` from its list while the
parent's STRUCTURED_MEMORIES names `RobEntryFile.regfile`, so synthesis
stopped in `gen_memories`. Listed again, the flattened Verilog is a
remote-cache hit, the one the baseline was built from.

**The parent, measured (2026-09-24, main's tree, cold build on the
batched `write_timing_model` binary):** `reg2reg` worst slack -12 727 ps
at 800 ps, a minimum period of **13 527 ps**, from the baseline's
45 985. The worst path is no longer the clock: it launches in the
parent's ctrlBlock (clock network delay 2 093 ps; the parent's own tree
is 55 levels at its deepest), crosses the parent in 804 ps, 410 of them
on one wire into the pin, and ends at a Frontend input whose library
setup is 12 534 ps to a **falling** clock edge. That is Frontend's own
worst path, the TAGE SRAM bank's clock-gate enable latch, which Frontend
alone measures at 14 114 ps: the top level now sits where the per block
series said it would.

| parent stage | time | peak |
|---|---|---|
| floorplan | ~50 min, 29+ of them in `pdn.tcl` single-threaded | |
| placement | ~80 min | 22 GB when sampled |
| CTS (`-no_insertion_delay`) | 18 min 55 | 47 GB |
| route-0 | 49 min 37 (`global_route`), 74 min the stage | 55.7 GB |

Route-0 against take 24's (entry 23), same floorplan, new clock trees:

| route-0 at M9 | take 24 | blocks at cts |
|---|---|---|
| total congestion | 41,781,243 | 41,923,366 |
| worst horizontal / vertical edge | 426 / 120 | 465 / 125 |
| capacity used | 20.6 % | 20.58 % |
| wirelength | 143.7 m | 144.1 m |
| M6 / M8 worst edge | 166 / 35 | 210 / 111 |

Within a percent, as it should be: the change moves clock trees, not the
floorplan, and the wall is still the horizontal layers over the blocks.
`global_route` took 49 min against take 24's 22; not chased here.

The grt stage then failed after the route, and this is why `XSCore_grt`
has never finished in bazel: with no diode cell on asap7, antenna repair
finds 0 violations and still leaves no route, and the next
`estimate_parasitics -global_routing` stops on EST-0005. The workbench
chains set `SKIP_ANTENNA_REPAIR=1` by hand; the flow never did.

The floorplan's power grid is new: chain 4's whole floorplan stage took
19 min. Not chased here.

`write_timing_model` before and after the batched model (#1078), the
place-stage abstract of each block from the same ODB: MemBlock 399 s
then 489 s, Frontend 289 s then 227 s, Region_1 61 s then 59 s. Not an
A/B: the two ran on different machine loads (two and three concurrent
jobs), so the numbers say only that the batched model is not a clear win
on the largest block; a controlled comparison is a study of its own.

## 25. Frontend at cts and at grt: 28 percent pessimistic, same worst paths

The question (2026-09-25): the blocks are abstracted at `cts`, before the
global-route stage's `repair_design`; how wrong is a block's timing there,
and does the `cts` checkpoint still rank the paths the way a route does?

Method: one odb-debug session on Frontend's `4_cts.odb`, with XiangShan's
`ClockGate` mapped onto the ICG cell and patches 0087 and 0007 (ORFS #4563,
OpenROAD #11525) in. Measured as it stands, then in the same session a
route-0 global route with the block's grt settings (signals M2-M9, clocks
M4-M9, adjustment 0.25, resistance-aware, `-congestion_iterations 0
-allow_congestion`), `estimate_parasitics -global_routing`, `repair_design`,
ORFS's incremental legalisation bracket, and measured again. `repair_timing`
is on neither side: the blocks skip it at `cts`, so the comparison skips it
at `grt`. About 25 minutes for the route and repair.

| Frontend | at `cts` | after route-0 grt + `repair_design` |
|---|---|---|
| `reg2reg` worst slack at 800 ps | -4,217 ps | -2,803 ps |
| minimum period | 5,017 ps | 3,603 ps |
| in2reg / reg2out / in2out | -4,017 / -1,854 / -1,664 | -2,477 / -1,380 / -763 |
| slew-violating pins (worst) | 59,407 (4.3 ns) | 1,159 (548 ps) |
| clock latency launch / capture, setup skew | 1,124 / 847, 269 ps | 813 / 681, 127 ps |
| cells | 1,566,983 | 1,570,694 |

Ranking, top 200 `reg2reg` endpoints: overlap 5/10, 14/20, 25/50, 69/100,
104/200; Spearman 0.59 over the shared endpoints. The worst endpoint is the
same (`bpu/ubtb.t1_hitTargetSame`) and the route's top ten sit at `cts`
ranks 0-16. Route-0 congestion: a worst gcell edge of 30; the congestion
markers stop at 20,000, so their total (126,983) is a lower bound.

Reading. The `cts` checkpoint is 28 percent pessimistic on the block's
period and ranks the worst paths correctly; it degrades further down the
list. The clock tree is not the difference: latency and skew fall only
because the clock nets get global-route parasitics. The pessimism is the
slew the global-route stage's `repair_design` repairs (59 k violating pins
to 1 k). The earlier 14.1 ns at `place` was mostly the behavioural clock
gate's latch, which the ICG mapping removes.

Decision: keep the blocks' abstract at `cts`. Revisit when absolute block
periods drive a decision (budgeting the top level, closing to a target);
`Frontend_grt_probe_grt` is the probe, and the flow's own grt stage with
`repair_timing` is a separate, longer measurement.

## 26. The parent's worst paths are bare wires between blocks

At 473 ps (2026-09-26, `XSTile_grt`, 5,543 ps), the top 3,000 `reg2reg`
endpoints come from 25 startpoints, 19 of them MemBlock pins. The worst
path breaks down like this:

| segment | ps |
|---|---|
| clock to MemBlock's pin | 1,238 |
| MemBlock's clock-to-output arc (its tree and load s3 logic) | 2,251 |
| one net, MemBlock pin to Region_1 pin, fanout 1, 244 fF, slew 6,088 ps | 1,938 |
| Region_1 through (the write-back arbiter) | 419 |
| parent: repeaters and the busy table's decode | ~900 |

Across the 25 distinct paths, wire is 60 percent of the data delay, 17
of them violate the library's 320 ps slew limit (up to 6.2 ns), and the
median path has no parent logic at all: block pin, wire, block pin. The
parent's own nets beside them got their repeaters. The pins of the worst
net are 2.4 mm apart (1,322 by 1,124 um); repeated, that is a few
hundred picoseconds.

The net is not `dont_touch`; it has no violation to repair. The cts
abstracts `write_timing_model` writes carry a capacitance per port and
no `max_transition` or `max_capacitance`, not even a library default
(checked on the miniature's BlockB: none of 353 ports), and the output
arcs are tabled only to 92 fF. A net whose only driver and load are
block ports therefore never shows the parent's `repair_design` a limit.
A commercial ETM or ILM carries the boundary cells' design-rule limits.

Fixed in the model writer: OpenSTA patch 0008, the source of
parallaxsw/OpenSTA#518, gives an input the tightest `max_transition` of
its loads and an output its driver's `max_capacitance`, the cells' own
limits; `LibertyWriter` already writes both. A version that backed the
limits off by the internal wire's slew and load gave some ports 0 and
stopped XSTile's placement on RSZ-0090 and RSZ-0169: estimates are not
facts. A design-wide `set_max_transition` / `set_max_capacitance` in
the parent's SDC checks the same nets without any change to OpenSTA.
`test/planned_parent:drv_limits_test` checks every signal port of the
miniature's abstracts.

Measured (2026-09-27, `XSTile_grt` from source): 5,543 to 5,143 ps. The
old worst path went from -5,070 to -3,615 ps and its net now drives a
repeater; across the distinct worst paths wire fell from 60 to 23
percent of the data delay and slew violations from 17 of 25 paths to 2
of 11. What leads now is repeater chains (36 percent), the long
crossings themselves, and logic (33 percent, 30 FO4 at the median).

Behind it on the same path: the block's own clock-to-output, 2,251 ps,
which is the blocks' synthesis and their unrepaired netlists (entry 25;
`ABC_AREA=1` came in as a turnaround setting and was never flipped), and
the 1.2 ns capture latency on the parent's side (entry 24).

## 27. The worst paths in the Chisel source

The worst `reg2reg` path of each block at its place stage and of the top
level at global route (2026-09-27, 473 ps), read at the source of the
V3 head. Gate levels are a reading, not a measurement. Paths relative to
the archives' `src/main/scala`: `xiangshan/`, `coupledL2/` (xs_cache),
`yunsuan/` (xs_yunsuan).

1. Frontend, `mbtb.t1_startPcVec_0_addr[13]` to a bank's write
   `setIdx_r[6]`: `t1_startPcVec = RegEnable(...)` at
   `xiangshan/frontend/bpu/mbtb/MainBtb.scala:126` drives the write request; the
   end is `MainBtbInternalBank.scala:174`, enabled by
   `writeValid || (flush && wayMask && !conflict)` with `conflict` an
   8-bit set compare and a 16-bit zero detect (`:164-167`). 6 to 8
   levels; one PC bit feeds 4 internal banks of 4 ways. Single cycle.
2. MemBlock, redirect `robIdx` to `loadQueueReplay` vaddr:
   `xiangshan/mem/MemBlock.scala:495` registers the redirect;
   `xiangshan/mem/lsqueue/LoadQueueReplay.scala:356` `needFlush` (a 10-bit age
   compare, `xiangshan/backend/rob/RobBundles.scala:383`), `:821` pop count and
   free-slot mux, `:823` a 7-to-120 one-hot, `:888` the write into
   `Reg(Vec(120, UInt(50.W)))` (`:284`). About 15 levels. Single cycle,
   no timing comment.
3. CoupledL2, `directory/metaAll_s3` to the L1 hint queue:
   `coupledL2/Directory.scala:252`, hit and `Mux1H` at `:271-311`,
   `MainPipe.scala:245-262` into `CustomL1Hint.scala:91-126`, an
   `Arbiter`, a `chisel3.util.Queue` of 16 (flops). 15 to 20 levels.
   `Directory.scala:209` computes the hit in s3 "Cuz SRAM latency is high".
4. VecRegionModule, `Vfma` `isWiden` to `s0ToS1` CSA:
   `xiangshan/backend/fu/wrapper/VFMacWrapper.scala:31`;
   `yunsuan/vector/VectorFMA/VectorFMAS0.scala:40-393`,
   operand muxes, radix-4 Booth (53 bits, 27 partial products), a
   27-to-4 carry-save tree; the end is `VectorFMA.scala:16`. 16 to 20
   levels; stage 0 of a 3-cycle unit.
5. Region_1, FMA `is_fp64_reg0` to `lshift_mask_valid_reg`:
   `yunsuan/fpu/FloatFMA.scala:57` to `:437`, a 107-bit add with carry select
   (`:305-334`), a 110-bit invert (`:354`) and an AND-reduce compare
   (`:433`). About 20 levels; stage 2 of 3.
6. XSTile, `out_toIntRegion_vstdCanAccept_1_0` to `decodeBufBits_7`:
   `xiangshan/backend/vector/VecIssueQueue.scala:503`, through
   `Region.scala:277`, `Backend.scala:286`, `dispatch/Dispatch.scala:634`,
   `PipeGroupConnect.scala:136` and `rename/Rename.scala:114`, to
   `CtrlBlock.scala:511-560`, a priority mux, an adder and an 8-to-1
   index into `Reg(Vec(8, DecodeInUop))`. 20 to 30 levels.
   `CtrlBlock.scala:488` adds the decode buffer "for in.ready better
   timing", and `PipeGroupConnect.scala:134` and `Dispatch.scala:622`
   note the same concern.

None of the six passes through a memory XiangShan builds as SRAM.

## 28. The design is as fast as its slowest part; the parent is one part

The parent's period is its `reg2reg` group at global route. The paths
inside a block live in its abstract and are not in that group. Each block alone
at its place stage, ideal clock (2026-09-27, 473 ps, #1101's tree):
Frontend 6,186 ps, MemBlock 5,527, CoupledL2 2,820, VecRegionModule
2,471, Region_1 1,990, against the parent's 5,143. The design's minimum
period is the largest of these, 6,186 ps, and today it is a block's, not
the parent's. That largest is the KPI; `kpi.py` draws it red, the parent
and each block dashed beneath it.

## 29. The SDC declares no design rule limits

`constraints.sdc` sets `set_max_fanout 32` and no
`set_max_transition` or `set_max_capacitance`. A signoff SDC sets both
for the design. On an unpatched OpenSTA, a model whose ports carry no
limits and a parent with 200 fF on the net between two instances: with
`set_max_transition 0.1985 [current_design]` both model pins report the
0.46 ns slew, with `set_max_capacitance 60.65` the driving pin reports
201 fF. `repair_design` honours SDC limits, so a design-wide limit would
have had the 2.4 mm bare net of entry 26 buffered without patch 0008.
Not measured on XSTile yet.

## 30. What OpenROAD does with limits, and where it stops

- `repair_design` repairs a long wire only with `-max_wire_length`;
  `rsz::check_max_wire_length` is called with `use_default false` for
  it (only `repair_clock_nets` computes a default), and ORFS passes none.
  Buffering on this flow is driven by slew and capacitance limits alone.
- A limit no cell can meet stops `repair_design`: RSZ-0090 (a
  `max_transition` of 1.562 ps, "best achievable 3.691 ps") and RSZ-0169
  (a `max_capacitance` of 0.246 fF). Both came from a version of patch
  0008 that backed port limits off by the block's internal wire and load
  (#1104, closed); the cells' own limits (#1105) meet neither.
- OpenSTA checks a library's `default_max_transition` on driver pins and
  not on input pins; `set_max_transition [current_design]` checks both.
- `write_timing_model`'s output arcs are tabled to 92 fF on asap7; a
  parent load of 244 fF (entry 26) is extrapolated.
- Global route peaked at 55.7 GB on the parent in entry 24. Two XSTile
  variants took it to 112 GB resident and were killed on the 122 GB
  machine: the parent's CTS with
  insertion-delay balancing (`-no_insertion_delay` removed), and entry
  31's first floorplan. The delay buffers of the first were not counted.

## 31. The tile's ports on one edge, and blocks next to their partners

XiangShan's own SoC top (`XSNoCTop` around `XSTileWrap`) makes the tile a
single NoC node: CHI, the interrupts, CLINT time, MSI, the trace port,
the reset vector and the hart id all go to one place. The flow placed
1,099 of the 1,640 ports on the bottom and 540 on the right (trace 375,
CLINT time 65, reset vector 48, the rest a few each).

Pin partners from the parent's synthesis (30,943 block pins): every block
talks mostly to the parent's logic, 60 to 92 percent of its pins.
MemBlock is the hub of the block-to-block traffic (Frontend 1,193,
VecRegionModule about 1,006, CoupledL2 372, Region_1 198); only CoupledL2
talks to the ports (1,118, CHI).

The planner learned a port side and a partner cost, pins times distance
to each partner block and to the parent's logic, within 10 percent of
the smallest die. On `test/planned_parent` it put the four blocks in one
row with the cross-traffic pair side by side (their nets from 150 to
20 um) and every port on the bottom. On XSTile it failed its gate:

| placed XSTile | #1101's floorplan | partner layout |
|---|---|---|
| ports on the bottom | 1,099 of 1,640 | 1,640 of 1,640 |
| 11 worst crossings, pin to pin | 11,749 um | 9,307 um |
| longest crossing | 1,849 um | 2,350 um |
| half-perimeter wirelength | 103.8 m | 128.4 m |
| global route | completes | killed at 112 GB resident |

Frontend's crossings shortened from 1.3-1.5 mm to 0.4-0.5 mm; the parent's
own paths lengthened (the ROB's 986 to 1,600 um, MemBlock into the busy
table 748 to 1,752 um). The region became a 2,552 by 889 um strip, and
the cost models the parent's logic as one point at its centre, which a
strip is not. Today's arrangement with every port on the bottom is the
candidate being measured.

## 32. Synthesis maps for area

`ABC_AREA=1` came in with the first full synthesis as a turnaround
setting, "flip back for the measured run" (727bef1f), and was never
flipped. Region_1 at its place stage: 2,020 ps with the area script,
1,624 ps with the speed script, and 369,873 cells instead of 408,706.
XSTile on PR 0's tree: 5,543 to 5,462 ps, a gain the bare net of entry
26 hid; not yet measured on #1101's.

## 33. Not measured yet

The logic floor and the wire floor of each block and of XSTile, ideal
clock with and without placement parasitics, and the best-effort delay
mapping of each worst cone: the measurements that would say whether any
path's logic alone exceeds 41 FO4 (#1103).

## 34. Which cut on kunminghu-v3: five blocks stay

After the re-plan onto aa6b520 (#1118), a selection by the macro
selection skill's own rule, every macro's period its own KPI. Space
table on the flat RTL, interface bits:

| module | bits | note |
|---|---|---|
| Backend | 7,086 | its four children sum to 42,868: CtrlBlock 13,349, Region 12,315, VecRegionModule 9,908, FltRegionModule 7,296 |
| MemBlock | 10,493 | no narrower cut inside: LsqWrapper 7,257, DCacheWrapper 5,495, three NewLoadUnit 4,743 each |
| Frontend, CoupledL2 | 3,291, 2,810 | 0.86 and 0.82 pins per um of perimeter |
| VecRegionModule, FltRegionModule, MemBlock | | 3.07, 2.74, 2.63 pins per um: past the skill's 2 |

Candidates, each one XSTile build to global route and every macro
measured (parent at grt, blocks alone at place, 473 ps SDC):

| candidate | parent | Frontend | MemBlock | CoupledL2 | Vec | Flt | Backend | grt |
|---|---|---|---|---|---|---|---|---|
| today (five blocks) | 5,188 | 5,681 | 3,741 | 3,464 | 2,301 | 1,826 | | 108 GiB, 37 min, congestion 42,570 |
| today, pins from the regenerated partner dump | 5,661 | 5,681 | 3,730 | 2,848 | 2,664 | 2,372 | | 107 GiB, 35 min, congestion 49,348, wire -7 % |
| Backend hardened whole | 6,866 | 5,756 | 4,728 | 2,848 | | | 9,038 | 54 GiB, 3 min, congestion 759 |
| both regions flattened | | | | | | | | killed at 119 GB resident |
| MemBlock flattened too | | | | | | | | not built |

No candidate qualified (no macro more than 2 percent worse, grt under
115 GB, parent congestion within 10 percent), so the five blocks stay.

- Backend is the narrow cut the architecture drew, and hardening it is
  still wrong: its worst path is the rename buffer's enqueue register
  back to itself, 9,038 ps alone at place, a loop the flat parent closes
  inside 5,188. The tangled core packaged whole spreads, and its own
  loops get long wires. What it buys is the tool cost: the parent routes
  in 3 minutes at half the memory.
- Flattening the regions does not fit the machine: the parent's global
  route passes 119 GB.
- MemBlock flattened would put its generated SRAMs in the parent, where
  the plan does not place them and rtl_macro_placer refuses to run beside
  the parent's FIRM netlist-mode register files (MPL-0050). The regions'
  first build hit the same refusal with their register files, fixed by
  putting those in netlist mode too; SRAMs have no netlist mode.
- Pin order moves a block's own period by up to 30 percent either way.
  With the regenerated partner dump CoupledL2 went from 3,464 to 2,848 ps
  in both builds that used it, while the regions got worse. Per block,
  CoupledL2's new pins are a candidate on their own.
- The block pins' partners are 57 percent the parent's logic, 24 percent
  another block (each connection counted twice), 16 percent unconnected,
  3 percent ports: a hub, not abutment. The planner aims every
  logic-facing pin at one point, the region's centre.
- A block with a generated memory needs an explicit keep list: without
  one ORFS keeps modules by size, and yosys stops with "Missing cost
  information on instanced blackbox FpRegFile".

## 35. Pin order on XSTile: shorter wire, more overflow

Three single-variable pin experiments on today's five blocks (#1120's
baseline, the same tools), each one XSTile build with every macro
measured (parent at grt, blocks alone at place, 473 ps SDC):

| run | parent | Frontend | MemBlock | CoupledL2 | Vec | Flt | wire | congestion |
|---|---|---|---|---|---|---|---|---|
| baseline | 5,188 | 5,681 | 3,741 | 3,464 | 2,301 | 1,826 | 136.2 m | 42,570 |
| partner dump regenerated on aa6b520 | 5,661 | 5,681 | 3,730 | 2,848 | 2,664 | 2,372 | 126.2 m | 49,348 |
| CoupledL2's CHI port pins moved along its outer side, nothing else | 5,205 | 5,681 | 3,741 | 2,848 | 2,301 | 1,826 | 123.9 m | 50,056 |
| logic-facing pins ordered by where their logic is | 5,278 | 5,711 | 3,794 | 3,640 | 2,534 | 1,826 | 113.3 m | 104,731 |

Global route peaked at 106 to 107 GiB in 34 to 35 minutes in every run.

- Every pin order that shortens the parent's wire raises its overflow.
  Putting each logic-facing pin in front of its logic (the planner's
  logic segment was in name order) cut the wire by 17 percent and more
  than doubled the overflow: the wires now meet where the logic is
  dense, which is where the router has the fewest tracks left. At a
  fixed floorplan the pin order trades wire for overflow, and the
  period does not follow the wire.
- CoupledL2's 1,117 CHI port pins at other positions along its outer
  side make CoupledL2 alone 17.8 percent faster (3,464 to 2,848 ps, the
  same in three builds), change no other period, and raise the parent's
  overflow by 17.6 percent. It failed its gate on the overflow bound
  alone (at most 10 percent); whether that bound should hold against a
  per-macro gain with no period regression is an open decision.
- Pin order moves a block's own period by up to 30 percent either way:
  the block's placement follows its pins even when measured alone.
- The macro step's refusal (MPL-0050) beside the plan's netlists is
  fixed in the planner (#1121). The regions' flattened candidate in
  entry 34 got past it before that, by putting its register files in
  netlist mode, and then failed on memory.

Not worth retrying without new data:

- Ordering the logic segment by logic position, as is: +146 percent
  overflow, no macro better.
- A regenerated partner dump for today's five blocks: the parent 9 percent
  and the regions 16 and 30 percent worse.
- Backend hardened whole (entry 34): its own loops at 9,038 ps.
- Flattening a region or MemBlock into the parent on a 122 GB machine
  (entry 34): the parent's global route passes 119 GB.
- A block with a generated memory and no keep list: yosys cannot cost
  the blackbox (entry 34).

## 36. Where global route's time and memory go, and each macro's floor

On the 5,118 ps baseline (0a0228b4), XSTile's global-route stage alone
from its cts checkpoint, sampled every 5 s with timestamped log lines:

| step | s | resident at its end | note |
|---|---|---|---|
| load, liberty, database | 65 | 28 GiB | |
| global_route | 1,224 | 89 GiB | under 2 cores; 942 of its 3,294 CPU-seconds in the kernel |
| estimate_parasitics | 131 | 101 GiB | |
| repair_antennas and check_antennas | 311 | 105 GiB | 0 violations, no diode cell, about 15 cores |
| estimate_parasitics again | 130 | 108.5 GiB | the peak |
| reports and writes | about 100 | | |

- Nothing is returned between steps: the peak is the sum.
- The allocator never gets huge pages: AnonHugePages stayed 0 with the
  host at madvise, 37 million minor faults, 1,861 CPU-seconds in the
  kernel over the stage. Whether THP=always removes them is a host
  setting, not measured.
- In the route, 26.6 percent of samples are Graph2D::insertUsedGrid, a
  std::set<std::pair<int, int>> insert per used edge, and 29 percent
  routeMonotonic. In the antenna phase about 22 percent are linear
  layer lookups (dbTech::findRoutingLayer and its iterator), the
  pattern OpenROAD #11549 fixed in est.

Each macro at its place checkpoint, ideal clock, reg2reg period with the
flow's wire parasitics and with every routing, cut and wire RC at 1e-6
(an RC of 0 is taken as unset by set_layer_rc and set_wire_rc, and the
period does not move):

| macro | with wires | wire RC 1e-6 | wire share | floor in FO4 |
|---|---|---|---|---|
| Frontend | 4,912 | 1,133 | 77 % | 79 |
| MemBlock | 2,725 | 1,094 | 60 % | 76 |
| CoupledL2 | 2,053 | 835 | 59 % | 58 |
| VecRegionModule | 2,375 | 1,136 | 52 % | 79 |
| FltRegionModule | 1,374 | 887 | 35 % | 62 |
| XSTile (parent, at place) | 6,751 | 4,740 | 30 % | 330 |

With timing-driven placement on, the floors are entry 38's.

- Wires are most of every block's period, 77 percent of Frontend's, the
  macro that sets the design's.
- Without wires every block is 58 to 79 FO4, above the 41 FO4 of the
  333 ps goal. That is the mapped netlist with its pin loads, so it
  counts yosys and ABC as well as the RTL; entry 27 read the RTL's worst
  paths at 9 to 45 FO4, and the difference between the two is the next
  measurement that says whether the gap is the RTL's or the mapping's.
- The parent's floor keeps the blocks' timing models, which carry each
  block's own wires; it is not a logic floor.

## 37. Timing-driven placement was off, and ABC's chains do not matter once it is on

A study of Frontend's buffer trees from synthesis to CTS (#1125, a
closed reference; 473 ps SDC, `reg2reg` with placement parasitics and an
ideal clock at place, the README's block measure):

| Frontend at place | period | endpoints over 1,000 ps |
|---|---:|---:|
| the flow before #1128 | 5,118 | 69,636 |
| the flow's own netlist, timing- and routability-driven placement | 2,266 | 50,514 |
| ABC without `buffer -c`, same placement | 2,865 | 55,301 |
| the same, balanced trees built before floorplan | 2,143 | 57,368 |
| the same, OpenROAD's `repair_design -pre_placement` before floorplan | 2,395 | 52,050 |

- The XiangShan flows set `GPL_TIMING_DRIVEN=0` and
  `GPL_ROUTABILITY_DRIVEN=0` for turnaround. ORFS's defaults, back in
  #1128, take the period 56 percent down at twice the place stage's
  time (28 to 56 minutes on Frontend). The KPI after it needs the
  parent rebuilt on a machine with more than 128 GB.
- At synthesis ABC's `buffer -c` builds chains up to 18 buffers deep
  (470 to 690 ps on the worst paths); balanced trees take the endpoints
  over 1,000 ps from 16,382 to 566. None of that survives timing-driven
  placement: the flow's own netlist is the best arm on the endpoint
  count, and the trees built beforehand trade the bulk for the worst
  path. With the clock tree the order holds (+30 to 70 ps).
- ABC gets no delay target: ORFS passes the period as `-D` with a
  script file, which Yosys drops (ORFS #4585).
- `repair_design -pre_placement` on a hierarchical netlist crashed on a
  top-level port with more than `max_fanout` loads (its early sizing
  round took the top module's `dbModNet`); fixed upstream as OpenROAD
  #11590. A profile of its 56 minutes on Frontend puts about 80 percent
  in OpenSTA propagating timing.
- Open: `tools/structured_gen`'s model liberty is a formula. On
  `FtqMetaQueueResolve` it says 358 ps for the read that the array's
  own gates take 3,625 ps over, with its wide nets unbuffered; the
  study's generator changes (buffer trees, pins at their columns, 813
  ps) stay on its branch until a measurement in the parent justifies
  them.

## 38. The floors with timing-driven placement

Entry 36's measurement repeated on the first full build with timing-
and routability-driven placement and RVT, LVT and SLVT from synthesis
(e6c482e3 with #1133 and #1134, the KPI of #1139): each macro at its
place checkpoint, ideal clock, reg2reg period with the flow's wire
parasitics and with every routing, cut and wire RC at 1e-6. FO4 as in
entry 36, 14.4 ps.

| macro | with wires | wire RC 1e-6 | wire share | floor in FO4 | entry 36: with wires, floor |
|---|---|---|---|---|---|
| Frontend | 2,259 | 856 | 62 % | 60 | 4,912, 1,133 |
| CoupledL2 | 2,222 | 767 | 65 % | 53 | 2,053, 835 |
| MemBlock | 2,057 | 906 | 56 % | 63 | 2,725, 1,094 |
| VecRegionModule | 1,247 | 836 | 33 % | 58 | 2,375, 1,136 |
| FltRegionModule | 814 | 667 | 18 % | 46 | 1,374, 887 |
| XSTile (parent, at place) | 10,855 | 2,418 | 78 % | 168 | 6,751, 4,740 |

- Every block's floor fell, by 8 (CoupledL2) to 26 percent, and
  Frontend's period with wires by more than half. Two things changed
  between the runs, placement and the threshold voltages; this does not
  separate them.
- Wire is still more than half of Frontend's, CoupledL2's and
  MemBlock's period.
- The parent at place is 10,855 ps with placement parasitics, twice
  its 5,402 ps at global route, on the same worst path (the int
  region's `pipeToALU0` into `ctrlBlock`). Without wire it is 2,418 ps
  on another path, the int region's `pipeToBJU2` into Frontend's FTQ
  resolve; the blocks' timing models still carry their own wires, so it
  is not a logic floor. Its global route is the most congested yet
  (#1139: 698,703 total, 30.5 percent of the routing resources).

## 39. A delay target for ABC makes Frontend slower

ABC gets no delay target: ORFS passes the SDC period as `abc -D` with a
script file, and Yosys hands `-D` to ABC only through the `{D}`
placeholder of its own scripts (ORFS #4585). The script file came in for
wireload support (b9c1485f9) with `-D` kept beside it, so the loss was
not a decision; upstream #4586 now makes it one and drops `-D`.

The experiment gives ABC the target: a copy of `abc_speed.script` with
`-D <period>` on the commands that take one (`&nf`, `map`, `upsize`,
`dnsize`; `buffer` has none), 473 ps. Frontend at place on main
c8ca8d30, the README's block measure:

| Frontend at place | period | instances | worst `reg2reg` path |
|---|---:|---:|---|
| ABC with no delay target, the flow | 1,541 ps | 1,516,968 | a TAGE SRAM's reset state into `sramResetDone` |
| ABC with a 473 ps target | 1,652 ps | 1,537,751 | the ITLB's hit into the ICache's way lookup |

- The target makes the netlist 1.4 percent larger and the period 7
  percent longer, against a gate of 2 percent better; it is not carried.
  The target, 473 ps, is far below any block's period; why the mapping
  it asks for places worse is not measured.
- The flow's Frontend on this main is 1,541 ps against #1139's 2,259
  ps; the ORFS bump to ecb3cfdeb1ca and the halo-to-channel change came
  between them. The next full KPI run says what the parent and the other
  blocks did.

## 40. The parent's worst paths were global placement's buffer chains

On the KPI tree of #1139 (5,402 ps), a census of the parent's 200 worst
`reg2reg` paths at global route, each split from OpenSTA's JSON path
report into launch and capture clock latency, repeater cells (BUF, INV,
CKINV), other cells, arcs through a block abstract and wire, with the
Manhattan length of its net hops against the distance from its first
point to its last:

| per path, mean of 200 | KPI tree | `GPL_KEEP_OVERFLOW=0` (#1143) |
|---|---:|---:|
| period range | 5,402 to 4,615 ps | 4,226 to 4,105 ps |
| repeaters | 77.6 cells, 1,612 ps | 28.7 cells, 1,188 ps |
| other cells | 1,285 ps | 1,130 ps |
| wire | 902 ps | 393 ps |
| clock skew | 40 ps | 49 ps |
| net hops / first-to-last span | 10.9 mm / 1.65 mm | 2.5 mm / 0.79 mm |

- Repeaters were the largest component of 198 of the 200 paths. On the
  worst, about 90 of its 117 were the rebuffer's `place<N>` BUFx6f
  (`Rebuffer::fullyRebuffer`, called by `findResizeSlacks` from
  timing-driven global placement), one net's chain jumping 50 to 150 um
  back and forth at each hop: the chains were made at the first
  timing-driven iteration, at overflow 0.63, and kept
  (`keep_resize_below_overflow` defaults to 1), and the cells moved
  after.
- On the same checkpoint: placement parasitics give 10,899 ps against the
  route's 5,402, an ideal clock 5,381, and every RC at 1e-6 2,376 (on
  another path). `repair_timing -setup -repair_tns 0 -max_passes 50` on
  the cts checkpoint took 421 s for 6.8 percent, nearly all of it
  threshold-voltage swaps.
- OpenROAD #6165, which made the repair non-virtual, chose 0.3 by its
  experiments; XSTile has two timing-driven iterations (0.63, 0.19), and
  0.3 against 0 is not measured.

The parent, the blocks unchanged:

| parent | reg2reg | global route: congestion, wire, peak |
|---|---:|---|
| KPI tree | 5,402 ps | 698,703, 189.6 m, 100.5 GiB |
| `GPL_KEEP_OVERFLOW=0` (#1143) | 4,226 ps | 76,033, 107.9 m, 88.8 GiB |
| and repair after CTS (#1144) | 3,785 ps | 72,760, 107.9 m, 88.6 GiB |

With #1143 all 200 of the worst paths start at one Frontend output,
`cfVec_2_bits_instr[16]`, and end in CtrlBlock's decode buffer; with
#1144 the worst is `cfVec_1_bits_instr[12]` into CtrlBlock's store set
table (no census of it yet). `SKIP_INCREMENTAL_REPAIR` is the parent's
remaining turnaround setting that changes the netlist.

## 41. Peeling a block's output flops into the parent: no target once the clock trees balance

#1148 (closed, branch `study/peel-boundary-flops` kept) splits a block at
synthesis: the flops that drive its output ports go to the parent, whose
placer can put them anywhere along the crossing. On its miniatures it
pays: a 32-bit crossing 238 to 198 ps; a 2 x 2 multiplier array 881 to
396 ps with ABC retiming, where retiming or peeling alone do not.

On XiangShan, the branch's probes on main + #1150 (the parent's CTS
balancing the blocks' clock trees, 2,976 ps):

| block | outputs registered at the port | output flops that peel without a new core pin |
|---|---:|---:|
| Frontend | 804 of 1,205 | 539 |
| MemBlock | 1,091 of 5,341 | 1,069 |
| CoupledL2 | 642 of 1,464 | 632 |
| VecRegionModule | 742 of 4,921 | 688 |
| FltRegionModule | 1,059 of 3,566 | 21 |

- None of the parent's 1,000 worst `reg2reg` endpoints at global route is
  launched by a peelable flop: 972 start in the parent's own
  `core/backend` logic, 24 at its L2 TileLink buffer into CoupledL2, 4 at
  a MemBlock output that is not a flop. `peel_bound`: 2,976 ps with the
  peel, 2,976 ps now.
- Before #1150 all of the parent's 200 worst paths launched from
  Frontend's `cfVec` output flops, about 1,030 ps of each in Frontend's
  own clock tree: the unbalanced insertion delay, which balancing
  recovered directly.
- Input peeling is not implemented; the parent's worst path now ends at
  CoupledL2's inputs, of which 8 of 1,346 are registered at the port.

Revisit when the parent's own paths are shorter than its block-launched
ones: the branch's three probes give the bound in about an hour of
sessions (`test/peel/README.md`, "The full run on XiangShan").

## 42. The parent's density and die: a quarter less die at the same period

Branch `xiangshan-parent-density-sweep` (#1164) lets the parent place
each block at a footprint mocked to placement density 0.6 (`mock_area`
with the block's own liberty, `mock_sources`), holds each block's side,
and gives every part a `_kpi` build target. The question was whether the
blocks' generous outlines made the parent's floorplan pay for density
the blocks have not been tuned to, and what density and die the parent
wants once they do not.

On main + #1157 (memories timed), the parent at global route; the
blocks' own periods are unchanged throughout (2,170 / 1,870 / 1,591 /
1,386 / 900 ps), since only the parent's floorplan moves. Every point
is smaller than main's die: main's blocks are unmocked, at density 0.2:

| parent density | die (um) | die area | parent period (ps) | vs main | grt congestion | grt peak |
|---|---|---:|---:|---:|---:|---:|
| main (blocks unmocked, 0.2) | 2377 x 3043 | 7.23 mm2 | 3,330 | | 17.9 % | 93 GB |
| 0.2 | 2025 x 3085 | 6.25 mm2 (-14 %) | 3,302 | -0.8 % | 22.2 % | 92 GB |
| 0.3 | 2025 x 2666 | 5.40 mm2 (-25 %) | 3,341 | +0.3 % | 21.2 % | 81 GB |
| 0.45 | 2025 x 2386 | 4.83 mm2 (-33 %) | 3,766 | +13 % | 29.4 % | 86 GB |
| 0.6 | 2025 x 2247 | 4.55 mm2 (-37 %) | 3,537 | +6 % | 32.4 % | 86 GB |

- With the blocks mocked at 0.6, the parent's die shrinks by a quarter
  (0.3) at the same period, inside the 2 % gate, with 12 GB less at
  global route and global route a minute faster; congestion rises from
  17.9 to 21.2 %.
- Below that it costs: a third less die is 6 to 13 % slower. The two
  points are not monotonic, so one run of the parent carries several
  percent of noise.
- Every block's own outline and pin file at 0.3 is byte-identical to
  main's: the plan changes the parent alone, as measured.

The parent's period is not in its floorplan area: it stays where it is
down to a quarter less die. At zero wire its own logic is about 10 FO4 a
path (entry 44); the rest is repeaters and the blocks' arcs.

## 43. CoupledL2's detour was the flow's, and the memories were untimed

CoupledL2 at its own global route (473 ps SDC) measured 1,128 ps; most of
it was one buffer tree, SinkC's 514-bit read-register enable, that walked
1,360 um to a sink 155 um from its root (#1146). An ORFS test design of
the same path (ORFS #4599, closed) found 580-711 ps and no detour. One
change at a time from the flow that made it, each at global route:

| flow | change | worst | into SinkC's register | walk / direct |
|---|---|---:|---:|---:|
| bazel-orfs | as built: the plan's annealer, the plan's pins, kept placement repair | 1,128 ps | 1,128 ps | 8.8 |
| bazel-orfs | RTL-MP instead of the annealer | 743 ps | 737 ps | 1.0 |
| bazel-orfs | default pins instead of the plan's | 780 ps | 776 ps | 1.1 |
| bazel-orfs | `GPL_KEEP_OVERFLOW=0` | 1,374 ps | 1,370 ps | 1.1 |
| plain ORFS | CoupledL2 cut out, as in ORFS #4547 | 1,129 ps | 932 ps | 1.0 |
| plain ORFS | CoupledL2 flattened into a mock XSTile | 1,449 ps | 964 ps | 1.0 |

- The detour needs the annealer, the plan's pins and global placement's
  kept repair (entry 40) together; either of the first two alone removes
  it. Plain ORFS never makes it. The 1,128 ps was not CoupledL2's.
- Every bazel-orfs row above, and the XSTile rows below, timed the
  generated memories as black boxes from floorplan on: 0075 scoped
  `AUTO_MEMORIES` to synthesis, and `load.tcl` reads the memories' views
  only while it is set (fixed in #1157). The plain ORFS rows had their
  memories timed. The detour is geometric; the periods are not the
  design's.
- In XSTile, with the memories timed (main bf39d26d), RTL-MP does not
  beat the annealer:

  | XSTile, memories timed | annealer | RTL-MP for CoupledL2 |
  |---|---:|---:|
  | parent, reg2reg at global route | 3,330 ps | 3,328 ps |
  | CoupledL2 at its place stage | 1,591 ps | 1,894 ps |

  The parent's worst path, CtrlBlock's ROB flush into VecRegionModule's
  floating-point read data, is the same in both. CoupledL2's worst is
  MainPipe's status into a DataStorage SRAM's write data in both; with
  RTL-MP the next is the DataStorage read into grantBuf, the two-cycle
  read the RTL states (`readMCP2`). With the memories untimed, the same
  change had measured CoupledL2 1,321 to 1,008 ps: the gain was in paths
  that do not set the period once the memories are timed.
- MemBlock, the annealer's other block, fails its own global-route probe
  at pin access (DRT-0073 on an SRAM's clock pin), the off-lattice
  signature.

What it cost to find out, and what to do first next time:

- Take the flow's own machinery out one piece at a time before writing a
  test design: the annealer, the planned pins and a kept-repair setting
  were each a suspect, and three overnight arms named them.
- Check that every stage loads the memories' `.lib` and `.lef`: a period
  read with a memory untimed is a lower bound, whatever the checkpoint,
  and an A/B read untimed can rank the arms the wrong way round, as the
  macro placers' did here.
- A tool failure on an older pin is first checked against OpenROAD
  master: CTS's `repair_timing` upsized a FIRM register-file cell into
  its neighbour (DPL-0033) on the pin before the bump that carries
  OpenROAD #11493 and #11584, which keep a fixed cell's footprint.
- One output base per arm, or measure an arm before the next builds: an
  arm that changes a block writes its stage outputs at the other arm's
  paths, and the other arm's stages then re-run.
- Measure through a deployed `_deps` tree with plain `make`: running an
  `odb_debug` target after a finished build re-ran synthesis. On #1157's
  branch the `_deps` deploy itself re-ran every block from floorplan to
  CTS after a finished build; the cause is not found yet.
- 62 GB with 126 GB of swap runs the parent's 91 GiB global route; a
  peak above physical memory is not a reason to move machines.

#1146 (draft, closed; branch `ideas/coupledl2-full-design` kept) holds the
write-up, with diagrams, in `test/coremark_joule/xstile_mock/README.md`.
It also holds a method and a plan that were not pursued:

- A block is studied inside a mock of its real parent, flattened into it,
  never cut out, so that its boundary is the tile's. A problem counts as
  reproduced when its signature shows at global route, not when a period
  matches.
- CoupledL2's generated Verilog flattened into a mock XSTile, built with
  plain ORFS. Readable SystemVerilog would be written from the Chisel's
  intent and proven equivalent to the generated Verilog module by module
  by LEC. The folder is a small Bazel module that regenerates the Verilog
  and runs that proof, as a certificate, not a tool.

## 44. With the memories timed: the baseline, and the blocks' only timing repair

KPI row 9 (#1158) is the first row with the generated memories timed in
every stage (#1157, entry 43), on main d4e62b4f; the blocks at their own
place stage, the parent at global route:

| part | row 8 (memories untimed) | row 9 (memories timed) |
|---|---:|---:|
| parent, the design's period | 3,860 ps | 3,330 ps |
| Frontend | 1,541 ps | 2,170 ps |
| MemBlock | 2,057 ps | 1,870 ps |
| CoupledL2 | 2,222 ps | 1,591 ps |
| VecRegionModule | 1,247 ps | 1,386 ps |
| FltRegionModule | 814 ps | 900 ps |

The rows are not like for like: between them came #1150 (the parent's
CTS balancing the blocks' trees) and two bumps, and before row 9 the flow
neither reported nor optimized paths through a memory, so a block can
move either way. Parent global route: 17.5 min, 93 GB, 17.9 % congestion.

Two placement-repair settings, measured against row 9:

| change | result |
|---|---|
| parent `GPL_KEEP_OVERFLOW` 0 to 0.3, OpenROAD #6165's choice | place 3 h 50 min against about 2 h; global route at 118 GB with 1 GB free after 34 min, stopped; no period |
| every planned block's `GPL_KEEP_OVERFLOW` 1 to 0, as the parent (#1143) | at place: Frontend 4,234 ps, CoupledL2 2,433, VecRegionModule 2,129, FltRegionModule 900 to 1,539; stopped before the parent |

- 0.3 does not dominate on the parent: it costs time and memory before
  it can show a period, and the parent stays at 0.
- Kept repair is the blocks' only timing repair: `_planned_block` sets
  `SKIP_CTS_REPAIR_TIMING=1`, so dropping global placement's repair
  leaves a block with none. The parent could drop it because it repairs
  after CTS (#1144). Entry 43's CoupledL2 row (1,128 to 1,374 ps at its
  global route) is the same effect. Before removing a repair, list the
  flow's other repairs.
- The next arm follows from that: the blocks repair after CTS. Their
  abstracts are cut at CTS, so it shows in the parent's period, not in a
  block's place-stage number.

Where the parent's period sits, from a census of its 200 worst paths at
zero wire (every RC at 1e-6) on KPI row 11's build: the memories timed
(#1157), the mocked plan (#1170), the blocks repairing after CTS (#1171):

- 2,383 ps at zero wire against 3,256 ps routed: about a quarter of the
  period is wire and its repeaters (323 ps of repeaters a path).
- All 200 launch at a parent flop, CtrlBlock's
  `s1_robFlushRedirect_valid_last_REG`, and cross a block input to
  output: 1,866 ps of each path is inside block arcs. The parent's own
  logic is 71 ps a path.
- The worst crosses two blocks in series: the flush into
  VecRegionModule (`in_flush_bits_robIdx`) and out as a read enable to
  FltRegionModule, 751 ps inside VecRegionModule; then FltRegionModule's
  FP register file read out to the integer region
  (`out_toIntRegion_fpRfRdataOut`), 1,161 ps inside FltRegionModule.
  128 of the 200 end in the integer region, 72 in VecRegionModule.

An earlier census, before #1157, had MemBlock launching 111 of the 200;
with the memories timed and the blocks repaired, that is gone. The
parent's floor is in combinational paths through the two regions, not in
its own logic or its floorplan's area (entry 42): dissolving them into
the parent is the direct test.

A single run of the parent carries several percent of noise: the density
sweep's 0.45 and 0.6 points (entry 42) are 3,766 and 3,537 ps, the
smaller die the faster. An arm within a few percent of the 2 % gate gets a
second run before it counts.

## 45. The wire campaign (#1153), closed: what it would have asked, and what is kept

#1153 (draft, closed; branch `study/xstile-wire-campaign` kept) planned to
test the claim that the parent's period is set by long wires. It had two
levers upstream of routing. Phase 1 was which modules are hardened (arms
A0 to A4), and Phase 2 was global placement density at a fixed floorplan.
Nothing ran. Since it was written:

- The claim is half of the period. At zero wire the parent was 2,039 of
  3,042 ps; most of the rest of a path is inside the blocks' boundary
  arcs (entry 44). Shorter wires bound the gain at about a third.
- The density question was answered at the floorplan's level: with the
  blocks mocked, a quarter less die is flat and a third less is 6 to
  13 % slower (entry 42). `PLACE_DENSITY` at a fixed
  die is not measured, and is bounded by the same third.
- "At least 128 GB" was wrong: the parent's global route peaks at 93 GB
  on a 122 GB machine (row 9), and 62 GB with swap runs it (entry 43).
- Its probe and ledger are covered by each part's `_kpi` target and the
  zero-wire census. Phase 1's flattening arms are the queued dissolves,
  and A2's SRAM placement is their harness.

Kept as ideas, not planned:

- **The hub (A5).** Harden Backend whole: it is the architecture's narrow
  cut, 7,086 interface bits against its children's 42,868. Frontend and
  MemBlock stay flat around it, and CoupledL2 stays hard. Entry 44 says
  the parent's floor is in the blocks' boundary paths, MemBlock's above
  all, which is the case a cut with fewer crossings is for. It is gated
  on Backend's boundary timing, then Backend alone at place, then the
  top level (the branch's plan, "Follow-up").
- **Cut at any module boundary, route by abutment** (the branch's plan,
  last section).

## 46. The register files did not read the way the RTL does; LEC found it

Entry 44's census put the parent's worst path through FltRegionModule:
a read enable in, FP register-file data out, 1,161 ps, combinational.
The RTL has no such path. XiangShan's IntRegFile, FpRegFile and
VfRegFile register each read address (`io_readPorts_<n>_data_REG`) and
read from the register; structured_gen, which replaces the module whole,
decoded straight from the address ports. Checking the generated netlist
against the RTL by logic equivalence (kepler-formal, #1180) found two
more on IntRegFile (#1181):

| RTL | the generator | |
|---|---|---|
| read address registered (Int, Fp, Vf) | combinational from the port | a cycle early, and a false path through every block holding one |
| Int's read banks interleaved (bank k's entry l is word l * 4 + k) | contiguous | a banked read returned the wrong word |
| Int's word 0 the constant zero, no register (x0) | stored | |

RobEntryFile, RenameBufferFile and the Ftq queues do read
combinationally, and were right. Every period measured with these files
so far timed a path the design does not have, through FltRegionModule,
VecRegionModule and the parent's IntRegFile: entry 44's floor and the
dissolve arms (D2v below) stand on it, and are re-measured after #1181.

How the check is built, and what it costs:

- The fixtures are the RTL firtool writes. `lec_fixture.py` reproduces
  the Chisel build's FpRegFile, VfRegFile and IntRegFile token for token
  at their sizes (62,360, 31,640 and 64,536 tokens; `faithful_test`),
  and writes the same shapes small. Getting there took firtool's
  conventions: the last case label is `default`, an address past a
  bank's end reads entry 0 (an out-of-range Vec index), write enables
  are numbered by stored word, not address, and the all-ones address
  compares as `(&addr)`.
- kepler-formal checks 8- to 32-word versions in seconds each (12 tests,
  about 15 s with yosys). The full FpRegFile (256 x 64, 21 ports, 33,888
  outputs compared) built its miter in 4 minutes and then sat in one SAT
  call for over half an hour with nothing logged; it was stopped. The
  generator builds every size from the same code, so the small sizes are
  the check. kepler-formal now names the problem it hands its solver
  (carried patch, #1180).
- kepler-formal exits 0 when a combinational check finds a difference;
  `lec_test` reads its verdict instead. Its SystemVerilog frontend checks
  only sequentially and does not read liberty cells, so a gate netlist
  is checked against yosys's synthesis of the RTL, flops paired by the
  RTL's register names.

D2v, VecRegionModule dissolved into the parent on KPI row 11's
configuration, has taken eight runs so far, each a finding (its period
is re-judged after #1181 anyway):

- The plan listed VfRegFile as a parent netlist; its spec was macro mode
  (FLW-0003). As a leftover macro RTL-MP refused it at every target
  utilisation, even 1.0 (MPL-0065): the parent's 1.28 M netlist cells
  stand aside as movable for the macro step. As a netlist-mode copy,
  placed by the planner like the parent's other register files, it
  works.
- Detailed placement failed on one cell of 3.5 M at the parent's 100 um
  window, and a 450 um window searched for two hours. A diagnosis tree
  (`XSTile_place_deps`, 3_1 to 3_4 once, 3_5 repeated in minutes) showed
  why: the resizer leaves about 38,000 buffers inside the hard blocks'
  footprints, on no row, and one was 138 um from a legal site. Moving
  each to just outside its block's nearest edge before legalizing
  (a `PRE_DETAIL_PLACE_TCL` hook) made the step legal in 11 minutes.
  CTS's clock-net repair does the same, so the hook wraps every
  legalization of the parent's place, CTS and global route.

## 47. The register files fixed: a new baseline, the dissolve's premise gone, and #1184's regression

KPI row 12 (#1181) re-measured every part with the register files
reading as the RTL does (entry 46), against row 11:

| part | row 11 | row 12 |
|---|---:|---:|
| parent, the design's period | 3,256 ps | 3,162 ps |
| Frontend | 2,170 ps | 2,170 ps |
| MemBlock | 1,870 ps | 1,870 ps |
| CoupledL2 | 1,591 ps | 1,572 ps |
| VecRegionModule | 1,386 ps | 1,479 ps |
| FltRegionModule | 900 ps | 895 ps |

Parent global route: 16.6 min, 84 GB, 21.6 % congestion.

- The false 1,161 ps read path through FltRegionModule is gone. The
  parent's worst path is now its own CtrlBlock logic
  (`rob/vtypeBuffer` into `decodeBufBits`), not a block crossing.
- VecRegionModule is 6.7 % slower: VfRegFile's read-address registers
  are real now, and they are in its paths.

**The dissolve arms lost their premise.** Entry 44 made dissolving
VecRegionModule and FltRegionModule into the parent the direct test of a
floor set by two block crossings in series. The second crossing was the
false read path. D2v's eighth run (VecRegionModule dissolved, the
legalization hook of entry 46, still on the old register files) placed,
ran CTS and routed: parent 5,244 ps against row 11's 3,256 (+61 %),
global route 25.5 min, 106 GB, 27.9 %. Its worst path is a one-flop
shift in CtrlBlock (`decodeBufValid_1` to `decodeBufValid_2`) at
-4,771 ps. That is logic with nothing in it, so it is placement, not
the design: a lead, not a result. The FltRegionModule arm and the arm
dissolving both modules are held. They would need a new plan on row 12's
die and a reason that row 12 does not remove.

**The legalization hook is neutral.** Row 12's configuration with the
hook (#1188) gives 3,163 ps against 3,162. The hook moved 7,443 cells
out of the blocks' footprints before legalizing. Main cannot place
XSTile without it: two stranded buffers fail detailed placement
(DPL-0036).

**#1184 costs 22 %.** #1184 leaves the register files' periphery (read
address registers and decode) to the parent. Main with #1184 and the
hook gives 3,855 ps against the hook alone on row 12's configuration,
3,163 (+21.9 %). The blocks are identical. Global route takes 19.8 min,
88 GB, 25.2 % against 21.6 %, and its overflow is 3.4 times the
reference. A zero-wire census of each (every RC at 1e-6) shows the
mechanism:

| | row 12 + hook | main (#1184 + hook) |
|---|---:|---:|
| zero-wire floor | 2,160 ps | 2,701 ps |
| repeaters on a worst path | 15 (262 ps) | 88 (1,096 ps) |
| clock skew on a worst path | -153 ps | +776 ps |
| cells the hook moves out of the blocks | 7,443 | 33,122 |

All 200 of #1184's worst paths end at Frontend's inputs, from CtrlBlock
and MemBlock. The freed periphery gives the parent's repair room for
long buffer chains, entry 40's pattern. The read-address registers,
now the parent's flops, move its clock tree. Whether to fix that (the
chains, the clock tree) or revert #1184 is open.

**The run that looked like a cache miss was not.** The #1184 run
re-ran the blocks' stages although only the parent's sources had
changed. Its 203 processes were 17,006 action-cache hits, 8 remote-cache
hits and 184 local runs, all of them the parent's. What looked like
re-placed blocks were the block ODBs downloading from the remote cache
(Frontend's place ODB 33 minutes). The earlier build had left them
remote-only, and the parent's new inputs needed the bytes.
`/cache-miss` answers whether a target is cached without building it.

## 48. AUTO_MEMORIES_REGFILES on XSTile: the blocks identical, the parent +224 ps, not yet explained

#1187 moves the register files from STRUCTURED_MEMORIES and
STRUCTURED_PLACEMENT to AUTO_MEMORIES_REGFILES. A file is a macro
through synthesis and macro placement: the parent's planned files are
placed by the plan's `place_macros.tcl`, then dissolved into their cells
at the end of the macro step. Before, they were dropped FIRM at
floorplan. Measured at #1187's `aeae86ac` (main at `4b67304b` merged in),
XSTile built from source to global route, against row 12:

| part | row 12 | #1187 `aeae86ac` |
|---|---:|---:|
| parent, the design's period | 3,162 ps | 3,386 ps |
| Frontend | 2,170 ps | 2,170 ps |
| MemBlock | 1,870 ps | 1,870 ps |
| CoupledL2 | 1,572 ps | 1,572 ps |
| VecRegionModule | 1,479 ps | 1,479 ps |
| FltRegionModule | 895 ps | 895 ps |

- The blocks are identical to the picosecond, as expected: their
  register files (FpRegFile, VfRegFile, the Ftq queues) stay macros, and
  OpenROAD's `generate_regfile` writes them byte for byte as
  `structured_gen` did.
- The parent's three files dissolved where the plan put them, all R0:
  RenameBufferFile 384,280 cells (280,608 FIRM, 30,240 dead),
  RobEntryFile 399,400 (310,848 FIRM, 15,120 dead), IntRegFile 542,811
  (510,720 FIRM, none dead).
- The parent is 7.1 % slower. Its worst path is row 12's, CtrlBlock's
  own logic (`rob/vtypeBuffer/state[0]` into
  `decodeBufBits_1_ftqOffset[3]`), slower; it does not end at
  Frontend's inputs, where all 200 of #1184's worst paths did (entry 47).
- Parent placement took 54 GB, on a 62 GB machine.

**Not explained, not fixed.** #1187 includes #1184 (the register
files' periphery is the parent's), which costs +21.9 % alone (entry 47,
3,855 ps). #1187 measures a third of that, on a different worst path.
So it is either #1184's mechanism in part, or something the dissolve
adds, or in part the several percent of noise one run of the parent
carries (entries 42 and 44); this is one run. The mechanism has not been
looked at.

**To revisit:** entry 47's zero-wire census on this run's
`XSTile_grt` (repeaters and clock skew on the worst paths, cells the
legalization hook moves), against row 12's and #1184's. It needs only
the checkpoint, which `aeae86ac` rebuilds. #1187 has since changed the
dissolve (cells onto the module's nets, rows cut around macros,
inverting read bit lines, a clock gate per word), unmeasured on
XiangShan; a census of #1187's tip answers both at once.

## 49. #1187's tip on XSTile: the blocks faster, the parent +3.6 %, and placed files beat inlined ones

Two XSTile builds from source to global route, both on #1187 at
`f681c302`. Neither carries the legalization hook of #1188, which merged
after; KRh measured the hook as neutral on the parent (entry 47), and
neither run met DPL-0036.

| part | row 12 | entry 48 (`aeae86ac`) | T1: `f681c302` | T2b: parent's files inlined |
|---|---:|---:|---:|---:|
| parent, the design's period | 3,162 ps | 3,386 ps | **3,276 ps** | 3,529 ps |
| Frontend | 2,170 ps | 2,170 ps | **1,792 ps** | 1,792 ps |
| MemBlock | 1,870 ps | 1,870 ps | 1,870 ps | 1,870 ps |
| CoupledL2 | 1,572 ps | 1,572 ps | 1,572 ps | 1,572 ps |
| VecRegionModule | 1,479 ps | 1,479 ps | **1,278 ps** | 1,278 ps |
| FltRegionModule | 895 ps | 895 ps | 951 ps | 951 ps |
| parent global route | 16.6 min, 84 GB, 21.6 % | | 18.7 min, 83 GB, 21.5 % | 22.1 min, 93 GB, 29.2 % |

**The blocks.** `generate_regfile`'s read path changed since entry 48:
an AOI22 per word pair and a NAND2/NOR2 tree in place of AND2 and OR2,
and tiles sized from their rows. It shows where a block's worst path
reads a register file:
- Frontend gains 17 % (its Ftq queues), VecRegionModule 14 % (VfRegFile).
- FltRegionModule loses 6 %. Its worst path now ends at FpRegFile's
  write port (`fpWbDataPath` into `fpRegFile/io_writePorts_2_data`), and
  it stays far below the parent.
- MemBlock and CoupledL2 have no generated register file, and are
  identical to the picosecond.

**The parent.** 3,276 ps, half of entry 48's +224 ps recovered;
+3.6 % against row 12 remains. The zero-wire census (every RC at 1e-6)
on T1's checkpoint, against row 12's configuration with the hook (KRh)
and #1184 on main (KM3h):

| | KRh | KM3h | T1 | T2b |
|---|---:|---:|---:|---:|
| zero-wire floor | 2,160 ps | 2,701 ps | 2,021 ps | 2,113 ps |
| repeaters on a worst path | 15.2 | 88.0 | 25.9 | 37.2 |
| clock skew on a worst path | -153 ps | +776 ps | -792 ps | -687 ps |
| hop length | 1,783 um | 784 um | 2,954 um | 4,419 um |

T1's floor is the lowest of the four: the parent's logic is not the
problem. The routed period is lost in wire and in its repeaters, which
#1184's mechanism (the files' periphery left to the parent) brings: 26
repeaters a path against KRh's 15, on hops 1.7 times as long, though far
from KM3h's 88. The skew is large and negative, and it is not yet looked
at.

**Placed files beat inlined ones on XSTile (T2b).** The same plan with
`place_macros.tcl`'s register-file loop removed and the parent's
`AUTO_MEMORIES_MACRO_PLACE` empty, so global placement places the three
files' 1.3 M cells: the parent is 7.7 % slower than T1. Global route
congestion goes from 21.5 to 29.2 %, and the worst paths' hops grow by
half. The plan keeping each array in one place is worth more than
anything inlining saves. riscv32i's result, inline at parity in period
on less area, does not carry to a parent this size.

**Turnaround.** T1's parent floorplan took 5,862 s against KR's
1,300 s, nearly all of it single-threaded in the macro step that
dissolves the three files. T2b, with nothing to dissolve, built its
parent from synthesis to global route in four hours.

**To revisit:** the skew of T1's worst paths, the parent's floorplan
time in the dissolve, and FltRegionModule's write-port path.

## 50. The parent's clock skew: one late pocket, and the CTS knobs left alone

Entry 49 left the skew of the worst paths to look at. The clock latency
of every register clock pin in the parent after CTS (no repair), with
the blocks' CTS-stage abstracts, on a placement at density 0.3:

| | |
|---|---:|
| clock pins with a latency | 153,692 |
| median latency | 2,065 ps |
| 1st to 99th percentile | 181 ps |
| latest sink | +326 ps |

The tree is even except for one pocket: about 4,000 of intRegion's
issue-queue flops, between x 150 and 600 um and y 750 and 1,050 um, at
+140 to +210 ps. The latest of them sits at the die's west edge, and its
leaf buffer hangs 850 um from the nearest tap of the tree; the clock-net
repair bridges the gap with eight wire buffers, 289 ps. Sink clustering
grouped flops the H-tree's taps do not reach.

**A yak-shave, decided against for now.** The CTS knobs (cluster size
and diameter, buffer distance, the tree's stop criteria) could be
computed from the placement by an `orfs_arguments` script before the
parent's CTS, as `lb_32x128_auto_utilization` does for the floorplan.
Which tap a leaf cluster is matched to is not a knob, though, so
whether knobs remove the pocket would take a sweep, and a fix in the
matching belongs to CTS itself. It is also not what sets the period: on
a full build of the parent, every one of the 200 worst paths after
global route launches from MemBlock, with about 2,158 ps of each inside
its abstract, and the skew on them is negative. So the knobs stay as
they are, and we wait for upstream CTS improvements, measured with the
same skew profile when they come.

## 51. Dissolving hardened blocks after macro placement: negative, three times

**Before trying this again:** dissolving XSTile's hardened blocks into
the parent has now failed three times (entry 47's D2v, and phase B and
phase C below), each time on the period and, with every block
dissolved, on runtime too. Do not run it again as a way to a shorter
period without first fixing what is listed at the end of this entry,
and measure a one-block arm before an all-block one. The dissolve
itself works; what the parent does with the cells afterwards does not.

The method: each block is hardened through place, macro-placed in the
parent as an abstract at its real outline, and then dissolved. Its
placed cells become the parent's, translated rigidly by the macro's
placement. The block's core goes FIRM (resizable, footprint kept), and
its port cones (port to first flop) stay movable, so placement has
something to pull across the seams. Inner macros stay macros where the
block put them. The block brings logic only: its taps are left behind,
the parent taps over the placed core, the overlapping core cells pack
along their rows, and power is the parent's PDN. The dissolve was an
OpenROAD `dissolve_macro` command and an ORFS `block_dissolve.tcl`,
carried as patches on a branch that is not proposed for merge.

Checked on the ODB, the mechanics are sound: the dissolved cells sit at
one common offset, the tap pack moves a few percent of them by whole
sites (at most 0.86 um), and every cell is legal and powered.

All three arms ran in dirty lanes from floorplan on, on #1187's base
with row 15's parent settings, against a control on the same die with
every block a macro. The lane numbers compare with each other only, not
with the KPI rows.

| Stage | Control | Phase B: FltRegionModule | Phase C: all five blocks |
|---|---|---|---|
| cells dissolved | | 417,311 | 6.9 M |
| place | ~5 h 05 | 5 h 25 (1.07x) | 9 h 00 (1.77x), 604,570 buffers from global placement's repair |
| CTS | 2 h 06 | 2 h 17 (1.09x) | stopped at 5 h 37 (>2.7x), in setup repair |
| global route | 3 h 10 | 3 h 54 (1.23x) | not reached |
| reg2reg period | 3,316 ps | 4,292 ps (1.29x) | not reached; -18.9 ns worst slack at CTS |

The gate was: the run completes, no stage over 2x the control's time,
the period at most 1.2x the control's.

- **Phase B** missed the period gate, and not in the dissolved block.
  Both lanes' worst path is the parent's reorder buffer reading its
  register file: the plan puts robEntryFile at the die's west edge (x 21
  um, its FIRM core at median x 144 um) while placement puts rob's logic
  by MemBlock and CoupledL2 (median x ~1,900 um). Dissolving one block
  moved where the file's movable edge cells landed (254 right of x 700
  um against 32 in the control), and the path crosses the die twice.
- **Phase C** failed on time and on slack. At CTS's setup repair every
  one of the parent's 571,504 endpoints violated, the worst at -18.9 ns
  in Frontend's branch target registers, and the repair, at about ten
  steps a minute and a half over 5,715 endpoints, would have needed some
  13 hours more. OpenROAD held 58 GB of a 62 GB machine with 127 GB of
  swap in use. It was stopped by hand; the stage timeout would have
  ended it two hours later with nothing more.

With the blocks as macros, their internal paths were closed by their own
flows and the parent saw abstracts. Dissolved, the parent times and
repairs six million cells it cannot move, through port cones that
global placement stretches and then buffers, at the parent's own
density and on its own clock tree. Entry 40's buffer chains, at scale.

What would have to change first:

- The plan has to place register files by connectivity to their logic,
  not at the die's edge (robEntryFile above). The planner does that now
  (`owner_um`, #1260); entry 53 has the evidence, which is placement
  only, and the full run that decides it. The period this bullet first
  gave for robEntryFile moved by hand (3,058 ps against 3,316, -7.8 %)
  and the hold numbers of the three lanes are withdrawn: the control
  lane never reproduced the built parent's period (entry 53).
- The parent's placement must not stretch a FIRM core's port cones
  across the die: either a region per dissolved block or the cones kept
  near their core.
- The block's own clock tree and timing closure must survive the
  dissolve, or the parent has to redo them for every block at once, which
  is what phase C could not do in a day.
- Found on the way: the parent's own register-file cores are dont_touch,
  and `global_connect` skips dont_touch instances, so 406,272 of them
  had no supply nets in the netlist (the M1 rails touch them
  physically). That is independent of the dissolve, and fixed: ORFS
  patch 0124 (#1254) lifts dont_touch from an instance with a supply pin
  on no net for the platform's global connections, and restores it.

## 52. tools/structured_gen retired; generate_ram builds the register files

2026-10-15. `tools/structured_gen`, bazel-orfs's own C++ generator of
placed register files, is deleted. The flows have
built their register files with OpenROAD's `generate_ram` since
AUTO_MEMORIES_REGFILES (patches 0011 to 0023, 0089); structured_gen's
only remaining users were its own C++ tests, which linked OpenROAD's
library through patch 0002 (also retired) and rebuilt on every OpenROAD
patch change, and the LEC harness, now `test/regfile_lec` on
`generate_ram` alone.

If generated CAMs or other regular structures (a TLB's match array, a
scoreboard, a wide one-hot select) become worth building as placed
macros, structured_gen is in git history to resurrect. The generate_ram
work is probably the better starting point: it is where the register
files' features, tests and upstream review now are (OpenROAD #11723).

## 53. Register files at their owner's logic: open, needs a full run

2026-10-15. The planner places each register file the plan lists in a
row along the top of the logic region. On XSTile that puts robEntryFile
at the die's west edge, while placement puts rob's own cells, 650,000 of
them, about 1,800 um east. The file's core is FIRM, so global placement
cannot bring it to its logic; it stretches the file's periphery (the
decode and select cells the generator leaves to the parent) across the
gap instead.

**The change.** A plan's netlist entry takes `owner_um`, where the
file's owner (the module that instantiates it) put its own cells in an
earlier placement of the parent, and the planner centres the file there,
inside the logic region and clear of the other files.
`tools/macro_select/probe_netlist_owners.tcl` measures it on a placed
parent. On main's XSTile plan, file centre to owner median:

| File | in the row | at its owner |
|---|---|---|
| robEntryFile | 1,972 um | 0 |
| intRegFile | 501 um | 0 |
| renameBuffer | 80 um | 37 um (the region's top edge holds it) |

XSTile's `owner_um` are mapped from the old base's placement below by
their fraction of the logic region, not measured on main; the blocks sit
in the same arrangement on a smaller die.

**The evidence is placement only.** On the old base (entry 51's base),
the control's 3_3_place_gp against lane R, which is the control with
robEntryFile moved by hand to rob's logic:

| | Control | R |
|---|---|---|
| rob's own cells, median | (1,977, 1,279) um | (1,555, 1,383) um |
| robEntryFile periphery more than 500 um from its core | 11,571 cells | 117 |
| renameBuffer periphery more than 500 um from its core | 1,983 | 72 |

Moving the file 1,780 um to its logic moved the logic about 240 um: the
owner's median is a stable target, not one placement chases.

**The lane periods are withdrawn**: entry 51's 3,316 ps control, R's
3,058 ps (-7.8 %) and the hold numbers. The control lane was never
checked against a build, and it read 3,316 ps where the built parent
read 3,860; the blocks were also abstracted at CTS then (entry 25's
28 % on Frontend). No timing claim is made for the change.

**The miniature does not show it.** test/planned_parent with FileC moved
under an owner fed from one block: with a few hundred owner cells the
owner settles on the file wherever the file is. With a 16-stage chain
tied to the block at both ends, the owner sits about 68 um from the row
and centring the file on it shortens FileC's nets 5.2 % while FileA's
and FileB's grow 4.6 and 6.0 % (all three +3.5 %). A 168 um die cannot
show a 1,972 um effect; the miniature was not changed.

**What decides it**, in a full build of main with the change: the KPI
at grt against main's, and the periphery scatter at 3_3_place_gp, which
only this change moves. Scatter down and the KPI not better: the idea is
dead. Then `owner_um` is measured on main's own placement with the probe
and the plan regenerated; a second iteration should move the files only
a little (the 240 um above).

**The full run, step by step.** On main from #1260 on, nothing else
needed. `X` below is `//test/coremark_joule/designs/asap7/xiangshan`; every
build in its own `systemd-run --user --scope` with `--jobs=12`, one
XSTile build at a time (the parent peaks near 60 GB).

1. The blocks are identical to main's before #1260: `X:<block>_kpi` for
   Frontend, MemBlock, FltRegionModule, VecRegionModule and CoupledL2.
   Ask the cache first (`/cache-miss`); build what misses.
2. `X:XSTile_place`, about 6 h after the blocks.
3. The gate, on the placed parent:

   ```sh
   bazelisk run //test/coremark_joule/designs/asap7/xiangshan:XSTile_place_odb_debug -- ODB_DEBUG_DIR=tmp/odb-debug GUI_TIMING=0 &
   python3 tools/odb_debug/odbdebug.py tmp/odb-debug --tcl "set ::env(NETLISTS) {core/backend/inner_ctrlBlock/rob/robEntryFile core/backend/inner_intRegion/intDataPath/intRegFile core/backend/inner_ctrlBlock/rob/rab/renameBuffer}; set ::env(PROBE_OUT) $PWD/tmp/owners.txt; source $PWD/tools/macro_select/probe_netlist_owners.tcl"
   ```

   The reference, the same probe on the old base's control (files in the
   row), at 3_3_place_gp; the odb_debug target opens the detailed
   placement, a few um of legalization later:

   | File | owner median, um | core box, um | periphery | p50 | p90 | beyond 500 um |
   |---|---|---|---|---|---|---|
   | robEntryFile | 1,976.9, 1,278.6 | 21-270, 1,702-1,894 | 73,432 | 204 | 581 | 11,571 |
   | intRegFile | 363.7, 1,436.4 | 359-611, 1,652-1,894 | 32,091 | 25 | 204 | 241 |
   | renameBuffer | 1,102.0, 1,823.0 | 767-1,008, 1,703-1,894 | 73,432 | 45 | 184 | 1,983 |

   Pass: robEntryFile's beyond-500 count at most a tenth of the
   reference (1,157), and each owner median within 250 um of the file's
   centre. Fail: stop the run and record it here; the plan's owner_um
   did not hold on main, and the probe's medians are the next owner_um
   to try (regenerate the plan as the design's BUILD says).
4. `X:XSTile_kpi` through grt. The KPI is kpi.py's: the largest of the
   parent's period and each block's.
5. The baseline is main just before #1260 (2c23c4a4), the same blocks:
   the KPI row from that commit if one is recorded, else `X:XSTile_kpi`
   built there (another ~11 h on the cached blocks).
6. The verdict, against the baseline, with the gate passed:
   - at least 3 % faster: the idea holds. Re-measure owner_um with step
     3's probe on this run's placement, regenerate, and record the move;
     under 250 um per file, stop iterating.
   - anything less: the files reached their logic and the period did not
     follow, so the idea is dead. Revert the three owner_um lines and
     the regenerated plan; the planner option and the probe stay.

   Record the run in README.md's KPI table and here.

## 54. Cluster pull in global placement: mixed on ORFS designs, a third of XSTile's excess

2026-10-20, issue #1263. The idea, from Andrew Kahng's group's
Hier-RTLMP and DG-RePlAce: hold logic that belongs together together in
global placement, with a force that fades to zero by Nesterov iteration
150 (a pull that never fades fights density spreading and diverges, as
the first try did). Three OpenROAD patches on the branch
`study/gpl-cluster-pull`, not on main; the first is recorded as the
draft OpenROAD #11768, not for review:

| Patch | Pull |
|---|---|
| 0127 `-cluster_pull_weight` | each of rtl_macro_placer's clusters (`RTLMP_KEEP_CLUSTERING`) to its centroid |
| 0129 `-cluster_pull_depth` | groups from the logical hierarchy instead: module instances at depth d |
| 0130 `-dataflow_pull_weight` | each group toward the macros it reaches within three register stages |

**Stopped before the XSTile answer.** XSTile's control on main (d70bb5b3)
reproduced row 17 exactly: 2,504 ps, 5,259 of 156,690 reg2reg endpoints
over 2,000 ps, 733 ns of excess over it. The two pull arms (centroid and
dataflow, weight 4, the 391 module groups at depth 5) were stopped
unread. What the mid-size ORFS designs say, ranked by the failing mass
(a WNS outlier is a problem of its own, with its own fix), at global
route against a control that keeps the clusters and does not pull them,
one seed per arm:

| Design (TNS of the control) | centroid w1 / w4 / w16 | dataflow w1 / w4 |
|---|---|---|
| swerv_wrapper (-2,162) | +23 % / +2 % / +13 % | -6 % / -9 % |
| bp_fe_top (-6.6) | -10 % / +389 % / -16 % | -15 % / -14 % |
| bp_be_top, riscv32i-mock-sram, aes-block, uart-blocks | TNS about 0 | |

By the minimum period no variant wins consistently (-4.1 % to +2.1 %).
The dataflow pull is the only one that took failing mass off both
designs that have any, and it diverged (GPL-0307) on aes-block, where
21 small macros pull their groups into blocked area.

**What the study found on the way:**

- **rtl_macro_placer's clusters are too coarse to pull.** With automatic
  sizes and fewer than 15 macro masters, `setBaseThresholds` clusters at
  one level whatever `-max_num_level` says: 3 to 11 clusters on designs
  of 30,000 to 100,000 cells. Forced finer with explicit
  `RTLMP_MIN/MAX_INST`, its own macro placement fails (MPL-0003,
  MPL-0008, or PDN-0179 after it).
- **XSTile keeps its hierarchy, the mid-size designs do not.** After
  synthesis they have 1 to 9 module groups (swerv_wrapper's database is
  flat); XSTile has 391 at depth 5, the largest 180,000 cells. XSTile's
  macros are placed by its plan, not by rtl_macro_placer, so on XSTile
  only the hierarchy groups exist.
- **The pull costs nothing in the Nesterov loop** (0.00 % of the
  samples). Global placement on swerv_wrapper is mostly timing analysis:
  4.65 of 48 cores, the main thread 86 % busy, 69 % of it STA inside the
  timing-driven iterations. Speeding that up is not pursued here: what
  looks easy in it has been tried.
- **A bring-your-own binary is built `-c opt`.** The pull arms' global
  placement took 16 h against the control's 4.6 h on a fastbuild study
  binary; that was the build, not the pull (#1335).

**Before trying this again:** the arms are ready on the branch
(`test/cluster_pull` for the ORFS designs; XSTile's were dirty lanes from
the control's floorplan with `GLOBAL_PLACEMENT_ARGS`). Run the dataflow
arm first, on an optimized study binary rebased onto the then main,
against a built control, and read it by the failing mass. A first XSTile
attempt on a tree before ORFS patch 0135 measured nothing: its worst
paths were the MemBlock abstract arc that 0135 fixes, a timing-model
error that also steered the timing-driven placement and repair of both
arms.

**XSTile's answer, from a parallel arm.** The same idea with named
hierarchy groups instead of rtl_macro_placer's clusters: OpenROAD's
`global_placement -clusters_file` (a patch, not upstreamed), each group
pulled toward its own centroid with weight 1 and no fade. The pull ran in
dirty lanes from the control's floorplan through grt, one seed per arm,
and the KPI was read at grt with block abstracts, not the stitched view:

| Arm | Worst | Endpoints >= 2,000 ps | Excess |
|---|---:|---:|---:|
| control (row 17) | 2,504 | 5,259 | 733 ns |
| dispatch, decode, rename, memCtrl, the 13 integer issue queues | 2,524 | 4,336 | 548 ns |
| the same and fusionDecoder | 2,484 | 4,499 | 466 ns |
| the same and the ROB (658,000 cells) | diverged (GPL-0307) | | |

With six groups, the excess over 2,000 ps falls by more than a third, and
the worst path barely moves. A group as large as the ROB diverges under a
pull that never fades, as the first try here did. The residual over
2,000 ps then sits in memCtrl (about 1,150 endpoints), dispatch (1,030),
the store-data issue queues' round trip to MemBlock (538, worst 2,513 ps)
and fusionDecoder.

The patch, the six groups and the lane are on the branch
`study/gpl-cohesion` (`ideas/gpl-cohesion/`). To read it on a built tree
rather than a lane: one full build with the patch and the groups, then the
stitched headroom view (entry 55).

## 55. Where the period is left: the headroom plan, retiming included

Progress is judged by the mass over 2,000 ps: the reg2reg endpoints at or
over it and their total excess, at global route, not the worst path
alone. The worst path is one problem; the mass is what a lever moves, and
what it leaves is a list of specific problems, each with its own lever.
The constraints ask 473 ps, so nearly every endpoint violates and TNS
against the SDC says nothing.

Where the arms stand, the parent at global route (abstracts):

| Arm | Worst | Endpoints >= 2,000 ps | Excess |
|---|---:|---:|---:|
| main, no change | 2,504 | 5,259 | 733 ns |
| global placement with cluster cohesion (6 clusters) | 2,484 | 4,499 | 466 ns |
| the same + Flt's `canAccept` cone cut into the parent | 2,419 | 5,741 | 763 ns |

Cohesion pulls each named module's cells towards their own centroid
during Nesterov placement (an OpenROAD gpl patch, not upstreamed). The
cut moved the worst path and made the mass worse: the entry valids it
leaves inside Flt keep the crossing. It is dropped.

The arms guessed at where the period is. `XSTile_headroom`
(`orfs_headroom`, the `repair-headroom` skill) measures it on the
stitched tile, every block's real netlist in place of its abstract, with
`target = 2000`: the mass at the period as built, with wires at zero, at
the one-flop-loop and retiming floors, with useful skew, and with the
cones at the fastest VT (all three are loaded; what is left is what
repair did not use). The retiming floor is skew with hold ignored, which
no retiming passes; `top_moved` names the instances whose flops it moves.

The next experiment follows from where the mass goes away:

| Mass removed mostly by | Next |
|---|---|
| zero wire | placement: cohesion as a flow setting, then clusters for memCtrl, dispatch, the ROB in parts (all of it at once diverged), the store data queues' round trip to MemBlock |
| VT | repair stopped early: grt repair arms with the repair log (why it stopped), and whether a block's SDC stops its repair before the parent's paths need it to |
| retiming | `SYNTH_RETIME_MODULES` on the `top_moved` modules whose loops stay inside them, a block first; each module proven sequentially equivalent with a negative control, dropped if it cannot be; judged by the mass |
| nothing above the floors | logic: the residual paths go to the `surgery` list and to Chisel candidates; no RTL edit here |

Order: a scoped run (`ends = 1000`) to learn the time and memory of a
whole tile in one OpenSTA session, then every endpoint, then the
cohesion build with its own headroom run, one heavy job at a time.

**First answer: a one-flop loop sets a floor above 2,000 ps.** The
scoped run (`ends = 1000`, `target = 2000`) on the tile as main builds
it (row 17), stitched in one OpenSTA session at 106 GB:

| Measurement | Result |
|---|---|
| reg2reg period, stitched | 2,474 ps (2,504 with the blocks as abstracts) |
| endpoints >= 2,000 ps, excess | 13,744, 1,447 ns, of 761,301 endpoints |
| one-flop-loop floor, over the 1,642 loops in scope | **2,151 ps**, `core/backend/inner_ctrlBlock/decodeBufValid_3` |

`decodeBufValid_3` is a register whose path from its own clock pin back
to its own data pin takes 2,151 ps. No clock arrival shortens a loop
through one register, so neither useful skew nor retiming can take the
tile below 2,151 ps, whatever they do elsewhere. 2,000 ps needs that
loop itself to be faster: its wire (placement), its cells (VT, sizing),
or its logic (a surgery or Chisel candidate). Scoped to the flops of the
1,000 worst endpoints, the floor is a lower bound, and above the target
that is conclusive: a loop outside the scope can only raise it.

The stitched mass counts each block's own reg2reg paths, which the
parent's KPI does not see; 13,744 against the parent's 5,259 is not yet
split into the parent's and the blocks' share.

The skew measurement re-times every endpoint each round; on 761k
endpoints it had not finished after 18 hours. Judging each round by the
paths through the flops it moves, measuring in full only once, is the
next change to the tool.

The loop at grt, after the last repair that changes cells (the loop's
clock cancels, its wire and cells do not), each what-if undone and the
loop measured again at 2,151.2 ps:

| Reading of the `decodeBufValid_3` loop | Loop | Bounds |
|---|---:|---|
| `floor_cycles`, the route's wire | 2,151 ps | what skew and retiming never pass |
| zero wire, cells as built | 1,250 ps | skew, retiming and wire together |
| zero wire, the loop's 20 cells not yet SLVT at SLVT | 1,213 ps | resizing too |

**The loop is the flow's, not the logic's.** With its wires at zero the
loop is 1,250 ps, well under 2,000: no Chisel change is needed to reach
the target, and VT is worth 37 ps. Its 66 stages are 31 logic cells and 35
repeaters: of the 2,078 ps from the register's output back to its input,
941 ps are buffers, 778 ps logic and 360 ps wire. The loop crosses about
ten high-fanout control nets, each driven through a chain of two to four
small buffers (fanout 7, 18, 32 in series, many `BUFx2` at LVT or RVT):
fanout trees that do not know which sink is critical, built under the
SDC's `set_max_fanout 32`, a value its own comment calls unswept.

It is not one loop's problem. The 300 worst one-flop loops are all the
decode buffer's state in `inner_ctrlBlock` (`decodeBufValid_*`,
`decodeBufBits_*_vtype`, `decodeBufBits_*_instr`), and across them
repeaters take 41 % of the loop delay and wire 16 %. So the fix to try is
general, in the flow: how high-fanout control nets are buffered and
placed, read by the floor and the mass over 2,000 ps at grt. The first
arm re-places the parent without `set_max_fanout`; timing-driven
buffering of the critical sink (repair_timing's rebuffer moves at grt) is
the next.

Since then (entry 56): both arms failed. Without `set_max_fanout` the
mass grew, and the floor's verdict line says the decode buffer's loop
buffers are a trade, not a mistake: they also carry the design's worst
path, and the floor does not set the period. `test/fanout_loop` shows
the same trade in miniature; stock repair takes the buffer off a loop
that is the worst path through it.

A flow could report the floor after grt and at the end, beside the worst
slack. A period at the floor says only that loop's wire, cells or logic
help; a floor above the target says no flow setting reaches it, and
names the register, before anyone spends a placement arm on it. The
check would belong in OpenROAD or OpenSTA, scoped to the registers of
the worst endpoints so that it is cheap enough to run always; that is to
be measured on ORFS-sized designs first.

## 56. The keep list, re-decided on timing: a first A/B, and a fanout cap kept

**No `set_max_fanout`** (the parent re-placed without the SDC's cap of
32): worse, 2,522 ps, 6,205 endpoints over 2,000 ps, 901 ns excess
against main's 2,504 / 5,259 / 733 ns. The cap stays. The one-flop-loop
floor moved to 2,399.8 ps at `decodeBufValid_2`, and its new second line (#1368)
says it does not bind: the loop's buffers carry a 2,519.0 ps path, the
design's worst, so the buffering is a trade for that path, not a repair
mistake. That path launches 876 ps inside `Frontend`, runs through
`DecodeStage` and `UopBufferCtrlDecoder` to `SSIT`; of its 2,284 ps in
the parent, 952 ps are buffers (444 long-wire, 356 fanout, 152 slew).

**The keep census** (`tools/macro_select/keep_census.tcl`) on that run:
of 6,204 endpoints over 2,000 ps, 3,569 cut `Dispatch` mid-cone (545
ns), 1,991 `DecodeStage` (501 ns), 1,921 `Rename` (421 ns); 3,545 start
or end at the floating-point region's pins (542 ns). Shares overlap.

**The A/B: `Dispatch`, `DecodeStage` and `Rename` not kept.** Worse at
global route, 2,510 ps, 6,949 endpoints, 1,246 ns (main: 2,504 / 5,259 /
733 ns). The mass at the floating-point region's pins grew to 5,166
paths, 1,132 ns: flattening the three into `CtrlBlock` made the corridor
worse, not better. Not explained yet. A candidate: synthesis splits a
module into partitions for its parallel runs (`SYNTH_NUM_PARTITIONS`), by
size, so a flattened `Dispatch` may be cut where no RTL author would,
where a keep cuts it at its interface.

**At synthesis the same A/B pointed both ways.** Timed at zero wire,
unbuffered with the blocks' pre-layout abstracts (where `MemBlock`'s
feedthrough arc is 7,071 ps), dropping the keeps looked better, 27,929
endpoints over 2,000 ps and 40,514 ns against 28,031 and 41,766 ns;
buffered with the post-layout abstracts it looked worse, 6,774 / 3,748 ns
against 5,334 / 3,366 ns. Only global route said which: dogfooding
rule 14, no ranking before grt.

## 57. The size rule keeps memory wrappers by accident

`SYNTH_MINIMUM_KEEP_SIZE` is meant to measure the logic yosys works on,
but `convert_liberty_areas` gives a macro the gate equivalent of its area,
and yosys does no work on a macro: a thin wrapper around SRAMs looks like a
large module and is kept (ORFS #4714). `test/cut_keep_size/keep_probe.py`
(deleted since, in git history)
runs yosys to the keep decision, today and with macros at cost 0: of the
eleven ORFS designs that synthesise hierarchically with a keep threshold
and macros, nine keep fewer modules, and every module dropped is a memory
wrapper or a module holding one (`keeps.json`).

The accident is common; what it costs depends on where the wrapper sits.
Through global route at a clock repair cannot meet
(`//test/cut_keep_size:table`, read with `tools/endpoint_band`):

| design | clock | today | macros at cost 0 | | endpoints within 10 %: faster / slower |
|---|---|---:|---:|---:|---:|
| asap7/riscv32i | 780 ps | 835.6 ps | 797.4 ps | −4.6 % | 995 / 0 |
| nangate45/bp_be_top | 1.90 ns | 1.993 ns | 1.975 ns | −0.9 % | 225 / 7 |
| nangate45/bp_fe_top | 1.38 ns | 1.680 ns | 1.671 ns | −0.5 % | 21 / 33 |

riscv32i is the pathological case: its only keep, `dmem`, is four SRAMs
(1,376 µm²) and 56 µm² of address decode, and that accidental boundary sits
on the worst path, between the ALU's address adder and the SRAMs' enable
decode, which synthesis then optimises apart. Elsewhere the wrappers are
mostly off the worst path: bp_be_top gains a little, bp_fe_top is neutral.
No hold buffers in any arm.

The clock matters as much as the arms. At 2.21 ns, which bp_be_top's
reg2reg meets in both arms (WNS a reg2out path), the same comparison read
+1.9 % with 457 endpoints slower; at riscv32i's own 950 ps every keep list
closed at the clock. An A/B at a clock repair can meet ranks the wrong way
or not at all. Not measured: ariane133/136, mempool_group, black_parrot,
bp_multi_top and bp_quad (too big for a workstation), and the gf12
designs (private PDK).

## 58. Where XSTile stands: the campaign parked

The parent at global route, judged by the mass over 2,000 ps (entry 55):
main's 2,504 ps, 5,259 endpoints over 2,000 ps, 733 ns of excess. Timed
flat with every block's real cells (`orfs_headroom`, stitched in
OpenSTA) the period is 2,473.5 ps. Every arm since main lost on the mass:

| Arm | Worst | Endpoints >= 2,000 ps | Excess | Entry |
|---|---:|---:|---:|---|
| main | 2,504 | 5,259 | 733 ns | |
| global placement with cluster cohesion | 2,484 | 4,499 | 466 ns | 54, stopped |
| the same + Flt's `canAccept` cone cut into the parent | 2,419 | 5,741 | 763 ns | 55 |
| no `set_max_fanout` | 2,522 | 6,205 | 901 ns | 56 |
| `Dispatch`, `DecodeStage`, `Rename` not kept | 2,510 | 6,949 | 1,246 ns | 56 |

Cohesion is the one with less mass; it was stopped on the ORFS designs
where it was mixed (entry 54).

What is known:

- **The one-flop-loop floor is not the limit.** 2,151 ps at
  `decodeBufValid_3`, exact, below the period. Its 31 buffers carry a
  2,447.6 ps path, 26 ps under the worst: the decode buffer's loops sit
  on the critical corridor, and repair is right to buffer them for it.
  `test/fanout_loop` reproduces the trade; stock repair takes the buffer
  off a loop that is the worst path through it.
- **The worst path's cost is in the parent.** It launches inside
  `Frontend`, 876 ps to its pin, of which about 694 ps are the block's
  clock insertion and about 190 ps a registered output, an inverter and
  three wire buffers: no logic, and the clock latency largely cancels at
  the capture. Then 2,284 ps in the parent, decode through
  `uopBufferCtrlDecoder` to `SSIT`: 1,332 ps of logic and 952 ps of
  buffers (444 long-wire, 356 fanout, 152 slew), 2,526 um of wire for
  1,151 um from end to end.
- **The mass sits in one corridor**, the floating-point region's pins
  and `CtrlBlock`'s decode, dispatch and rename: 3,545 of 6,204 paths
  over 2,000 ps start or end at the floating-point region's pins, and
  nearly the same paths cross `Dispatch`. Keeping `Dispatch`,
  `DecodeStage` and `Rename` helps; flattening them made the corridor
  worse. Why is not known.

Open, and parked: each is a global-route arm of about six hours, run only
with a named reason why it is new (`.claude/skills/dogfooding`, rule 14).

- why keeping those modules helps;
- buffering and placement aimed at the decode to `SSIT` chain's buffers;
- the pins between the floating-point region and `CtrlBlock`;
- the skew headroom: `orfs_headroom`'s skew cannot finish on the
  stitched tile, since each move re-times all 761,301 endpoints; it
  needs one re-time per round first.

## 59. The parent macro: placed compact, repaired on reg2reg

Status: measured in a dirty lane (`XSTile_parent`, stages from the
cached build, settings edited by hand); the hermetic build of the same
settings is to come.

The carved tile's parent macro (`XSTile_parent`, #1425) flushed through
global route at 4,537 ps with its repair skipped. Phase 1 of the
partition campaign asked where that comes from before choosing a cut:

- **The space table** (`select_table`, areas from the parent's own
  synthesis): `Dispatch` 13.3 pins per micron, `Rename` 6.3,
  `DecodeStage` 5.9, each integer issue queue 1,000 to 1,250 bits on
  about 5,000 um2, `DataPath` 10,461 bits on 11,800 um2. Nothing timing
  critical in the parent is a macro under 2 pins per micron; only the
  memory block's leftovers come near (`TLBNonBlock_2` 1.95,
  `TLBNonBlock_1` 2.36), and they are off the failing paths.
- **Who talks to whom** (`kpi_run.tcl`'s census, `KPI_CENSUS_DEPTH`):
  of 31,907 reg2reg endpoints over 2,000 ps, about 8,900 are CtrlBlock to
  CtrlBlock (rename, decode, fusion), about 12,000 the integer region and
  its issue queues, about 3,000 CtrlBlock to the integer region, 1,280
  the memory block's leftovers into the integer region. None crosses
  into a hardened block: the mass is the out-of-order core itself.
- **Where it sits**: the plan holds every block above or below the
  logic region, so the region is a 4,326 x 388 um strip between two rows
  of blocks. At `PLACE_DENSITY` 0.3 the core's ~400k um2 of placed
  cells needs 1.3 mm2, 2.5 mm along the strip: CtrlBlock spread over
  x 1,590 to 4,420 um, dispatch to rename to decode a millimetre apart,
  5.7 mm of wire on the worst path for registers 1,005 um apart.
- **What the flow skipped** (dogfooding, rule 10): the parent macro
  skips repair at CTS and global route and places without timing or
  routability drive.

Measured at global route, the same blocks and floorplan:

| arm | reg2reg period | note |
|---|---:|---|
| as built (density 0.3, no repair) | 4,537 | |
| grt repair on, every path group, `TNS_END_PERCENT` 1 | 4,535 | every iteration chased one block pin at -5.4 ns (in2out) |
| density 0.6, after grt's `repair_design` | 3,768 | iteration 0 of the repair below |
| density 0.6, grt repair on reg2reg only | 2,826 | capped at 1,600 iterations (94 min); uncapped it held -835.6 ps from 1,610 to 1,990 |

The parent's ports are its blocks' pins, and their `set_max_delay`
budgets run through a block the parent cannot repair; repairing every
group spends the 1 % of endpoints on them. `REPAIR_TIMING_PATH_GROUP`
(ORFS patch 0179) passes `repair_timing -path_group`;
`REPAIR_TIMING_MAX_ITERATIONS` (0180) the cap.

Memory: every parent step that times it with the route's parasitics
peaks at 56 to 59 GB (global route, its repair, the KPI's STA alone),
about 18 kB per placed instance, 3.3 M of them. Under 60 GB with room
needs about 2.7 M; the parent's movable modules that are near 2 pins
per micron hold 460k. Open.

Endpoints over 2,000 ps: 31,907 as built, 18,153 at 2,826 ps. The worst
path is now the integer register file's read port into the ALU pipeline
register, 1,997 um apart: the plan put `IntRegFile` where its owner sat
in an earlier placement (x 319 um), and at density 0.6 the integer
region's cells sit at x 1,600 to 2,200 um. The register file is the next
move, then timing-driven global placement.

Global route at density 0.6: total overflow 23.8 M against 17.2 M, the
worst edge 225 against 569, wirelength 105 against 97 m. The strip is
the routing problem as well as the timing one.

## 60. The parent macro: the register file moved, two units held in regions

The parent at density 0.6 (entry 59), on a 122 GB machine. Each arm is
#1425's flow through CTS, built hermetically, then global route in a
dirty lane, read by the KPI census (`kpi_run.tcl`); every number is
from a lane, not a clean build. "Before repair" means the flow's grt
without `repair_timing`. Excess is the sum over endpoints of their
period over 2,000 ps.

| arm | change | reg2reg | endpoints > 2,000 ps | excess | grt overflow |
|---|---|---|---|---|---|
| J5 | `IntRegFile` at its readers, (1,927.7, 1,045.7) um | 3,253 ps | 16,955 | 7,312 ns | 44.9 M |
| J6 | J5, global placement timing- and routability-driven | 5,302 ps | 41,702 | | 31.9 M |
| J7 | J5, `inner_ctrlBlock` fenced through legalization | stopped: detailed placement over 75 min | | | |
| J7b | J5, `inner_ctrlBlock` in a region for global placement only | 2,985 ps | 19,221 | 4,300 ns | 42.0 M |
| J8 | J7b, the load TLB in a region beside it | 3,126 ps | 11,567 | 3,191 ns | 28.7 M |
| J9b | J8, `inner_intRegion` in a region too | 3,062 ps | 12,221 | 4,597 ns | 37.4 M |
| J8r | J8, grt repair on reg2reg capped at 1,600 iterations | **2,598 ps** | **9,402** | 1,830 ns | |

All but J8r are before repair. J8r against entry 59's J3 (the same
repair on the plan's old register file and no regions): 2,826 to
2,598 ps, and 18,153 to 9,402 endpoints over 2,000 ps.

- With `IntRegFile` at its readers the mass moved inside
  `inner_ctrlBlock`: dispatch, rename and decode were smeared 850 um
  along the strip, the worst path 3.9 mm of wire between registers
  0.47 mm apart. A 400 x 380 um region for it took the excess from 7.3
  to 4.3 us and moved the mass to the load TLB it now sat away from;
  a region for the TLB beside it took that away (8,209 endpoints).
- A region is a hard fence to both placers. Global placement converges
  in it; the diamond legalizer inside it was still searching after 75
  min. The regions are dissolved before the first legalization
  (`legalize_out_of_blocks.tcl`), which then took 6 min, and the cells
  stay near where global placement put them.
- A region for `inner_intRegion` as well (J9b) fixed its own paths and
  pushed the excess onto its neighbours: worse overall. At 0.56 of its
  sites (J9) global placement diverged (GPL-0307).
- Timing- and routability-driven global placement cut the wire and the
  overflow and lost 2 ns: the worst path launches 870 ps later, and the
  mass moves to `inner_ctrlBlock` into the load TLB.
- Memory: grt without repair peaked at 100-110 GB; with repair 114 GB
  plus 36 GB of swap, 84 min, the repair 45 of them. J5's repair ran out
  at 105 GB plus 20 GB of swap in the incremental reroute after
  `repair_design`.

The plan carries the regions (`plan.json`'s `parent.regions`), which the
planner writes into `place_macros.tcl` and keeps out of `plan.bzl`.

## 61. The campaign below 2,000 ps, from KPI run 22

The baseline is the carve on origin/main (KPI run 22, #1499): the parent
macro at 2,488 ps, 9,766 endpoints over 2,000 ps, 1,689 ns of excess;
every block at or under 1,960 ps. Each arm is the parent macro built
hermetically from floorplan through its capped reg2reg repair at global
route and the KPI census, about 3 h, its synthesis reused (an arm changes
place_macros.tcl only; plan.json would re-key the surgery).

| arm | change | reg2reg | endpoints > 2,000 ps | excess | verdict |
|---|---|---|---|---|---|
| baseline | KPI run 22 | 2,488 ps | 9,766 | 1,689 ns | |
| C1 | the three load units in regions beside the uncache buffer | 2,545 ps | 6,850 | 1,175 ns | mass -30 %, period +57 ps: not a winner alone |
| C2 | C1, ALU5's issue queue, pipe and execution unit in regions together east, by toMemExu | 2,689 ps | 8,499 | 1,528 ns | worse: ALU5's loads now cross the strip (toMemExu_3 to memBlock's atomics unit 1,466 um; LoadUnit_0 to pipeToALU5) |
| C3 | C1, ALU5's three pieces in regions together west by ALU0-4 | | | | global placement diverged (GPL-0307) at 55-110 um boxes and again at C2's sizes: regions of a few hundred to a few thousand cells are unstable here |
| C4 | C1, the parent at density 0.7 | 2,528 ps | 6,338 | 1,177 ns | the fewest endpoints; worst path now ALU5's issue-queue wakeup to dispatch's issue-queue count, 284 um apart but 60 cells deep (1,938 ps of cells), 29 of them buffers: placement (below) |
| C5 | C1, the parent at density 0.8 | 2,470 ps | 6,832 | 1,148 ns | **the first winner**: period -18 ps, endpoints -30 %, excess -32 % against the baseline; worst path now pipeToBJU2 to the oldest-redirect register in intRegion, registers 680 um apart, 4.2 mm of wire, 28 of 57 cells buffers, leaving intExuBlock for the top three times |

- The surgery check on C4's worst path (the skill's test: would any
  placement fix it?): yes, placement. ALU5's issue-queue wakeup leaves
  intRegion, enters ALU1/BJU1's issue-queue entries (the destination
  register compared in every entry), counts the ready entries and ends
  in dispatch's issue-queue count register: XiangShan's wakeup, ready
  count and dispatch back-pressure. Its 60 cells are 29 buffers and about
  31 of logic; it detours from ALU5's queue (x 3,050 um) west through
  ALU1's (2,070-2,155) and back to dispatch (2,650), 2.7 mm of wire for
  registers 284 um apart. ALU5's issue queue placed among the other
  integer queues would remove most of the buffering; a region for it
  alone (3,552 cells) is under the size global placement converges at
  here (C3).

- C5 is what #1499's tree became in the pull request that followed it:
  the load-unit regions recorded in plan.json (and its place_macros.tcl)
  and the parent at density 0.8. Recording the regions in plan.json
  re-keys the surgery once; the netlist does not change, the builds
  are deterministic, so the numbers stand.
- Density, 0.6 -> 0.7 -> 0.8 with the same regions, took the period
  2,545 -> 2,528 -> 2,470 ps down every step; the endpoints over
  2,000 ps went 6,850 -> 6,338 -> 6,832 and the excess stayed near
  1,150-1,180 ns. The worst paths are wire inside
  intRegion between pieces of one execution unit placed apart.

- C1 reproduces J10 (entry 60's tree with the same regions) to the
  picosecond and the endpoint: the builds are deterministic.
- C1's worst path is inside intRegion, pipeToALU5 to io_toMemExu_2_0:
  registers 761 um apart, 1,585 of 2,545 ps cells, 33-40 of them
  buffers. ALU5 is spread 1.7 mm: its execution unit at x 1,344 um, its
  pipe registers 1,411-2,485, its issue queue 3,048, toMemExu 3,091;
  ALU0-4 sit at 1,930-2,390.

## 62. The Top in two passes: the crossing paths' cells placed again, pairs over 2,000 ps 35,097 to 27,895, worst 4,356 to 3,627 ps

Status: measured on XSTile from a dirty lane, not a clean build, one
size, against KPI run 27's Top as the first pass; the flow is
`parent_macro_flow`'s two passes (`tools/carve`), which runs on the toy
under Bazel, where its verdict says moved by its pairs rule; the
hermetic build of the two passes on XSTile is to come.

Run 27's Top leaves every cell where its block's or the parent's own
flow put it, and its crossings report has 35,097 start and end pairs
over 2,000 ps, the worst 4,356 ps. Each side of a crossing was placed
against a `set_max_delay` budget at a pin, never against the cells on
the other side. The idea: a second pass of the Top that places those
cells again. From the Top's floorplan, the cells of every crossing path
into the end pins of the first pass's crossing paths over 2,000 ps,
failing or not (an upper bound on those paths' cells), the registers at
both ends included, are unfirmed: placed and not dont_touch, the nets
on them, but the clock's, without routes, every other cell fixed.
Global placement places them among the fixed rest with the timing and
routability drivers on, timed on the paths between the registers before
and after them, and `repair_design` repairs them; then the tree, the
legaliser, global route and the crossings report, as the first pass
runs them.

What is new against what was tried before: the registers move, not
only the logic between them; the cells are those of the crossing paths
into the ends over the budget, not every crossing cone; both drivers
are on; the timing scope is set before placement. With only
FltRegionModule's cone logic movable (949 thousand cells), the
registers fixed, and wirelength-only global placement, the worst Rob to
FltRegionModule crossing went from run 26's 2,706 ps to 3,710 ps
(commit 336eb4ab); entry 51 dissolved the blocks inside the parent's
own flow.

Where the numbers come from. From a dirty lane, not a clean build, on
run 27's tree: main at 9c39ea7b (OpenROAD ab2683a9, ORFS aef47dd6,
yosys 0.68.bcr.2) with run 27's changes, before the bump 1214274d to
OpenROAD 3cf922cc, ORFS 05bbba72 and yosys 0.68.bcr.3. The first pass's
numbers and the parts' periods are run 27's hermetic build's (the
kpi.json row of 2026-11-11). The blocks and the parent under the second
pass are that run's builds from before its dissolve fix re-keyed every
part; the run rebuilt them after it, with the same periods to the
picosecond. Run by hand: the Top's floorplan, its dissolve and power
grid with a bring-your-own optimized OpenROAD build of that pin
carrying the dissolve fix (carried patch 0171) and the supply
connections run 27 then committed; the place step, by the lane's
script, whose selection and unfirm this change rewrites as
`tools/carve/unfirm.tcl`; the second pass's Top (clock tree, legalise
and check, global route), with run 27's `top_level.tcl`; the crossing
plan, sets, timing and report, with run 27's scripts. The second pass's
own steps ran with run 27's branch's own OpenROAD build. The lane ran
the stop for stranded cells (FLW 22) after global placement; the landed
step runs it after `repair_design`. The code as landed ran at the
current pins (OpenROAD 3cf922cc, ORFS 05bbba72) on the toy only. Its
selection and unfirm (`unfirm.tcl`, by `unfirm_check.tcl`) ran once on
XSTile's floorplan in the lane, with the lane's OpenROAD and ORFS,
whose `load_design` still takes the constraints as an argument, passed
by a shim: the same counts as the lane's script, 550,721 cells unfirmed
(57,678 registers, 493,043 logic), 670,041 nets without their route and
a timing scope of 172,058 starts and 342,824 ends, and each of its
eleven negative controls stopped as it must (23 minutes, 39.9 GB). The
landed global placement, `repair_design` and the steps after them have
not run on XSTile. The next clean build confirms or replaces the row.

The second pass on XSTile, from run 27's crossing data, each step a
process of its own (memory is the process's peak resident size as
`resources.json` counts it, kbytes / 1024 / 1024, written GB; run 27's
row counted in kbytes / 1e6):

| step | wall | peak | what it did |
|---|---:|---:|---|
| place: load, select, unfirm, timing scope | 510 s | 35.4 GB | 550,721 cells unfirmed, 670,041 nets without their route |
| place: global placement | 6,169 s | 74.1 GB | 3,191 Nesterov iterations, 7 routability and 2 timing-driven passes |
| place: `repair_design` | 414 s | | 12,007 buffers in 8,146 nets, 89 cells resized |
| place, in all | 1 h 59 min 25 s | 74.1 GB | its 60-minute timer was removed by hand at 56 min; it ended by itself |
| tree | 9 min 13 s | 41.6 GB | |
| cts: legalise and check | 4 min 7 s | 46.5 GB | from the tree's checkpoint, no timing repair (below) |
| global route | 9 min 42 s | 51.2 GB | |
| route check | 1 min 41 s | 19.6 GB | 0 of 7,839,683 signal and 149,593 clock nets of two or more pins unrouted |
| crossing plan | 7 min 48 s | 34.8 GB | the first pass's nine sets |
| crossing sets | 1 h 10 min 46 s | 43.4 GB | |
| crossing timing | 2 h 7 min 17 s | 48.3 GB | |

The place step records cells, moves, the placement's passes, time and
memory; nothing from it is a period. The periods below are the
crossings timed after global route.

- **The selection**, the paths only, every crossing path into the end
  pins, failing or not: 39,103 end pins in 21 groups and 21,204 start
  registers (the first pass's rows over 2,000 ps name 32 of them);
  550,721 of 8,347,575 cells (6.6 %), 57,678 registers and 493,043
  logic. By macro: the parent 270,456, Frontend 95,894, VecRegionModule
  94,328, CoupledL2 42,368, FltRegionModule 30,853, MemBlock 8,782, Rob
  8,040. The end pins are keyed by name and place: 8,987 of them have a
  name another register has too, which the report's pairs, counted by
  name, count once. The timing scope holds 172,058 starts and 342,824
  ends, the clock at the SDC's 2,000 ps.
- **Global placement**, 6,169 s (103 minutes): density 0.60, pads 0,
  step coefficients 0.95 and 1.05, keep-resize overflow 0, initial
  placement on, both drivers on. Seven routability passes took the
  weighted congestion from 3.63 to 2.09, and it ended at 2.00 against a
  target of 1.01 that it did not reach (GPL-0089: it reverts to the
  least congestion seen). Both timing-driven passes are virtual
  (keep-resize 0): their buffers are made on the final placement by
  `repair_design`.
- **Where the cells went**: all 550,721 are still there after the
  repair; 467,715 (84.9 %) moved more than 1 um and 25,134 (4.6 %) left
  their macro's region. The parent's moved most, a median 27.3 um for
  logic and 18.3 um for registers; the blocks' 0.5 to 5.4 um at the
  median, up to 1 mm.
- **Global route** left no net of two or more pins without a route
  (7,839,683 signal and 149,593 clock nets); 734,382 cells are placed,
  the selection, the repair's buffers and the clock tree, and 7,796,854
  fixed.

The crossings, pairs by name over 2,000 ps (`crossing_verdict`):

| | first pass (run 27) | second pass |
|---|---:|---:|
| pairs over 2,000 ps | 35,097 | 27,895 |
| worst crossing | 4,356 ps | 3,627 ps |
| combinations of from, to and through | 21 | 16 |
| verdict | | moved the crossings |

```
moved the crossings: pairs by name over 2000 ps: 27895 (firm 35097, -20.5 %), worst crossing 3626.9 ps (firm 4355.8, -728.9 ps)
```

The first pass's eight groups with more than 500 paths, against the
second pass:

| From | To | Through | first pass | worst | second pass | worst |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| parent | Frontend | - | 9,800 | 4,356 | 9,771 | 3,200 |
| Rob | parent | - | 11,746 | 3,849 | 6,863 | 3,627 |
| parent | VecRegionModule | - | 1,266 | 3,519 | 1,268 | 2,892 |
| MemBlock | parent | FltRegionModule | 1,545 | 3,412 | 1,527 | 2,554 |
| parent | parent | FltRegionModule | 1,511 | 2,938 | 8 | 2,803 |
| FltRegionModule | parent | - | 542 | 2,811 | 0 | - |
| MemBlock | parent | - | 811 | 2,778 | 0 | - |
| parent | CoupledL2 | - | 6,708 | 2,201 | 8,166 | 2,314 |

The second pass's worst path is Rob's `state` into the parent's
`core/backend/inner_ctrlBlock/decodeBufBits_3_instr`, through no other
macro, 3,627 ps; the first pass's was the parent's BJU1 pipe register
into Frontend, a group whose worst is 3,200 ps now. Rob into the parent
lost 4,883 of its 11,746 paths. The parent into Frontend is 9,771 paths
from one register in each pass (the first pass's group has 29 more,
from another), `pipeToBJU1.io_out_bits_data_src_1` in the first and
`pipeToBJU1.io_out_bits_data_src_0` in the second, into the same 9,771
end pins, and lost 1,156 ps at the worst; no path from `src_1` is over
2,000 ps in the second pass. The parent into CoupledL2, one register
again, `l2top/inner_buffer.nodeOut_c_q.deq_ptr_value`, got worse in
paths and in its worst. Those two and Rob's `state` start 89 % of the
second pass's paths; the first pass's three started 80 % of its.
Outside the eight groups, the parent into FltRegionModule has fewer
paths and a worse worst (267 to 175, 2,837 to 2,892 ps), and two of the
second pass's 16 combinations are new: 5 paths, the worst 2,143 ps.

Paths inside one macro are timed only where a crossing set holds them
(reported, not a condition of the verdict): inside the parent 17,945
pairs over 2,000 ps, worst 3,916 ps, in the first pass, and 12,753,
worst 3,752 ps, in the second, 9,528 of them not over in the first. No
macro whose inside paths the first pass's sets list is missing from the
second's.

Found on the way:

- **No timing repair after CTS.** `repair_timing -path_group crossing`
  has never completed on XSTile. On a Top with every block's crossing
  cones movable (6 November) its first minute took 70.9 to 103.9 GB and
  it was stopped by hand after 1 h 47 min at 104 GB, still on its first
  iteration; the same repair without the group took 70.8 to 99.3 GB in
  its first minute and finished with 118,477 of 118,489 endpoints still
  failing. The second pass's cts step first ran it and was killed at
  its 100 GB cap, 10 min 14 s in; the pass went on from the tree's
  checkpoint without it. So neither pass repairs timing after its clock
  tree.
- **The toy** (`test/parent_macro`, about 20,000 cells, a 150 ps budget)
  has fewer pairs over its budget in the second pass, 31 to 22 at the
  paths only and 31 to 21 one register deep, and the verdict says moved
  by its pairs rule. Its worst crossing, hub logic between BlockA and
  BlockB (16 pairs through the parent), is not helped by the landed
  place step (keep-resize 0): 201.4 ps in the first pass, 203.1 ps at
  the paths only, 206.4 ps one deep. At the paths only (212 cells, 61
  registers) global placement ends at Nesterov iteration 0: one
  routability pass and one timing-driven pass print, and all 212 cells
  moved, 210 of them more than 1 um. The stop for a placement that did
  not place (FLW 134: no routability pass, no timing-driven iteration,
  or no unfirmed cell moved) passes it, so the toy runs one register
  deep: 758 cells, 137 registers, 454 iterations.
- **Zero wire.** The earlier dirty-lane readings of run 27's crossing
  sets with no signal wire (`set_wire_rc -signal` near zero, estimated
  from placement) are not used, for two reasons. The script, run by
  hand in the dirty lane and not in this repository, zeroed the clock's
  leaf nets too, as read from OpenROAD's source (est gives a net that
  reaches a register's clock pin the signal wires' RC: isNonLeafClock)
  and never shown on those readings. And its as-placed control on set 7
  missed its prediction: the parent into Frontend, worst 6,224.5 ps
  against the report's 4,355.8 ps. The crossing floor
  (`<pm>_crossing_floor`, `tools/carve/crossing_floor.tcl`) puts the
  platform's RC back and estimates every clock net again before its
  second reading, and writes every end's capture clock delay in both
  readings; its check fails on an end of the first reading whose clock
  differs in the second or is missing there. Its control leaves the
  signal wires as placed and must read the same twice. It has run on
  the toy only: on the toy's second pass, 26 ends over 150 ps as
  placed, worst 202.3 ps, and none still over with no signal wire,
  worst 127.7 ps. Both are estimates from placement, not the report's
  206.4 ps after global route.

Open:

- **The larger sizes.** One size only was placed: the paths' place step
  took 1 h 59 min against the 60 minutes a size was given, so the
  larger sizes were not run. One register deep the landed selection
  counts, on XSTile's floorplan, 1,450,132 cells taken behind only
  (17.4 %), 2,020,124 ahead only (24.2 %) and 2,580,407 on both sides
  (30.9 %); two deep has not been counted by the landed selection. The
  1.45-million-cell point, one register deep behind, has not been
  placed.
- **A repair after CTS in a form that fits memory**, judged at the
  crossings against this row.
- **The hermetic build** of the two passes on XSTile, which confirms or
  replaces the row. Under Bazel the place step's settings have been read
  back on the toy only.
- **The paths inside one macro whose cells moved.** The second pass
  moves cells of every block and of the parent; a path inside one macro
  is timed only where a crossing set holds it, and the parts' periods
  are run 27's.
- **The crossing floor on XSTile's second pass.**

## 63. Below 2,000 ps: the parent at 1,992 ps with cohesion, and what is next

Status: **parked at run 33 (1,992 ps, from a dirty lane); the list below
is the approved future work, none of it built yet.** XSTile is a single
top again (#1578); its parent went 2,206 ps (run 31) to 2,113 (run 32) to
1,992 ps (run 33, #1625), every block far below (814 to 1,260 ps).

What got it there, each carried as a patch with a test that fails
without it:

- **Global placement ended in a wirelength burst** (0224 to 0227): late
  in a long descent Nesterov's momentum (coefficient about 0.994 by
  iteration 500) carried the fillers, then the cells, away, and the
  placement written was the look-ahead, one momentum step past the
  iterate. Placement now ends on its iterate and restarts its momentum
  where its wirelength rises near the end; none of gpl's 116 test
  placements restarts.
- **VecRegionModule's clock arrived 245 ps late** (OpenSTA 0230, ORFS
  0231): `write_timing_model` wrote a nested register-file macro's pin
  arrival without its own clock tree, so the block's
  max_clock_tree_path (216 ps) fell below its min (501 ps) and the
  parent's CTS balanced the block on it. `generate_abstract` now stops
  on a model whose max is below its min.
- **Cohesion** (0242, `global_placement -clusters_file`, entry 54
  revisited): run 32's tail was 61 % the control block's own paths, wire
  four times their register distance. Eight groups pulled toward their
  centres (dispatch, decode, rename, memCtrl, the integer issue queues,
  fusionDecoder, ALU0 with its CSR, the decode buffer's 712 flops by
  name; the ROB left out) took the parent from 2,113 to 1,992 ps and
  global route overflow from 231,541 to 45,132.

Measured on the way and not the cause: CTS (the blocks were balanced at
CTS's own parasitic estimate, -31..+23 ps, and drift to -98..+22 at
global route as the clock wires get faster), the blocks' positions (a
floorplan move bought less than removing detour), and balancing the
block clocks (it makes the tail worse: the early block clocks hide the
paths out of the blocks).

### Where run 33 stands

| at or over | endpoints | excess |
|---|---:|---:|
| 1,900 ps | 1,096 | 41 ns |
| 1,800 ps | 2,328 | 204 ns |
| 1,700 ps | 5,479 | 578 ns |
| 1,666 ps | 6,932 | 792 ns |

At 1,900 ps or more: Frontend into the parent 899 endpoints (wire 4.1x
the pin-to-pin distance, plus Frontend's own arcs, skew neutral); the
integer region's own paths 89, the worst at 1,992 ps (5.8 mm of wire for
1.1 mm between the registers); MemBlock into Flt and Vec 62 (wire equal
to the distance); the parent into blocks whose clocks arrive early 37.
Floors measured on run 32's placement: 1,515 ps with every parent wire
at zero, a retiming floor of 1,950 ps (-163), one-flop loops at least
1,731 ps with the wires as built.

### Future work, ranked

Near term, the measured levers:

1. **Cohesion, second round:** groups for the integer region's
   execution and memory-issue ports (the new worst class), and anchors
   (the patch has them) drawing decode and the decode buffer toward
   Frontend's instruction pins (the 899).
2. **Measure what is merged but not yet measured:** MemBlock/Vec/Flt pin
   order (`pin_order` in the planner) and the per-block clock offsets
   at CTS (0240/0241, `CTS_LATENCY_OFFSETS`); then one correction of the
   offsets from the arrivals at global route.
3. **The timing pull on the tail only** (0221's
   `-timing_driven_pin_pull_slack`, behind `XS_GPL_TAIL_PULL`, off),
   stacked on cohesion. Without the threshold it pulled 138,000 of
   156,682 endpoints and ground for 8 h 34 min.
4. **MemBlock's output budget:** its own arcs are 65 % of its paths into
   the parent; a tighter `set_max_delay` on its write-back outputs lets
   its own repair shorten them.

Beyond about 1,800 ps:

5. **Retiming**, once OpenROAD #12304 lands: forward moves only today,
   no async set/reset flops (23 % of XSTile's), no hierarchical
   designs, the hard blocks to be fenced off; its bound here is -163 ps
   and it cannot reach MemBlock into Vec (no parent register).
6. **Surgery** on logic-heavy cones (decode into `ssit`) and on the
   one-flop loops (`decodeBufValid`).
7. **Boundary repartition or soft dissolve** of the failing crossing
   cones (entries 51, 59-62): the parent's flow then sees whole
   crossings; the way to 1,666 ps.

Tools and infrastructure:

8. **OpenROAD for a fast ECO loop:** place only a named set of cells,
   repair over a band of endpoints, incremental CTS. The tail's cones at
   1,900 ps hold about 122,000 cells, 5 % of the parent; an iteration
   that re-places only those is estimated at 45-85 minutes against
   2 h 51 for the parent's flow.
9. **Routability and the momentum restart:** a restart ends a
   routability settle wait one iteration later, so pass 1 measures a
   placement still contracting (1.18 then, 0.83 once settled) and the
   passes after it are wasted. Keep the wait open across a restart.
10. **The KPI report:** its skew column differs pin arrivals, which for
    a block includes the block's internal latency (family B read +625
    ps against -8 between the registers), and its distance column uses
    a block's centre. Report register-to-register skew and pin-to-pin
    distance.
11. **Small fixes found:** gpl puts cut fillers back in reverse order
    after a revert (rounding drift; a fix with a test exists); a dirty
    lane's checks during a stage must read ORFS's `.tmp.log`, the stage
    log is renamed only at the end.

### From 1,992 to 1,666 ps (5 x 333), in 100 ps steps, the happy case

| step | what has to go | a commercial tool would | doable in OpenROAD | to expect |
|---|---|---|---|---|
| 1,992 -> 1,900 | 1,096 endpoints, 41 ns | timing-driven placement that weights the failing nets itself; useful skew per register with clock and data together | cohesion second round, block clock offsets at CTS, pin order | cohesion packs cells (congestion 2.07 at its first pass); groups by name are fragile; offsets drift from CTS to global route |
| 1,900 -> 1,800 | 2,328, 204 ns; MemBlock's arcs | budgets for every crossing given to the blocks automatically; resynthesis of the critical cones knowing the placement | tail pull, MemBlock output budget, useful skew at CTS | a block rebuild per budget; OCV and hold cost of skew; repair works on 1 % of the endpoints at a time |
| 1,800 -> 1,700 | 5,479, 578 ns; one-flop loops | retiming and register duplication across the placement; remapping critical cones | retiming (#12304), surgery, the loops' wire, VT swaps | retime's limits above; every surgery needs LEC, which kepler-formal does at small sizes |
| 1,700 -> 1,666 | 6,932, 792 ns; about 150 ps of wire left on the worst paths at the zero-wire floor | flat or soft-hierarchy place and route at about 8 M cells, logic moved freely across block boundaries | boundary repartition, soft dissolve, flat timing of the tile | a flat tile is 8.3 M cells at 74-80 GB a step; equivalence at that size; hours per iteration |

Below about 1,800 ps the wire is no longer the only wall: the loops and
the blocks' own boundary arcs start to bind.

### Upstream candidates

For the human's call, not acted on: the gpl fixes 0224-0227 with their
bug list (eleven items, the routability and snapshot findings among
them), OpenSTA 0230, ORFS 0231, cohesion 0242, 0221's slack option, and
the CTS offsets 0240/0241.

## Method notes

- slang `--keep-hierarchy` names every module `<Definition>$<instance
  path>`. Every by-name interface has to say which it means: blackboxes
  are by definition (`--blackboxed-module`, and the imported black box
  has the definition as its cell type; ORFS patch 0081), kept modules are
  resolved by the flow's three-spellings logic, memory specs name
  definitions, yosys `%m` selection breaks on the `$`. When something by
  name goes missing under slang, this is the first thing to check.

- Synthesis-stage numbers are read after `repair_design`, never before;
  on the whole core that means the blocks' and the parent's place stages
  (entry 4), not a flat session.
- Retiming (`SYNTH_RETIME_MODULES`) is applied per module where the idiom
  is present, measured per module on its own synthesis; unverified for
  equivalence by ORFS, so the list stays short and named.
