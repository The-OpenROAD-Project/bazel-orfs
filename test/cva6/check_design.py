"""What the CVA6 study's flow is meant to build, checked.

check_design.py sdc <constraints.sdc>
check_design.py synth <synth outputs...>

sdc: one clock, core_clock on clk_i at 1000 ps; the boundary written as
set_max_delay targets through the platform constraints.sdc; no input or
output delay and no exception (only reg2reg paths can fail closure).

synth: the RAMs became the macros intended, the eight RAMs of a 2 KiB
2-way I-cache and a cv-hpdcache D-cache in four shapes, two instances
each, and nothing else did; the netlist's ports are cv32a60x's: a 32-bit
hart id, and rvfi_probes_o kept as upstream has it.
"""

import argparse
import json
import os
import re
import sys

PERIOD_PS = 1000

# master -> (rows, bits, instances)
MACROS = {
    "hpdcache_sram_1rw": (64, 28, 2),
    "hpdcache_sram_wbyteenable_1rw": (128, 64, 2),
    "tc_sram_array_64x256": (64, 256, 2),
    "tc_sram_array_64x25": (64, 25, 2),
}

FORBIDDEN_SDC = [
    "set_input_delay",
    "set_output_delay",
    "set_false_path",
    "set_multicycle_path",
    "set_clock_uncertainty",
]


def strip_comments(text):
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def check_sdc(text):
    """Problems with the study's SDC, an empty list when there are none."""
    body = strip_comments(text)
    problems = []
    settings = dict(re.findall(r"^\s*set\s+(\w+)\s+(\S+)\s*$", body, re.M))
    if settings.get("clk_port_name") != "clk_i":
        problems.append("the clock is not on clk_i")
    if settings.get("clk_period") != str(PERIOD_PS):
        problems.append("clk_period is not %d" % PERIOD_PS)
    for name, fraction in (
        ("in2reg_max", "0.8"),
        ("reg2out_max", "0.8"),
        ("in2out_max", "0.6"),
    ):
        want = "[expr { $clk_period * %s }]" % fraction
        if not re.search(
            r"^\s*set\s+%s\s+%s\s*$" % (name, re.escape(want)), body, re.M
        ):
            problems.append("%s is not %s of the period" % (name, fraction))
    if not re.search(r"source\s+\$::env\(PLATFORM_DIR\)/constraints\.sdc", body):
        problems.append("the platform constraints.sdc is not sourced")
    for command in FORBIDDEN_SDC:
        if command in body:
            problems.append(command + " is used")
    return problems


def macro_instances(netlist):
    """master -> instance count, for the masters in MACROS."""
    counts = {m: 0 for m in MACROS}
    pattern = re.compile(r"^\s*(\S+)\s+\\?\S+\s*\(\s*$", re.M)
    for master in pattern.findall(netlist):
        if master in counts:
            counts[master] += 1
    return counts


def port_width(netlist, direction, name):
    m = re.search(
        r"^\s*%s\s+(?:\[(\d+):(\d+)\]\s+)?%s\s*;" % (direction, re.escape(name)),
        netlist,
        re.M,
    )
    if not m:
        return 0
    if m.group(1) is None:
        return 1
    return abs(int(m.group(1)) - int(m.group(2))) + 1


def check_synth(memories, netlist):
    """Problems with synthesis's memories and netlist."""
    problems = []
    fakeram = {
        m["name"]: (m["rows"], m["bits"])
        for m in memories["memories"]
        if m.get("kind") == "fakeram"
    }
    want = {name: shape[:2] for name, shape in MACROS.items()}
    if fakeram != want:
        problems.append("fakeram macros %s, expected %s" % (fakeram, want))
    counts = macro_instances(netlist)
    for master, (_, _, n) in MACROS.items():
        if counts[master] != n:
            problems.append(
                "%d instances of %s, expected %d" % (counts[master], master, n)
            )
    if port_width(netlist, "input", "hart_id_i") != 32:
        problems.append("hart_id_i is not 32 bits: not a 32-bit configuration")
    if port_width(netlist, "output", "rvfi_probes_o") == 0:
        problems.append("rvfi_probes_o is gone; upstream has it")
    return problems


def pick(paths, basename):
    found = [p for p in paths if os.path.basename(p) == basename]
    if len(found) != 1:
        sys.exit("check_design: %d files named %s" % (len(found), basename))
    return found[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=["sdc", "synth"])
    parser.add_argument("paths", nargs="+")
    args = parser.parse_args()
    if args.what == "sdc":
        with open(args.paths[0]) as f:
            problems = check_sdc(f.read())
    else:
        with open(pick(args.paths, "memories.json")) as f:
            memories = json.load(f)
        with open(pick(args.paths, "1_2_yosys.v")) as f:
            netlist = f.read()
        problems = check_synth(memories, netlist)
    for problem in problems:
        print("check_design: " + problem, file=sys.stderr)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
