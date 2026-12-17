#!/usr/bin/env python3
"""Plan a parent floorplan from its macros' interfaces.

A macro chosen by its interface has few pins for its area, and they belong
on the one side that faces the logic they talk to. That side has to be long
enough for the pins at a routable pitch, which fixes the macro's aspect
ratio; the channel in front of it has to carry the wires and the cells the
parent puts there; and the parent's own logic needs a region of its own.
None of that is a placer's job to discover. This plans it:

  pin side     S = pins * pitch * margin / layers, split over two adjacent
               sides when one side would break the aspect cap
  outline      S by A / S, the pin side facing the logic region
  channel      W = max(channel_min, pins / track_density * lateral):
               wires that run along the channel before turning in, plus
               the cells the parent puts there (buffers, the clock tree)
  logic region a square of the parent's cell area over its density
  ring         macros around the region, pin sides inward, assigned to the
               region's four sides so their pin-side lengths balance; the
               region grows to the longest side's need
  die          the ring's bounding box plus the core margin
  timing       each macro's worst boundary slack minus the wire it now has
               to cross (channel plus half the region), from the platform's
               ps per um; a negative result means the cut is wrong for this
               geometry, not that the floorplan is

Input is one JSON (see the docstring of load_plan); output is one JSON with
every number and, per block, the outline and pin side its own flow needs,
and for the parent the macro positions, all R0: a block's pin side is chosen
in its own frame so that no flip is needed, which keeps every pin on the
parent's tracks (see macro_anneal.flip_legal for why flips are trouble).
When the tech names the pin layers' origin lattice (asap7 with pins on M2
to M5: 0.144 by 2.16 um), every outline is rounded up to it and every
macro origin snapped to it, so the blocks' tracks are the parent's.
When it also names the global router's gcell (gcell_um, asap7: 0.57 um),
the lattice is the common multiple of both, so a block's gcells are the
parent's: guides a block was routed with then fall on the top level's
gcells and cover its pins (global_route -start_incremental,
OpenROAD#12488), where an origin or edge between gcells would leave a pin
a gcell away.

--emit DIR writes what the flows consume: per block <name>_pins.tcl (an
IO_CONSTRAINTS script putting every signal pin on the planned side; with
a pin-partner dump in the plan, the side is split into one segment per
partner, ordered by where the partner sits, so both ends of an
interface face each other: pin placement is a compromise between two
blocks and belongs to the parent's plan),
place_macros.tcl for the parent (place_macro -exact per block, found by
master name) and plan.bzl, a Starlark dict of DIE_AREA/CORE_AREA per
block and for the parent, with each block's pin side and keep list.

--previous DIR keeps a previous plan's pins: a block's pin that DIR's
<name>_pins.tcl placed keeps its row, a new pin takes the nearest free
track of its layer, a pin gone is dropped; a block whose interface did
not change gets a byte-identical pins file and keeps its flow's cache
key when a neighbour gains ports. DIR may be the --emit directory.

--keep DIR keeps a plan emitted before as it is, when only the parent's
netlists change (a register file generate_ram built at another size):
DIR's die, its blocks' places, outlines and footprints, and every
*_pins.tcl, byte for byte. The plan names the same blocks and keep lists,
and each netlist its own x_um and y_um; each is checked against the core,
the blocks, their bands and the other netlists, a gap clear. plan.bzl
gets the new netlists and place_macros.tcl this planner's template. The
plan's pin-partner dump is not read: the pins files are DIR's.

A block's pin_order (load_plan) moves named pins along their side to the
end that faces a partner, in a fresh plan and in a kept one alike: the
probe names one partner per pin, and a pin whose net reaches several
blocks, or a block through the parent's logic, is placed for the wrong
one. The pins trade slots, so every pin stays on its side and its track.

Stdlib only; python 3.6.
"""

import argparse
import ast
import itertools
import json
import os
import re
import math
import shutil
import sys

SIDES = ("bottom", "right", "top", "left")
# Which side of the block, in its own frame, faces the region when the
# block sits on the given side of the region, placed R0.
FACING = {"bottom": "top", "top": "bottom", "left": "right", "right": "left"}
# a macro with at least this share of its pins on the parent's ports sits on
# the parent's port side, its port pins on its outer side facing them
PORT_SIDE_SHARE = 0.25
# how much larger than the smallest die a layout may be for shorter wires
# between partner blocks
DIE_SLACK = 0.10


def load_plan(path):
    """The plan's input.

    {
      "tech": {"pin_pitch_um": 0.096, "pin_layers": 2,
               "track_density_per_um": 48.6, "wire_ps_per_um": 0.6,
               "site_um": 0.054, "row_um": 0.27,
               "lattice_x_um": 0.144, "lattice_y_um": 2.16, "gcell_um": 0.57,
               "pin_layers_v": [{"name": "M3", "pitch": 0.036, "offset": 0.009, "width": 0.018},
                                {"name": "M5", "pitch": 0.048, "offset": 0.012, "width": 0.024}],
               "pin_layers_h": [{"name": "M4", "pitch": 0.048, "offset": 0.012, "width": 0.024}]},
      "parent": {"cell_area_um2": 220000, "density": 0.5,
                 "core_margin_um": 10, "keep": ["Backend", "Frontend"]},
      "margins": {"pin_side": 1.5, "channel_min_um": 40,
                  "lateral": 0.5, "aspect_cap": 3.0, "gap_um": 10.8},
      "macros": [{"name": "Frontend", "pins": 3294, "area_um2": 910000,
                  "slack_ps": 300, "keep": ["Bpu", "Ftq"]}, ...],
      "pin_partners": "pin_partners.txt",
      "netlists": [{"module": "RobEntryFile",
                    "instance": "backend/inner_ctrlBlock/rob/robEntryFile",
                    "w_um": 318.4, "h_um": 192.5}, ...]
    }

    netlists (optional) are the parent's generated register files
    (AUTO_MEMORIES_REGFILES in mode netlist), macros until they dissolve
    into their cells after the macro step: the planner lays them in a row
    along the top of the logic region, left to right, a gap apart, and
    place_macros.tcl places each by its instance; an entry may fix its
    own x_um and y_um instead. An entry with owner_um, [x, y], is centred
    there instead, inside the region and clear of the other netlists:
    owner_um is where the file's owner, the module that instantiates it,
    put its own cells in an earlier placement of the parent
    (probe_netlist_owners.tcl). A file away from its owner's logic
    stretches that logic's decode and select cells across the gap.

    pin_partners (optional) is probe_pin_partners.tcl's dump, one
    "pin <block> <pin> <partner>" line per block pin, partner a block
    name, "logic" (the parent's own cells), "port" (a top-level pin) or
    "unconnected". Pins to ports and unconnected pins go on the block's
    outer side, the one facing the die boundary, out of the region's way;
    everything else shares the pin side in partner segments.

    pin_layers_v (for pins on the top and bottom edges) and pin_layers_h
    (left and right) are the layers the plan places pins on, with their
    track pitch and offset in the block's frame and their wire width;
    with them the plan places every partner pin at an exact track
    coordinate (place_pin, FIRM, which the flow's pin placer then leaves
    alone) instead of handing the placer an interval. Without them the
    segments are emitted as interval constraints.
    Optional per macro: pin_order, [{"pins": "<regex>", "toward":
    "<planned block>", "partner_pins": "<regex>"}, ...]: the pins whose
    names match take the run of slots on their side nearest the partner,
    its centre or, with partner_pins, those of its pins as the parent sees
    them after its own pin_order; every other pin keeps its order in the
    slots left (order_pins). For a crossing the probe's one partner per
    pin misplaces: XSTile's load write-back leaves MemBlock for Vec, Flt
    and the integer region at once, and reaches Vec through parent logic.
    Needs the exact pin tables (pin_layers_v and pin_layers_h).
    Optional per macro: pin_side_margin and channel_min_um override the
    plan's margins for that macro; min_side_um is a floor on its pin side,
    for a block that holds a macro wider than its square. Optional in margins: region_aspect_max
    caps the logic region's long side over its short one; the smallest die
    within the cap wins, and past it the least elongated.
    Optional in parent: regions, [{"name": "ctrlBlock", "instance":
    "core/backend/inner_ctrlBlock", "box_um": [x0, y0, x1, y1]}, ...],
    each a placement region global placement keeps the instance's cells
    (below it, or beside it with a dot when flattened) in, so a unit is
    not smeared along a long logic region; the flow
    dissolves them before detailed placement (the legalizer inside a fence
    is slow). A box must lie in the die and clear of the planned blocks.
    Optional in parent: clock_pins, the blocks' clock port names; each
    block's clock pin is placed on its side facing the parent's ports,
    where the top level's clock tree is (a parent built as a macro,
    //tools/carve).
    lattice_*_um and the keep lists are optional; the parent's keep list is
    the modules its own synthesis keeps after the blocks are hardened
    (keep_under.py --outside). core_margin_um is also the block flows'
    core margin. A relative pin_partners path is relative to the plan's
    own directory, so a plan and its dump can be kept side by side.
    """
    with open(path) as f:
        plan = json.load(f)
    partners = plan.get("pin_partners")
    if partners and not os.path.isabs(partners):
        plan["pin_partners"] = os.path.join(
            os.path.dirname(os.path.abspath(path)), partners
        )
    return plan


def shape(macro, tech, margins, core_margin=0.0):
    """Pin side length, outline and channel for one macro, in um.

    The pins set a minimum for their side; the block is never deeper than
    it is wide for that alone (a square when the pins fit on its side with
    room to spare), and never deeper than the aspect cap allows. When even
    the cap cannot give the pins one side, they go on two adjacent sides.

    With the macro's content_um2 (its cells and memories, measured) and
    margins' block_density, the parent sees a footprint instead of the
    outline: the outline scaled by mock_area in both axes, as mock_area.tcl
    scales the mocked abstract's die, so that its core holds the content at
    block_density -- never below what its pins need, never above the
    outline. The block's own flow keeps the outline; its density is the
    block's concern, the footprint the parent's.
    """
    pins = macro["pins"]
    area = macro["area_um2"]
    # a macro may carry its own pin-side margin and channel floor, for the
    # block whose side walls; the rest take the plan's
    pin_margin = macro.get("pin_side_margin", margins["pin_side"])
    need = pins * tech["pin_pitch_um"] * pin_margin / tech["pin_layers"]
    square = math.sqrt(area)
    two_sides = False
    if need > square * math.sqrt(margins["aspect_cap"]):
        need = need / 2.0
        two_sides = True
    # a macro may set a floor on its pin side, the one that holds a wide
    # macro of its own (Rob's register file, 577 um wide)
    side = max(need, square, macro.get("min_side_um", 0.0))
    depth = area / side
    lx, ly = _lattice(tech)
    if lx and ly:
        # the outline's width and height in the block's own frame: the pin
        # side is a horizontal edge (top or bottom) when the block sits
        # above or below the region, a vertical one otherwise; both are
        # rounded to the coarser period so either placement is legal
        period = max(lx, ly)
        side = math.ceil(side / period) * period
        depth = math.ceil(depth / period) * period
    mock = 1.0
    content, density = macro.get("content_um2"), margins.get("block_density")
    if content and density:
        # (f side - 2 m)(f depth - 2 m) = content / density: the core keeps
        # its absolute margins when the die scales
        a, b, c = (
            side * depth,
            -2.0 * core_margin * (side + depth),
            (2.0 * core_margin) ** 2 - content / density,
        )
        mock = (-b + math.sqrt(b * b - 4.0 * a * c)) / (2.0 * a)
        mock = min(1.0, max(mock, need / side))
    channel = max(
        macro.get("channel_min_um", margins["channel_min_um"]),
        pins / tech["track_density_per_um"] * margins["lateral"],
    )
    return {
        "name": macro["name"],
        "pins": pins,
        "area_um2": area,
        "pin_side_um": round(side, 3),
        "depth_um": round(depth, 3),
        "two_sides": two_sides,
        "channel_um": round(channel, 3),
        "pins_per_um": round(pins / (side * (2 if two_sides else 1)), 3),
        "region_side": macro.get("region_side"),
        "region_order": macro.get("region_order"),
        "mock_area": round(mock, 4),
        "fp_side_um": round(side * round(mock, 4), 3),
        "fp_depth_um": round(depth * round(mock, 4), 3),
    }


