---
name: odb-debug
description: >-
  Answers questions about a placed or routed design through a persistent OpenROAD session on a
  flow stage's ODB (the odb-debug daemon and its MCP tools): macros, cells inside a macro
  footprint or in slivers, check_placement, worst paths and the period by path group, outliers
  against a mass of paths, why a pin has no access point (DRT-0073), heat maps and headless
  pictures. Use when a stage is stuck, a legaliser fails, a floorplan looks wrong, an error
  names an object but no reason, before choosing a fix for a period, or whenever the answer is
  in the database rather than the log.
---

Ask a placed or routed design questions through a persistent OpenROAD
session, instead of reading logs or re-running a stage to print one
number. The tool is `tools/odb_debug/` in bazel-orfs (`README.md` there is the
manual): a daemon Tcl that opens a stage's ODB in the flow's own OpenROAD
and serves it through OpenROAD's web viewer on localhost, a stdlib Python
client, and an MCP server exposing the daemon's procs as tools. Loading a large design once
and asking it many questions is the point: a 1 M-instance ODB loads in
seconds without liberty and in minutes with it, and every question after
that is milliseconds.

## 0. The stage that will not finish is not the diagnosis

A stage does its job; it is not a tool for finding out whether that job
can be done. Global route will route the design or die on that hill, and
hours into a maze iteration you have learned that it is stuck and little
else. The same holds for every stage: the legaliser that never returns,
the CTS that buffers for an hour, the repair that loops. Do not wait out
a stuck stage for a diagnosis and do not rerun it with knobs hoping for
one. Open the **previous** stage's ODB and ask it why this one is stuck:

- **Route stuck?** Ask the placed or CTS design where the wire demand is
  (a RUDY map: per-net HPWL demand spread over its bounding box, binned,
  with the macros drawn on it) and set it against layer capacity after
  blockage and adjustment. Overflow visible at 45 µm bins is a wall at
  GCell scale.
- **Legaliser stuck?** §4: slivers, cells inside macros, crowded squares.
- **Placer stuck?** The floorplan: utilisation, channels, halos, pins.

The problem is visible in the stage before; the fix is usually further
back still, and may be nowhere near the tool that stalled. **Before any
fix is proposed, the reply carries the ladder below, one line per rung,
top to bottom, each saying what the evidence in hand says about that
rung or `not examined`.** A rung marked `not examined` above the
proposed fix is a defect in the diagnosis, visible to the reader in
seconds; a fix on a lower rung is only credible once every rung above it
has a line. An approved plan for any rung is the current answer to a
question that every stuck stage reopens, not a fixed point.

1. **RTL**: a design with a record of being routable (XiangShan has one)
   shifts suspicion onto the flow's choices; RTL with no such record may
   itself be the problem, a fan-out, a crossbar, a mux tree no floorplan
   can help.
2. **Choice of macros**: which modules are hardened is a floorplan
   decision made at synthesis. Sometimes dissolving a macro into the
   parent fixes it (its pins were the wall), sometimes hardening one more
   does (its logic was the blob nothing could route through). The number
   for this rung: pins times pin pitch against the block's perimeter, and
   for a mock, the pin-fitted side against the side its logic needs. A
   block whose pins set its size is a wall by construction (eight 40 µm
   mocks with 1117 pins each, 4 µm apart, took the XiangShan parent's
   global route past 2.5 h in its first maze iteration); it is dissolved,
   or banked only with channels sized for its pin count.
