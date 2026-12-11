"""harvest.py and report.py on small fixtures."""

import json
import os
import tempfile
import unittest

import harvest
import report

POWER = """Group                  Internal  Switching    Leakage      Total
                          Power      Power      Power      Power (Watts)
----------------------------------------------------------------
Sequential             1.00e-03   2.00e-04   1.00e-06   1.20e-03  20.0%
Combinational          2.00e-03   1.00e-03   2.00e-06   3.00e-03  50.0%
Clock                  1.00e-03   5.00e-04   0.00e+00   1.50e-03  25.0%
Macro                  2.00e-04   0.00e+00   1.00e-04   3.00e-04   5.0%
Pad                    0.00e+00   0.00e+00   0.00e+00   0.00e+00   0.0%
----------------------------------------------------------------
Total                  4.20e-03   1.70e-03   1.03e-04   6.00e-03 100.0%
"""


def probe(stem, reg2reg):
    return {
        "stage": stem,
        "period_ps": 1000,
        "setup_ws_reg2reg": reg2reg,
        "setup_ws_in2reg": -12.5,
        "setup_ws_reg2out": 3.0,
        "setup_ws_in2out": "none",
        "hold_ws": 4.25,
        "setup_tns": -1234.0,
        "power_report": POWER,
        "check_setup": "Warning: There are 2 unclocked register/latch pins.\n",
        "die_area_um2": 20000.0,
        "core_area_um2": 18000.0,
        "std_cell_area_um2": 7000.0,
        "macro_area_um2": 2720.0,
        "std_cells": 45000,
        "flops": 9000,
        "buffers": 3000,
        "inverters": 2000,
        "macros": 8,
    }


class HarvestTest(unittest.TestCase):
    def write(self, directory, name, text):
        path = os.path.join(directory, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_logs_and_probes(self):
        d = tempfile.mkdtemp()
        footer = "Elapsed time: {}[h:]min:sec. CPU time: user 1 sys 0 (99%). Peak memory: {}KB.\n"
        paths = [
            self.write(d, "1_2_yosys.log", footer.format("3:33.45", 354424)),
            self.write(
                d, "4_1_cts.log", "[ 12.0] " + footer.format("1:02:03.50", 2097152)
            ),
            self.write(
                d,
                "5_1_grt.log",
                "Total            1000      500    50.00%     7 /  3 /  4\n"
                "Total            1000      400    40.00%     2 /  1 /  5\n"
                "[INFO GRT-0018] Total wirelength: 123456.78 um\n"
                + footer.format("5:00.00", 1048576),
            ),
            self.write(
                d,
                "5_2_route.log",
                "Number of violations = 12.\nNumber of violations = 0.\n"
                + footer.format("10:00.00", 1048576),
            ),
            self.write(
                d,
                "6_final_probe.jsonl",
                '{"key": "stage", "value": "6_final"}\n{"key": "period_ps", "value": 1000}\n',
            ),
            self.write(d, "no_footer.log", "nothing\n"),
        ]
        # a log a later stage carries again counts once
        result = harvest.harvest(paths + [paths[0]])
        self.assertEqual(
            sorted(result["steps"]), ["1_2_yosys", "4_1_cts", "5_1_grt", "5_2_route"]
        )
        self.assertAlmostEqual(result["steps"]["1_2_yosys"]["elapsed_s"], 213.45)
        self.assertAlmostEqual(result["steps"]["4_1_cts"]["elapsed_s"], 3723.5)
        self.assertAlmostEqual(result["steps"]["4_1_cts"]["peak_mb"], 2048.0)
        self.assertEqual(result["steps"]["5_2_route"]["stage"], "route")
        self.assertEqual(result["grt_overflow"], 5)
        self.assertEqual(result["grt_wirelength_um"], 123456.78)
        self.assertEqual(result["drc_violations"], 0)
        self.assertEqual(result["probes"]["6_final"]["period_ps"], 1000)


class ReportTest(unittest.TestCase):
    def results(self):
        return {
            "steps": {
                "1_2_yosys": {"stage": "synth", "elapsed_s": 120.0, "peak_mb": 512.0},
                "1_1_yosys_canonicalize": {
                    "stage": "synth",
                    "elapsed_s": 60.0,
                    "peak_mb": 256.0,
                },
            },
            "probes": {
                "5_1_grt": probe("5_1_grt", -80.0),
                "6_final": probe("6_final", 20.0),
            },
            "grt_overflow": 0,
            "run": {
                "bazel_orfs_commit": "abc123",
                "started": "2026-12-11 19:57 CET",
                "executor": "local",
                "loadavg_at_start": 0.38,
            },
        }

    def test_period_is_sdc_minus_reg2reg(self):
        self.assertEqual(report.period_ps(probe("x", -80.0)), 1080.0)
        self.assertEqual(report.period_ps(probe("x", 20.0)), 980.0)
        self.assertIsNone(
            report.period_ps({"period_ps": 1000, "setup_ws_reg2reg": "none"})
        )

    def test_power_rows(self):
        groups = report.power(POWER)
        self.assertEqual(groups["Total"], (4.2e-3, 1.7e-3, 1.03e-4, 6.0e-3))
        self.assertEqual(len(groups), 6)

    def test_stage_times(self):
        stages = report.stage_times(self.results()["steps"])
        self.assertEqual(stages["synth"], (180.0, 512.0))

    def test_markdown_says_what_is_missing(self):
        text = report.markdown(self.results())
        self.assertIn("| grt | 1,000 | -80.0 | 1,080.0 | 926 |", text)
        self.assertIn("| final | 1,000 | 20.0 | 980.0 | 1,020 |", text)
        # route never ran: its row and the DRC count say so
        self.assertIn("| route | not yet measured | not yet measured |", text)
        self.assertIn("| detailed route violations | not yet measured |", text)
        self.assertIn("| in2reg | 800 | -12.5 | 800 | -12.5 |", text)
        self.assertIn("2 unclocked register/latch pins", text)
        self.assertIn("| Total | 4.200 | 1.700 | 0.103 | 6.000 |", text)
        self.assertIn("| macros | 8 |", text)
        self.assertIn("| 1-minute load average at start | 0.38 |", text)

    def test_empty_results(self):
        text = report.markdown({})
        self.assertIn("| grt | not yet measured |", text)
        self.assertIn("### Power (final)\n\nnot yet measured", text)
        self.assertIn("### Run\n\nnot yet measured", text)

    def test_csv(self):
        rows = report.csv_rows(self.results())
        self.assertIn(["5_1_grt", "period_ps", 1080.0], rows)
        self.assertIn(["synth", "1_2_yosys.elapsed_s", 120.0], rows)
        self.assertIn(["6_final", "power_total_w.Total", 6.0e-3], rows)


if __name__ == "__main__":
    unittest.main()