def _die_for(
    placed, region_area, extents, gap, margin, min_w=0.0, min_h=0.0, extra=None
):
    """Die width and height for one assignment of macros to sides.

    min_w and min_h are what the region must hold besides its cells: the
    placed netlists' row (netlist_row). extra is length a side must keep
    free of macros besides their pin sides: the parent's own ports on its
    port side, where they face the region."""
    extra = extra or {}

    def need(side):
        free = extra.get(side, 0.0)
        return _span(placed[side], gap) + (
            free + gap if free and placed[side] else free
        )

    need_w = max(need("bottom"), need("top"), min_w)
    need_h = max(need("left"), need("right"), min_h)
    w = max(need_w, math.sqrt(region_area))
    h = max(need_h, region_area / w)
    w = max(need_w, region_area / h)
    die_w = w + extents["left"] + extents["right"] + 2 * margin
    die_h = h + extents["bottom"] + extents["top"] + 2 * margin
    return w, h, die_w, die_h


def _span(items, gap):
    return sum(s["pin_side_um"] for s in items) + gap * max(0, len(items) - 1)


def _extents(placed):
    return {
        s: max([m["channel_um"] + m["depth_um"] for m in placed[s]] or [0.0])
        for s in SIDES
    }


def _pin_points(placed, region_w, region_h, gap):
    """The centre of each macro's pin side, the region's corner at (0, 0),
    macros centred along their side as layout places them."""
    points = {}
    for side in SIDES:
        along = region_w if side in ("bottom", "top") else region_h
        pos = (along - _span(placed[side], gap)) / 2.0
        for sh in placed[side]:
            c = pos + sh["pin_side_um"] / 2.0
            w = sh["channel_um"]
            points[sh["name"]] = {
                "bottom": (c, -w),
                "top": (c, region_h + w),
                "left": (-w, c),
                "right": (region_w + w, c),
            }[side]
            pos += sh["pin_side_um"] + gap
    # the parent's own logic fills the region: its centre stands for it
    points["logic"] = (region_w / 2.0, region_h / 2.0)
    return points


def partner_cost(placed, region_w, region_h, gap, pairs):
    """Pins between partners times the distance between them, summed: the
    wire a layout makes the parent carry. A partner is a block (its pin
    side's centre) or "logic", the parent's own cells, which fill the
    region (its centre)."""
    pts = _pin_points(placed, region_w, region_h, gap)
    return sum(
        n * (abs(pts[a][0] - pts[b][0]) + abs(pts[a][1] - pts[b][1]))
        for (a, b), n in pairs.items()
        if a in pts and b in pts
    )


def _held_order(items):
    """The macros' region_order, where given, is their order along the side
    (left to right, bottom to top): a plan that puts a block at a corner,
    next to the logic its crossings end in, holds it there."""
    ranks = [
        sh.get("region_order") for sh in items if sh.get("region_order") is not None
    ]
    return ranks == sorted(ranks)


def _orders(placed):
    """Every order of the macros along each side that keeps region_order."""
    per_side = [
        [p for p in itertools.permutations(placed[s]) if _held_order(p)] for s in SIDES
    ]
    for combo in itertools.product(*per_side):
        yield {s: list(items) for s, items in zip(SIDES, combo)}


def assign_sides(
    shapes,
    region_area,
    gap,
    margin,
    min_w=0.0,
    min_h=0.0,
    aspect_max=None,
    pairs=None,
    port_side=None,
    on_port_side=(),
    port_free_um=0.0,
):
    """Macros to the region's sides so the die is smallest.

    Every assignment is tried for up to eight macros (65536 cases), the
    region rectangle sized to hold the cells and the pin sides along it;
    beyond eight, longest first onto the least loaded side. A shape with a
    region_side keeps it, so a study that varies the parent can hold the
    blocks' pin sides still. Returns ({side: [shapes]}, region_w, region_h).

    With pairs ({(a, b): pins} between partner blocks) the smallest die
    is no longer the goal but a bound: among the assignments within
    DIE_SLACK of it, and every order along each side, the one with the
    least partner_cost wins. With a port side, the macros named in
    on_port_side sit on it unless their region_side is held elsewhere,
    and the side keeps port_free_um open to the region for the parent's
    own ports.
    """
    extra = {port_side: port_free_um} if port_side else {}
    if not shapes:
        w = max(math.sqrt(region_area), min_w)
        return {s: [] for s in SIDES}, w, max(region_area / w, min_h)
    best = None
    candidates = []
    if len(shapes) <= 8:
        n = len(shapes)
        for code in range(4**n):
            placed = {s: [] for s in SIDES}
            c = code
            held = True
            for sh in shapes:
                held &= sh.get("region_side") in (None, SIDES[c % 4])
                placed[SIDES[c % 4]].append(sh)
                c //= 4
            if not held:
                continue
            if any(
                sh["name"] in on_port_side and sh.get("region_side") is None
                for s in SIDES
                if s != port_side
                for sh in placed[s]
            ):
                continue
            w, h, dw, dh = _die_for(
                placed, region_area, _extents(placed), gap, margin, min_w, min_h, extra
            )
            # the region's elongation, when capped: an assignment over the
            # cap loses to any under it, and among themselves by die area
            aspect = max(w, h) / min(w, h)
            over = 0 if aspect_max is None or aspect <= aspect_max else aspect
            candidates.append(((over, dw * dh), placed, w, h))
            if best is None or (over, dw * dh) < best[0]:
                best = ((over, dw * dh), placed, w, h)
    else:
        placed = {s: [] for s in SIDES}
        for sh in sorted(
            shapes, key=lambda s: (s.get("region_side") is None, -s["pin_side_um"])
        ):
            side = sh.get("region_side") or min(
                SIDES, key=lambda s: _span(placed[s], gap)
            )
            placed[side].append(sh)
        w, h, dw, dh = _die_for(
            placed, region_area, _extents(placed), gap, margin, min_w, min_h, extra
        )
        best = ((0, dw * dh), placed, w, h)
    if pairs and candidates:
        over_best, area_best = best[0]
        chosen = None
        for (over, area), placed, w, h in candidates:
            if over != over_best or area > area_best * (1 + DIE_SLACK):
                continue
            for order in _orders(placed):
                key = (partner_cost(order, w, h, gap, pairs), area)
                if chosen is None or key < chosen[0]:
                    chosen = (key, order, w, h)
        best = chosen
    return best[1], best[2], best[3]


def partner_terms(plan):
    """From the pin-partner dump: pins between each pair of blocks and
    between each block and the parent's logic, the blocks that belong on
    the parent's port side, and how much of that side the parent's own
    ports need open to the region.

    The parent's port side is plan["parent"]["port_side"]; its signal
    port count, plan["parent"]["ports"], less the block pins that go to a
    port, is what the parent's logic drives there. With
    plan["parent"]["partner_layout"] false the pairs only report the
    layout's partner wire; the smallest die decides the arrangement."""
    path = plan.get("pin_partners")
    if not path:
        return None, None, (), 0.0
    names = {m["name"] for m in plan["macros"]}
    pairs = {}
    total = {}
    to_port = {}
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) < 4 or p[0] != "pin" or p[2] in ("VDD", "VSS"):
                continue
            block, partner = p[1], p[3]
            total[block] = total.get(block, 0) + 1
            if partner == "port":
                to_port[block] = to_port.get(block, 0) + 1
            elif partner in names and partner != block:
                key = tuple(sorted((block, partner)))
                pairs[key] = pairs.get(key, 0) + 1
            elif partner not in names and partner != "unconnected":
                # the parent's logic, and memories and arrays that are part
                # of it (fold_partners)
                key = (block, "logic")
                pairs[key] = pairs.get(key, 0) + 1
    parent = plan["parent"]
    side = parent.get("port_side")
    if not side:
        return pairs, None, (), 0.0
    on_side = tuple(
        sorted(b for b in total if to_port.get(b, 0) >= PORT_SIDE_SHARE * total[b])
    )
    tech, margins = plan["tech"], plan["margins"]
    logic_ports = max(0, parent.get("ports", 0) - sum(to_port.values()))
    free = logic_ports * tech["pin_pitch_um"] * margins["pin_side"] / tech["pin_layers"]
    return pairs, side, on_side, free


