"""kpi.py's design period: the slowest part, and a lower bound until every
part, the Top of a carved run included, is measured."""

import unittest

import kpi


class DesignPeriodTest(unittest.TestCase):
    def test_slowest_part_sets_the_period(self):
        run = {"blocks": {"Rob": 2117, "XSTile_parent": 2111}, "top_ps": 2300}
        self.assertEqual(kpi.design_ps(run), 2300)
        run["top_ps"] = 1900
        self.assertEqual(kpi.design_ps(run), 2117)

    def test_carved_run_without_the_top_is_a_lower_bound(self):
        run = {"blocks": {"Rob": 2117, "XSTile_parent": 2111}}
        self.assertFalse(kpi.measured_all(run))
        run["top_ps"] = 2300
        self.assertTrue(kpi.measured_all(run))

    def test_flat_parent_run_needs_only_its_blocks(self):
        self.assertTrue(kpi.measured_all({"parent_ps": 2504, "blocks": {"Rob": 1939}}))
        self.assertFalse(kpi.measured_all({"parent_ps": 2504}))

    def test_table_marks_the_lower_bound(self):
        runs = [
            {
                "date": "2026-11-03",
                "note": "no Top",
                "blocks": {"Rob": 2117, "XSTile_parent": 2111},
            },
            {
                "date": "2026-11-04",
                "note": "Top",
                "blocks": {"Rob": 2117, "XSTile_parent": 2111},
                "top_ps": 2050,
            },
        ]
        rows = kpi.table(runs).splitlines()[2:]
        self.assertIn("| ≥ 2,117 |", rows[0])
        self.assertIn("| 2,117 | 2,050 |", rows[1])


class SdcTest(unittest.TestCase):
    """A period is measured against its row's SDC; the table says which,
    with the parent's worst slack, and the chart marks where it changes."""

    def test_parent_wns_recorded_or_derived(self):
        self.assertEqual(
            kpi.parent_wns(
                {"sdc_ps": 1800, "parent_ps": 2377, "wns_ps": {"parent": -577}}
            ),
            -577,
        )
        # period = SDC - WNS
        self.assertEqual(kpi.parent_wns({"sdc_ps": 473, "parent_ps": 1822}), -1349)
        self.assertIsNone(kpi.parent_wns({"parent_ps": 1822}))
        self.assertIsNone(kpi.parent_wns({"sdc_ps": 473}))

    def test_sdc_changes(self):
        runs = [{"sdc_ps": 800}, {"sdc_ps": 473}, {"sdc_ps": 473}, {"sdc_ps": 1800}]
        self.assertEqual(kpi.sdc_changes(runs), [(1, 473), (3, 1800)])

    def test_table_gives_sdc_and_parent_wns(self):
        runs = [
            {
                "date": "2026-11-21",
                "sdc_ps": 1800,
                "note": "n",
                "parent_ps": 2377,
                "blocks": {"Frontend": 1858},
                "wns_ps": {"parent": -577, "Frontend": -58},
            }
        ]
        head, _, row = kpi.table(runs).splitlines()
        self.assertIn("| date | SDC | design | Top | parent | parent WNS |", head)
        self.assertIn("| 2026-11-21 | 1,800 | 2,377 |  | 2,377 | -577 |", row)


