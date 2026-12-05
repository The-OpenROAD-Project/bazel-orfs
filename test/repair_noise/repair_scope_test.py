"""The repair-scope parsers and statistics, on hand-written log lines."""

import os
import tempfile
import unittest

import repair_scope as rs

GRT_R2R = """\
[INFO ORD-0030] Using 32 thread(s).
repair_timing -setup_margin 0 -phases PARALLEL_EVAL -effort high -repair_tns 100 -setup -path_group reg2reg -verbose
[INFO RSZ-0228] Created path group 'reg2reg'.
       0* |       0 |       0 |        0 |      0 |     0 |    +0.0% |  -18.081 |      -18.1 |      1 | u130/D
    final |       0 |       1 |        3 |      0 |     0 |    +0.5% |  -16.532 |      -16.5 |      1 | u130/D
[WARNING RSZ-0062] Unable to repair all setup violations.
repair_timing -setup_margin 0 -phases PARALLEL_EVAL -effort high -repair_tns 100 -setup -path_group in2reg -verbose
    final |       0 |       0 |        0 |      0 |     0 |    +0.0% |  169.330 |        0.0 |      0 | u63/D
[INFO RSZ-0098] No setup violations found
repair_timing -setup_margin 0 -phases PARALLEL_EVAL -effort high -repair_tns 100 -hold -verbose
[INFO RSZ-0033] No hold violations found.
repair_timing -setup -sequence "vt_swap reroute" -repair_tns 0 -verbose -path_group reg2reg
repair_scope: reg2reg -16.328077 core_clock 310.000000
repair_scope: in2reg 169.330185 core_clock 310.000000
repair_scope: reg2out -36.763618 vclk_core_clock 310.000000
repair_scope: in2out none
repair_scope: all -36.763618 vclk_core_clock 310.000000
Elapsed time: 0:02.51[h:]min:sec. CPU time: user 6.37 sys 0.39 (268%).
"""

GRT_LEGACY = """\
repair_timing -setup_margin 0 -hold_margin 0 -repair_tns 100 -verbose
repair_timing -setup -sequence "vt_swap reroute" -repair_tns 0 -verbose
repair_scope: reg2reg none
repair_scope: all -0.25 clk 5.0
Elapsed time: 1:02:03.5[h:]min:sec.
"""


def _write(text):
    fd, path = tempfile.mkstemp(suffix=".log")
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    return path


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.r2r = _write(GRT_R2R)
        self.legacy = _write(GRT_LEGACY)

    def tearDown(self):
        os.remove(self.r2r)
        os.remove(self.legacy)

    def test_groups_and_period_reg2reg(self):
        g = rs.parse_groups(self.r2r)
        self.assertIsNone(g["in2out"])
        self.assertEqual(g["reg2out"]["clock"], "vclk_core_clock")
        p, cls = rs.period_ps(g, "asap7/gcd")
        self.assertEqual(cls, "reg2reg")
        self.assertAlmostEqual(p, 326.328077)

    def test_period_falls_back_to_all_in_platform_units(self):
        g = rs.parse_groups(self.legacy)
        p, cls = rs.period_ps(g, "sky130hd/x")
        self.assertEqual(cls, "all")
        self.assertAlmostEqual(p, 5250.0)

    def test_elapsed(self):
        self.assertAlmostEqual(rs.elapsed_s(self.r2r), 2.51)
        self.assertAlmostEqual(rs.elapsed_s(self.legacy), 3723.5)
        self.assertIsNone(rs.elapsed_s(None))

    def test_repair_r2r(self):
        r = rs.parse_repair(self.r2r)
        self.assertEqual(r["policy"], "PARALLEL_EVAL")
        self.assertEqual(r["effort"], ["high"])
        self.assertEqual(r["path_groups"], ["reg2reg", "in2reg", "reg2reg"])
        self.assertEqual(r["threads"], 32)
        self.assertEqual(rs.stop_summary(r), "gave up")
        self.assertEqual(
            r["group_final_wns"], [["reg2reg", -16.532], ["in2reg", 169.33]]
        )
        self.assertEqual(
            rs.witness("pe_r2r", {"cts": r, "grt": r}),
            [],
        )
        self.assertTrue(rs.witness("pe", {"cts": r, "grt": r}))

    def test_repair_legacy(self):
        r = rs.parse_repair(self.legacy)
        self.assertEqual(r["policy"], "LEGACY")
        self.assertEqual(r["effort"], [])
        self.assertEqual(rs.witness("ctl", {"cts": r, "grt": r}), [])
        bad = rs.witness("pe", {"cts": r, "grt": r})
        self.assertIn("cts: policy LEGACY", bad)