def layout(plan):
    tech = plan["tech"]
    margins = plan["margins"]
    parent = plan["parent"]
    gap = margins["gap_um"]
    shapes = []
    for m in plan["macros"]:
        sh = shape(m, tech, margins, parent["core_margin_um"])
        # the parent lays out footprints; the block's own outline rides along
        sh["own_side_um"], sh["own_depth_um"] = sh["pin_side_um"], sh["depth_um"]
        sh["pin_side_um"], sh["depth_um"] = sh["fp_side_um"], sh["fp_depth_um"]
        shapes.append(sh)
    region_area = parent["cell_area_um2"] / parent["density"]
    min_w, min_h = netlist_row(plan)
    pairs, port_side, on_port_side, port_free = partner_terms(plan)
    # partner_layout false keeps the smallest die's arrangement and only
    # puts the parent's ports on their side
    layout_pairs = pairs if parent.get("partner_layout", True) else None
    placed, region_w, region_h = assign_sides(
        shapes,
        region_area,
        gap,
        parent["core_margin_um"],
        min_w,
        min_h,
        margins.get("region_aspect_max"),
        layout_pairs,
        port_side,
        on_port_side,
        port_free,
    )
    extent = _extents(placed)
    margin = parent["core_margin_um"]
    # a strip of rows between a block row and the die edge: the parent's
    # port buffers need sites next to the ports on that edge, and the rows
    # of the blocks' band are removed (block_bands); without the strip the
    # legaliser's nearest-site search walks a millimetre per buffer
    # (XiangShan take 24: 4 309 buffers, initialSnap never finished)
    strip = plan["margins"].get("port_strip_um", PORT_STRIP_UM)
    for side in ("bottom", "top", "left", "right"):
        if placed[side]:
            extent[side] += strip
    # the flow snaps the core's corners onto the site and row grid, inward;
    # one lattice period of clearance keeps every macro inside it
    cx = margin + tech.get("lattice_x_um", tech.get("site_um", 0.0))
    cy = margin + tech.get("lattice_y_um", tech.get("row_um", 0.0))
    x0 = cx + extent["left"]
    y0 = cy + extent["bottom"]
    region_box = (x0, y0, x0 + region_w, y0 + region_h)
    macros = []
    for side in SIDES:
        items = placed[side]
        if items and all(sh.get("region_order") is not None for sh in items):
            items = sorted(items, key=lambda sh: sh["region_order"])
        along = region_w if side in ("bottom", "top") else region_h
        # centred along the side, or pushed to its start (left, bottom) or
        # end (right, top) by margins' side_align, for a corner the plan
        # holds blocks at
        align = margins.get("side_align", {}).get(side, "centre")
        free = along - _span(items, gap)
        start = {"start": 0.0, "end": free}.get(align, free / 2.0)
        for sh in items:
            s, d, w = sh["pin_side_um"], sh["depth_um"], sh["channel_um"]
            if side == "bottom":
                x, y, wdt, hgt = x0 + start, y0 - w - d, s, d
            elif side == "top":
                x, y, wdt, hgt = x0 + start, y0 + region_h + w, s, d
            elif side == "left":
                x, y, wdt, hgt = x0 - w - d, y0 + start, d, s
            else:
                x, y, wdt, hgt = x0 + region_w + w, y0 + start, d, s
            m = dict(sh)
            # up along the side, after the macro before it, and outward
            # from the region, so a coarse lattice neither overlaps two
            # macros nor eats into a channel
            x, y = _snap(x, y, tech, down_x=side == "left", down_y=side == "bottom")
            own_s, own_d = sh["own_side_um"], sh["own_depth_um"]
            own_w, own_h = (
                (own_s, own_d) if side in ("bottom", "top") else (own_d, own_s)
            )
            m.update(
                {
                    "region_side": side,
                    "pin_side": FACING[side],
                    "x_um": round(x, 3),
                    "y_um": round(y, 3),
                    "w_um": round(wdt, 3),
                    "h_um": round(hgt, 3),
                    "own_w_um": round(own_w, 3),
                    "own_h_um": round(own_h, 3),
                    "orient": "R0",
                }
            )
            # wire the crossing has to add: the channel and half the region
            wire = w + (region_w if side in ("left", "right") else region_h) / 2.0
            m["wire_um"] = round(wire, 1)
            m["wire_ps"] = round(wire * tech["wire_ps_per_um"], 1)
            if "slack_ps" in sh or "slack_ps" in plan_macro(plan, sh["name"]):
                slack = plan_macro(plan, sh["name"]).get("slack_ps")
                if slack is not None:
                    m["slack_after_wire_ps"] = round(slack - m["wire_ps"], 1)
                    m["timing_ok"] = m["slack_after_wire_ps"] >= 0
            macros.append(m)
            start = (x - x0 if side in ("bottom", "top") else y - y0) + s + gap
    # a macro snapped outward past the core margin moves everything in
    lx, ly = _lattice(tech)
    dx = max([0.0] + [cx - m["x_um"] for m in macros])
    dy = max([0.0] + [cy - m["y_um"] for m in macros])
    if lx and ly and (dx or dy):
        dx = math.ceil(dx / lx - 1e-9) * lx
        dy = math.ceil(dy / ly - 1e-9) * ly
        for m in macros:
            m["x_um"] = round(m["x_um"] + dx, 3)
            m["y_um"] = round(m["y_um"] + dy, 3)
        x0, y0 = x0 + dx, y0 + dy
        region_box = (x0, y0, x0 + region_w, y0 + region_h)
    die_w = x0 + region_w + extent["right"] + cx
    die_h = y0 + region_h + extent["top"] + cy
    for m in macros:  # a snapped origin may have moved a macro outward
        die_w = max(die_w, m["x_um"] + m["w_um"] + cx)
        die_h = max(die_h, m["y_um"] + m["h_um"] + cy)
    macro_area = sum(m["area_um2"] * m["mock_area"] ** 2 for m in macros)
    return {
        "region_um": [round(v, 3) for v in region_box],
        "die_um": [0.0, 0.0, round(die_w, 3), round(die_h, 3)],
        "core_margin_um": margin,
        "macros": macros,
        "macro_area_mm2": round(macro_area / 1e6, 4),
        "cell_area_mm2": round(parent["cell_area_um2"] / 1e6, 4),
        "die_area_mm2": round(die_w * die_h / 1e6, 4),
        "utilisation": round(
            (macro_area + parent["cell_area_um2"]) / (die_w * die_h), 3
        ),
        "timing_failures": [m["name"] for m in macros if m.get("timing_ok") is False],
        "port_side": port_side,
        "partner_pin_um": (
            round(partner_cost(placed, region_w, region_h, gap, pairs))
            if pairs
            else None
        ),
    }


def _lattice(tech):
    """The x and y periods a macro's origin and outline keep to: the pin
    layers' origin lattice and, when the tech names the gcell, a multiple
    of it and of the site and row too, since a block dissolved into the
    top level must land its cells on the top level's rows (in nm, so
    0.144, 0.054 and 0.57 make 41.04 exactly)."""
    lx, ly = tech.get("lattice_x_um"), tech.get("lattice_y_um")
    g = tech.get("gcell_um")
    if not g:
        return lx, ly

    def lcm(*vs):
        n = 1
        for v in vs:
            if v:
                v = round(v * 1000)
                n = n * v // math.gcd(n, v)
        return n / 1000.0

    return (
        lcm(lx, tech.get("site_um"), g),
        lcm(ly, tech.get("row_um"), g),
    )


def _snap(x, y, tech, down_x=False, down_y=False):
    """The origin onto the lattice, when the tech has one: up, or down
    along an axis named."""
    lx, ly = _lattice(tech)
    if not (lx and ly):
        return x, y

    def to(v, p, down):
        return (math.floor(v / p + 1e-9) if down else math.ceil(v / p - 1e-9)) * p

    return to(x, lx, down_x), to(y, ly, down_y)


def plan_macro(plan, name):
    for m in plan["macros"]:
        if m["name"] == name:
            return m
    return {}


def check(out, site_um=0.054, row_um=0.27):
    """No two macros overlap and none leaves the core the flow snaps to
    (corners moved inward onto the site and row grid)."""
    problems = []
    dx0, dy0, dx1, dy1 = out["die_um"]
    m = out["core_margin_um"]
    x0 = math.ceil((dx0 + m) / site_um - 1e-9) * site_um
    y0 = math.ceil((dy0 + m) / row_um - 1e-9) * row_um
    x1 = math.floor((dx1 - m) / site_um + 1e-9) * site_um
    y1 = math.floor((dy1 - m) / row_um + 1e-9) * row_um
    boxes = [
        (m["name"], m["x_um"], m["y_um"], m["x_um"] + m["w_um"], m["y_um"] + m["h_um"])
        for m in out["macros"]
    ]
    for n, a, b, c, d in boxes:
        if a < x0 - 1e-6 or b < y0 - 1e-6 or c > x1 + 1e-6 or d > y1 + 1e-6:
            problems.append("{} outside the snapped core".format(n))
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            _, a, b, c, d = boxes[i]
            _, e, f, g, h = boxes[j]
            if a < g and e < c and b < h and f < d:
                problems.append("{} overlaps {}".format(boxes[i][0], boxes[j][0]))
    return problems


def summary(out):
    lines = [
        "die {:.0f} x {:.0f} um, region {:.0f} x {:.0f} um, utilisation {:.0%} (macros {:.2f} mm2, cells {:.2f} mm2)".format(
            out["die_um"][2],
            out["die_um"][3],
            out["region_um"][2] - out["region_um"][0],
            out["region_um"][3] - out["region_um"][1],
            out["utilisation"],
            out["macro_area_mm2"],
            out["cell_area_mm2"],
        ),
        "{:<20} {:>6} {:>8} {:>8} {:>7} {:>6} {:>8} {:>8} {}".format(
            "macro",
            "pins",
            "side um",
            "depth um",
            "chan um",
            "pin/um",
            "wire ps",
            "slack",
            "on",
        ),
    ]
    for m in out["macros"]:
        lines.append(
            "{:<20} {:>6} {:>8.0f} {:>8.0f} {:>7.0f} {:>6.2f} {:>8.0f} {:>8} {} {}{}".format(
                m["name"],
                m["pins"],
                m["pin_side_um"],
                m["depth_um"],
                m["channel_um"],
                m["pins_per_um"],
                m["wire_ps"],
                m.get("slack_after_wire_ps", "-"),
                m["region_side"],
                "pins " + m["pin_side"],
                " (two sides)" if m["two_sides"] else "",
            )
        )
    if out["timing_failures"]:
        lines.append(
            "timing: the cut is wrong for this geometry at "
            + ", ".join(out["timing_failures"])
        )
    return "\n".join(lines)


def read_partners(path):
    """{block: {partner: [pin names]}} from probe_pin_partners.tcl's dump.

    When the dump names the pin at the other end (its fifth column), the
    two ends of a block-to-block interface are ordered as one sequence:
    the block whose name sorts first keeps its pins in name order, and
    the other's are ordered by the partner pin they connect to, so the
    parent's wires between the two runs do not cross. Older four-column
    dumps give name order on both ends.
    """
    out = {}
    other_end = {}
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) >= 4 and p[0] == "pin" and p[2] not in ("VDD", "VSS"):
                out.setdefault(p[1], {}).setdefault(p[3], []).append(p[2])
                if len(p) >= 5 and p[4] != "-":
                    other_end[(p[1], p[2])] = p[4]
    for block, groups in out.items():
        for partner, pins in groups.items():
            if partner in out and partner != block:
                lead, follow = sorted([block, partner])
                if block == lead:
                    pins.sort()
                else:
                    lead_pins = sorted(out[partner].get(block, []))
                    rank = {name: i for i, name in enumerate(lead_pins)}
                    pins.sort(
                        key=lambda n: (
                            rank.get(other_end.get((block, n), ""), len(rank)),
                            n,
                        )
                    )
            else:
                pins.sort()
    return out


def _anchor(m, partner, by_name, out):
    """Where a partner sits, along the axis of m's pin side, in parent um."""
    horizontal = m["pin_side"] in ("top", "bottom")
    x0, y0, x1, y1 = out["region_um"]
    dx0, dy0, dx1, dy1 = out["die_um"]
    if partner in by_name:
        q = by_name[partner]
        cx, cy = q["x_um"] + q["w_um"] / 2.0, q["y_um"] + q["h_um"] / 2.0
    elif partner == "port" and out.get("port_side"):
        # the parent's ports are on its port side: straight across to it
        cx, cy = m["x_um"] + m["w_um"] / 2.0, m["y_um"] + m["h_um"] / 2.0
        cx = {"left": dx0, "right": dx1}.get(out["port_side"], cx)
        cy = {"bottom": dy0, "top": dy1}.get(out["port_side"], cy)
    elif partner == "port":
        # the die edge nearest along the axis: ports sit on the boundary
        cx = dx0 if m["x_um"] + m["w_um"] / 2.0 < (dx0 + dx1) / 2.0 else dx1
        cy = dy0 if m["y_um"] + m["h_um"] / 2.0 < (dy0 + dy1) / 2.0 else dy1
    else:  # logic, unconnected: the region
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return cx if horizontal else cy


# the side of the block facing away from the region: where its pins to
# the parent's ports and its unconnected pins go
OUTER = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
OUTER_PARTNERS = ("port", "unconnected")


def fold_partners(groups, planned, me):
    """Partners that are not planned macros (the parent's own memory
    macros and generated arrays, the clock's macro pins) are the parent's
    logic for the pin side's purposes: one group, not a segment per SRAM."""
    out = {}
    for partner, pins in groups.items():
        key = partner
        if partner not in planned and partner not in OUTER_PARTNERS and partner != me:
            key = "logic"
        out.setdefault(key, []).extend(pins)
    for pins in out.values():
        pins.sort()
    return out


def split_groups(groups, ports_outer=True):
    """({partner: pins} for the pin side, {partner: pins} for the outer side).

    With ports_outer false (the parent's ports are on a side this block
    does not sit on) the port pins stay on the pin side, facing the region
    they cross to reach them; only unconnected pins go outside."""
    outer_partners = OUTER_PARTNERS if ports_outer else ("unconnected",)
    inner = {k: v for k, v in groups.items() if k not in outer_partners}
    outer = {k: v for k, v in groups.items() if k in outer_partners}
    return inner, outer


