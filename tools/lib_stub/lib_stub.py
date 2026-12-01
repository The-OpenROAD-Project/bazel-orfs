"""A stub of a liberty file, for stages that time no paths.

Keeps the header, the types and templates, the cells, buses, bundles,
pins and every simple attribute (direction, capacitance, max_capacitance,
max_transition, area, ...), and the timing groups that make a pin a
register's: the checks (setup, hold, recovery, removal, minimum pulse
width and period, skew, non-sequential), the clock-to-output arcs
(rising_edge, falling_edge, clear, preset) and every other timing_type
that is not combinational. OpenSTA's all_registers and the SDC
exceptions written over it see the macro as the full model does.

Of a pin's combinational arcs (timing_type combinational*, or none,
which liberty reads as combinational) it keeps the first of each
timing_type: a timing model drives an output pin with one driver, so every
arc into the pin has the same transition and load slope, and one arc gives
repair_design the pin's drive. Drops the rest, one per input in a
pin's fan-in cone, and the power and current groups: the bulk of a macro's
timing model.

A line-oriented filter on brace depth, braces in strings not counted: the
liberty a timing model is written as opens every group on its header line.
A dropped group that does not, or braces that do not balance, are refused
rather than stubbed wrong.
"""

import argparse
import gzip
import re
import sys

DROPPED_GROUPS = (
    "internal_power",
    "leakage_power",
    "leakage_current",
    "dynamic_current",
    "intrinsic_parasitic",
    "receiver_capacitance",
    "output_current_rise",
    "output_current_fall",
    "ccsn_first_stage",
    "ccsn_last_stage",
)

_STRING = re.compile(rb'"[^"]*"')
_DROP = re.compile(
    rb"^\s*(" + b"|".join(g.encode() for g in DROPPED_GROUPS) + rb")\s*\("
)
_TIMING = re.compile(rb"^\s*timing\s*\(")
_TIMING_TYPE = re.compile(rb'^\s*timing_type\s*:\s*"?([A-Za-z_]+)')


def _combinational(group):
    """A buffered timing group's timing_type if it is a combinational arc."""
    for line in group:
        match = _TIMING_TYPE.match(line)
        if match:
            kind = match.group(1)
            return kind if kind.startswith(b"combinational") else None
    return b"combinational"


def stub(src, dst):
    """Copies src to dst without the dropped groups; returns lines dropped."""
    depth = 0
    skip_at = None
    timing_at = None
    timing = []
    kept_at = None
    kept = set()
    dropped = 0
    for number, line in enumerate(src, 1):
        if b"{" in line or b"}" in line:
            braces = _STRING.sub(b"", line) if b'"' in line else line
            opens = braces.count(b"{")
            delta = opens - braces.count(b"}")
        else:
            opens = delta = 0
        if skip_at is None and timing_at is None:
            if _DROP.match(line):
                if not opens:
                    raise ValueError(
                        "line %d: a dropped group opens on a later line" % number
                    )
                skip_at = depth
            elif _TIMING.match(line):
                if not opens:
                    raise ValueError(
                        "line %d: a timing group opens on a later line" % number
                    )
                timing_at = depth
        if skip_at is not None:
            dropped += 1
        elif timing_at is not None:
            timing.append(line)
        else:
            dst.write(line)
        depth += delta
        if depth < 0:
            raise ValueError("line %d: unbalanced '}'" % number)
        if skip_at is not None and depth <= skip_at:
            skip_at = None
        if timing_at is not None and depth <= timing_at:
            kind = _combinational(timing)
            if kind is not None and kept_at != timing_at:
                kept_at = timing_at
                kept = set()
            if kind is None or kind not in kept:
                dst.writelines(timing)
                if kind is not None:
                    kept.add(kind)
            else:
                dropped += len(timing)
            timing_at = None
            timing = []
        if kept_at is not None and depth < kept_at:
            kept_at = None
    if depth != 0:
        raise ValueError("unbalanced braces at the end of the file")
    return dropped


def _open(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rb")
    return open(path, "rb", buffering=1 << 24)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("src", help="liberty file, .lib or .lib.gz")
    parser.add_argument("dst", help="the stub, plain text")
    args = parser.parse_args(argv)
    with _open(args.src) as src, open(args.dst, "wb", buffering=1 << 24) as dst:
        stub(src, dst)


if __name__ == "__main__":
    sys.exit(main())
