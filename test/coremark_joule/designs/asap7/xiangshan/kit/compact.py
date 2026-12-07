"""The kit's flat floorplan compacted onto the smallest die a utilization
allows.

The kit's flat floorplan (flat_macros.py) puts every block's macros where
the block's own run put them, on the planned parent's die, which leaves
the tile at a utilization of about 0.35. This keeps each block's macros
in their relative positions and shrinks the rest around them:

- each block gets a region of its macro area plus its standard-cell area
  at the flow's PLACE_DENSITY, square unless the macros need more of one
  axis (the stretches between them keep at least MIN_KEEP of their
  length in the block), and its macros are squeezed into it as snapshot.py's squeeze()
  does (only the stretches no macro covers shrink);
- the blocks keep the plan's two rows, the plan's order within a row,
  abutting, no channel between them: the bottom row on the core's bottom
  edge, the top row on its top edge, each centred, or else to the left
  or the right where that lets the rest fit;
- the parent's register files sit between the rows, each on the bottom
  row's skyline, clear of the top row and of each other, as near as fits
  to where the plan put it, scaled;
- the core is (standard cells + macros) / utilization, as square as the
  rows and the register files allow.

  python3 compact.py --utilization 0.6 --density 0.65 --margin 2 --site "0.054 0.27" \
      --plan-core "x0 y0 x1 y1" --flat-cells <cells.txt> \
      --block <Block>,<x_um>,<y_um>,<side_um>,<macros.csv>,<cells.txt> ... \
      --regfile <instance>,<x_um>,<y_um>,<w_um>,<h_um> ... \
      --out <macros.tcl> --arguments <floorplan.json> --report <report.txt>

macros.csv is block_macros.tcl's output, cells.txt block_cells.tcl's;
side_um is the block's side in the plan; --flat-cells is block_cells.tcl's
output on the flat netlist, whose standard-cell area sets the die. A
block's own standard-cell area sizes only its region. macros.tcl is
flat_macros.py's format, for flat_kit_place.tcl; floorplan.json gives DIE_AREA and
CORE_AREA to the floorplan. Stops when the rows and the register files cannot fit
the core, when the standard cells would fill the core's free area beyond
the density, and on overlapping macros or a macro outside the core.
"""

import argparse
import json
import math
import sys

from flat_macros import read_block
from snapshot import overlaps, squeeze


def covered(intervals):
    """Length of an axis that the intervals cover."""
    total, end = 0.0, None
    for lo, hi in sorted(intervals):
        if end is None or lo > end:
            total += hi - lo
            end = hi
        elif hi > end:
            total += hi - end
            end = hi
    return total


# the least share of a block's own stretches between macros that its
# region keeps: room for the cells and the wires at a macro's pins
MIN_KEEP = 0.25


def region(macros, std_um2, density, die):
    """(w, h) of a block's region: its macros plus its standard cells at
    the density, square unless the macros cover so much of an axis that
    the stretches between them would shrink below MIN_KEEP of the
    block's own (die, the block's outline)."""
    area = sum(
        (m["box"][2] - m["box"][0]) * (m["box"][3] - m["box"][1]) for m in macros
    )
    need = area + std_um2 / density
    cx = covered([(m["box"][0], m["box"][2]) for m in macros])
    cy = covered([(m["box"][1], m["box"][3]) for m in macros])
    mx = cx + MIN_KEEP * (die[2] - die[0] - cx)
    my = cy + MIN_KEEP * (die[3] - die[1] - cy)
    w = h = math.sqrt(need)
    if w < mx:
        w, h = mx, need / mx
    if h < my:
        h, w = my, max(need / my, mx)
    return w, h


def place_block(name, origin, size, die, macros):
    """The block's macros squeezed from its own die into a region of
    size at origin."""
    bw, bh = die[2] - die[0], die[3] - die[1]
    fx, _ = squeeze(
        [(m["box"][0] - die[0], m["box"][2] - die[0]) for m in macros], bw, size[0]
    )
    fy, _ = squeeze(
        [(m["box"][1] - die[1], m["box"][3] - die[1]) for m in macros], bh, size[1]
    )
    out = []
    for m in macros:
        x0, y0, x1, y1 = m["box"]
        lx, ly = fx(x0 - die[0]), fy(y0 - die[1])
        out.append(
            {
                "block": name,
                "name": m["name"],
                "master": m["master"],
                "orient": m["orient"],
                "box": [
                    round(origin[0] + lx, 4),
                    round(origin[1] + ly, 4),
                    round(origin[0] + lx + x1 - x0, 4),
                    round(origin[1] + ly + y1 - y0, 4),
                ],
            }
        )
    return out