# how far apart two neighbours in a row may be for their pins to face
# each other: the planner leaves its channel and lattice snap between them
# (41 um on XSTile), which their wires cross directly
FACING_GAP_UM = 100.0


def facing_side(m, partner, by_name, gap_um=FACING_GAP_UM):
    """The edge of m its pins to partner go on when plan["margins"]
    ["pins_any_edge"] is set: the edge facing a block that is m's direct
    neighbour in the same row (no block between them, the two outlines
    within gap_um), so their wires cross the gap between them instead of
    both running out into the region; None, the region side, otherwise."""
    q = by_name.get(partner)
    if q is None or q is m or q.get("region_side") != m.get("region_side"):
        return None
    horizontal_row = m["region_side"] in ("top", "bottom")
    if horizontal_row:
        lo, hi, qlo, qhi = (
            m["x_um"],
            m["x_um"] + m["w_um"],
            q["x_um"],
            q["x_um"] + q["w_um"],
        )
        before, after = "left", "right"
    else:
        lo, hi, qlo, qhi = (
            m["y_um"],
            m["y_um"] + m["h_um"],
            q["y_um"],
            q["y_um"] + q["h_um"],
        )
        before, after = "bottom", "top"
    if qlo >= hi:
        gap, side, between = qlo - hi, after, (hi, qlo)
    elif qhi <= lo:
        gap, side, between = lo - qhi, before, (qhi, lo)
    else:
        return None
    if gap > gap_um + 1e-6:
        return None
    for o in by_name.values():
        if o is m or o is q or o.get("region_side") != m["region_side"]:
            continue
        olo = o["x_um"] if horizontal_row else o["y_um"]
        ohi = olo + (o["w_um"] if horizontal_row else o["h_um"])
        if olo < between[1] and ohi > between[0]:
            return None
    return side


# The pin placer keeps pins this far from a block's corners; a segment
# that reaches into the corner has no slots there (PPL-0107 on Region_1,
# whose 24 self-connected pins were given the last 3 um of the side).
SEGMENT_EDGE_UM = 5.0

# rows kept between a block row and the die edge, for the port buffers
PORT_STRIP_UM = 20.0


def pin_segments(m, groups, out, edge_um=SEGMENT_EDGE_UM):
    """[(partner, lo_um, hi_um, pins)] along m's pin side in the block's
    own frame, partners ordered by where they sit, lengths by pin count,
    the whole run kept edge_um clear of both corners."""
    by_name = {q["name"]: q for q in out["macros"]}
    horizontal = m["pin_side"] in ("top", "bottom")
    length = m["w_um"] if horizontal else m["h_um"]
    usable = max(length - 2 * edge_um, 1.0)
    total = float(sum(len(v) for v in groups.values())) or 1.0
    ordered = sorted(groups.items(), key=lambda kv: _anchor(m, kv[0], by_name, out))
    segs = []
    pos = edge_um
    for partner, pins in ordered:
        seg = usable * len(pins) / total
        segs.append(
            (partner, round(pos, 3), round(min(pos + seg, length - edge_um), 3), pins)
        )
        pos += seg
    return segs


PINS_TCL = """# Generated by plan_floorplan.py: every signal pin of {name} on its {side}
# side, the side that faces the parent's logic region when the parent
# places the block R0 on the region's {region_side}.
set names {{}}
foreach bterm [[ord::get_db_block] getBTerms] {{
  if {{ [$bterm getSigType] ne "SIGNAL" && [$bterm getSigType] ne "CLOCK" }} {{ continue }}
  lappend names [$bterm getName]
}}
{constraint}
puts "{name}_pins.tcl: [llength $names] pins on {sides}"
"""

ONE_SIDE = "set_io_pin_constraint -region {side}:* -pin_names $names"

PARENT_PINS_TCL = """# Generated by plan_floorplan.py: every signal port of the parent on its
# {side} edge, the one facing what it plugs into; the blocks with port
# partners sit on that side with their port pins on their outer side.
set names {{}}
foreach bterm [[ord::get_db_block] getBTerms] {{
  if {{ [$bterm getSigType] ne "SIGNAL" && [$bterm getSigType] ne "CLOCK" }} {{ continue }}
  lappend names [$bterm getName]
}}
set_io_pin_constraint -region {side}:* -pin_names $names
puts "parent_pins.tcl: [llength $names] ports on the {side} edge"
"""

SEGMENTS_TCL = """# Generated by plan_floorplan.py: every signal pin of {name} on its {side}
# side, in one segment per partner block, ordered by where the partner
# sits in the parent's plan (pin_partners: probe_pin_partners.tcl).
set names {{}}
foreach bterm [[ord::get_db_block] getBTerms] {{
  if {{ [$bterm getSigType] ne "SIGNAL" && [$bterm getSigType] ne "CLOCK" }} {{ continue }}
  lappend names [$bterm getName]
}}
set placed {{}}
{segments}
# whatever the dump did not name stays on the same side
set rest {{}}
foreach n $names {{ if {{ [lsearch -exact $placed $n] < 0 }} {{ lappend rest $n }} }}
if {{ [llength $rest] > 0 }} {{ set_io_pin_constraint -region {side}:* -pin_names $rest }}
puts "{name}_pins.tcl: [llength $placed] pins in {count} partner segments ({side} side, ports and unconnected on the outer side), [llength $rest] free on the {side} side"
"""

SEGMENT_TCL = """# {partner}: {n} pins on {side} at {region} um
set seg [lmap n {{{pins}}} {{ expr {{ [lsearch -exact $names $n] >= 0 ? $n : [continue] }} }}]
if {{ [llength $seg] > 0 }} {{
  set_io_pin_constraint -region {side}:{region} -pin_names $seg
  set placed [concat $placed $seg]
}}"""
TWO_SIDES = """set half [expr {{ [llength $names] / 2 }}]
set_io_pin_constraint -region {side}:* -pin_names [lrange $names 0 [expr {{ $half - 1 }}]]
set_io_pin_constraint -region {other}:* -pin_names [lrange $names $half end]"""

# the second side of a two-sided block: adjacent, clockwise from the first
NEXT_SIDE = {"top": "right", "right": "bottom", "bottom": "left", "left": "top"}


def place_exact(m, segs, tech):
    """[(pin, layer, x_um, y_um, w_um, h_um)] for every pin of every
    segment of m, pins alternating over the edge's layers, each on its
    layer's track nearest the pin's share of the segment, never closer on
    one layer than two tracks. Refuses a segment its pins do not fit."""
    side = m["pin_side"]
    horizontal_edge = side in ("top", "bottom")
    layers = tech["pin_layers_v" if horizontal_edge else "pin_layers_h"]
    length = m["w_um"] if horizontal_edge else m["h_um"]
    pin_len = 0.36
    out = []
    for partner, lo, hi, pins in segs:
        if lo is None:  # a whole side
            lo, hi = SEGMENT_EDGE_UM, length - SEGMENT_EDGE_UM
        n = len(pins)
        if n == 0:
            continue
        # capacity: each layer takes every len(layers)-th pin at two tracks
        for k, lay in enumerate(layers):
            share = len(pins[k :: len(layers)])
            if share * 2 * lay["pitch"] > (hi - lo) + 1e-6:
                raise SystemExit(
                    "plan_floorplan: %s: %d pins of partner %s do not fit %.1f um on %s "
                    "(%d on %s need %.1f um at two tracks); a wider side or a different cut"
                    % (
                        m["name"],
                        n,
                        partner,
                        hi - lo,
                        side,
                        share,
                        lay["name"],
                        share * 2 * lay["pitch"],
                    )
                )
        last = {lay["name"]: -1e9 for lay in layers}
        for i, pin in enumerate(pins):
            lay = layers[i % len(layers)]
            want = lo + (i + 0.5) * (hi - lo) / n
            k = math.floor((want - lay["offset"]) / lay["pitch"] + 0.5)
            x = lay["offset"] + k * lay["pitch"]
            if x < last[lay["name"]] + 2 * lay["pitch"] - 1e-9:
                x = last[lay["name"]] + 2 * lay["pitch"]
            last[lay["name"]] = x
            # the layer's wire width: at two, no asap7 M3 pin had an access
            # point in the parent's pin access (DRT-0073), every M5 pin did
            w = lay["width"]
            if horizontal_edge:
                y = m["h_um"] - pin_len / 2.0 if side == "top" else pin_len / 2.0
                out.append(
                    (pin, lay["name"], round(x, 4), round(y, 4), round(w, 4), pin_len)
                )
            else:
                xx = m["w_um"] - pin_len / 2.0 if side == "right" else pin_len / 2.0
                out.append(
                    (pin, lay["name"], round(xx, 4), round(x, 4), pin_len, round(w, 4))
                )
    return out


EXACT_TCL = """# Generated by plan_floorplan.py: every pin of {name} at an exact track
# coordinate, its partner pins on its {side} side in one run per partner
# block ordered by where the partner sits in the parent's plan
# (pin_partners: probe_pin_partners.tcl), alternating {layers}, and its
# clock pins where the parent's clock comes from. The parent builds its
# hole for {name} from this table (::plan_pins_only), so a pin the table
# does not name stops the floorplan: placed by anyone else, it would not
# meet the parent's.
set ::plan_pins({name}) {{
{rows}
}}
if {{ [info exists ::plan_pins_only] }} {{ return }}
set names {{}}
foreach bterm [[ord::get_db_block] getBTerms] {{
  if {{ [$bterm getSigType] ne "SIGNAL" && [$bterm getSigType] ne "CLOCK" }} {{ continue }}
  lappend names [$bterm getName]
}}
set placed {{}}
foreach {{pin layer x y w h}} $::plan_pins({name}) {{
  if {{ [lsearch -exact $names $pin] < 0 }} {{ continue }}
  place_pin -pin_name $pin -layer $layer -location [list $x $y] -pin_size [list $w $h] -force_to_die_boundary
  lappend placed $pin
}}
set rest {{}}
foreach n $names {{ if {{ [lsearch -exact $placed $n] < 0 }} {{ lappend rest $n }} }}
if {{ [llength $rest] > 0 }} {{
  utl::error FLW 4 "{name}_pins.tcl: [llength $rest] pins the plan does not place, [lrange $rest 0 9]; regenerate the plan from a pin_partners dump that names them"
}}
puts "{name}_pins.tcl: [llength $placed] pins placed by the plan on {sides}"
"""

