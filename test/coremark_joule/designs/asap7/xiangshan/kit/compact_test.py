"""compact.py: a block's region is its macros plus its standard cells at
the density, square unless the macros need more of an axis; the core is
the design's area over the utilization; the blocks keep the plan's rows
and order, abutting; the register files land in the band between the
rows; a floorplan that cannot fit, or that packs the standard cells
beyond the density, is refused."""

import math
import os
import sys
import tempfile
import unittest

import compact


def macro(name, x0, y0, x1, y1):
    return {"name": name, "master": "SRAM", "orient": "R0", "box": [x0, y0, x1, y1]}


def block(name, x, y, side, macros, std):
    return {
        "name": name,
        "x": x,
        "y": y,
        "side": side,
        "die": [0, 0, 100, 100],
        "macros": macros,
        "std": std,
    }


class Region(unittest.TestCase):
    def test_square(self):
        # 400 um2 of macros, 650 um2 of cells at 0.65: 1,400 um2
        w, h = compact.region([macro("m", 0, 0, 20, 20)], 650, 0.65, [0, 0, 40, 40])
        self.assertAlmostEqual(w, math.sqrt(1400))
        self.assertAlmostEqual(h, w)

    def test_wide_macros_widen_it(self):
        # a 60 x 5 um macro row in a 100 x 10 um block, on a 1,000 um2 region:
        # 60 + 0.25 x 40 = 70 wide, 1,000 / 70 tall
        w, h = compact.region([macro("m", 0, 0, 60, 5)], 455, 0.65, [0, 0, 100, 10])
        self.assertAlmostEqual(w, 70)
        self.assertAlmostEqual(w * h, 300 + 455 / 0.65)

    def test_covered(self):
        self.assertEqual(compact.covered([(0, 10), (5, 20), (30, 40)]), 30)


class Layout(unittest.TestCase):
    def sized(self, name, w, h):
        return {"name": name, "size": (w, h)}

    def test_square_when_it_fits(self):
        core, origins, rf = compact.layout(
            10000,
            [self.sized("A", 50, 40)],
            [self.sized("B", 50, 40)],
            [],
            [0, 0, 100, 100],
            0,
        )
        self.assertEqual(core, [0, 0, 100, 100])
        self.assertEqual(origins, {"A": (25, 0), "B": (25, 60)})

    def test_register_file_between_rows(self):
        rf = {"name": "rf", "x": 0, "y": 0, "w": 30, "h": 15}
        core, origins, at = compact.layout(
            10000,
            [self.sized("A", 50, 40)],
            [self.sized("B", 50, 40)],
            [rf],
            [0, 0, 100, 100],
            0,
        )
        x, y = at["rf"]
        # on the bottom row's skyline: on A where it overlaps A, else on the floor
        self.assertTrue(y == 0 or (y == 40 and x + 30 > 25 and x < 75))
        self.assertLessEqual(y + 15, 100 - (40 if x + 30 > 25 and x < 75 else 0))

    def test_register_file_beside_a_tall_column(self):
        # the rows leave no band, the register file goes where a row is short
        rf = {"name": "rf", "x": 50, "y": 0, "w": 30, "h": 30}
        bottom = [self.sized("A", 50, 60), self.sized("C", 50, 20)]
        top = [self.sized("B", 50, 40), self.sized("D", 50, 30)]
        core, origins, at = compact.layout(
            10000, bottom, top, [rf], [0, 0, 100, 100], 0
        )
        x, y = at["rf"]
        self.assertGreaterEqual(x, 50)
        self.assertEqual(y, 20)

    def test_core_on_the_site_grid(self):
        core, origins, rf = compact.layout(
            10000,
            [self.sized("A", 50, 40)],
            [self.sized("B", 50, 40)],
            [],
            [0, 0, 100, 100],
            2,
            (0.054, 0.27),
        )
        # 2 um rounds up to 2.052 and 2.16, the core's sides up to the grid
        self.assertEqual(core[:2], [2.052, 2.16])
        for v, step in ((core[2] - core[0], 0.054), (core[3] - core[1], 0.27)):
            self.assertAlmostEqual(v / step, round(v / step), places=6)
        self.assertGreaterEqual((core[2] - core[0]) * (core[3] - core[1]), 10000)

    def test_nothing_fits(self):
        rf = {"name": "rf", "x": 0, "y": 0, "w": 100, "h": 30}
        self.assertIsNone(
            compact.layout(
                10000,
                [self.sized("A", 100, 50)],
                [self.sized("B", 100, 40)],
                [rf],
                [0, 0, 100, 100],
                0,
            )
        )


