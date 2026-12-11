"""Two designs equal by register correspondence, proved by yosys's SAT.

miter.py <yosys> <slang.so> <expect: equivalent|different>
         --gold <files...> --gate <files...> [--rename SIDE:REGEX=REPL ...]

Each side is read as the flow reads it (read_slang -D SYNTHESIS, so the
translate pragmas are honoured), with lec_top as its top, then flattened,
its memories mapped to registers and every register cut: what it holds
an input port, its next state an output port (cut()). --rename
maps one side's register names onto the other's, as the surgery moves a
register into a module of its own. The miter of the two cut designs is
proved 0 by SAT over all inputs and all register values: from any state
the two sides agree on, they agree on every output and every next state,
so from reset they agree forever. That is an inductive proof; it needs
the registers to correspond one to one, and fails, naming them, when
they do not.

kepler-formal is the checker the surgery skill names, but its
SystemVerilog frontend refuses upstream's tc_sram (its initial block, and
an asynchronous-reset block that leaves rdata_q unassigned in reset), so
the gold side cannot be read there; yosys reads it as synthesis does.

`expect different` is a negative control: the proof must fail with a
counterexample, not stop for any other reason.
"""

import argparse
import json
import os
import re
import subprocess
import sys

PROVED = "SAT proof finished - no model found: SUCCESS!"
REFUTED = "SAT proof finished - model found: FAIL!"