PLACE_TCL = """# Generated by plan_floorplan.py: the planned floorplan, each block found
# by its master and placed R0 with -exact (mpl's snapper would move the
# origin off the pin lattice the plan put it on).
set block [ord::get_db_block]
# A macro built larger than the plan's outline is placed where the plan
# made room for the planned one: it overlaps a neighbour, and place_macro
# blames the neighbour (MPL-0041). Stop here, naming both. A smaller one
# fits the room (a register file generate_ram sizes, for one).
proc plan_check_size {{ what inst w h }} {{
  set dbu [[ord::get_db_tech] getDbUnitsPerMicron]
  set master [$inst getMaster]
  set bw [expr {{ double([$master getWidth]) / $dbu }}]
  set bh [expr {{ double([$master getHeight]) / $dbu }}]
  foreach {{built planned}} [list $bw $w $bh $h] {{
    if {{ $built - $planned > max(1.0, 0.005 * $planned) }} {{
      utl::error FLW 3 [format "plan: %s is %.3f x %.3f um as built, larger than the %.3f x %.3f um the plan made room for; build it to the plan's outline or regenerate the plan" $what $bw $bh $w $h]
    }}
  }}
}}
# A parent built as a macro (//tools/carve) has holes where the blocks
# go, at the top level: PLAN_BLOCKS_ELSEWHERE skips them here.
set plan_blocks {{
{rows}
}}
if {{ [info exists ::env(PLAN_BLOCKS_ELSEWHERE)] }} {{ set plan_blocks {{}} }}
foreach {{master x y w h}} $plan_blocks {{
  set insts {{}}
  foreach inst [$block getInsts] {{
    if {{ [[$inst getMaster] getName] eq $master }} {{ lappend insts $inst }}
  }}
  if {{ [llength $insts] != 1 }} {{
    utl::error FLW 1 "plan: $master has [llength $insts] instances, the plan places one"
  }}
  plan_check_size $master [lindex $insts 0] $w $h
  place_macro -macro_name [[lindex $insts 0] getName] -location [list $x $y] -orientation R0 -exact
  [lindex $insts 0] setPlacementStatus FIRM
  puts "place_macros.tcl: $master at $x $y um, R0"
}}
# The band the blocks occupy is the blocks' and the wires': a soft
# placement blockage over it, from the lowest block bottom to the lowest
# block top of the row (mirrored for a top row). Global placement blocks
# the sites of every blockage, soft or not, so no parent cell is seeded in
# a pocket under a shorter block or in a channel between two, where its
# wires would have to leave through the channel (XiangShan take 23: 7
# percent of the route-0 overflow). The detailed placer skips soft
# blockages (dbToOpendp.cpp), so the rows stay legal underneath, and the
# few hundred buffers repair_design puts there afterwards -- it respects
# neither rows nor blockages -- have a site under them. A hard blockage,
# or removing the rows, strands those buffers instead: the negotiation
# legaliser's initialSnap then relocates each by an expanding ring search
# whose cost grows with the distance, and the stage does not return
# (inventory entry 21).
set dbu [[ord::get_db_tech] getDbUnitsPerMicron]
set core [$block getCoreArea]
set bands 0
foreach {{lo hi}} {{
{bands}
}} {{
  set bl [odb::dbBlockage_create $block [$core xMin] [expr {{ int($lo * $dbu) }}] [$core xMax] [expr {{ int($hi * $dbu) }}]]
  $bl setSoft
  incr bands
}}
puts "place_macros.tcl: $bands soft placement blockage(s) over the blocks' bands; the rows stay"
# The plan's register files (AUTO_MEMORIES_REGFILES in mode netlist) are
# macros until the end of this step, each found by its instance and placed
# where the plan put it; they dissolve into their cells after it. The
# macro is the instance itself, or generate_ram's RAM, ram, inside the
# wrapper that takes the module's place.
foreach {{inst x y w h}} {{
{netlists}
}} {{
  set names [list $inst $inst/ram $inst.ram]
  foreach name $names {{
    set i [$block findInst $name]
    if {{ $i ne "NULL" }} {{ break }}
  }}
  # A kept module's instance name can hold the divider escaped, as
  # core\\/backend\\/inner_intRegion/intDataPath/intRegFile: the plan
  # writes the path unescaped, so compare the macros' names without the
  # escapes.
  if {{ $i eq "NULL" }} {{
    foreach m [$block getInsts] {{
      if {{ [[$m getMaster] isBlock] && [string map {{\\\\ ""}} [$m getName]] in $names }} {{
        set i $m
        break
      }}
    }}
  }}
  if {{ $i eq "NULL" }} {{
    utl::error FLW 2 "plan: no register file instance $inst"
  }}
  plan_check_size "register file $inst" $i $w $h
  place_macro -macro_name [$i getName] -location [list $x $y] -orientation R0 -exact
  $i setPlacementStatus FIRM
  puts "place_macros.tcl: register file $inst at $x $y um, R0"
}}
# Macros the plan does not name (the parent's own generated register files
# and memories) go around the planned blocks, which are FIRM and stay put.
set rest {{}}
foreach inst [$block getInsts] {{
  if {{ [[$inst getMaster] isBlock] && ![$inst isFixed] }} {{ lappend rest [$inst getName] }}
}}
if {{ [llength $rest] > 0 }} {{
  puts "place_macros.tcl: [llength $rest] macros not in the plan; rtl_macro_placer places them around the planned blocks"
  rtl_macro_placer -halo_width 2 -halo_height 2
}}
# The plan's placement regions: global placement keeps each instance's
# cells inside its box. Names compared without the escaped dividers.
set dbu [[ord::get_db_tech] getDbUnitsPerMicron]
foreach {{name prefix x0 y0 x1 y1}} {{
{regions}
}} {{
  set region [odb::dbRegion_create $block $name]
  odb::dbBox_create $region [expr {{ round($x0 * $dbu) }}] [expr {{ round($y0 * $dbu) }}] \\
    [expr {{ round($x1 * $dbu) }}] [expr {{ round($y1 * $dbu) }}]
  set group [odb::dbGroup_create $region $name]
  set n 0
  foreach inst [$block getInsts] {{
    if {{ [[$inst getMaster] isBlock] }} {{ continue }}
    # a kept module's cells are below it (/), a flattened one's beside
    # it with a dot (inner_LoadUnit_2.dataPath.s3Data)
    set iname [string map {{\\\\ ""}} [$inst getName]]
    if {{ [string first $prefix/ $iname] == 0 || [string first $prefix. $iname] == 0 }} {{
      $group addInst $inst
      incr n
    }}
  }}
  if {{ $n == 0 }} {{
    utl::error FLW 5 "plan: region $name holds no cell of $prefix"
  }}
  puts "place_macros.tcl: region $name at $x0 $y0 $x1 $y1 um: $n cells of $prefix"
}}
"""


def place_clock(m, side, rows, tech, clocks):
    """[(pin, layer, x_um, y_um, w_um, h_um)] for m's clock pins on side,
    the side that faces the parent's ports, where the top level's clock
    tree is: on the edge's upper pin layer, on the track nearest the
    side's centre that keeps two tracks from every pin already on that
    layer of that side."""
    horizontal_edge = side in ("top", "bottom")
    lay = tech["pin_layers_v" if horizontal_edge else "pin_layers_h"][-1]
    length = m["w_um"] if horizontal_edge else m["h_um"]
    pin_len = 0.36
    taken = []
    for pin, layer, x, y, w, h in rows:
        if layer != lay["name"]:
            continue
        on_side = {
            "bottom": abs(y - pin_len / 2.0) < 1e-6,
            "top": abs(y - (m["h_um"] - pin_len / 2.0)) < 1e-6,
            "left": abs(x - pin_len / 2.0) < 1e-6,
            "right": abs(x - (m["w_um"] - pin_len / 2.0)) < 1e-6,
        }[side]
        if on_side:
            taken.append(x if horizontal_edge else y)
    out = []
    centre = math.floor((length / 2.0 - lay["offset"]) / lay["pitch"] + 0.5)
    for clock in clocks:
        for step in range(int(length / lay["pitch"])):
            k = centre + (step + 1) // 2 * (1 if step % 2 else -1)
            t = lay["offset"] + k * lay["pitch"]
            if t < SEGMENT_EDGE_UM or t > length - SEGMENT_EDGE_UM:
                continue
            if all(abs(t - u) >= 2 * lay["pitch"] - 1e-9 for u in taken):
                break
        else:
            raise SystemExit(
                "plan_floorplan: %s: no free %s track on its %s side for clock %s"
                % (m["name"], lay["name"], side, clock)
            )
        taken.append(t)
        w = lay["width"]
        if horizontal_edge:
            y = m["h_um"] - pin_len / 2.0 if side == "top" else pin_len / 2.0
            out.append(
                (clock, lay["name"], round(t, 4), round(y, 4), round(w, 4), pin_len)
            )
        else:
            x = m["w_um"] - pin_len / 2.0 if side == "right" else pin_len / 2.0
            out.append(
                (clock, lay["name"], round(x, 4), round(t, 4), pin_len, round(w, 4))
            )
    return out


def previous_rows(directory, name, suffix=""):
    """The pin table a previous plan wrote for a block, pin -> row text, in
    its order; None when there is no previous plan for it."""
    if not directory:
        return None
    path = os.path.join(directory, name + suffix + "_pins.tcl")
    if not os.path.exists(path):
        return None
    m = re.search(
        r"set ::plan_pins\(" + re.escape(name) + r"\) \{\n(.*?)\n\}",
        open(path).read(),
        re.S,
    )
    if not m:
        return None
    rows = {}
    for line in m.group(1).split("\n"):
        if line.strip():
            rows[line.split()[0]] = line
    return rows


def stable_rows(name, rows, prev, tech, w_um, h_um):
    """A block's pin rows that keep the previous plan's: a pin it placed
    keeps its row exactly; a new pin starts where the fresh plan put it and
    moves to the nearest free track of its layer, never within two tracks
    of another pin on that edge; a pin gone is dropped. With no new and no
    gone pins the table is the previous one, byte for byte, so a block
    whose interface did not change keeps its cache key (a neighbour's new
    ports used to shift every pin of every block, rebuilding them all)."""
    pitch = {
        l_["name"]: l_["pitch"]
        for l_ in tech.get("pin_layers_v", []) + tech.get("pin_layers_h", [])
    }

    def edge(row):
        pin, layer, x, y, w, h = row.split()
        x, y, w, h = float(x), float(y), float(w), float(h)
        # a pin on a top or bottom edge is long in y and slides along x
        if h > w:
            return (layer, "x", round(y, 4)), x
        return (layer, "y", round(x, 4)), y

    fresh = {r.split()[0]: r for r in rows}
    kept = [prev[p] for p in prev if p in fresh]
    taken = {}
    for r in kept:
        key, pos = edge(r)
        taken.setdefault(key, []).append(pos)
    added = []
    for pin, r in fresh.items():
        if pin in prev:
            continue
        key, pos = edge(r)
        layer, axis, fixed = key
        step = pitch.get(layer, 0.048)
        length = w_um if axis == "x" else h_um
        lo, hi = SEGMENT_EDGE_UM, length - SEGMENT_EDGE_UM

        def free(q):
            return lo <= q <= hi and all(
                abs(q - o) >= 2 * step - 1e-9 for o in taken.get(key, [])
            )

        for k in range(0, int(length / step) + 2):
            cands = [pos + k * step, pos - k * step] if k else [pos]
            hit = next((q for q in cands if free(q)), None)
            if hit is not None:
                break
        else:
            raise SystemExit(
                "plan_floorplan: %s: no free %s track for new pin %s on its edge; "
                "the side is full, regenerate without --previous" % (name, layer, pin)
            )
        taken.setdefault(key, []).append(hit)
        p_, l_, x, y, w, h = r.split()
        if axis == "x":
            x = "{:.4f}".format(round(hit, 4))
        else:
            y = "{:.4f}".format(round(hit, 4))
        added.append("  {} {} {} {} {} {}".format(p_, l_, x, y, w, h))
    return kept + added


# a pins file's row: "  <pin> <layer> <x> <y> <w> <h>", um in the block's
# frame, the pin's centre and size (EXACT_TCL, and the kept plans' older
# files, which list their rows the same way)
PIN_ROW = re.compile(r"^  (\S+) (\S+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)$")


def _row_side(row):
    """(side, position along it) of a pins file row: a pin long in y sits
    on the bottom or top edge and slides along x, one long in x on the left
    or right edge and slides along y; pins sit on the die boundary, so a
    centre within a micron of 0 is the bottom or left edge."""
    _, _, x, y, w, h = row.split()
    x, y, w, h = float(x), float(y), float(w), float(h)
    if h > w:
        return ("bottom" if y < 1.0 else "top"), x
    return ("left" if x < 1.0 else "right"), y