# rows aligned to the core's left edge, centred or to its right edge
ALIGNS = (0.5, 0.0, 1.0)

# core widths tried, from the widest row up to the square and beyond
WIDTH_STEPS = 200


def row_spans(row, x0, width, align):
    """[(x0, x1, h)] of a row's blocks, abutting in order, aligned in a
    core of width starting at x0."""
    x = x0 + (width - sum(b["size"][0] for b in row)) * align
    spans = []
    for b in row:
        spans.append((x, x + b["size"][0], b["size"][1]))
        x += b["size"][0]
    return spans


def height_over(spans, x0, x1):
    """The tallest of spans over [x0, x1], 0 where none is."""
    return max([h for a, b, h in spans if a < x1 and x0 < b] or [0.0])


def place_regfiles(regfiles, bottom, top, core, want):
    """{name: (x, y)}: each register file between the rows, on the bottom
    row's skyline, clear of the top row and the other register files, at
    the feasible x nearest want[name]; None when one does not fit. The
    tallest are placed first."""
    cx0, cy0, cx1, cy1 = core
    edges = sorted({cx0, cx1} | {e for a, b, _ in bottom + top for e in (a, b)})
    done = {}
    for r in sorted(regfiles, key=lambda r: -r["h"]):
        w, h = r["w"], r["h"]
        cands = {want[r["name"]]} | {e for e in edges} | {e - w for e in edges}
        cands |= {x for x0, y0, x1, y1 in done.values() for x in (x1, x0 - w)}
        best = None
        for x in sorted(cands):
            # on the 0.1 nm grid the floorplan is written in, inside the core
            x = min(
                max(math.ceil(x * 1e4) / 1e4, cx0), math.floor((cx1 - w) * 1e4) / 1e4
            )
            y = cy0 + height_over(bottom, x, x + w)
            # rounded up off the bottom row, the top row a micron away
            y = math.ceil(y * 1e4) / 1e4
            if y + h > cy1 - height_over(top, x, x + w) - 1.0:
                continue
            if any(
                x < b[2] and b[0] < x + w and y < b[3] and b[1] < y + h
                for b in done.values()
            ):
                continue
            d = abs(x - want[r["name"]])
            if best is None or d < best[0]:
                best = (d, x, y)
        if best is None:
            return None
        done[r["name"]] = (best[1], best[2], best[1] + w, best[2] + h)
    return {n: (b[0], b[1]) for n, b in done.items()}


def snap(v, step):
    """v rounded up to a multiple of step (v itself when step is 0)."""
    return math.ceil(v / step - 1e-9) * step if step else v


def layout(area, bottom, top, regfiles, plan_core, margin, site=(0.0, 0.0)):
    """(core, block origins, register file origins) of the most square
    core of area that holds the rows and the register files; None when
    no width tried does."""
    row_w = max(
        [sum(b["size"][0] for b in row) for row in (bottom, top) if row]
        + [r["w"] for r in regfiles]
    )
    hb = max([b["size"][1] for b in bottom] or [0.0])
    ht = max([b["size"][1] for b in top] or [0.0])
    hi = area / max(max(hb, ht), 1e-9)
    side = math.sqrt(area)
    widths = [row_w + (hi - row_w) * i / WIDTH_STEPS for i in range(WIDTH_STEPS + 1)]
    for cw in sorted(widths, key=lambda w: abs(w - max(side, row_w))):
        ch = area / cw
        # on the site grid, as the floorplan snaps the core: rounded up,
        # never a smaller core than asked for
        x0, y0 = snap(margin, site[0]), snap(margin, site[1])
        cw, ch = snap(cw, site[0]), snap(ch, site[1])
        core = [round(x0, 4), round(y0, 4), round(x0 + cw, 4), round(y0 + ch, 4)]
        for ab in ALIGNS:
            for at in ALIGNS:
                sb = row_spans(bottom, core[0], cw, ab)
                st = row_spans(top, core[0], cw, at)
                if any(
                    a < b and c < d and hb_ + ht_ > ch
                    for a, b, hb_ in sb
                    for c, d, ht_ in st
                ):
                    continue
                sx = cw / (plan_core[2] - plan_core[0])
                want = {
                    r["name"]: core[0] + (r["x"] - plan_core[0]) * sx for r in regfiles
                }
                rf = place_regfiles(regfiles, sb, st, core, want)
                if rf is None:
                    continue
                origins = {}
                for row, spans, y in (
                    (bottom, sb, lambda b: core[1]),
                    (top, st, lambda b: core[3] - b["size"][1]),
                ):
                    for b, (a, _, _) in zip(row, spans):
                        origins[b["name"]] = (round(a, 4), round(y(b), 4))
                return core, origins, rf
    return None


