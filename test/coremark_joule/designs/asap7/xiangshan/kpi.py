#!/usr/bin/env python3
"""Draw the KPI: XiangShan's minimum clock period over time, against the target.

    bazelisk run //test/coremark_joule/designs/asap7/xiangshan:kpi

Reads kpi.json beside it, writes kpi.png and rewrites the table between
the kpi-table markers in README.md. Add a row to the json when a change
moves the number, re-run this, commit all three.

The red series is the design's minimum clock period, the KPI: the largest
of the parent's period and each block's, since the design is only as fast
as its slowest part. The parent and each block are drawn dashed beneath
it, each a period that has to be at or below the design's. The parent's
number is its reg2reg group with its clock tree, at global route; each
block's is that block alone, likewise at its global route with its clock
tree (rows up to 2026-10-14 read the blocks at their place stage,
against an ideal clock). A run that
did not measure the blocks, or a carved run that did not measure the Top,
gives only a lower bound, drawn hollow and written "≥" in the table.

The carved runs, 22 to 30, built the parent as a macro of its own beside
the blocks under a top level that dissolved them all; the flow no longer
does. They have no parent_ps: the parent macro is a part in `blocks`
like any block (XSTile_parent), and top_ps, the Top series, is the worst
path of the top level's crossing report, every register-to-register path
not contained in one macro. They are drawn as history.

Each period is measured against its row's SDC (sdc_ps), and repair works
toward that SDC: kpi.png draws a grey rule, labelled, where it changes, and
the table gives it with the parent's reg2reg worst slack (wns_ps, or the
SDC minus the parent's period where a row did not record it).

The table's floor column is the parent's one-flop-loop floor at global
route (tools/headroom/report_floor_cycles.tcl), where a run measured it:
the worst path from a register back to itself, which no clock skew or
retiming passes. A floor above the target says no clocking reaches it;
`floor_register` in the json names the register.

Under the period, the memory: each stage's peak (GB) in the run's
heaviest part, from orfs_schedule's resources.json as the build measured
it (`--memory resources.json` records the last run's), and the peak over
every stage, the black line, the memory a machine needs to build it.
kpi_memory.png is the same for `memory_history`, one entry per change that
moved it, the Top's steps as the patches that cut them landed; its
table is between the kpi-memory markers. You become what you measure.

The image carries no text beyond its axes and legend: the numbers and
what changed are the README's table, where they can be read and copied.
The runs are numbered on the horizontal axis and in the table, because a
date does not name a run: some days have two.

kpi_hist.png is every reg2reg endpoint's period of the last run that
recorded `histograms` (kpi_run.tcl's 10 ps bins), stacked, one colour for
the parent and one per block; the run before it is outlined. The mass
right of 2,000 ps is what remains. `--hist-only --bin 20 --log` redraws
it alone, from the json, in a second.

kpi_flat_hist.png is the same for the flat flows (`flat_flow`) that
recorded a `histogram`, their <flow>_kpi.txt's, one outline per flow on a
log scale.

The flat flows' rows also carry what a run was and what it cost, written
as three more tables: its stage, corner, threshold voltages, synthesis,
endpoints and tool pins; its instance counts (`instances`); and each ORFS
step's time, memory and CPU (`steps`). kpi.json's `_flat_flow_fields`
names every field and its source. A field a row lacks is an empty cell.

The chart starts at the first run below START_BELOW_PS. The runs before
it, tens of nanoseconds of clock-tree and abstraction artefacts, would
take the whole axis and draw every later change as a flat line; they
stay in the table, unnumbered. From there the range is about ten times,
so the axis is linear and a change of a few hundred picoseconds shows.
"""

import argparse
import json
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# beside this file, in the source tree: under `bazelisk run`, the
# workspace Bazel names, not the runfiles
HERE = (
    os.path.join(
        os.environ["BUILD_WORKSPACE_DIRECTORY"],
        "test/coremark_joule/designs/asap7/xiangshan",
    )
    if os.environ.get("BUILD_WORKSPACE_DIRECTORY")
    else os.path.dirname(os.path.abspath(__file__))
)

# the blocks, in the order they are drawn and tabulated, with a colour each
BLOCK_COLORS = {
    "Frontend": "#6baed6",
    "MemBlock": "#2171b5",
    "CoupledL2": "#d94801",
    "VecRegionModule": "#238b45",
    "FltRegionModule": "#807dba",
    "Region_1": "#807dba",
}
# a block the table does not name is still drawn, in grey
OTHER_COLOR = "#737373"
# a carved run's parent macro, a part in `blocks` like any block
PARENT_MACRO = "XSTile_parent"
# the chart starts at the first run whose design period is below this:
# the Frontend block's 14,114 ps, the last of the early artefacts
START_BELOW_PS = 14114

# the period every part has to reach; kpi_hist.png counts the endpoints above it
GOAL_PS = 2000
# kpi_hist.png's bin width: a multiple of the json's (10 ps)
HIST_BIN_PS = 50

# the flat timing's (<parent>_ilm_sta) classes, grouped for the histogram: where
# an endpoint's worst path starts and ends, and whether it passes through a
# block it neither starts nor ends in
PARENT = "XSTile"
GROUP_COLORS = {
    "parent → parent": "0.3",
    "block → parent": "#d94801",
    "parent → block": "#2171b5",
    "block → block": "#807dba",
    "inside a block": "#bdbdbd",
    "through a block": "#e7298a",
}
FLAT_BEGIN = "<!-- kpi-flat begin: written by kpi.py -->"
FLAT_END = "<!-- kpi-flat end -->"