def _sides(rows):
    """{side: [row index, by position along the side]}"""
    out = {}
    for i, r in enumerate(rows):
        side, pos = _row_side(r)
        out.setdefault(side, []).append((pos, i))
    return {s: [i for _, i in sorted(v)] for s, v in out.items()}


def order_pins(rows, orders, origin, fixed=(), who=""):
    """The pin order pin_order asks for, on the rows of one pins file in
    the parent's view of the block (its footprint, placed at origin).

    orders is [(regex, (x, y))]: the pins whose names the regex matches
    take, on each side they are on, the run of consecutive slots whose
    centre is nearest the anchor (x, y) along that side, in parent um; the
    other pins keep their order in the slots left. A slot is a row without
    its pin (layer, track, size), so the side keeps its tracks: no pin
    leaves its side or its track, and no two share one. The fixed pins (the
    clocks) keep their slots. Orders apply one after another. A regex that
    matches no pin stops the plan: a pin renamed would leave its group
    behind without a word.

    Returns ({side: [pin names in slot order]}, [report lines])."""
    sides = _sides(rows)
    names = {s: [rows[i].split()[0] for i in idx] for s, idx in sides.items()}
    report = []
    for regex, anchor in orders:
        pat = re.compile(regex)
        hit = False
        for side, idx in sides.items():
            along = 0 if side in ("bottom", "top") else 1
            pos = [_row_side(rows[i])[1] + origin[along] for i in idx]
            now = names[side]
            free = [k for k, n in enumerate(now) if n not in fixed]
            group = [now[k] for k in free if pat.search(now[k])]
            if not group:
                continue
            hit = True
            moved = set(group)
            rest = [now[k] for k in free if now[k] not in moved]
            m = len(group)
            start = min(
                range(len(free) - m + 1),
                key=lambda k: (
                    abs((pos[free[k]] + pos[free[k + m - 1]]) / 2.0 - anchor[along]),
                    k,
                ),
            )
            seq = rest[:start] + group + rest[start:]
            new = list(now)
            for k, n in zip(free, seq):
                new[k] = n
            was = {n: pos[k] for k, n in enumerate(now)}
            shift = [abs(pos[k] - was[n]) for k, n in enumerate(new) if n not in moved]
            report.append(
                "%s: %d pins /%s/ to %s %.1f-%.1f um, toward %.0f; %d others moved, "
                "at most %.1f um"
                % (
                    who,
                    m,
                    regex,
                    side,
                    pos[free[start]],
                    pos[free[start + m - 1]],
                    anchor[along],
                    sum(1 for s_ in shift if s_ > 1e-6),
                    max(shift or [0.0]),
                )
            )
            names[side] = new
        if not hit:
            raise SystemExit(
                "plan_floorplan: %s: pin_order /%s/ names no pin; the pins were "
                "renamed or the order is stale" % (who, regex)
            )
    return names, report


def reordered_rows(rows, order, who=""):
    """rows, in their own order, each slot given the pin order puts there
    ({side: [pin names in slot order]}, from order_pins on another file of
    the same block: its outline or footprint, which hold the same pins on
    the same sides). Only the pin names change; every slot's text stays."""
    sides = _sides(rows)
    out = list(rows)
    for side, idx in sides.items():
        names = order.get(side)
        if names is None:
            continue
        have = [rows[i].split()[0] for i in idx]
        if sorted(have) != sorted(names):
            raise SystemExit(
                "plan_floorplan: %s: the pins on its %s side differ between its "
                "outline's and its footprint's pins files; regenerate both"
                % (who, side)
            )
        for i, n in zip(idx, names):
            pin = rows[i].split()[0]
            out[i] = "  " + n + rows[i][len("  " + pin) :]
    return out


def _pin_order_sequence(plan):
    """The planned blocks with a pin_order, each after the blocks its
    partner_pins anchors read, so it faces where they end up."""
    specs = {m["name"]: m.get("pin_order") or [] for m in plan["macros"]}
    done, seq = set(), []

    def visit(name, path):
        if name in done:
            return
        if name in path:
            raise SystemExit(
                "plan_floorplan: pin_order anchors go round in a circle: %s"
                % " -> ".join(path + [name])
            )
        for spec in specs.get(name, []):
            if spec.get("partner_pins") and specs.get(spec["toward"]):
                visit(spec["toward"], path + [name])
        done.add(name)
        seq.append(name)

    for name in sorted(specs):
        if specs[name]:
            visit(name, [])
    return [n for n in seq if specs[n]]


def apply_pin_orders(plan, out, files):
    """Each block's pin_order applied to its pins files' rows.

    files is {block: {suffix: rows}}, suffix "" for the block's outline and
    "_mock" for its footprint; the parent sees the footprint when there is
    one, so the order is worked out there and the outline gets the same
    order. An anchor is the partner block's centre, or with partner_pins
    the mean place of those pins on the partner as the parent sees them,
    after the partner's own pin_order: the two ends then face each other.
    Returns ({block: {suffix: rows}} for the blocks it changed, report)."""
    by_name = {m["name"]: m for m in out["macros"]}
    clocks = set(plan["parent"].get("clock_pins", []))
    done = {}
    report = []

    def view(name):
        suffix = "_mock" if by_name[name].get("mock_area", 1.0) < 1.0 else ""
        rows = done.get(name, files.get(name, {})).get(suffix)
        if rows is None:
            raise SystemExit(
                "plan_floorplan: pin_order needs %s%s_pins.tcl, a block's exact "
                "pin table" % (name, suffix)
            )
        return suffix, rows

    for name in _pin_order_sequence(plan):
        m = by_name[name]
        orders = []
        for spec in plan_macro(plan, name)["pin_order"]:
            partner = spec.get("toward")
            if partner not in by_name or partner == name:
                raise SystemExit(
                    "plan_floorplan: %s: pin_order toward %r, which is not another "
                    "planned block" % (name, partner)
                )
            q = by_name[partner]
            if spec.get("partner_pins"):
                pat = re.compile(spec["partner_pins"])
                pts = []
                for r in view(partner)[1]:
                    pin, _, x, y = r.split()[:4]
                    if pat.search(pin):
                        pts.append((q["x_um"] + float(x), q["y_um"] + float(y)))
                if not pts:
                    raise SystemExit(
                        "plan_floorplan: %s: pin_order partner_pins /%s/ names no "
                        "pin of %s" % (name, spec["partner_pins"], partner)
                    )
                anchor = (
                    sum(p[0] for p in pts) / len(pts),
                    sum(p[1] for p in pts) / len(pts),
                )
            else:
                anchor = (q["x_um"] + q["w_um"] / 2.0, q["y_um"] + q["h_um"] / 2.0)
            orders.append((spec["pins"], anchor))
        suffix, rows = view(name)
        order, lines = order_pins(
            rows, orders, (m["x_um"], m["y_um"]), clocks, name + suffix
        )
        report += lines
        done[name] = {
            s: reordered_rows(r, order, name + s)
            for s, r in files.get(name, {}).items()
        }
    return done, report


def netlist_row(plan):
    """(width, height) of the row place_netlists lays along the region's
    top: the region has to be at least that wide and that tall, whatever
    its cell area alone would make it. Netlists with a fixed corner are
    not in the row; one at its owner is not either, but the region holds
    it."""
    gap = plan["margins"]["gap_um"]
    items = [n for n in plan.get("netlists") or [] if not ("x_um" in n and "y_um" in n)]
    row = [n for n in items if "owner_um" not in n]
    # a netlist at its owner needs the region to hold it, not the row's width
    w = max([2 * gap + n["w_um"] for n in items if "owner_um" in n] or [0.0])
    if row:
        w = max(w, gap * (len(row) + 1) + sum(n["w_um"] for n in row))
    if not items:
        return 0.0, 0.0
    return w, 2 * gap + max(n["h_um"] for n in items)


def place_netlists(out, plan):
    """[(module, instance, x_um, y_um, w_um, h_um)]: the parent's placed
    netlists in a row along the top of the logic region, left to right,
    gap_um apart, unless an entry fixes its corner or names where its
    owner's logic is (owner_um, at_owner). The region is where the
    parent's logic goes and the arrays are that logic's densest part; the
    top of it keeps them off the blocks' pin sides."""
    items = plan.get("netlists") or []
    if not items:
        return []
    gap = plan["margins"]["gap_um"]
    x0, y0, x1, y1 = out["region_um"]
    x = x0 + gap
    rows = []
    for n in items:
        w, h = n["w_um"], n["h_um"]
        if "owner_um" in n and not ("x_um" in n and "y_um" in n):
            rows.append(None)  # after the fixed corners and the row
            continue
        if "x_um" in n and "y_um" in n:
            rows.append(
                (
                    n["module"],
                    n["instance"],
                    round(n["x_um"], 3),
                    round(n["y_um"], 3),
                    w,
                    h,
                )
            )
            continue
        if x + w > x1 - gap + 1e-6:
            raise SystemExit(
                "plan_floorplan: the netlists do not fit in one row along the region's top "
                "(%s at x %.0f um, region %.0f wide); give %s its own x_um and y_um"
                % (n["module"], x, x1 - x0, n["module"])
            )
        y = y1 - gap - h
        rows.append((n["module"], n["instance"], round(x, 3), round(y, 3), w, h))
        x += w + gap
    taken = [r[2:] for r in rows if r]
    for k, n in enumerate(items):
        if rows[k] is None:
            ax, ay = at_owner(n, out["region_um"], gap, taken)
            rows[k] = (n["module"], n["instance"], ax, ay, n["w_um"], n["h_um"])
            taken.append(rows[k][2:])
    return rows


def _overlaps(a, b, gap):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (
        ax < bx + bw + gap - 1e-6
        and bx < ax + aw + gap - 1e-6
        and ay < by + bh + gap - 1e-6
        and by < ay + ah + gap - 1e-6
    )


def at_owner(n, region, gap, taken):
    """(x_um, y_um): the corner that centres netlist n on its owner_um,
    inside the region a gap from its edges and a gap clear of the
    netlists already placed (taken, [(x, y, w, h)]); when the centre is
    taken, the nearest free corner on a gap-sized grid around it."""
    x0, y0, x1, y1 = region
    w, h = n["w_um"], n["h_um"]
    lo_x, hi_x = x0 + gap, x1 - gap - w
    lo_y, hi_y = y0 + gap, y1 - gap - h
    if hi_x < lo_x - 1e-6 or hi_y < lo_y - 1e-6:
        raise SystemExit(
            "plan_floorplan: %s (%.0f x %.0f um) does not fit in the region"
            % (n["module"], w, h)
        )
    ox, oy = n["owner_um"]
    cx = min(max(ox - w / 2.0, lo_x), hi_x)
    cy = min(max(oy - h / 2.0, lo_y), hi_y)
    steps_x = int((hi_x - lo_x) / gap) + 1
    steps_y = int((hi_y - lo_y) / gap) + 1
    best = None
    for i in range(-steps_x, steps_x + 1):
        for j in range(-steps_y, steps_y + 1):
            x = min(max(cx + i * gap, lo_x), hi_x)
            y = min(max(cy + j * gap, lo_y), hi_y)
            d = abs(x - cx) + abs(y - cy)
            if best is not None and d >= best[0]:
                continue
            if any(_overlaps((x, y, w, h), t, gap) for t in taken):
                continue
            best = (d, x, y)
    if best is None:
        raise SystemExit(
            "plan_floorplan: no room in the region for %s next to its owner"
            % n["module"]
        )
    return round(best[1], 3), round(best[2], 3)