def compact(
    blocks, regfiles, std, plan_core, utilization, density, margin, site=(0.0, 0.0)
):
    """The compacted floorplan.

    blocks: [{name, x, y, side, die, macros, std}] in the plan's
    coordinates; regfiles: [{name, x, y, w, h}]; std, the flat
    netlist's standard-cell area. Returns a dict with the
    die, core, block origins and sizes and every macro placed; raises
    ValueError when it does not fit."""
    for b in blocks:
        b["size"] = region(b["macros"], b["std"], density, b["die"])
    macro = sum(
        (m["box"][2] - m["box"][0]) * (m["box"][3] - m["box"][1])
        for b in blocks
        for m in b["macros"]
    ) + sum(r["w"] * r["h"] for r in regfiles)
    area = (std + macro) / utilization
    if std / (area - macro) > density:
        raise ValueError(
            "standard cells fill %.3f of the core's free area at utilization %.2f, beyond PLACE_DENSITY %.2f"
            % (std / (area - macro), utilization, density)
        )

    # the plan's rows: bottom are the blocks centred below the core's middle
    mid = (plan_core[1] + plan_core[3]) / 2
    bottom = sorted(
        [b for b in blocks if b["y"] + b["side"] / 2 < mid], key=lambda b: b["x"]
    )
    top = sorted(
        [b for b in blocks if b["y"] + b["side"] / 2 >= mid], key=lambda b: b["x"]
    )
    found = layout(area, bottom, top, regfiles, plan_core, margin, site)
    if found is None:
        raise ValueError(
            "utilization %.2f: no core of %.0f um2 holds the rows (%s | %s) and the register files"
            % (
                utilization,
                area,
                " ".join("%s %.0fx%.0f" % (b["name"], *b["size"]) for b in bottom),
                " ".join("%s %.0fx%.0f" % (b["name"], *b["size"]) for b in top),
            )
        )
    core, origins, rf = found
    placed = []
    for b in blocks:
        b["origin"] = origins[b["name"]]
        placed += place_block(b["name"], b["origin"], b["size"], b["die"], b["macros"])
    for r in regfiles:
        r["origin"] = rf[r["name"]]
        placed.append(
            {
                "block": "",
                "name": r["name"],
                "master": "",
                "orient": "R0",
                "box": [
                    r["origin"][0],
                    r["origin"][1],
                    round(r["origin"][0] + r["w"], 4),
                    round(r["origin"][1] + r["h"], 4),
                ],
            }
        )

    named = [dict(m, name="%s/%s" % (m["block"], m["name"])) for m in placed]
    over = overlaps(named)
    eps = 1e-6
    outside = [
        m["name"]
        for m in named
        if m["box"][0] < core[0] - eps
        or m["box"][1] < core[1] - eps
        or m["box"][2] > core[2] + eps
        or m["box"][3] > core[3] + eps
    ]
    if over or outside:
        raise ValueError(
            "%d overlapping pairs and %d macros outside the core: %s"
            % (len(over), len(outside), (over + outside)[:10])
        )
    return {
        "core": core,
        "die": [0.0, 0.0, core[2] + margin, core[3] + margin],
        "std_um2": std,
        "macro_um2": macro,
        "utilization": (std + macro) / ((core[2] - core[0]) * (core[3] - core[1])),
        "std_utilization": std / ((core[2] - core[0]) * (core[3] - core[1]) - macro),
        "blocks": blocks,
        "regfiles": regfiles,
        "macros": placed,
    }


