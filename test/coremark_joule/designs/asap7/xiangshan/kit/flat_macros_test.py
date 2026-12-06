"""flat_macros.py: a block dissolved into the kit's flat floorplan keeps
its macros' sizes, keeps abutting macros abutting, shrinks only the
stretches no macro covers, and lands at the block's origin; a floorplan
with an overlap or a macro outside the core is refused."""

import os
import sys
import tempfile
import unittest

import flat_macros


def write_block(d, rows, die="0 0 100 100"):
    path = os.path.join(d, "block.csv")
    with open(path, "w") as f:
        f.write("# die %s\n" % die)
        f.write("name,master,x0,y0,x1,y1,orient,status\n")
        for r in rows:
            f.write(",".join(str(v) for v in r) + ",FIXED\n")
    return path


ROWS = [
    ("a/m", "SRAM", 0, 0, 20, 10, "R0"),
    ("b.m", "SRAM", 20, 0, 40, 10, "MX"),
    ("c/m", "RF", 70, 50, 80, 60, "R0"),
]


class Dissolve(unittest.TestCase):
    def test_squeeze_at_origin(self):
        with tempfile.TemporaryDirectory() as d:
            die, macros = flat_macros.read_block(write_block(d, ROWS))
        out, footprint = flat_macros.dissolve("B", (100, 200), 0.8, die, macros)
        self.assertEqual(footprint, (80.0, 80.0))
        boxes = {m["name"]: m["box"] for m in out}
        # x: macros cover 50 of 100 um, the other 50 shrink to 30 (0.6)
        # y: macros cover 20 of 100 um, the other 80 shrink to 60 (0.75)
        self.assertEqual(boxes["a/m"], [100, 200, 120, 210])
        self.assertEqual(boxes["b.m"], [120, 200, 140, 210])
        self.assertEqual(boxes["c/m"], [158, 240, 168, 250])
        self.assertEqual({m["name"]: m["orient"] for m in out}["b.m"], "MX")


class Main(unittest.TestCase):
    def run_main(self, d, rows, core):
        out = os.path.join(d, "macros.tcl")
        sys.argv = [
            "flat_macros",
            "--core",
            core,
            "--block",
            "B,100,200,0.8,%s" % write_block(d, rows),
            "--regfile",
            "core/rf,10,10,30,30",
            "--out",
            out,
        ]
        flat_macros.main()
        with open(out) as f:
            return f.read()

    def test_writes_every_macro(self):
        with tempfile.TemporaryDirectory() as d:
            tcl = self.run_main(d, ROWS, "5 5 400 400")
        self.assertIn("{B 100.0000 200.0000 80.0000 80.0000 3}", tcl)
        self.assertIn("{B {c/m} RF 158.0000 240.0000 168.0000 250.0000 R0}", tcl)
        self.assertIn("{core/rf 10.0000 10.0000}", tcl)

    def test_outside_core_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit):
                self.run_main(d, ROWS, "5 5 160 400")

    def test_overlap_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit):
                self.run_main(
                    d, ROWS + [("d/m", "RF", 75, 55, 85, 65, "R0")], "5 5 400 400"
                )


if __name__ == "__main__":
    unittest.main()