def plan_regions(out, plan):
    """The parent's placement regions (plan["parent"]["regions"]), each box
    checked to lie in the die and clear of every planned block."""
    regions = plan["parent"].get("regions") or []
    _, _, dx, dy = out["die_um"]
    for r in regions:
        x0, y0, x1, y1 = r["box_um"]
        if not (0 <= x0 < x1 <= dx and 0 <= y0 < y1 <= dy):
            raise SystemExit(
                "plan_floorplan: region {} {} is not inside the die".format(
                    r["name"], r["box_um"]
                )
            )
        for m in out["macros"]:
            if _overlaps(
                (x0, y0, x1 - x0, y1 - y0),
                (m["x_um"], m["y_um"], m["w_um"], m["h_um"]),
                0.0,
            ):
                raise SystemExit(
                    "plan_floorplan: region {} {} overlaps block {}".format(
                        r["name"], r["box_um"], m["name"]
                    )
                )
    return regions


def band_spans(out):
    """[(lo, hi)]: the y bands (um) a row of blocks owns: from the lowest
    bottom to the lowest top of a bottom row, from the highest bottom to
    the highest top of a top row. place_macros.tcl puts a soft placement
    blockage over each; the port strip between the band and the die edge
    stays clear of it, for the parent's port buffers."""
    bands = []
    bottom = [m for m in out["macros"] if m["region_side"] == "bottom"]
    if bottom:
        bands.append(
            (
                min(m["y_um"] for m in bottom),
                min(m["y_um"] + m["h_um"] for m in bottom),
            )
        )
    top = [m for m in out["macros"] if m["region_side"] == "top"]
    if top:
        bands.append(
            (max(m["y_um"] for m in top), max(m["y_um"] + m["h_um"] for m in top))
        )
    return bands


def block_bands(out):
    """band_spans as place_macros.tcl's rows."""
    return ["  %.3f %.3f" % band for band in band_spans(out)]


def _area(x0, y0, x1, y1):
    return "{:.3f} {:.3f} {:.3f} {:.3f}".format(x0, y0, x1, y1)


def emit(out, plan, directory, previous=None):
    """Write the flows' files into directory; returns the paths written."""
    import os

    margin = out["core_margin_um"]
    written = []

    def write(name, text):
        path = os.path.join(directory, name)
        with open(path, "w") as f:
            f.write(text)
        written.append(path)

    partners = {}
    if plan.get("pin_partners"):
        partners = read_partners(plan["pin_partners"])
    by_name_all = {q["name"] for q in out["macros"]}
    # the exact pin tables, {block: {suffix: rows}}, and their files' words
    exact, exact_text = {}, {}
    bzl = {"parent": {}, "macros": {}}
    dx, dy = out["die_um"][2], out["die_um"][3]
    bzl["parent"]["DIE_AREA"] = _area(0, 0, dx, dy)
    bzl["parent"]["CORE_AREA"] = _area(margin, margin, dx - margin, dy - margin)
    if plan["parent"].get("keep"):
        bzl["parent"]["SYNTH_KEEP_MODULES"] = " ".join(plan["parent"]["keep"])
    if plan["parent"].get("port_side"):
        write(
            "parent_pins.tcl", PARENT_PINS_TCL.format(side=plan["parent"]["port_side"])
        )
        bzl["parent"]["pins"] = "parent_pins.tcl"
    for m in out["macros"]:
        # the block's own pins on its own outline; a mocked block's pins
        # again on its footprint, for the mocked abstract the parent places
        shapes_ = [("", dict(m, w_um=m["own_w_um"], h_um=m["own_h_um"]))]
        if m["mock_area"] < 1.0:
            shapes_.append(("_mock", m))
        for suffix, pm in shapes_:
            side = pm["pin_side"]
            sides = side
            constraint = ONE_SIDE.format(side=side)
            if pm["two_sides"]:
                other = NEXT_SIDE[side]
                sides = side + " and " + other
                constraint = TWO_SIDES.format(side=side, other=other)
            if pm["name"] in partners and not pm["two_sides"]:
                ports_outer = (
                    not out.get("port_side") or pm["region_side"] == out["port_side"]
                )
                inner, outer = split_groups(
                    fold_partners(partners[pm["name"]], by_name_all, pm["name"]),
                    ports_outer,
                )
                by_side = {side: {}}
                if plan["margins"].get("pins_any_edge"):
                    by_name_out = {q["name"]: q for q in out["macros"]}
                    for partner, pins in inner.items():
                        sd_ = (
                            facing_side(by_name_out[pm["name"]], partner, by_name_out)
                            or side
                        )
                        by_side.setdefault(sd_, {})[partner] = pins
                else:
                    by_side[side] = inner
                segs = []
                for sd_, groups_ in by_side.items():
                    if groups_:
                        segs += [
                            (sd_,) + s_
                            for s_ in pin_segments(dict(pm, pin_side=sd_), groups_, out)
                        ]
                if outer:
                    # ports and unconnected pins on the outer side, one
                    # segment each sized by its pins: two groups over the
                    # whole side put pins on the same tracks (GRT-0080)
                    segs += [
                        (OUTER[side],) + s_
                        for s_ in pin_segments(
                            dict(pm, pin_side=OUTER[side]), outer, out
                        )
                    ]
                tech = plan["tech"]
                if "pin_layers_v" in tech and "pin_layers_h" in tech:
                    pin_rows = []
                    sides_used = []
                    for sd in [side, OUTER[side]] + [
                        x
                        for x in ("left", "right", "top", "bottom")
                        if x not in (side, OUTER[side])
                    ]:
                        on_side = [
                            (p_, lo, hi, pins)
                            for sd_, p_, lo, hi, pins in segs
                            if sd_ == sd
                        ]
                        if not on_side:
                            continue
                        sides_used.append(sd)
                        mm = dict(pm, pin_side=sd)
                        for pin, layer, x, y, w, h in place_exact(mm, on_side, tech):
                            pin_rows.append(
                                "  {} {} {:.4f} {:.4f} {:.4f} {:.4f}".format(
                                    pin, layer, x, y, w, h
                                )
                            )
                    clocks = plan["parent"].get("clock_pins", [])
                    if clocks:
                        clock_side = out.get("port_side") or "bottom"
                        mm = dict(pm, pin_side=clock_side)
                        rows_ = [
                            tuple(
                                [r.split()[0], r.split()[1]]
                                + [float(v) for v in r.split()[2:]]
                            )
                            for r in pin_rows
                        ]
                        for pin, layer, x, y, w, h in place_clock(
                            mm, clock_side, rows_, tech, clocks
                        ):
                            pin_rows.append(
                                "  {} {} {:.4f} {:.4f} {:.4f} {:.4f}".format(
                                    pin, layer, x, y, w, h
                                )
                            )
                        if clock_side not in sides_used:
                            sides_used.append(clock_side)
                    prev = previous_rows(previous, pm["name"], suffix)
                    if prev is not None:
                        pin_rows = stable_rows(
                            pm["name"], pin_rows, prev, tech, pm["w_um"], pm["h_um"]
                        )
                    # written once every block's rows are known: a
                    # pin_order may face a neighbour's pins (apply_pin_orders)
                    exact.setdefault(pm["name"], {})[suffix] = pin_rows
                    exact_text[(pm["name"], suffix)] = dict(
                        name=pm["name"],
                        side=side,
                        sides=" and ".join(sides_used),
                        layers="/".join(
                            l_["name"]
                            for l_ in tech[
                                (
                                    "pin_layers_v"
                                    if side in ("top", "bottom")
                                    else "pin_layers_h"
                                )
                            ]
                        ),
                    )
                    pm["pin_segments"] = [
                        {
                            "side": sd,
                            "partner": p_,
                            "lo_um": lo,
                            "hi_um": hi,
                            "pins": len(pins),
                        }
                        for sd, p_, lo, hi, pins in segs
                    ]
                    pm["pins_placed_exact"] = len(pin_rows)
                    # the block's entry and its place_macros row follow below,
                    # like every other block's: this branch only chose its pins file
                    text = None
                else:
                    text = SEGMENTS_TCL.format(
                        name=pm["name"],
                        side=side,
                        count=len(segs),
                        segments="\n".join(
                            SEGMENT_TCL.format(
                                partner=partner,
                                n=len(pins),
                                side=sd,
                                region=(
                                    "*"
                                    if lo is None
                                    else "{:.3f}-{:.3f}".format(lo, hi)
                                ),
                                pins=" ".join(pins),
                            )
                            for sd, partner, lo, hi, pins in segs
                        ),
                    )
                    pm["pin_segments"] = [
                        {
                            "side": sd,
                            "partner": p_,
                            "lo_um": lo,
                            "hi_um": hi,
                            "pins": len(pins),
                        }
                        for sd, p_, lo, hi, pins in segs
                    ]
            else:
                text = PINS_TCL.format(
                    name=pm["name"],
                    side=side,
                    sides=sides,
                    region_side=pm["region_side"],
                    constraint=constraint,
                )
            if text is not None:
                write(pm["name"] + suffix + "_pins.tcl", text)
            if not suffix:
                m.update(
                    {k: pm[k] for k in ("pin_segments", "pins_placed_exact") if k in pm}
                )
        w, h = m["own_w_um"], m["own_h_um"]
        entry = {
            "DIE_AREA": _area(0, 0, w, h),
            "CORE_AREA": _area(margin, margin, w - margin, h - margin),
            "pin_side": side,
            "x_um": m["x_um"],
            "y_um": m["y_um"],
        }
        if m["mock_area"] < 1.0:
            entry["MOCK_AREA"] = "{:.4f}".format(m["mock_area"])
        # an empty list is stated too: the block flattens everything
        keep = plan_macro(plan, m["name"]).get("keep")
        if keep is not None:
            entry["SYNTH_KEEP_MODULES"] = " ".join(keep)
        bzl["macros"][m["name"]] = entry
    ordered, report = apply_pin_orders(plan, out, exact)
    out["pin_order"] = report
    for (name, suffix), words in sorted(exact_text.items()):
        rows = ordered.get(name, exact[name])[suffix]
        write(
            name + suffix + "_pins.tcl", EXACT_TCL.format(rows="\n".join(rows), **words)
        )
    netlists = place_netlists(out, plan)
    write("place_macros.tcl", place_macros_tcl(out, plan, netlists))
    if netlists:
        bzl["parent"]["netlists"] = netlist_entries(netlists)
        out["netlists"] = bzl["parent"]["netlists"]
    if plan["parent"].get("clock_pins"):
        bzl["parent"]["clock_pins"] = list(plan["parent"]["clock_pins"])
    write("plan.bzl", plan_bzl_text(bzl))
    return written


def macro_row(m):
    """A block's row in place_macros.tcl: master, origin and footprint."""
    return "  {} {:.3f} {:.3f} {:.3f} {:.3f}".format(
        m["name"], m["x_um"], m["y_um"], m["w_um"], m["h_um"]
    )


def place_macros_tcl(out, plan, netlists):
    """place_macros.tcl: the blocks, their bands, the netlists (rows of
    place_netlists) and the plan's regions."""
    regions = plan_regions(out, plan)
    return PLACE_TCL.format(
        regions="".join(
            "  {} {} {:.3f} {:.3f} {:.3f} {:.3f}\n".format(
                r["name"], r["instance"], *r["box_um"]
            )
            for r in regions
        ).rstrip("\n"),
        rows="\n".join(macro_row(m) for m in out["macros"]),
        bands="\n".join(block_bands(out)),
        netlists="".join(
            "  {} {:.3f} {:.3f} {:.3f} {:.3f}\n".format(i_, x, y, w, h)
            for m_, i_, x, y, w, h in netlists
        ).rstrip("\n"),
    )


