"""flist.bzl is upstream's synthesis file list at the pinned commits.

The flow reads the files flist.bzl lists, in its order. This recomputes
the list from the pinned Flist.cva6 and hpdcache.Flist by upstream's own
recipe (flist.py) and fails when the two differ, as after a bump.
"""

import sys
import unittest

from python.runfiles import runfiles

import flist

RUNFILES = runfiles.Create()


def read(rlocation):
    with open(RUNFILES.Rlocation(rlocation)) as f:
        return f.read()


class FlistTest(unittest.TestCase):
    def test_flist_bzl_is_upstreams_list(self):
        cva6, hpdcache, listed = (read(p) for p in sys.argv[1:4])
        expected = flist.labels(cva6, hpdcache, "cv32a60x")
        self.assertEqual(listed.split(), expected)

    def test_recipe_order(self):
        """Packages first, hpdcache_pkg after them, the tracer left out."""
        cva6 = "\n".join(
            [
                "+incdir+${CVA6_REPO_DIR}/core/include/",
                "${CVA6_REPO_DIR}/core/a.sv",
                "${CVA6_REPO_DIR}/core/include/${TARGET_CFG}_config_pkg.sv",
                "${CVA6_REPO_DIR}/common/local/util/instr_tracer.sv",
                "-F ${HPDCACHE_DIR}/rtl/hpdcache.Flist",
            ]
        )
        hpdcache = "\n".join(
            [
                "+incdir+${HPDCACHE_DIR}/rtl/include",
                "${HPDCACHE_DIR}/rtl/src/hpdcache_pkg.sv",
                "${HPDCACHE_DIR}/rtl/src/b_pkg.sv",
            ]
        )
        self.assertEqual(
            flist.synth_flist(cva6, hpdcache, "cv32a60x"),
            [
                "${CVA6_REPO_DIR}/core/include/cv32a60x_config_pkg.sv",
                "${HPDCACHE_DIR}/rtl/src/b_pkg.sv",
                "${HPDCACHE_DIR}/rtl/src/hpdcache_pkg.sv",
                "${CVA6_REPO_DIR}/core/a.sv",
            ],
        )

    def test_submodules_map_to_their_archives(self):
        self.assertEqual(
            flist.label("${CVA6_REPO_DIR}/core/cvfpu/src/fpnew_pkg.sv"),
            "@cvfpu//:src/fpnew_pkg.sv",
        )
        self.assertEqual(
            flist.label(
                "${CVA6_REPO_DIR}/core/cvfpu/src/fpu_div_sqrt_mvp/hdl/a.sv"
            ),
            "@fpu_div_sqrt_mvp//:hdl/a.sv",
        )
        self.assertEqual(
            flist.label("${HPDCACHE_DIR}/rtl/src/a.sv"), "@cv_hpdcache//:rtl/src/a.sv"
        )


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
