"""mac_gds writes a merged stream file.

The top cell is in it, and every cell it places is defined in the same
file: the standard cells were merged in, not left as references.
"""

import struct
import sys
import unittest

GDS = [p for p in sys.argv[1:] if p.endswith(".gds")]

STRNAME = 0x06
SNAME = 0x12


def _records(data):
    pos = 0
    while pos + 4 <= len(data):
        length, kind = struct.unpack(">HB", data[pos : pos + 3])
        if length < 4:
            raise AssertionError("bad record length %d at %d" % (length, pos))
        yield kind, data[pos + 4 : pos + length]
        pos += length


def _name(payload):
    return payload.rstrip(b"\0").decode("ascii")


class MacGdsTest(unittest.TestCase):
    def setUp(self):
        self.assertEqual(len(GDS), 1, sys.argv[1:])
        with open(GDS[0], "rb") as f:
            data = f.read()
        self.defined = set()
        self.placed = set()
        for kind, payload in _records(data):
            if kind == STRNAME:
                self.defined.add(_name(payload))
            elif kind == SNAME:
                self.placed.add(_name(payload))

    def test_top_cell(self):
        self.assertIn("mac", self.defined)

    def test_placed_cells_are_defined(self):
        self.assertTrue(self.placed, "no cell is placed")
        self.assertEqual(self.placed - self.defined, set())


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