def netlist_entries(netlists):
    """plan.bzl's parent netlists, from rows of place_netlists."""
    return [
        {"module": m_, "instance": i_, "x_um": x, "y_um": y, "w_um": w, "h_um": h}
        for m_, i_, x, y, w, h in netlists
    ]


def plan_bzl_text(bzl):
    """plan.bzl: PLAN, a Starlark dict. buildifier wants a trailing comma on
    the last element of a multi-line dict or list (a lookahead, so a closer
    that ends one element and precedes another closer gets its comma too),
    so the emitted file is the file the linter leaves alone and the drift
    tests compare bytes."""
    starlark = re.sub(
        r"([^\[{,\s])(?=\n\s*[\]}])",
        r"\1,",
        json.dumps(bzl, indent=4, sort_keys=True),
    )
    return (
        '"""Generated by plan_floorplan.py from the macro selection tables; do not edit."""\n\n'
        "PLAN = " + starlark + "\n"
    )


def read_plan_bzl(path):
    """PLAN from an emitted plan.bzl: a Starlark dict literal, which Python
    reads."""
    text = open(path).read()
    m = re.search(r"^PLAN\s*=\s*", text, re.M)
    if not m:
        raise SystemExit("plan_floorplan: no PLAN in %s" % path)
    return ast.literal_eval(text[m.end() :])


# the side of the region a block sits on, from the side its pins face
REGION_SIDE = {pin: region for region, pin in FACING.items()}


def kept_layout(plan, directory):
    """layout()'s result for a plan emitted before into directory, kept as
    it is: its die, each block's place, outline and footprint, from its
    plan.bzl; the plan's netlists at their own corners (kept_netlists).

    The plan itself must still describe that floorplan: the same blocks,
    the same keep lists. A plan that changed anything else is a new plan,
    regenerated without --keep."""
    bzl = read_plan_bzl(os.path.join(directory, "plan.bzl"))
    names = sorted(m["name"] for m in plan["macros"])
    if names != sorted(bzl["macros"]):
        raise SystemExit(
            "plan_floorplan: --keep %s plans the blocks %s, the plan names %s: "
            "regenerate the plan without --keep"
            % (directory, ", ".join(sorted(bzl["macros"])), ", ".join(names))
        )
    keeps = [
        (
            "the parent's",
            plan["parent"].get("keep"),
            bzl["parent"].get("SYNTH_KEEP_MODULES"),
        )
    ]
    keeps += [
        (
            name + "'s",
            plan_macro(plan, name).get("keep"),
            bzl["macros"][name].get("SYNTH_KEEP_MODULES"),
        )
        for name in names
    ]
    for who, keep, kept in keeps:
        if (" ".join(keep) if keep is not None else None) != kept:
            raise SystemExit(
                "plan_floorplan: --keep %s: %s keep list is not the plan's; a "
                "block keeps what its outline was sized for, so regenerate the "
                "plan without --keep" % (directory, who)
            )
    die = [float(v) for v in bzl["parent"]["DIE_AREA"].split()]
    core = [float(v) for v in bzl["parent"]["CORE_AREA"].split()]
    margin = core[0] - die[0]
    if abs(margin - plan["parent"]["core_margin_um"]) > 1e-6:
        raise SystemExit(
            "plan_floorplan: --keep %s has a core margin of %.3f um, the plan %.3f"
            % (directory, margin, plan["parent"]["core_margin_um"])
        )
    macros = []
    for name, e in bzl["macros"].items():
        own = [float(v) for v in e["DIE_AREA"].split()]
        own_w, own_h = own[2] - own[0], own[3] - own[1]
        mock = float(e.get("MOCK_AREA", "1.0"))
        side = REGION_SIDE[e["pin_side"]]
        macros.append(
            {
                "name": name,
                "region_side": side,
                "pin_side": e["pin_side"],
                "x_um": e["x_um"],
                "y_um": e["y_um"],
                # the footprint, as layout() scales it
                "w_um": round(own_w * mock, 3),
                "h_um": round(own_h * mock, 3),
                "own_w_um": round(own_w, 3),
                "own_h_um": round(own_h, 3),
                "mock_area": mock,
                "orient": "R0",
            }
        )
    # in layout()'s order: by side, then along it
    macros.sort(
        key=lambda m: (
            SIDES.index(m["region_side"]),
            m["x_um"] if m["region_side"] in ("bottom", "top") else m["y_um"],
        )
    )
    out = {
        "kept": directory,
        "die_um": die,
        "core_margin_um": margin,
        "macros": macros,
    }
    out["netlists"] = netlist_entries(kept_netlists(out, plan))
    return out


def kept_netlists(out, plan):
    """Rows of place_netlists for a kept floorplan (kept_layout): each of
    the plan's netlists at its own corner, x_um and y_um, which it must
    have, since the kept files do not record the logic region an owner_um
    would need. Each must lie inside the core the flow snaps to, and clear
    the blocks' footprints, the soft blockages over their bands and the
    other netlists, all by a gap; anything else stops the plan, naming
    what it hits."""
    gap = plan["margins"]["gap_um"]
    dx0, dy0, dx1, dy1 = out["die_um"]
    m = out["core_margin_um"]
    x0 = math.ceil((dx0 + m) / 0.054 - 1e-9) * 0.054
    y0 = math.ceil((dy0 + m) / 0.27 - 1e-9) * 0.27
    x1 = math.floor((dx1 - m) / 0.054 + 1e-9) * 0.054
    y1 = math.floor((dy1 - m) / 0.27 + 1e-9) * 0.27
    hits = [
        ("block " + b["name"], (b["x_um"], b["y_um"], b["w_um"], b["h_um"]))
        for b in out["macros"]
    ]
    hits += [
        ("the blocks' band %.3f-%.3f" % (lo, hi), (x0, lo, x1 - x0, hi - lo))
        for lo, hi in band_spans(out)
    ]
    rows = []
    for n in plan.get("netlists") or []:
        if not ("x_um" in n and "y_um" in n):
            raise SystemExit(
                "plan_floorplan: --keep places %s at its own x_um and y_um: the "
                "kept floorplan records no logic region to put it in" % n["module"]
            )
        x, y, w, h = round(n["x_um"], 3), round(n["y_um"], 3), n["w_um"], n["h_um"]
        if (
            x < x0 + gap - 1e-6
            or y < y0 + gap - 1e-6
            or x + w > x1 - gap + 1e-6
            or y + h > y1 - gap + 1e-6
        ):
            raise SystemExit(
                "plan_floorplan: %s at %.3f %.3f (%.3f x %.3f um) is not inside "
                "the core a gap clear" % (n["module"], x, y, w, h)
            )
        for what, box in hits:
            if _overlaps((x, y, w, h), box, gap):
                raise SystemExit(
                    "plan_floorplan: %s at %.3f %.3f (%.3f x %.3f um) is within "
                    "a gap of %s" % (n["module"], x, y, w, h, what)
                )
        rows.append((n["module"], n["instance"], x, y, w, h))
        hits.append(("register file " + n["module"], (x, y, w, h)))
    return rows


def kept_summary(out):
    lines = [
        "kept die {:.3f} x {:.3f} um and {} blocks from {}".format(
            out["die_um"][2], out["die_um"][3], len(out["macros"]), out["kept"]
        )
    ]
    for n in out["netlists"]:
        lines.append(
            "  {module}: {w_um:.3f} x {h_um:.3f} um at {x_um:.3f} {y_um:.3f}".format(
                **n
            )
        )
    return "\n".join(lines)


def emit_kept(out, plan, directory):
    """Write a kept floorplan (kept_layout) into directory: every pins file
    of the kept plan byte for byte, but for the pin names a block's
    pin_order moves along its kept slots (apply_pin_orders),
    place_macros.tcl in this planner's template with the plan's netlists,
    and plan.bzl with its parent's netlists replaced. Returns the paths
    written."""
    written = []
    kept = out["kept"]
    if os.path.realpath(kept) != os.path.realpath(directory):
        for f in sorted(os.listdir(kept)):
            if f.endswith("_pins.tcl"):
                shutil.copyfile(os.path.join(kept, f), os.path.join(directory, f))
                written.append(os.path.join(directory, f))
    # a block's pin_order moves pins along its kept sides: only the names in
    # its rows change, every other byte of its pins files stays
    files, lines = {}, {}
    for m in out["macros"]:
        for suffix in ("", "_mock"):
            path = os.path.join(directory, m["name"] + suffix + "_pins.tcl")
            if not os.path.exists(path):
                continue
            text = open(path).read().split("\n")
            at = [i for i, l_ in enumerate(text) if PIN_ROW.match(l_)]
            if at:
                files.setdefault(m["name"], {})[suffix] = [text[i] for i in at]
                lines[(m["name"], suffix)] = (path, text, at)
    ordered, out["pin_order"] = apply_pin_orders(plan, out, files)
    for name, by_suffix in ordered.items():
        for suffix, rows in by_suffix.items():
            path, text, at = lines[(name, suffix)]
            for i, r in zip(at, rows):
                text[i] = r
            with open(path, "w") as f:
                f.write("\n".join(text))
            if path not in written:
                written.append(path)
    rows = [
        (n["module"], n["instance"], n["x_um"], n["y_um"], n["w_um"], n["h_um"])
        for n in out["netlists"]
    ]
    bzl = read_plan_bzl(os.path.join(kept, "plan.bzl"))
    if rows:
        bzl["parent"]["netlists"] = netlist_entries(rows)
    else:
        bzl["parent"].pop("netlists", None)
    for name, text in [
        ("place_macros.tcl", place_macros_tcl(out, plan, rows)),
        ("plan.bzl", plan_bzl_text(bzl)),
    ]:
        path = os.path.join(directory, name)
        with open(path, "w") as f:
            f.write(text)
        written.append(path)
    return written


def main(argv):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("plan")
    ap.add_argument("--out", help="JSON of the result")
    ap.add_argument(
        "--previous",
        metavar="DIR",
        help="a previous plan's emitted directory: a block's pins it placed keep "
        "their rows, new pins take free tracks, so an unchanged block's pins file "
        "stays byte-identical; may be the --emit directory itself",
    )
    ap.add_argument(
        "--emit",
        metavar="DIR",
        help="write the flows' files (pin constraints, macro placement, plan.bzl)",
    )
    ap.add_argument(
        "--keep",
        metavar="DIR",
        help="a plan emitted before: keep its die, its blocks and every pins file, "
        "and place only the plan's netlists, each at its own x_um and y_um; may be "
        "the --emit directory itself",
    )
    a = ap.parse_args(argv[1:])
    if a.keep and a.previous:
        ap.error("--keep keeps every pins file; --previous has nothing to do")
    plan = load_plan(a.plan)
    if a.keep:
        out = kept_layout(plan, a.keep)
        print(kept_summary(out))
    else:
        out = layout(plan)
        print(summary(out))
    problems = check(out)
    if a.out:
        with open(a.out, "w") as f:
            json.dump(out, f, indent=1, sort_keys=True)
    if a.emit and not problems:
        paths = (
            emit_kept(out, plan, a.emit)
            if a.keep
            else emit(out, plan, a.emit, a.previous)
        )
        for line in out.get("pin_order", []):
            print("pin_order " + line)
        for path in paths:
            print("wrote " + path)
    for p in problems:
        print("plan_floorplan: " + p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