def run(yosys, script, log):
    r = subprocess.run(
        [yosys, "-l", log, "-p", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    with open(log) as f:
        return r.returncode, f.read() + r.stderr.decode()


def read_side(yosys, plugin, files, out, log):
    """The side, cut at its registers, as yosys JSON."""
    script = "; ".join(
        [
            "plugin -i " + plugin,
            "read_slang -D SYNTHESIS --top lec_top " + " ".join(files),
            "hierarchy -top lec_top",
            "proc",
            "flatten",
            "memory -nomap",
            "memory_map",
            "opt_clean",
            "dffunmap",
            "opt_clean",
            "write_json " + out,
        ]
    )
    code, text = run(yosys, script, log)
    if code != 0:
        sys.exit("miter: reading %s failed:\n%s" % (files, text[-3000:]))


def register_name(netnames, bits):
    """The name of the net a register drives: public if it has one."""
    hidden = None
    for name, net in sorted(netnames.items()):
        if net["bits"] != bits:
            continue
        if not net.get("hide_name"):
            return name
        hidden = hidden or name
    if hidden is None:
        sys.exit("miter: a register drives no named net")
    return hidden.replace("$driver$", "")


def cut(path, rules, out):
    """The design at `path` cut at its registers, ports renamed by `rules`.

    Every $dff becomes an input port, <net>.q, for what it holds and an
    output port, <net>.d, for its next state, named after the net it
    drives. Returns the port names.
    """
    with open(path) as f:
        design = json.load(f)
    module = design["modules"]["lec_top"]
    ports = dict(module["ports"])
    cells = {}
    for name, cell in module["cells"].items():
        if cell["type"] not in ("$dff", "$adff", "$aldff"):
            if cell["type"].startswith("$") and "ff" in cell["type"]:
                sys.exit(
                    "miter: %s is a %s, not a $dff, $adff or $aldff"
                    % (name, cell["type"])
                )
            cells[name] = cell
            continue
        conn = cell["connections"]
        reg = register_name(module["netnames"], conn["Q"])
        ports[reg + ".q"] = {"direction": "input", "bits": conn["Q"]}
        ports[reg + ".d"] = {"direction": "output", "bits": conn["D"]}
        if cell["type"] == "$adff":
            # The asynchronous reset: its signal compared as a next state,
            # its polarity and value as part of the register's name.
            params = cell["parameters"]
            tag = ".arst_%s_%s" % (params["ARST_POLARITY"], params["ARST_VALUE"])
            ports[reg + tag] = {"direction": "output", "bits": conn["ARST"]}
        if cell["type"] == "$aldff":
            # The asynchronous load (slang's lowering of an asynchronous
            # reset): its enable and data compared as next states.
            tag = ".aload_%s" % cell["parameters"]["ALOAD_POLARITY"]
            ports[reg + tag] = {"direction": "output", "bits": conn["ALOAD"]}
            ports[reg + ".ad"] = {"direction": "output", "bits": conn["AD"]}
    module["cells"] = cells
    renamed = {}
    for name, port in ports.items():
        new = name
        for pattern, repl in rules:
            new = re.sub(pattern, repl, new)
        if new in renamed:
            sys.exit("miter: two ports named %s" % new)
        renamed[new] = port
    module["ports"] = renamed
    with open(out, "w") as f:
        json.dump(design, f)
    return set(renamed)


def restrict(path, keep):
    """Drop the ports of the JSON at `path` that are not in `keep`."""
    with open(path) as f:
        design = json.load(f)
    module = design["modules"]["lec_top"]
    module["ports"] = {n: p for n, p in module["ports"].items() if n in keep}
    with open(path, "w") as f:
        json.dump(design, f)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("yosys")
    parser.add_argument("plugin")
    parser.add_argument("expect", choices=["equivalent", "different"])
    parser.add_argument("--gold", nargs="+", required=True)
    parser.add_argument("--gate", nargs="+", required=True)
    parser.add_argument("--rename", action="append", default=[])
    args = parser.parse_args()

    rules = {"gold": [], "gate": []}
    for rule in args.rename:
        side, rest = rule.split(":", 1)
        pattern, repl = rest.split("=", 1)
        rules[side].append((pattern, repl))

    # A test's own outputs directory: the logs stay with the test.
    workdir = os.environ.get("TEST_UNDECLARED_OUTPUTS_DIR") or os.environ["TEST_TMPDIR"]
    names = {}
    for side, files in (("gold", args.gold), ("gate", args.gate)):
        read = os.path.join(workdir, side + "_read.json")
        read_side(
            args.yosys, args.plugin, files, read, os.path.join(workdir, side + ".log")
        )
        names[side] = cut(read, rules[side], os.path.join(workdir, side + ".json"))
    if names["gold"] != names["gate"] and args.expect == "different":
        # A control may lack registers the reference has (the techno cut
        # as upstream has it is empty): what one side alone holds is left
        # free and unchecked, and the difference must show at a port both
        # sides have.
        common = names["gold"] & names["gate"]
        for side in ("gold", "gate"):
            restrict(os.path.join(workdir, side + ".json"), common)
            names[side] = common
    if names["gold"] != names["gate"]:
        sys.exit(
            "miter: the registers do not correspond:\n  gold only: %s\n  gate only: %s"
            % (
                sorted(names["gold"] - names["gate"]),
                sorted(names["gate"] - names["gold"]),
            )
        )

    script = "; ".join(
        [
            "read_json " + os.path.join(workdir, "gold.json"),
            "rename lec_top gold",
            "read_json " + os.path.join(workdir, "gate.json"),
            "rename lec_top gate",
            "miter -equiv -flatten -make_outputs gold gate miter",
            "hierarchy -top miter",
            "sat -prove trigger 0 -show-ports miter",
        ]
    )
    code, text = run(args.yosys, script, os.path.join(workdir, "miter.log"))
    proved = PROVED in text
    refuted = REFUTED in text
    if code != 0 or proved == refuted:
        sys.exit("miter: no verdict:\n" + text[-3000:])
    if args.expect == "equivalent" and not proved:
        sys.exit("miter: the designs differ:\n" + text[-3000:])
    if args.expect == "different" and not refuted:
        sys.exit("miter: the control was not caught:\n" + text[-1500:])
    print(
        "miter: %d ports and register cuts, %s, as expected"
        % (len(names["gold"]), "proved" if proved else "refuted")
    )


if __name__ == "__main__":
    main()