# the flat flows (`flat_flow` in kpi.json): the whole tile as one flow, no
# hardened block, beside the hierarchical run each is compared with
FLAT_FLOW_BEGIN = "<!-- kpi-flat-flow begin: written by kpi.py -->"
FLAT_FLOW_END = "<!-- kpi-flat-flow end -->"
FLAT_FLOW_STAGES = ["synth", "floorplan", "place", "cts", "grt"]

# the same rows' facts, one table each: what a run was (library corner,
# threshold voltages, synthesis, stage reached, endpoints, tool pins), its
# instance counts, and each ORFS step's time, memory and CPU
FLAT_FACTS_BEGIN = "<!-- kpi-flat-facts begin: written by kpi.py -->"
FLAT_FACTS_END = "<!-- kpi-flat-facts end -->"
FLAT_INSTANCES_BEGIN = "<!-- kpi-flat-instances begin: written by kpi.py -->"
FLAT_INSTANCES_END = "<!-- kpi-flat-instances end -->"
FLAT_STEPS_BEGIN = "<!-- kpi-flat-steps begin: written by kpi.py -->"
FLAT_STEPS_END = "<!-- kpi-flat-steps end -->"

# `instances` of a flat_flow row, in the order a flow makes them: the
# key, and what the README's column says it is
FLAT_INSTANCE_KEYS = [
    ("synth_std_cells", "standard cells at synthesis"),
    ("synth_flip_flops", "of them flip-flops"),
    ("synth_clock_gates", "clock gates (ICG)"),
    ("synth_buffers", "buffers"),
    ("synth_inverters", "inverters"),
    ("macros", "macros"),
    ("ports", "ports"),
    ("tap_cells", "tap cells"),
    ("endcaps", "endcaps"),
    ("gpl_instances", "instances at global placement"),
    ("gpl_movable", "of them movable"),
    ("gpl_fixed", "fixed"),
    ("dp_cells", "cells legalized at detailed placement"),
    ("cts_setup_buffers", "setup buffers in CTS"),
    ("cts_hold_buffers", "hold buffers in CTS"),
    ("grt_setup_buffers", "setup buffers at global route"),
    ("grt_cells", "cells legalized after global route's repair"),
]
# kpi_flat_hist.png: the flat flows that recorded a `histogram`, a colour each
FLAT_HIST_COLORS = ["#d95f02", "#1b9e77", "#7570b3", "#e7298a", "#66a61e"]

# the stages a part's memory is measured in, in flow order, with a colour each
STAGE_COLORS = {
    "synth": "#bdbdbd",
    "floorplan": "#9e9ac8",
    "place": "#41ab5d",
    "cts": "#4292c6",
    # the Top's own step: the clock tree's buffers seated, placement checked
    "legaliser": "#9ecae1",
    "grt": "#ef6548",
}
MEMORY_BEGIN = "<!-- kpi-memory begin: written by kpi.py -->"
MEMORY_END = "<!-- kpi-memory end -->"

TABLE_BEGIN = "<!-- kpi-table begin: written by kpi.py -->"
TABLE_END = "<!-- kpi-table end -->"
WORST_BEGIN = "<!-- kpi-worst begin: written by kpi.py -->"
WORST_END = "<!-- kpi-worst end -->"


def design_ps(run):
    """The design is as fast as its slowest part: the parent, the Top (the
    paths between macros) or a block."""
    tops = [run[k] for k in ("parent_ps", "top_ps") if k in run]
    return max(tops + list(run.get("blocks", {}).values()))


def measured_all(run):
    """Whether the design's period is the run's, not a lower bound: the
    blocks measured, and in a carved run (the parent macro a part in
    `blocks`) the Top too, since a reg2reg path that crosses a macro
    boundary is one only at the Top."""
    blocks = run.get("blocks", {})
    if not blocks:
        return False
    return not any(n.endswith("_parent") for n in blocks) or "top_ps" in run


def parent_wns(run):
    """The parent's reg2reg worst slack: recorded in wns_ps, or derived from
    the row's SDC and period (period = SDC - WNS); None without either."""
    if "parent" in run.get("wns_ps", {}):
        return run["wns_ps"]["parent"]
    if "sdc_ps" in run and "parent_ps" in run:
        return run["sdc_ps"] - run["parent_ps"]
    return None


def sdc_changes(runs):
    """(index, sdc_ps) of each run whose SDC differs from the run before it."""
    return [
        (i, r["sdc_ps"])
        for i, r in enumerate(runs)
        if i > 0 and "sdc_ps" in r and r["sdc_ps"] != runs[i - 1].get("sdc_ps")
    ]


def block_names(runs):
    return [
        n for n in BLOCK_COLORS if any(n in r.get("blocks", {}) for r in runs)
    ] + sorted({n for r in runs for n in r.get("blocks", {})} - set(BLOCK_COLORS))


def first_drawn(runs):
    return next(i for i, r in enumerate(runs) if design_ps(r) < START_BELOW_PS)


