"""A pins-only stub of a liberty file, for stages that do no timing.

Keeps the header, the types and templates, the cells, buses, bundles,
pins and every simple attribute (direction, capacitance, max_capacitance,
max_transition, area, ...); drops the timing and power groups, which are
the bulk of a macro's timing model.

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
    "timing",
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


def stub(src, dst):
    """Copies src to dst without the dropped groups; returns lines dropped."""
    depth = 0
    skip_at = None
    dropped = 0
    for number, line in enumerate(src, 1):
        if b"{" in line or b"}" in line:
            braces = _STRING.sub(b"", line) if b'"' in line else line
            opens = braces.count(b"{")
            delta = opens - braces.count(b"}")
        else:
            opens = delta = 0
        if skip_at is None and _DROP.match(line):
            if not opens:
                raise ValueError(
                    "line %d: a dropped group opens on a later line" % number
                )
            skip_at = depth
        if skip_at is None:
            dst.write(line)
        else:
            dropped += 1
        depth += delta
        if depth < 0:
            raise ValueError("line %d: unbalanced '}'" % number)
        if skip_at is not None and depth <= skip_at:
            skip_at = None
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