def write_tcl(path, fp):
    with open(path, "w") as f:
        f.write(
            "# Generated by compact.py: the kit's flat floorplan compacted, read by flat_kit_place.tcl.\n"
        )
        f.write("# block origin_x origin_y footprint_w footprint_h macros\n")
        f.write("set xs_kit_blocks {\n")
        for b in fp["blocks"]:
            f.write(
                "  {%s %.4f %.4f %.4f %.4f %d}\n"
                % (
                    b["name"],
                    b["origin"][0],
                    b["origin"][1],
                    b["size"][0],
                    b["size"][1],
                    len(b["macros"]),
                )
            )
        f.write("}\n# block name master x0 y0 x1 y1 orient, um\n")
        f.write("set xs_kit_macros {\n")
        for m in sorted(fp["macros"], key=lambda m: (m["block"], m["name"])):
            if not m["block"]:
                continue
            f.write(
                "  {%s {%s} %s %.4f %.4f %.4f %.4f %s}\n"
                % (m["block"], m["name"], m["master"], *m["box"], m["orient"])
            )
        f.write("}\n# instance x0 y0, um, R0\n")
        f.write("set xs_kit_regfiles {\n")
        for r in fp["regfiles"]:
            f.write("  {%s %.4f %.4f}\n" % (r["name"], r["origin"][0], r["origin"][1]))
        f.write("}\n")


def area_text(box):
    return " ".join("%.3f" % v for v in box)


def report(fp):
    c, d = fp["core"], fp["die"]
    lines = [
        "die %.1f x %.1f um, %.3f mm2"
        % (d[2] - d[0], d[3] - d[1], (d[2] - d[0]) * (d[3] - d[1]) / 1e6),
        "core %.1f x %.1f um, %.3f mm2"
        % (c[2] - c[0], c[3] - c[1], (c[2] - c[0]) * (c[3] - c[1]) / 1e6),
        "std cells %.3f mm2, macros %.3f mm2"
        % (fp["std_um2"] / 1e6, fp["macro_um2"] / 1e6),
        "utilization %.3f, standard cells in the free area %.3f"
        % (fp["utilization"], fp["std_utilization"]),
    ]
    for b in fp["blocks"]:
        lines.append(
            "block %s at %.1f %.1f, %.1f x %.1f um, %d macros, std %.0f um2"
            % (
                b["name"],
                b["origin"][0],
                b["origin"][1],
                b["size"][0],
                b["size"][1],
                len(b["macros"]),
                b["std"],
            )
        )
    for r in fp["regfiles"]:
        lines.append(
            "regfile %s at %.1f %.1f" % (r["name"], r["origin"][0], r["origin"][1])
        )
    return "\n".join(lines) + "\n"


def read_std(path):
    with open(path) as f:
        key, value = f.read().split()
    if key != "std_um2":
        sys.exit("compact: %s is not block_cells.tcl's output" % path)
    return float(value)


def main():
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--utilization", type=float, required=True)
    p.add_argument("--density", type=float, required=True)
    p.add_argument("--margin", type=float, required=True)
    p.add_argument(
        "--site", default="0 0", help="site width and row height, um: the core's grid"
    )
    p.add_argument("--plan-core", required=True)
    p.add_argument("--flat-cells", required=True)
    p.add_argument("--block", action="append", default=[])
    p.add_argument("--regfile", action="append", default=[])
    p.add_argument("--out", required=True)
    p.add_argument("--arguments", required=True)
    p.add_argument("--report", required=True)
    a = p.parse_args()

    blocks = []
    for spec in a.block:
        name, x, y, side, csv_path, cells = spec.split(",")
        die, macros = read_block(csv_path)
        blocks.append(
            {
                "name": name,
                "x": float(x),
                "y": float(y),
                "side": float(side),
                "die": die,
                "macros": macros,
                "std": read_std(cells),
            }
        )
    regfiles = []
    for spec in a.regfile:
        name, x, y, w, h = spec.split(",")
        regfiles.append(
            {"name": name, "x": float(x), "y": float(y), "w": float(w), "h": float(h)}
        )
    try:
        fp = compact(
            blocks,
            regfiles,
            read_std(a.flat_cells),
            [float(v) for v in a.plan_core.split()],
            a.utilization,
            a.density,
            a.margin,
            tuple(float(v) for v in a.site.split()),
        )
    except ValueError as e:
        sys.exit("compact: %s" % e)
    write_tcl(a.out, fp)
    with open(a.arguments, "w") as f:
        json.dump(
            {"DIE_AREA": area_text(fp["die"]), "CORE_AREA": area_text(fp["core"])}, f
        )
    text = report(fp)
    with open(a.report, "w") as f:
        f.write(text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