def draw(runs, target, out):
    start = first_drawn(runs)
    drawn = runs[start:]
    xs = list(range(1, len(drawn) + 1))

    fig, (ax, mem) = plt.subplots(
        2, 1, figsize=(10, 7.5), sharex=True, gridspec_kw={"height_ratios": [2, 1]}
    )

    # a carved run's blocks the table does not colour share one grey entry,
    # and its parent macro is drawn as the parent is
    other_labelled = False
    for name in block_names(drawn):
        pts = [
            (x, r["blocks"][name])
            for x, r in zip(xs, drawn)
            if name in r.get("blocks", {})
        ]
        if not pts:
            continue
        if name == PARENT_MACRO:
            color, label = "0.3", "parent macro"
        elif name in BLOCK_COLORS:
            color, label = BLOCK_COLORS[name], name
        else:
            color, label = OTHER_COLOR, None if other_labelled else "carve's blocks"
            other_labelled = True
        ax.plot(
            [p[0] for p in pts],
            [p[1] for p in pts],
            "o--" if name == PARENT_MACRO else "s--",
            color=color,
            lw=1.2,
            ms=4,
            zorder=2,
            label=label,
        )
    # the Top: the worst path between macros of a carved run
    pts = [(x, r["top_ps"]) for x, r in zip(xs, drawn) if "top_ps" in r]
    if pts:
        ax.plot(
            [p[0] for p in pts],
            [p[1] for p in pts],
            "^--",
            color="0.1",
            lw=1.2,
            ms=7,
            # above the design's dot, which it usually is
            zorder=6,
            label="Top",
        )
    pts = [(x, r["parent_ps"]) for x, r in zip(xs, drawn) if "parent_ps" in r]
    ax.plot(
        [p[0] for p in pts],
        [p[1] for p in pts],
        "o--",
        color="0.3",
        lw=1.2,
        ms=4,
        zorder=2,
        label="parent",
    )

    # the parent's own flops, timed with every block's real cells (flat)
    pts = [
        (x, r["flat"]["classes"]["parent"]["worst_ps"])
        for x, r in zip(xs, drawn)
        if r.get("flat")
    ]
    if pts:
        ax.plot(
            [p[0] for p in pts],
            [p[1] for p in pts],
            "D",
            color="0.1",
            ms=6,
            zorder=5,
            label="parent → parent (flat)",
        )

    # the design, red: the KPI
    design = [design_ps(r) for r in drawn]
    ax.plot(xs, design, "-", color="firebrick", lw=2.4, zorder=3, label="design (KPI)")
    for x, y, r in zip(xs, design, drawn):
        ax.plot(
            x,
            y,
            "o",
            ms=8,
            zorder=4,
            color="firebrick",
            markerfacecolor="firebrick" if measured_all(r) else "white",
        )
    # a period is measured against its row's SDC: a rule where the SDC changes
    for i, sdc in sdc_changes(drawn):
        ax.axvline(xs[i] - 0.5, color="0.5", ls="-", lw=0.8, zorder=1)
        ax.annotate(
            f"SDC {sdc:,} ps",
            (xs[i] - 0.5, 1),
            xycoords=("data", "axes fraction"),
            xytext=(2, -2),
            textcoords="offset points",
            rotation=90,
            va="top",
            fontsize=7,
            color="0.4",
        )
    ax.axhline(target, color="black", ls=":", lw=1.5, label="target")
    ax.axhline(
        GOAL_PS, color="firebrick", ls=":", lw=1.2, label=f"goal, {GOAL_PS:,} ps"
    )

    ax.set_ylim(0, max(design) * 1.08)
    ax.set_xlim(0.5, len(drawn) + 0.5)
    ax.set_xticks(xs)
    ax.set_ylabel("minimum clock period (ps)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", alpha=0.3)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)

    draw_memory(mem, xs, [r.get("memory_gb", {}) for r in drawn])
    mem.set_xlabel("run (see the table)")

    fig.savefig(out, dpi=120, bbox_inches="tight")


def peak_gb(stages):
    """The peak over a part's stages: the memory a machine needs for it."""
    return max(stages.values()) if stages else None


def draw_memory(ax, xs, memories, complete=None, parts=None):
    """Each stage's peak memory over xs, and the peak over all of them, black;
    complete, one flag per x, leaves the peak out where a stage was measured
    alone (its own process, not the part's whole run); parts, one name per
    x, draws one peak line per part, never joining two parts."""
    complete = complete or [True] * len(xs)
    parts = parts or [None] * len(xs)
    for stage, color in STAGE_COLORS.items():
        labelled = False
        for part in dict.fromkeys(parts):
            pts = [
                (x, m[stage])
                for x, m, p in zip(xs, memories, parts)
                if stage in m and p == part
            ]
            if pts:
                ax.plot(
                    [p[0] for p in pts],
                    [p[1] for p in pts],
                    "o--",
                    color=color,
                    lw=1.2,
                    ms=4,
                    zorder=2,
                    label=None if labelled else stage,
                )
                labelled = True
    for k, part in enumerate(dict.fromkeys(parts)):
        pts = [
            (x, peak_gb(m))
            for x, m, c, p in zip(xs, memories, complete, parts)
            if m and c and p == part
        ]
        if pts:
            ax.plot(
                [p[0] for p in pts],
                [p[1] for p in pts],
                "-",
                marker="osD^"[k % 4],
                color="black",
                lw=2.2,
                ms=6,
                zorder=3,
                label="peak" if part is None else "peak, " + part,
            )
    ax.set_ylim(bottom=0)
    ax.set_ylabel("peak memory (GB)")
    ax.grid(axis="y", alpha=0.3)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)