3. **Floorplan**: die and core size (three per cent of the die in cells
   and 81 % of the sites free is a floorplan verdict, whatever the stage
   that stalled), macro placement and channels, halos, where the pins are
   (a pin-fitted mock squeezes a four-edge pin field onto two edges at
   track pitch: that is a wall of demand the parent's router must climb).
4. **Placement knobs**: density, timing- and routability-driven modes,
   the legaliser's window.
5. **The stalled stage's own knobs**: iteration budgets, layer ranges,
   batching. These change how long the stage takes to lose, rarely
   whether it wins.
6. **Tool code**: a profile that names one function, measured on a
   tens-of-seconds reproducer before the real design.

Run the diagnosis at the granularity that answers in minutes (a placed
ODB loads in tens of seconds and a RUDY map is under a minute), settle
the question on the highest rung it reaches, then let the flow rerun
from the stage the fix belongs to. See the
`no-paint-drying` skill: a long run is asked for with the
previous stage's picture attached.

## 1. Decide what you are asking, and pick the ODB

- **Where did the flow leave things?** The stage's own ODB: `_floorplan`
  (macro placement, rows, PDN), `_place`, `_cts`, `_grt`, `_route`.
- **Why did a stage fail or stall?** The last checkpoint *inside* the
  stage. ORFS writes one per substep (`3_2_place_iop.odb`,
  `3_3_place_gp.odb`, `3_4_place_resized.odb`, `3_5_place_dp.odb` ...);
  the one before the failing substep is what to open. These live in the
  flow's `@bazel-orfs//:dirty` tree after
  `bazelisk run @bazel-orfs//:dirty -- start //<project>:<module> place` and a
  `make do-place` there, or wherever the stalled run put them.
- **Geometry or timing?** Geometry (macros, rows, instance positions,
  legality) needs no liberty: pass `GUI_TIMING=0` and the load is seconds.
  Timing (slack, paths, reports) needs the design's liberty set: leave the
  default, pay the load once.

## 2. Launch the daemon

From a stage target, on the stage's finished ODB, with nothing added to a
BUILD file (the MCP `open` tool does the same without waiting):

```bash
bazelisk run @bazel-orfs//:odb_debug -- //<project>:cpu_place GUI_TIMING=0
```

Or from an `odb_debug()` target, which fixes the make variables in a BUILD
file:

```starlark
load("@bazel-orfs//:openroad.bzl", "odb_debug")

odb_debug(
    name = "cpu_place_odb_debug",
    src = ":cpu_place",
)
```

```bash
bazelisk run //<project>:cpu_place_odb_debug -- ODB_DEBUG_DIR=tmp/odb-debug GUI_TIMING=0 &
```

From a tree deployed by `bazelisk run @bazel-orfs//:dirty -- start <flow> <stage>`, on any checkpoint:

```bash
./make run RUN_SCRIPT=$PWD/tools/odb_debug/daemon.tcl \
    ODB_FILE=$PWD/tmp/lab/results/3_4_place_resized.odb \
    ODB_DEBUG_DIR=$PWD/tmp/odb-debug GUI_TIMING=0 &
```

An ODB whose stage is no longer cached (a kept copy, another machine's,
a cache that evicted it) loads on the stage's environment without
rebuilding anything: `bazelisk run @bazel-orfs//:dirty -- gui <flow>
<stage> <file.odb>`, its `.sdc` beside it under the same ORFS name; the
MCP `open` tool does the same with `odb`.

Wait for `tmp/odb-debug/daemon.json`. It carries the port, the ODB path,
the workspace and its git commit: **check the commit against the tree you
are studying** before trusting a number — a daemon from an earlier session
happily serves a stale ODB. The daemon stays until the machine needs its
memory: it leaves on its own when `MemAvailable` falls below 10 % of
`MemTotal`, and is the OOM killer's first pick (`ODB_DEBUG_IDLE_SECS`
adds an idle exit). Stop one you are done with (the `tcl` tool's
`exit`). Its `url` is the GUI: the same loaded design in a browser.

## 3. Ask

With the MCP server registered (`.mcp.json` in this repo does it for Claude
Code; the daemon directory is `tmp/odb-debug` relative to the workspace),
the tools are `open`, `gui`, `status`, `macros`, `cell_info`, `net_info`,
`check_placement`, `dump_geometry`, `wns`, `period`, `worst_paths`,
`report`, `image`, `pin_access`, `check_setup` (`check-setup`), the
headroom tools (`repair-headroom`) and `tcl`. Ask through them and never through the
shell client (`odbdebug.py`), which the guard refuses an agent: its
replies are not capped, the MCP tools' are. The server reads `daemon.json`
on every call, so a daemon started from another worktree is reached by
giving it this workspace's directory, absolute:

```bash
# from ../other-worktree
bazelisk run //my:cpu_place_odb_debug -- \
    ODB_DEBUG_DIR=/abs/path/of/this/workspace/tmp/odb-debug GUI_TIMING=0 &
```

Start with `status`: design, instance and macro counts, timing on or off,
die and core. Then the question you came with. `tcl` runs anything the
openroad shell would (odb API, `sta::`, `gpl::`, `dpl::`, `grt::`); it
returns the result and captured `puts` output separately. Prefer the
typed tools where one fits — their answers are JSON in microns.

**A stage that reports only a verdict has the reason in its debug
output; ask for that before guessing.** DRT-0073 names a pin and
nothing else; why each access candidate failed (RECTONLY, end-of-line
keep-out, a short with an obstruction) exists only in
`detailed_route_debug -pa -pa_markers`, which stops at every candidate
for a Continue. The `pin_access` tool runs it to the end and returns the
markers by constraint; `image` draws the area headless. Neither needs a
display or a click: the web viewer in the flow's own binary
does the pausing, and the client continues. The same holds for any tool
with a debug renderer — through `tcl`, every pause is continued and its
log returned.

**Heat maps.** `image` (`save_image -web`, carried 0257, OpenROAD
#12710) draws the renderers its display options turn on: control
paths such as `Heat Maps/Placement Density` or `Heat Maps/Estimated
Congestion (RUDY)`; cells under 5 px need
`Misc/Detailed view`. For numbers rather than a picture,
`gui::dump_heatmap` through `tcl` writes a heat map as CSV; its bins are
not uniform, so plot each bin on its own edges, not on a regular grid.

## 4. Placement forensics, the common case

A legaliser that fails (`DPL-0035`/`DPL-0036`) or never finishes is a
floorplan question, not a legaliser bug, until proven otherwise:

1. `dump_geometry` to a directory, then
   `python3 tools/odb_debug/geometry.py free <dir>`: how much site area
   there is and how much of it sits in row fragments too narrow to hold
   anything (slivers between abutting macros). A floorplan with mm² of
   free area and tens of thousands of 5–20 µm fragments has no room where
   the placer wants it.
2. `geometry.py inside <dir>`: which logic cells global placement left
   inside a macro footprint, per macro. Every one is a cell the legaliser
   must carry out of the macro; thousands of them is a density or
   channel-width problem.
3. Take the instance names from the failure log into a file and
   `geometry.py failed <dir> <names.txt>`: where the failed cells are,
   whether they are stacked on one coordinate, how crowded their
   neighbourhood is, which 100 µm squares they cluster in. Wire buffers in
   slivers point at channel width (`ANNEAL_BLOCK_GAP_UM`, macro halos);
   cells in the open in a crowded square point at density.
4. `--png` on any of the three draws the free-site grid, macro outlines and
   the cells in question; look at the picture before changing a knob.

Fix the floorplan (channel width, utilisation, halos, macro placement),
then let the flow re-run from floorplan. Widening the legaliser's search
window (`-max_displacement`, microns) is a mitigation, not a fix.

## 5. Timing: the minimum clock period of a stage

A flow reports no slack at any stage unless it sets
`SKIP_REPORT_METRICS=0`: bazel-orfs defaults it to 1, because the timing
metrics cost a timing graph per stage. The daemon is then the only way to a period, and
it is one question:

MCP `tcl`, `code`:

```tcl
set p [get_property [get_clocks] period]
set w [sta::worst_slack -max]
puts "period $p ps  wns $w ps  min period [expr {$p - $w}] ps"
```

**Ask which group is worst before reading anything into the number.**
Only `reg2reg` can fail closure; `in2reg`, `reg2out` and `in2out` are
optimization targets whose real check happens one level up
(`macro-constraints`). A worst slack quoted without its group is how a
study chases an optimization target for a week:

MCP `tcl`, `code`:

```tcl
foreach g {reg2reg in2reg reg2out in2out} {
  set ps [find_timing_paths -path_group $g -sort_by_slack -group_path_count 1]
  if {[llength $ps]} {
    set t [lindex $ps 0]
    puts [format "%-8s %8.0f ps  %s -> %s" $g [get_property $t slack] \
      [get_property [get_property $t startpoint] full_name] \
      [get_property [get_property $t endpoint] full_name]]
  }
}
```

Then read the worst path itself. `report_checks` writes to the session's
stdout, not to the Tcl result, so capture it:

MCP `tcl`, `code`:

```tcl
utl::redirectStringBegin
report_checks -path_delay max -path_group reg2reg -group_path_count 1 -digits 0
puts [utl::redirectStringEnd]
```

The first line of that report worth reading is **clock network delay**.
On a hierarchical design it is where a modelling error hides: a block
abstracted before its own clock tree presents its whole unbuffered clock
net at its clock pin, and the parent's one buffer spends the period
charging it. Measured on a 4.1 M-instance core: 43 715 ps of a 45 985 ps
minimum period was the clock reaching one block's pin, whose liberty
model said 145 071 fF. Nothing about that design's logic was in the
number. Check the pin against its model before believing a period:

MCP `tcl`, `code`:

```tcl
foreach b {BlockA BlockB} {
  puts "$b [get_property [get_lib_pins $b/clock] capacitance] fF" }
```

**What it costs.** Timing needs `GUI_TIMING=1` and the whole liberty
set. On 4.1 M instances and 3.7 M nets that was 900 s to load and 52 GB
resident, most of it in `sta::find_timing`; a smaller design is seconds.
Budget the memory before launching and ask everything in one session:
the daemon stays, so the load is paid once. The headroom tools
(`repair-headroom`) cost far more than the load on XSTile at global
route: `skew_headroom` peaked at ~215 GB with swap. Run them alone, on a machine with swap.
Geometry questions want `GUI_TIMING=0` instead and load in seconds.

### Outliers or a mass: the histogram and the false-path peel

One worst path says nothing about how many paths stand behind it. Before
choosing a fix for a period, ask whether it is set by a few outliers (one
startpoint, one broadcast, one bad placement: fix that) or by a mass of
paths within a few percent of each other (a placement density, a repair
budget, a floorplan: fix the flow setting). Two questions in one timing
session answer it: a histogram of every failing reg2reg endpoint's
required period, and a peel that records the worst path, sets a
`set_false_path -from` its startpoint register inside the session, and
repeats. [reference-outliers-or-mass.md](reference-outliers-or-mass.md)
has the Tcl for both, how to read them, what they cost and a worked
example; read it before running either. The false paths are a
measurement in a session that is thrown away, never a constraint
(`dogfooding`, rule 1).

## 6. Rules

- Never run the Qt GUI (`openroad-qt`, `openroad -gui`); the guard
  refuses it. A question only the GUI seems to answer becomes a new
  tool here, in `mcp_server.py` and the daemon, with its test.
- Never read a large ODB, log or geometry dump into context; ask the
  daemon or run `geometry.py` and read their summaries.
- `tcl` has the trust model of an interactive openroad shell on the same
  machine, and the daemon listens on `127.0.0.1` only. Do not write the
  ODB from the daemon; a study wants the flow's files read-only.
- A human who wants to look gets the link, `gui_url` (the `gui` tool;
  `warm-gui` says how to hand it over), never the viewer's own `url` and
  never an ssh tunnel (`ssh -L`) while the link reaches them: a tunnel
  to the viewer's port skips the token.
- One daemon per `ODB_DEBUG_DIR`. Relaunching overwrites `daemon.json`;
  stop the old one first, or use another directory.