class FlatFlowTest(unittest.TestCase):
    def test_flat_flow_against_its_hierarchical_run(self):
        runs = [
            {
                "date": "2026-12-04",
                "note": "",
                "parent_ps": 1964,
                "blocks": {"Rob": 1800},
                "flat": {"period_ps": 1937},
            },
        ]
        rows = [
            {
                "flow": "XSTile_flat",
                "date": "2026-12-06",
                "die_um": [3263.2, 3263.2],
                "utilization": 0.18,
                "sdc_ps": 1800,
                "period_ps": 2100,
                "wns_ps": -300,
                "macro_placement": "rtl_macro_placer",
                "legal": "yes",
                "stages": {"grt": {"minutes": 480, "peak_gb": 130}},
                "vs_run": 1,
            },
            {
                "flow": "XSTile_flat_kit",
                "date": "2026-12-07",
                "sdc_ps": 1800,
                "stopped": "floorplan",
                "macro_placement": "the kit's",
                "legal": "no",
                "vs_run": 1,
            },
        ]
        text = kpi.flat_flow_table(rows, runs)
        self.assertIn(
            "| `XSTile_flat` | 2026-12-06 | 3,263 x 3,263 | 10.65 | 0.18 | 1,800 | 2,100 | -300 |",
            text,
        )
        self.assertIn("| 8.0 / 130 |", text)
        self.assertIn("run 1: parent 1,964, timed flat 1,937", text)
        self.assertIn("not reached: floorplan", text)
        self.assertIn("| `XSTile_flat_kit` | 2026-12-07 |  |  |  | 1,800 |", text)
        self.assertIsNone(kpi.flat_flow_table([], runs))

    def test_flat_flow_counts_endpoints_over_the_sdc_and_the_goal(self):
        # 10 ps bins from 1,780 ps: 5 endpoints under the SDC, 3 + 2 at or
        # over it, none at the goal; a row without a histogram says nothing
        h = {"bin_ps": 10, "from_ps": 1780, "counts": [4, 1, 3, 2]}
        self.assertEqual(kpi.at_or_over(h, 1800), 5)
        self.assertEqual(kpi.at_or_over(h, 2000), 0)
        runs = [{"date": "2026-12-04", "note": "", "parent_ps": 1964, "blocks": {}}]
        row = {
            "flow": "XSTile_flat_c75",
            "date": "2026-12-08",
            "sdc_ps": 1800,
            "period_ps": 1811,
            "wns_ps": -11,
            "macro_placement": "the kit's, compacted",
            "legal": "yes",
            "stages": {"synth": {"minutes": 60, "peak_gb": 9}},
            "histogram": h,
            "vs_run": 1,
        }
        text = kpi.flat_flow_table([row, dict(row, histogram=None)], runs)
        head, _, with_hist, without = text.splitlines()
        self.assertIn("| synth h / GB | floorplan h / GB |", head)
        self.assertIn("| endpoints over SDC / over 2,000 |", head)
        self.assertIn("| 1.0 / 9 |  |  |  |  | 5 / 0 |", with_hist)
        self.assertIn("| 1.0 / 9 |  |  |  |  |  |", without)

    def test_flat_facts_leave_the_unknown_empty(self):
        # a row that reached global route with everything recorded, one
        # with nothing beyond its period, and one that stopped earlier
        h = {"bin_ps": 10, "from_ps": 1780, "counts": [4, 1, 3, 2]}
        full = {
            "flow": "XSTile_flat_c75",
            "sdc_ps": 1800,
            "period_ps": 1811,
            "wns_ps": -11,
            "stage": "grt",
            "corner": "FF",
            "vt": ["RVT", "LVT"],
            "synthesis": "hierarchical",
            "synth_flow": "XSTile_flat",
            "histogram": h,
            "tools": {
                "orfs": "58710a4b342a",
                "openroad": "f2bd51d8592e",
                "yosys": "0.68",
            },
            "instances": {"synth_std_cells": 8602726, "cts_hold_buffers": 262650},
            "steps": [
                {"step": "kpi", "seconds": 60, "peak_gb": 111.5, "cpu_pct": 568},
                {"step": "4_1_cts", "seconds": 42057, "peak_gb": 98.6, "cpu_pct": 239},
            ],
        }
        bare = {"flow": "XSTile_flat", "sdc_ps": 1800, "period_ps": 2601}
        bare["instances"] = {"synth_std_cells": 8602726}
        stopped = {"flow": "XSTile_flat_u30", "sdc_ps": 1800, "stopped": "floorplan"}
        facts = kpi.flat_facts_table([full, bare, stopped]).splitlines()
        self.assertEqual(len(facts), 4)
        self.assertIn(
            "| `XSTile_flat_c75` | grt | 1,800 | 1,811 | -11 | FF | RVT LVT "
            "| hierarchical (`XSTile_flat_synth`) | 10 | 5 | 0 "
            "| 58710a4b | f2bd51d8 |  | 0.68 |",
            facts[2],
        )
        self.assertIn(
            "| `XSTile_flat` |  | 1,800 | 2,601 |  |  |  |  |  |  |  |", facts[3]
        )
        inst = kpi.flat_instances_table([full, bare, stopped]).splitlines()
        self.assertEqual(inst[0], "| count | `XSTile_flat_c75` | `XSTile_flat` |")
        self.assertIn("| standard cells at synthesis | 8,602,726 | 8,602,726 |", inst)
        self.assertIn("| hold buffers in CTS | 262,650 |  |", inst)
        self.assertEqual(len(inst), 4)
        steps = kpi.flat_steps_table([full, bare, stopped]).splitlines()
        self.assertEqual(steps[2], "| 4_1_cts | 701.0 / 98.6 / 239 |")
        self.assertEqual(steps[3], "| kpi | 1.0 / 111.5 / 568 |")
        self.assertIsNone(kpi.flat_facts_table([stopped]))
        self.assertIsNone(kpi.flat_instances_table([stopped]))
        self.assertIsNone(kpi.flat_steps_table([stopped]))


if __name__ == "__main__":
    unittest.main()