def draw_memory_history(history, out):
    """kpi_memory.png: memory_history's entries, each stage and the peak."""
    if not history:
        return False
    fig, ax = plt.subplots(figsize=(10, 4))
    xs = list(range(1, len(history) + 1))
    draw_memory(
        ax,
        xs,
        [h["stages"] for h in history],
        [h.get("complete", True) for h in history],
        [h["part"] for h in history],
    )
    ax.set_xlim(0.5, len(history) + 0.5)
    ax.set_xticks(xs)
    ax.set_xlabel("change (see the memory table)")
    fig.savefig(out, dpi=120, bbox_inches="tight")
    return True


def memory_table(history):
    """memory_history as a markdown table, the numbers kpi_memory.png draws."""
    head = ["#", "date", "part"] + list(STAGE_COLORS) + ["peak", "change"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for i, h in enumerate(history, 1):
        st = h["stages"]
        cells = [str(i), h["date"], h["part"]]
        cells += [f"{st[k]:g}" if k in st else "" for k in STAGE_COLORS]
        peak = f"{peak_gb(st):g}" if h.get("complete", True) else ""
        cells += [peak, h["note"].replace("|", "\\|")]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def read_memory(resources):
    """A run's memory from orfs_schedule's resources.json: each stage's peak
    in the heaviest unit, and the unit whose stage set the peak."""
    stages, by = {}, {}
    for unit, u in resources["units"].items():
        for stage, v in u.get("stages", {}).items():
            gb = v.get("peak_gb")
            if stage in STAGE_COLORS and gb is not None and gb > stages.get(stage, -1):
                stages[stage], by[stage] = gb, unit
    top = max(stages, key=stages.get)
    return stages, "%s's %s" % (by[top], top)


def rebin(h, width):
    """A part's histogram {bin_ps, from_ps, counts} as {left edge: count} at
    `width` ps, a multiple of the recorded bin, on a grid aligned to multiples
    of `width`, so every part's bins line up."""
    out = {}
    for i, c in enumerate(h["counts"]):
        edge = h["from_ps"] + i * h["bin_ps"]
        key = edge - edge % width
        out[key] = out.get(key, 0) + c
    return out


def above(h, ps):
    """Endpoints whose period is above `ps`; the bin holding `ps` counts whole."""
    return sum(
        c
        for i, c in enumerate(h["counts"])
        if h["from_ps"] + (i + 1) * h["bin_ps"] > ps
    )


def at_or_over(h, ps):
    """Endpoints whose period is at or over `ps`, a multiple of the bin: the
    bins from the one starting at `ps`. A negative slack is over the SDC."""
    return sum(
        c for i, c in enumerate(h["counts"]) if h["from_ps"] + i * h["bin_ps"] >= ps
    )


WORST_LINE = re.compile(r"^reg2reg\s+-?[\d.]+ ps\s+(\S+) -> (\S+)", re.M)
PERIOD_LINE = re.compile(r"reg2reg min period (\d+) ps")
HIST_LINE = re.compile(r"reg2reg endpoints bin (\d+) ps from (-?\d+) ps: ([\d ]+)")


def read_worst(text):
    """The worst reg2reg path in a part's kpi_run.tcl output; `what`, the
    path in words, is written by hand."""
    m, p = WORST_LINE.search(text), PERIOD_LINE.search(text)
    if not m or not p:
        raise SystemExit("no reg2reg path in the KPI output")
    return {
        "period_ps": int(p.group(1)),
        "from": m.group(1),
        "to": m.group(2),
        "what": "",
    }


def read_histogram(text):
    """The endpoint histogram in a part's kpi_run.tcl output, as kpi.json keeps it."""
    m = HIST_LINE.search(text)
    if not m:
        raise SystemExit(
            "no 'reg2reg endpoints' line: an output from before the histograms"
        )
    return {
        "bin_ps": int(m.group(1)),
        "from_ps": int(m.group(2)),
        "counts": [int(c) for c in m.group(3).split()],
    }


CLASS_WORST = re.compile(r"^class (\S+) worst (-?\d+) ps  (\S+) -> (\S+)", re.M)
CLASS_HIST = re.compile(
    r"^class (\S+) endpoints bin (\d+) ps from (-?\d+) ps: ([\d ]+)", re.M
)


def group(c):
    """A flat class's group: where its endpoints' worst paths start and end,
    or that they pass through a block (classify.tcl's S->via:B->E)."""
    if "->via:" in c:
        return "through a block"
    if c == "parent":
        return "parent → parent"
    if "->" not in c:
        return "inside a block"
    s, e = c.split("->")
    if e == PARENT:
        return "block → parent"
    if s == PARENT:
        return "parent → block"
    return "block → block"


def merge(hists):
    """Histograms on the same bin as one."""
    b = hists[0]["bin_ps"]
    lo = min(h["from_ps"] for h in hists)
    hi = max(h["from_ps"] + b * len(h["counts"]) for h in hists)
    counts = [0] * ((hi - lo) // b)
    for h in hists:
        off = (h["from_ps"] - lo) // b
        for i, c in enumerate(h["counts"]):
            counts[off + i] += c
    return {"bin_ps": b, "from_ps": lo, "counts": counts}


def read_flat(text, nowire, old):
    """<parent>_ilm_sta's report with wires and without, as kpi.json keeps it; a
    class's hand-written `what` survives re-reading the same path."""
    hists = {
        m.group(1): {
            "bin_ps": int(m.group(2)),
            "from_ps": int(m.group(3)),
            "counts": [int(c) for c in m.group(4).split()],
        }
        for m in CLASS_HIST.finditer(text)
    }
    logic = {m.group(1): int(m.group(2)) for m in CLASS_WORST.finditer(nowire)}
    classes = {}
    for m in CLASS_WORST.finditer(text):
        c = m.group(1)
        was = old.get("classes", {}).get(c, {})
        same = (was.get("from"), was.get("to")) == (m.group(3), m.group(4))
        classes[c] = {
            "worst_ps": int(m.group(2)),
            "logic_ps": logic.get(c),
            "over_goal": above(hists[c], GOAL_PS),
            "endpoints": sum(hists[c]["counts"]),
            "from": m.group(3),
            "to": m.group(4),
            "what": was.get("what", "") if same else "",
        }
    groups = {}
    for c, h in hists.items():
        groups.setdefault(group(c), []).append(h)
    return {
        "period_ps": int(PERIOD_LINE.search(text).group(1)),
        "logic_ps": int(PERIOD_LINE.search(nowire).group(1)),
        "groups": {g: merge(hs) for g, hs in groups.items()},
        "classes": classes,
    }


def legend(part, hist, worst):
    """A part's legend entry: its worst period, and its endpoints above the goal."""
    head = f"{part}: worst {worst['period_ps']:,} ps, " if worst else f"{part}: "
    return head + f"{above(hist, GOAL_PS):,} above {GOAL_PS:,} ps"


def draw_hist(runs, out, width=HIST_BIN_PS, log=False):
    """Every reg2reg endpoint's period of the last run that recorded
    histograms, stacked: one colour for the parent and one per block, so a
    bar says where the paths at that period are. The run before it that
    recorded histograms is outlined, its total. The mass right of the goal
    line is what remains to be done."""
    with_hist = [r for r in runs if r.get("histograms")]
    # the flat groups only of the last run, never an older run's over it
    flat = [r for r in with_hist[-1:] if r.get("flat")]
    if not with_hist:
        return False
    if flat:
        # the flat timing's groups, the most accurate reading there is
        hists = flat[-1]["flat"]["groups"]
        parts = [g for g in GROUP_COLORS if g in hists]
        worst = {
            g: {
                "period_ps": max(
                    c["worst_ps"]
                    for n, c in flat[-1]["flat"]["classes"].items()
                    if group(n) == g
                )
            }
            for g in parts
        }
        with_hist = []
    else:
        hists = with_hist[-1]["histograms"]
        worst = with_hist[-1].get("worst_paths", {})
        parts = [p for p in ["Top", "parent"] + block_names(runs) if p in hists]
        parts += sorted(set(hists) - set(parts))
    rebinned = {p: rebin(hists[p], width) for p in parts}
    lo = min(min(r) for r in rebinned.values())
    hi = max(max(r) for r in rebinned.values())
    edges = list(range(lo, hi + width, width))

    fig, ax = plt.subplots(figsize=(10, 5))
    bottom = [0] * len(edges)
    for part in parts:
        counts = [rebinned[part].get(e, 0) for e in edges]
        ax.bar(
            edges,
            counts,
            width=width,
            bottom=bottom,
            align="edge",
            color=GROUP_COLORS.get(part)
            or {"parent": "0.3", "Top": "0.1"}.get(part)
            or BLOCK_COLORS.get(part, OTHER_COLOR),
            label=legend(part, hists[part], worst.get(part)),
        )
        bottom = [b + c for b, c in zip(bottom, counts)]
    if len(with_hist) > 1:
        prev = with_hist[-2]["histograms"]
        total = {}
        for h in prev.values():
            for e, c in rebin(h, width).items():
                total[e] = total.get(e, 0) + c
        pe = sorted(total)
        ax.step(
            pe + [pe[-1] + width],
            [total[e] for e in pe] + [total[pe[-1]]],
            where="post",
            color="black",
            lw=0.8,
            label="previous run, all parts",
        )
    ax.axvline(GOAL_PS, color="black", ls=":", lw=1.5)
    ax.axvspan(GOAL_PS, max(hi + width, GOAL_PS + width), color="firebrick", alpha=0.07)
    if log:
        ax.set_yscale("log")
    ax.set_xlim(min(0, lo), max(hi + width, GOAL_PS + width))
    ax.set_xlabel("reg2reg endpoint period: SDC period minus slack (ps)")
    ax.set_ylabel("reg2reg endpoints" + (" (log)" if log else ""))
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    return True


def table(runs):
    """The runs as a markdown table, the numbers the chart draws."""
    start = first_drawn(runs)
    names = block_names(runs)
    head = ["#", "date", "SDC", "design", "Top", "parent", "parent WNS", "floor"]
    head += names + ["peak GB", "change"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for i, r in enumerate(runs):
        blocks = r.get("blocks", {})
        design = f"{design_ps(r):,}"
        wns = parent_wns(r)
        cells = [
            str(i - start + 1) if i >= start else "not drawn",
            r["date"],
            f"{r['sdc_ps']:,}" if "sdc_ps" in r else "",
            ("%s" if measured_all(r) else "≥ %s") % design,
            f"{r['top_ps']:,}" if "top_ps" in r else "",
            f"{r['parent_ps']:,}" if "parent_ps" in r else "",
            f"{wns:+,}" if wns is not None else "",
            f"{r['floor_ps']:,}" if "floor_ps" in r else "",
        ]
        cells += [f"{blocks[n]:,}" if n in blocks else "" for n in names]
        m = r.get("memory_gb")
        cells.append(f"{peak_gb(m):g}" if m else "")
        cells.append(r["note"].replace("|", "\\|"))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def worst_table(runs):
    """Each part's worst reg2reg path of the last run that recorded them,
    with what it is in words."""
    with_worst = [r for r in runs if r.get("worst_paths")]
    if not with_worst:
        return None
    worst = with_worst[-1]["worst_paths"]
    parts = [p for p in ["parent"] + block_names(runs) if p in worst]
    parts += sorted(set(worst) - set(parts))
    lines = ["| part | period | worst reg2reg path | what it is |", "|---|---|---|---|"]
    for part in parts:
        w = worst[part]
        lines.append(
            "| %s | %s | `%s` → `%s` | %s |"
            % (
                part,
                f"{w['period_ps']:,}",
                w["from"],
                w["to"],
                w["what"].replace("|", "\\|"),
            )
        )
    return "\n".join(lines)


def flat_table(runs):
    """The flat timing's classes with endpoints above the goal: how many, the
    worst with wires and with the logic alone, and the worst path in words."""
    flat = [r for r in runs if r.get("flat")]
    if not flat:
        return None
    classes = flat[-1]["flat"]["classes"]
    lines = [
        "| class | endpoints above %s | worst | logic only | worst path | what it is |"
        % f"{GOAL_PS:,}",
        "|---|---|---|---|---|---|",
    ]
    for c, v in sorted(classes.items(), key=lambda kv: -kv[1]["over_goal"]):
        if not v["over_goal"]:
            continue
        name = c.replace("->", " → ").replace(PARENT, "parent")
        lines.append(
            "| %s | %s of %s | %s | %s | `%s` → `%s` | %s |"
            % (
                name,
                f"{v['over_goal']:,}",
                f"{v['endpoints']:,}",
                f"{v['worst_ps']:,}",
                f"{v['logic_ps']:,}" if v["logic_ps"] is not None else "",
                v["from"],
                v["to"],
                v["what"].replace("|", "\\|"),
            )
        )
    return "\n".join(lines)


def flat_flow_table(rows, runs):
    """The flat flows against the hierarchical run each names (`vs_run`,
    numbered as the KPI table numbers them): reg2reg period at global
    route, its worst slack, the die (`die_um`, width and height) and its
    area, the utilization (standard cells and macros over the core), the
    macro placement and whether it was legal,
    each stage's time and peak memory (synthesis where the row has its
    own: the variants that reuse another flow's leave it empty), the
    reg2reg endpoints over the SDC and over the goal where the row
    recorded its histogram, and the worst path."""
    if not rows:
        return None
    start = first_drawn(runs)
    head = ["flow", "date", "die (um)", "mm²", "util", "SDC", "reg2reg period"]
    head += ["WNS", "macros", "legal"]
    head += ["%s h / GB" % s for s in FLAT_FLOW_STAGES]
    head += ["endpoints over SDC / over %s" % f"{GOAL_PS:,}"]
    head += ["worst reg2reg path", "against"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        stages = r.get("stages", {})
        ref = runs[start + r["vs_run"] - 1]
        against = "run %d: parent %s, timed flat %s" % (
            r["vs_run"],
            f"{ref['parent_ps']:,}",
            (
                f"{ref['flat']['period_ps']:,}"
                if ref.get("flat", {}).get("period_ps")
                else "not timed"
            ),
        )
        period = r.get("period_ps")
        die = r.get("die_um")
        cells = [
            "`%s`" % r["flow"],
            r["date"],
            "%s x %s" % (f"{die[0]:,.0f}", f"{die[1]:,.0f}") if die else "",
            "%.2f" % (die[0] * die[1] / 1e6) if die else "",
            "%.2f" % r["utilization"] if "utilization" in r else "",
            f"{r['sdc_ps']:,}",
            (
                f"{period:,}"
                if period is not None
                else "not reached: " + r.get("stopped", "").replace("|", "\\|")
            ),
            f"{r['wns_ps']:+,}" if "wns_ps" in r else "",
            r["macro_placement"],
            r["legal"],
        ]
        for s in FLAT_FLOW_STAGES:
            v = stages.get(s)
            cells.append("%.1f / %g" % (v["minutes"] / 60, v["peak_gb"]) if v else "")
        h = r.get("histogram")
        cells.append(
            "%s / %s"
            % (f"{at_or_over(h, r['sdc_ps']):,}", f"{at_or_over(h, GOAL_PS):,}")
            if h
            else ""
        )
        w = r.get("worst_path")
        cells.append(
            "`%s` → `%s`: %s" % (w["from"], w["to"], w["what"].replace("|", "\\|"))
            if w
            else ""
        )
        cells.append(against)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def total(h):
    """Every endpoint of a histogram."""
    return sum(h["counts"])


def flat_facts_table(rows):
    """What each flat flow that reached a timed stage was: the stage its
    period was read at, the SDC, the library corner and threshold
    voltages, the synthesis, its reg2reg endpoints (all, at or over the
    SDC, at or over the goal) and the tool pins. A field a row does not
    carry is an empty cell: unknown, not zero."""
    rows = [r for r in rows if r.get("period_ps") is not None]
    if not rows:
        return None
    head = ["flow", "stage", "SDC", "period", "WNS", "corner", "VT"]
    head += ["synthesis", "reg2reg endpoints", "at or over SDC"]
    head += ["at or over %s" % f"{GOAL_PS:,}", "ORFS", "OpenROAD", "OpenSTA", "yosys"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        h = r.get("histogram")
        tools = r.get("tools", {})
        cells = [
            "`%s`" % r["flow"],
            r.get("stage", ""),
            f"{r['sdc_ps']:,}",
            f"{r['period_ps']:,}",
            f"{r['wns_ps']:+,}" if "wns_ps" in r else "",
            r.get("corner", ""),
            " ".join(r.get("vt", [])),
            (
                "%s (`%s_synth`)" % (r["synthesis"], r["synth_flow"])
                if "synthesis" in r
                else ""
            ),
            f"{total(h):,}" if h else "",
            f"{at_or_over(h, r['sdc_ps']):,}" if h else "",
            f"{at_or_over(h, GOAL_PS):,}" if h else "",
        ]
        for t in ["orfs", "openroad", "opensta"]:
            cells.append(tools[t][:8] if t in tools else "")
        cells.append(tools.get("yosys", ""))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def flat_instances_table(rows):
    """The instance counts of each flat flow that reached a timed stage,
    one column per flow, one row per count (FLAT_INSTANCE_KEYS). An empty
    cell is a count nobody recorded, not zero."""
    rows = [r for r in rows if r.get("period_ps") is not None and r.get("instances")]
    if not rows:
        return None
    head = ["count"] + ["`%s`" % r["flow"] for r in rows]
    lines = ["| " + " | ".join(head) + " |", "|---|" + "---:|" * len(rows)]
    for key, what in FLAT_INSTANCE_KEYS:
        values = [r["instances"].get(key) for r in rows]
        if all(v is None for v in values):
            continue
        cells = [what] + ["" if v is None else f"{v:,}" for v in values]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def flat_steps_table(rows):
    """Each ORFS step of each flat flow that recorded them (`steps`):
    wall-clock minutes, peak resident memory in GB (the step log's
    kilobytes over 1e6) and CPU, user plus system over wall-clock in
    percent, the average number of busy threads times 100."""
    rows = [r for r in rows if r.get("steps")]
    if not rows:
        return None
    names = []
    for r in rows:
        for s in r["steps"]:
            if s["step"] not in names:
                names.append(s["step"])
    names.sort(key=lambda n: (n == "kpi", n))
    head = ["step"] + ["`%s` min / GB / CPU %%" % r["flow"] for r in rows]
    lines = ["| " + " | ".join(head) + " |", "|---|" + "---:|" * len(rows)]
    for n in names:
        cells = [n]
        for r in rows:
            s = next((s for s in r["steps"] if s["step"] == n), None)
            cells.append(
                "%.1f / %.1f / %s"
                % (s["seconds"] / 60, s["peak_gb"], f"{s['cpu_pct']:,}")
                if s
                else ""
            )
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def draw_flat_hist(rows, out, width=10):
    """Every reg2reg endpoint's period of each flat flow that recorded a
    `histogram`, one outline per flow on a log scale: the tail that sets
    a flow's period is a handful of endpoints beside a bulk of tens of
    thousands a bin, and a linear axis would not show it. The dashed rule
    is the SDC, the dotted one the goal."""
    rows = [r for r in rows if r.get("histogram")]
    if not rows:
        return False
    fig, ax = plt.subplots(figsize=(10, 4.5))
    hi = 0
    for r, color in zip(rows, FLAT_HIST_COLORS):
        h = rebin(r["histogram"], width)
        edges = list(range(min(h), max(h) + width, width))
        counts = [h.get(e, 0) for e in edges]
        hi = max(hi, edges[-1] + width)
        ax.step(
            edges + [edges[-1] + width],
            counts + [counts[-1]],
            where="post",
            color=color,
            lw=1.1,
            label="%s: %s ps, %s at or over %s, %s at or over %s"
            % (
                r["flow"],
                f"{r['period_ps']:,}",
                f"{at_or_over(r['histogram'], r['sdc_ps']):,}",
                f"{r['sdc_ps']:,}",
                f"{at_or_over(r['histogram'], GOAL_PS):,}",
                f"{GOAL_PS:,}",
            ),
        )
    sdc = rows[0]["sdc_ps"]
    ax.axvline(sdc, color="black", ls="--", lw=1.0)
    ax.axvline(GOAL_PS, color="black", ls=":", lw=1.5)
    ax.axvspan(GOAL_PS, max(hi, GOAL_PS + width), color="firebrick", alpha=0.07)
    ax.set_yscale("log")
    ax.set_xlim(0, max(hi, GOAL_PS + width))
    ax.set_xlabel("reg2reg endpoint period: SDC period minus slack (ps)")
    ax.set_ylabel("reg2reg endpoints per %d ps (log)" % width)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.16), fontsize=8, frameon=False)
    fig.savefig(out, dpi=120, bbox_inches="tight")
    return True


def write_table(readme, text, begin=TABLE_BEGIN, end=TABLE_END):
    with open(readme) as f:
        src = f.read()
    block = "%s\n%s\n%s" % (begin, text, end)
    pattern = re.escape(begin) + ".*?" + re.escape(end)
    if not re.search(pattern, src, re.S):
        raise SystemExit("%s: no %s markers" % (readme, begin))
    new = re.sub(pattern, lambda _: block, src, flags=re.S)
    with open(readme, "w") as f:
        f.write(new)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--hist-only",
        action="store_true",
        help="redraw kpi_hist.png alone, to iterate on it",
    )
    ap.add_argument("--bin", type=int, default=HIST_BIN_PS, help="histogram bin, ps")
    ap.add_argument("--log", action="store_true", help="histogram on a log scale")
    ap.add_argument(
        "--histograms",
        nargs="+",
        metavar="PART=KPI_TXT",
        help="record these parts' <part>_kpi.txt histograms in the last run "
        "(the parent's part name is 'parent'), then draw",
    )
    ap.add_argument(
        "--flat",
        nargs=2,
        metavar=("ILM_STA_TXT", "ILM_STA_NOWIRE_TXT"),
        help="record <parent>_ilm_sta.txt and its _nowire twin in the last run, then draw",
    )
    ap.add_argument(
        "--memory",
        metavar="RESOURCES_JSON",
        help="record orfs_schedule's measured resources.json as the last "
        "run's memory, then draw",
    )
    args = ap.parse_args()
    path = os.path.join(HERE, "kpi.json")
    with open(path) as f:
        d = json.load(f)
    if args.flat:
        run = d["runs"][-1]
        with open(args.flat[0]) as f, open(args.flat[1]) as g:
            run["flat"] = read_flat(f.read(), g.read(), run.get("flat", {}))
    if args.memory:
        run = d["runs"][-1]
        with open(args.memory) as f:
            run["memory_gb"], run["memory_peak"] = read_memory(json.load(f))
    if args.histograms or args.flat or args.memory:
        run = d["runs"][-1]
        hists = run.setdefault("histograms", {})
        worst = run.setdefault("worst_paths", {})
        for spec in args.histograms or []:
            part, _, txt = spec.partition("=")
            with open(txt) as f:
                text = f.read()
            hists[part] = read_histogram(text)
            # a hand-written `what` survives re-reading the same path
            old = worst.get(part, {})
            worst[part] = read_worst(text)
            if (old.get("from"), old.get("to")) == (
                worst[part]["from"],
                worst[part]["to"],
            ):
                worst[part]["what"] = old.get("what", "")
        text = json.dumps(d, indent=2, ensure_ascii=False)
        # a histogram's counts on one line, not one line per bin
        text = re.sub(
            r'"counts": \[[\d,\s]*\]',
            lambda m: re.sub(r"\s+", " ", m.group(0))
            .replace("[ ", "[")
            .replace(" ]", "]"),
            text,
        )
        with open(path, "w") as f:
            f.write(text + "\n")
    hist = os.path.join(HERE, "kpi_hist.png")
    if draw_hist(d["runs"], hist, args.bin, args.log):
        print(hist)
    if args.hist_only:
        return
    out = os.path.join(HERE, "kpi.png")
    draw(d["runs"], d["target_ps"], out)
    print(out)
    readme = os.path.join(HERE, "README.md")
    write_table(readme, table(d["runs"]))
    worst = worst_table(d["runs"])
    if worst:
        write_table(readme, worst, WORST_BEGIN, WORST_END)
    history = d.get("memory_history", [])
    mem = os.path.join(HERE, "kpi_memory.png")
    if draw_memory_history(history, mem):
        print(mem)
        write_table(readme, memory_table(history), MEMORY_BEGIN, MEMORY_END)
    flat = flat_table(d["runs"])
    if flat:
        write_table(readme, flat, FLAT_BEGIN, FLAT_END)
    flat_flow = flat_flow_table(d.get("flat_flow", []), d["runs"])
    if flat_flow:
        write_table(readme, flat_flow, FLAT_FLOW_BEGIN, FLAT_FLOW_END)
    for make, begin, end in (
        (flat_facts_table, FLAT_FACTS_BEGIN, FLAT_FACTS_END),
        (flat_instances_table, FLAT_INSTANCES_BEGIN, FLAT_INSTANCES_END),
        (flat_steps_table, FLAT_STEPS_BEGIN, FLAT_STEPS_END),
    ):
        text = make(d.get("flat_flow", []))
        if text:
            write_table(readme, text, begin, end)
    flat_hist = os.path.join(HERE, "kpi_flat_hist.png")
    if draw_flat_hist(d.get("flat_flow", []), flat_hist):
        print(flat_hist)
    print(readme)


if __name__ == "__main__":
    main()