class VerdictTest(unittest.TestCase):
    def _row(self, key, ctl, pe, r2r, sigma, policy="LEGACY"):
        return {
            "key": key,
            "sigma_ps": sigma,
            "ctl_policy": policy,
            "arms": {
                "ctl": {"period_ps": ctl},
                "pe": {"period_ps": pe},
                "pe_r2r": {"period_ps": r2r},
            },
        }

    def test_z_and_exclusion(self):
        rows = [
            self._row("a", 100.0, 90.0, 80.0, 5.0),
            self._row("b", 200.0, 200.0, 190.0, 5.0, policy="PARALLEL_EVAL"),
        ]
        v = rs.verdicts(rows)
        # pe is counted only where the control runs LEGACY
        self.assertEqual(v["pe"]["n"], 1)
        self.assertAlmostEqual(v["pe"]["per_design"]["a"]["z"], -2.0)
        self.assertEqual(v["pe_r2r"]["n"], 2)
        self.assertAlmostEqual(v["pe_r2r"]["Z"], (-4.0 - 2.0) / 2**0.5)
        self.assertEqual(v["pe_r2r"]["beyond_2sigma_better"], 1)
        self.assertEqual(rs.verdict_word(v["pe_r2r"]), "better, beyond the noise")
        # B against A: the ordering alone
        self.assertAlmostEqual(v["r2r_only"]["per_design"]["b"]["z"], -2.0)
        self.assertAlmostEqual(v["pe_r2r"]["Z_pair"], v["pe_r2r"]["Z"] / 2**0.5)

    def test_lean_is_not_beyond(self):
        v = {"Z": -2.4, "Z_pair": -1.7, "better": 10, "worse": 5, "n": 15}
        self.assertTrue(rs.verdict_word(v).startswith("leans better"))

    def test_runtime_floor_needs_same_result(self):
        same = self._row("a", 1.0, 1.0, 1.0, 1.0, policy="PARALLEL_EVAL")
        for arm, t in (("ctl", 10.0), ("pe", 15.0)):
            same["arms"][arm].update({"grt_s": t, "groups": {"reg2reg": 1}})
        diff = self._row("b", 1.0, 1.0, 1.0, 1.0, policy="PARALLEL_EVAL")
        diff["arms"]["ctl"].update({"grt_s": 1.0, "groups": {"reg2reg": 1}})
        diff["arms"]["pe"].update({"grt_s": 9.0, "groups": {"reg2reg": 2}})
        self.assertEqual(rs.runtime_floor([same, diff]), [1.5])

    def test_nothing_measured(self):
        self.assertEqual(rs.verdict_word(rs.verdicts([])["pe"]), "not yet measured")

    def test_report_needs_results(self):
        old = rs.RESULTS
        rs.RESULTS = "/nonexistent/results.json"
        try:
            with self.assertRaises(SystemExit) as e:
                rs._load()
            self.assertIn("run the campaign first", str(e.exception))
        finally:
            rs.RESULTS = old

    def test_render_marks_unmeasured(self):
        text = rs.render(
            {"designs": [self._row("asap7/gcd", 300.0, 300.0, 290.0, 3.0)]}
        )
        self.assertIn("| asap7/ibex | not yet measured |", text)


if __name__ == "__main__":
    unittest.main()
