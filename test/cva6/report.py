"""The study's tables, written from results/cva6.json (harvest.py).

report.py <results.json> [--csv]

Markdown for the pull request's body, or with --csv the raw numbers, one
row per (stage, metric). A number the results do not hold reads "not
yet measured"; with no results file at all the report stops and says to
run the build first.

Period is the SDC period minus the reg2reg group's worst slack: only a
register-to-register path can fail timing closure. The in2reg, reg2out
and in2out groups are optimization targets set by set_max_delay, their
slack reported against those targets, not as closure.
"""

import argparse
import csv
import io
import json
import os
import re
import sys

NOT_MEASURED = "not yet measured"
STAGE_ORDER = ["synth", "floorplan", "place", "cts", "grt", "route", "final"]
GROUPS = ["reg2reg", "in2reg", "reg2out", "in2out"]
# The SDC's boundary targets, as fractions of the period (constraints.sdc).
TARGETS = {"in2reg": 0.8, "reg2out": 0.8, "in2out": 0.6}
POWER_GROUPS = ["Sequential", "Combinational", "Clock", "Macro", "Pad", "Total"]


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def number(value, fmt="{:,.0f}"):
    if value is None or value == "none":
        return NOT_MEASURED
    return fmt.format(float(value))


def period_ps(probe):
    """SDC period minus reg2reg worst slack, or None."""
    if not probe:
        return None
    ws = probe.get("setup_ws_reg2reg")
    if ws is None or ws == "none":
        return None
    return float(probe["period_ps"]) - float(ws)


def power(report_text):
    """{group: (internal, switching, leakage, total)} in watts."""
    groups = {}
    for line in (report_text or "").splitlines():
        fields = line.split()
        if len(fields) >= 5 and fields[0] in POWER_GROUPS:
            try:
                groups[fields[0]] = tuple(float(x) for x in fields[1:5])
            except ValueError:
                continue
    return groups


def check_setup_counts(text):
    """check_setup's warnings: [(count, what)]."""
    return [
        (int(n), what)
        for n, what in re.findall(r"There (?:is|are) (\d+) ([^.]+)\.", text or "")
    ]


def stage_times(steps):
    """{stage: (seconds, peak MB)}: the steps' times summed, peaks maxed."""
    stages = {}
    for step in steps.values():
        seconds, peak = stages.get(step["stage"], (0.0, 0.0))
        stages[step["stage"]] = (
            seconds + step["elapsed_s"],
            max(peak, step["peak_mb"]),
        )
    return stages


def minutes(seconds):
    return "{:.1f}".format(seconds / 60.0)


def section_period(results):
    probes = results.get("probes", {})
    rows = []
    for stage, stem in (("grt", "5_1_grt"), ("final", "6_final")):
        probe = probes.get(stem)
        period = period_ps(probe)
        rows.append(
            [
                stage,
                number(probe and probe.get("period_ps")),
                number(probe and probe.get("setup_ws_reg2reg"), "{:,.1f}"),
                number(period, "{:,.1f}"),
                number(period and 1e6 / period, "{:,.0f}"),
            ]
        )
    return "### Period\n\n" + table(
        ["stage", "SDC period (ps)", "reg2reg WNS (ps)", "period (ps)", "MHz"], rows
    )


def section_boundary(results):
    probes = results.get("probes", {})
    rows = []
    for group in ["in2reg", "reg2out", "in2out"]:
        row = [group]
        for stem in ("5_1_grt", "6_final"):
            probe = probes.get(stem)
            target = None
            if probe:
                target = float(probe["period_ps"]) * TARGETS[group]
            row += [
                number(target),
                number(probe and probe.get("setup_ws_" + group), "{:,.1f}"),
            ]
        rows.append(row)
    return "### Boundary groups: optimization targets, not closure\n\n" + table(
        [
            "group",
            "grt target (ps)",
            "grt worst slack (ps)",
            "final target (ps)",
            "final worst slack (ps)",
        ],
        rows,
    )


def section_hold_area(results):
    probe = results.get("probes", {}).get("6_final")
    rows = [
        ["worst hold slack (ps)", number(probe and probe.get("hold_ws"), "{:,.1f}")],
        ["setup TNS (ps)", number(probe and probe.get("setup_tns"), "{:,.0f}")],
        ["die area (um²)", number(probe and probe.get("die_area_um2"), "{:,.0f}")],
        ["core area (um²)", number(probe and probe.get("core_area_um2"), "{:,.0f}")],
        [
            "standard-cell area (um²)",
            number(probe and probe.get("std_cell_area_um2"), "{:,.0f}"),
        ],
        ["macro area (um²)", number(probe and probe.get("macro_area_um2"), "{:,.0f}")],
        ["standard cells", number(probe and probe.get("std_cells"))],
        ["flip-flops", number(probe and probe.get("flops"))],
        ["buffers", number(probe and probe.get("buffers"))],
        ["inverters", number(probe and probe.get("inverters"))],
        ["macros", number(probe and probe.get("macros"))],
    ]
    if probe:
        core = probe.get("core_area_um2")
        used = probe.get("std_cell_area_um2", 0) + probe.get("macro_area_um2", 0)
        if core:
            rows.append(["core utilization (%)", "{:.1f}".format(100.0 * used / core)])
    return "### Hold, area and counts (final)\n\n" + table(["metric", "value"], rows)


