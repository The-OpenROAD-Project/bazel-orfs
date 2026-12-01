"""StubToyTop's synthesis, floorplan and place write the same files on the
full macro models as on their stubs (orfs_flow macro_lib_stubs)."""

import os
import sys
import unittest

COMPARED = (
    "1_2_yosys.v",
    "1_synth.odb",
    "1_synth.sdc",
    "2_floorplan.odb",
    "2_floorplan.sdc",
    "3_place.odb",
    "3_place.sdc",
)

PATHS = []


def _by_variant(paths):
    variants = {"full": {}, "stubs": {}}
    for path in paths:
        parts = path.split("/")
        for variant, files in variants.items():
            if variant in parts and os.path.basename(path) in COMPARED:
                files[os.path.basename(path)] = path
    return variants


class LibStubsIdenticalTest(unittest.TestCase):
    def test_outputs_identical(self):
        variants = _by_variant(PATHS)
        for variant, files in variants.items():
            self.assertEqual(sorted(files), sorted(COMPARED), variant)
        for name in COMPARED:
            with open(variants["full"][name], "rb") as f:
                full = f.read()
            with open(variants["stubs"][name], "rb") as f:
                stubs = f.read()
            self.assertTrue(full == stubs, name + " differs")


if __name__ == "__main__":
    PATHS.extend(sys.argv[1:])
    del sys.argv[1:]
    unittest.main()
