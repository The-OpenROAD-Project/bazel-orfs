"""The study's raw numbers, out of a build's logs and probes, as one JSON file.

harvest.py --out <results/cva6.json> [--run <run.json>] <files...>

<files> are what the flow and the probes wrote: every stage's logs, and
the grt and final probes (probe.tcl, JSON lines). Each log's ORFS footer
gives its elapsed time and peak memory; the global route log its
overflow, the detailed route log its violation count. A log listed twice
(stages carry their inputs' logs) counts once. run.json, written by the
build script, says when, where and how the build ran.

A number a file does not hold is left out, never filled in: report.py
says "not yet measured" for it.
"""

import argparse
import json
import os
import re
import sys

ELAPSED = re.compile(
    r"Elapsed time: (?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\[h:\]min:sec\."
    r".*Peak memory: (\d+)KB"
)
# GRT's congestion report ends with a Total row: resource, demand, usage,
# then the largest horizontal and vertical overflow and the total.
GRT_TOTAL = re.compile(
    r"^(?:\[\s*[\d.]+\]\s*)?Total\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\d+)\s*/\s*(\d+)\s*/\s*(\d+)",
    re.M,
)
DRT_VIOLATIONS = re.compile(r"Number of violations = (\d+)")
GRT_WIRELENGTH = re.compile(r"GRT-0018\] Total wirelength: ([\d.]+) um")

# The stage a log belongs to, by its name.
STAGES = [
    ("synth", re.compile(r"^(memories_extract|1_)")),
    ("floorplan", re.compile(r"^2_")),
    ("place", re.compile(r"^3_")),
    ("cts", re.compile(r"^4_")),
    ("grt", re.compile(r"^5_1_")),
    ("route", re.compile(r"^5_[23]_")),
    ("final", re.compile(r"^6_")),
]


def stage_of(step):
    for stage, pattern in STAGES:
        if pattern.search(step):
            return stage
    return None


def footer(text):
    """(seconds, peak MB) of a log's last ORFS footer, or None."""
    found = ELAPSED.findall(text)
    if not found:
        return None
    hours, minutes, seconds, peak_kb = found[-1]
    elapsed = int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds)
    return elapsed, int(peak_kb) / 1024.0


def grt_overflow(text):
    """GRT's final total overflow, the last Total row of its report."""
    rows = GRT_TOTAL.findall(text)
    if not rows:
        return None
    return int(rows[-1][5])


def drt_violations(text):
    """Detailed route's violation count after its last iteration."""
    found = DRT_VIOLATIONS.findall(text)
    return int(found[-1]) if found else None


def read_probe(path):
    values = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                values[item["key"]] = item["value"]
    return values


def harvest(paths):
    result = {"steps": {}, "probes": {}}
    seen = set()
    for path in paths:
        base = os.path.basename(path)
        if base in seen:
            continue
        seen.add(base)
        if base.endswith("_probe.jsonl"):
            probe = read_probe(path)
            result["probes"][probe["stage"]] = probe
            continue
        if not base.endswith(".log"):
            continue
        step = base[: -len(".log")]
        stage = stage_of(step)
        if stage is None:
            continue
        with open(path, errors="replace") as f:
            text = f.read()
        measured = footer(text)
        if measured is not None:
            result["steps"][step] = {
                "stage": stage,
                "elapsed_s": measured[0],
                "peak_mb": measured[1],
            }
        if step.startswith("5_1_grt"):
            overflow = grt_overflow(text)
            if overflow is not None:
                result["grt_overflow"] = overflow
            wirelength = GRT_WIRELENGTH.findall(text)
            if wirelength:
                result["grt_wirelength_um"] = float(wirelength[-1])
        if step.startswith("5_2_route"):
            violations = drt_violations(text)
            if violations is not None:
                result["drc_violations"] = violations
    return result


def in_workspace(path):
    """A relative path, under `bazelisk run`, is the workspace's."""
    if not os.path.isabs(path) and "BUILD_WORKSPACE_DIRECTORY" in os.environ:
        return os.path.join(os.environ["BUILD_WORKSPACE_DIRECTORY"], path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--run")
    parser.add_argument("paths", nargs="+")
    args = parser.parse_args()
    result = harvest(args.paths)
    if not result["steps"]:
        sys.exit("harvest: no stage log with an ORFS footer among the inputs")
    if args.run:
        with open(in_workspace(args.run)) as f:
            result["run"] = json.load(f)
    with open(in_workspace(args.out), "w") as f:
        json.dump(result, f, indent=1, sort_keys=True)
        f.write("\n")
    print(
        "harvest: %d steps, probes %s -> %s"
        % (len(result["steps"]), sorted(result["probes"]), args.out)
    )


if __name__ == "__main__":
    main()