def section_power(results):
    probe = results.get("probes", {}).get("6_final")
    groups = power(probe and probe.get("power_report"))
    if not groups:
        return "### Power (final)\n\n" + NOT_MEASURED
    rows = [
        [g] + ["{:.3f}".format(v * 1e3) for v in groups[g]]
        for g in POWER_GROUPS
        if g in groups
    ]
    return "### Power (final, vectorless: OpenSTA's default activity)\n\n" + table(
        ["group", "internal (mW)", "switching (mW)", "leakage (mW)", "total (mW)"], rows
    )


def section_routability(results):
    rows = [
        ["global route overflow", number(results.get("grt_overflow"))],
        ["global route wirelength (um)", number(results.get("grt_wirelength_um"))],
        ["detailed route violations", number(results.get("drc_violations"))],
    ]
    return "### Routability\n\n" + table(["metric", "value"], rows)


def section_coverage(results):
    lines = ["### Timing coverage (check_setup)"]
    for stem in ("5_1_grt", "6_final"):
        probe = results.get("probes", {}).get(stem)
        if not probe:
            lines.append("- %s: %s" % (stem, NOT_MEASURED))
            continue
        counts = check_setup_counts(probe.get("check_setup"))
        if counts:
            text = "; ".join("%d %s" % c for c in counts)
        else:
            text = "no warnings"
        lines.append("- %s: %s" % (stem, text))
    return "\n".join(lines)


def section_runtime(results):
    stages = stage_times(results.get("steps", {}))
    rows = []
    total = 0.0
    for stage in STAGE_ORDER:
        if stage in stages:
            seconds, peak = stages[stage]
            total += seconds
            rows.append([stage, minutes(seconds), "{:.1f}".format(peak / 1024.0)])
        else:
            rows.append([stage, NOT_MEASURED, NOT_MEASURED])
    rows.append(["**total**", "**%s**" % minutes(total), ""])
    return "### Runtime and peak memory per stage\n\n" + table(
        ["stage", "wall (min)", "peak memory (GB)"], rows
    )


def section_run(results):
    run = results.get("run")
    if not run:
        return "### Run\n\n" + NOT_MEASURED
    rows = [
        ["bazel-orfs commit built", "`%s`" % run["bazel_orfs_commit"]],
        ["started", run["started"]],
        ["executor", run["executor"]],
        ["1-minute load average at start", "{:.2f}".format(run["loadavg_at_start"])],
    ]
    return "### Run\n\n" + table(["", ""], rows)


def markdown(results):
    return (
        "\n\n".join(
            [
                section_run(results),
                section_period(results),
                section_boundary(results),
                section_coverage(results),
                section_hold_area(results),
                section_power(results),
                section_routability(results),
                section_runtime(results),
            ]
        )
        + "\n"
    )


def csv_rows(results):
    rows = []
    for step, data in sorted(results.get("steps", {}).items()):
        rows.append([data["stage"], step + ".elapsed_s", data["elapsed_s"]])
        rows.append([data["stage"], step + ".peak_mb", round(data["peak_mb"], 1)])
    for stem, probe in sorted(results.get("probes", {}).items()):
        for key, value in sorted(probe.items()):
            if isinstance(value, (int, float)):
                rows.append([stem, key, value])
        period = period_ps(probe)
        if period is not None:
            rows.append([stem, "period_ps", round(period, 1)])
        for group, values in sorted(power(probe.get("power_report")).items()):
            rows.append([stem, "power_total_w." + group, values[3]])
    for key in ("grt_overflow", "grt_wirelength_um", "drc_violations"):
        if key in results:
            rows.append(["route", key, results[key]])
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("results")
    parser.add_argument("--csv", action="store_true")
    args = parser.parse_args()
    path = args.results
    if not os.path.isabs(path) and "BUILD_WORKSPACE_DIRECTORY" in os.environ:
        path = os.path.join(os.environ["BUILD_WORKSPACE_DIRECTORY"], path)
    if not os.path.exists(path):
        sys.exit("report: no %s; run the build and harvest.py first" % path)
    with open(path) as f:
        results = json.load(f)
    if args.csv:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["stage", "metric", "value"])
        writer.writerows(csv_rows(results))
        sys.stdout.write(out.getvalue())
    else:
        sys.stdout.write(markdown(results))


if __name__ == "__main__":
    main()
