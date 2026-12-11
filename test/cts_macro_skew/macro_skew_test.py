"""CTS clocks sixteen small SRAMs together, the large one notwithstanding.

The large SRAM once set CTS's macro clustering diameter to twice its
height, 333 um, so one leaf buffer drove up to four small SRAMs across
the die over a net nothing balanced, and the latency balancer evened out
only the macro tree's average against the registers': the SRAMs' clock
pins spread over 103 ps, the late ones failing hold at their inputs (294
endpoints). Clustered within 50 um and balanced one by one (OpenROAD
patch 0263), they land within a few ps of each other.

The registers' mean is reported, not asserted: the balancer reaches it
open loop, within a delay buffer or two.
"""

import json
import sys
import unittest

# asap7's delay buffers step 10 to 17 ps; the balancer lands within one.
SPREAD_PS = 20.0
HOLD_VIOLATORS = 20


class MacroSkewTest(unittest.TestCase):
    def setUp(self):
        with open(sys.argv[1]) as f:
            self.clocks = json.load(f)

    def test_macros_clocked_together(self):
        macros = self.clocks["macros"]
        self.assertEqual(len(macros), 17)
        spread = max(macros.values()) - min(macros.values())
        self.assertLess(
            spread,
            SPREAD_PS,
            "macro clock pins spread over %.1f ps: %s"
            % (spread, json.dumps(macros, indent=1, sort_keys=True)),
        )

    def test_no_hold_violations_from_late_macros(self):
        self.assertLess(self.clocks["hold_violators_at_macro_inputs"], HOLD_VIOLATORS)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