def plan():
    blocks = [
        block(
            "A",
            0,
            0,
            100,
            [macro("a/m", 0, 0, 20, 20), macro("a/n", 20, 0, 40, 20)],
            2000,
        ),
        block("B", 200, 0, 100, [macro("b/m", 80, 80, 100, 100)], 1000),
        block("C", 0, 400, 100, [macro("c/m", 40, 40, 60, 60)], 1500),
    ]
    regfiles = [{"name": "core/rf", "x": 150, "y": 200, "w": 30, "h": 30}]
    return blocks, regfiles


class Compact(unittest.TestCase):
    def test_floorplan(self):
        blocks, regfiles = plan()
        std = 2000 + 1000 + 1500 + 3000
        fp = compact.compact(blocks, regfiles, std, [0, 0, 300, 500], 0.5, 0.65, 2)
        macro_um2 = 4 * 400 + 900
        c = fp["core"]
        self.assertAlmostEqual(
            (c[2] - c[0]) * (c[3] - c[1]), (std + macro_um2) / 0.5, places=2
        )
        self.assertAlmostEqual(fp["utilization"], 0.5, places=6)
        self.assertEqual(c[:2], [2, 2])
        self.assertEqual(fp["die"], [0, 0, c[2] + 2, c[3] + 2])
        by = {b["name"]: b for b in fp["blocks"]}
        # A and B abut on the bottom edge, in the plan's order; C on the top
        self.assertAlmostEqual(
            by["A"]["origin"][0] + by["A"]["size"][0], by["B"]["origin"][0], places=3
        )
        self.assertEqual(by["A"]["origin"][1], 2)
        self.assertAlmostEqual(
            by["C"]["origin"][1] + by["C"]["size"][1], c[3], places=3
        )
        # the macros keep their sizes and relative order; abutting stay abutting
        boxes = {m["name"]: m["box"] for m in fp["macros"]}
        self.assertAlmostEqual(boxes["a/m"][2], boxes["a/n"][0])
        self.assertAlmostEqual(boxes["a/m"][2] - boxes["a/m"][0], 20)
        # B's macro in its top right corner stays there
        self.assertAlmostEqual(
            boxes["b/m"][2], by["B"]["origin"][0] + by["B"]["size"][0], places=3
        )
        # the register file sits between the rows: clear of every region
        rf = boxes["core/rf"]
        for b in by.values():
            x0, y0 = b["origin"]
            x1, y1 = x0 + b["size"][0], y0 + b["size"][1]
            self.assertFalse(
                rf[0] < x1 and x0 < rf[2] and rf[1] < y1 - 1e-6 and y0 + 1e-6 < rf[3],
                b["name"],
            )

    def test_beyond_density_refused(self):
        blocks, regfiles = plan()
        with self.assertRaises(ValueError):
            compact.compact(blocks, regfiles, 7500, [0, 0, 300, 500], 0.9, 0.65, 2)


class Main(unittest.TestCase):
    def test_writes_everything(self):
        with tempfile.TemporaryDirectory() as d:
            csv = os.path.join(d, "a.csv")
            with open(csv, "w") as f:
                f.write("# die 0 0 100 100\nname,master,x0,y0,x1,y1,orient,status\n")
                f.write("a/m,SRAM,10,10,30,30,R0,FIRM\n")
            cells = os.path.join(d, "a.txt")
            with open(cells, "w") as f:
                f.write("std_um2 2000.0\n")
            flat = os.path.join(d, "flat.txt")
            with open(flat, "w") as f:
                f.write("std_um2 3000.0\n")
            out, args, rep = (os.path.join(d, n) for n in ("m.tcl", "a.json", "r.txt"))
            sys.argv = [
                "compact",
                "--utilization", "0.5",
                "--density", "0.65",
                "--margin", "2",
                "--plan-core", "0 0 300 300",
                "--flat-cells", flat,
                "--block", "A,0,0,100,%s,%s" % (csv, cells),
                "--out", out,
                "--arguments", args,
                "--report", rep,
            ]  # fmt: skip
            compact.main()
            with open(out) as f:
                tcl = f.read()
            with open(args) as f:
                js = f.read()
        self.assertIn("{A {a/m} SRAM", tcl)
        self.assertIn("set xs_kit_regfiles {\n}", tcl)
        self.assertIn('"DIE_AREA": "0.000 0.000', js)
        self.assertIn('"CORE_AREA": "2.000 2.000', js)


if __name__ == "__main__":
    unittest.main()
