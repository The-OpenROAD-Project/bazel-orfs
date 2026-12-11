"""check_design.py's checks, on small fixtures."""

import unittest

import check_design

SDC = """set clk_name core_clock
set clk_port_name clk_i
set clk_period 1000
set in2reg_max [expr { $clk_period * 0.8 }]
set reg2out_max [expr { $clk_period * 0.8 }]
set in2out_max [expr { $clk_period * 0.6 }]
# set_input_delay in a comment is not a constraint
source $::env(PLATFORM_DIR)/constraints.sdc
"""

MEMORIES = {
    "memories": [
        {"name": name, "rows": rows, "bits": bits, "kind": "fakeram"}
        for name, (rows, bits, _) in check_design.MACROS.items()
    ]
    + [{"name": "load_unit.$auto$proc_rom$0", "rows": 128, "bits": 2, "kind": "flops"}]
}


def netlist(instances=2, hart=31, probes=True):
    lines = ["module cva6(clk_i, hart_id_i);", "  input [%d:0] hart_id_i;" % hart]
    if probes:
        lines.append("  output [99:0] rvfi_probes_o;")
    for master in check_design.MACROS:
        for i in range(instances):
            lines += [
                "  %s \\u_%s_%d  (" % (master, master, i),
                "    .clk(clk_i)",
                "  );",
            ]
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


class SdcTest(unittest.TestCase):
    def test_study_sdc(self):
        self.assertEqual(check_design.check_sdc(SDC), [])

    def test_input_delay_refused(self):
        sdc = SDC + "set_input_delay 100 -clock core_clock [all_inputs]\n"
        self.assertEqual(check_design.check_sdc(sdc), ["set_input_delay is used"])

    def test_other_period_refused(self):
        sdc = SDC.replace("clk_period 1000", "clk_period 910")
        self.assertEqual(check_design.check_sdc(sdc), ["clk_period is not 1000"])

    def test_platform_sdc_required(self):
        sdc = SDC.replace("source", "# source")
        self.assertEqual(
            check_design.check_sdc(sdc),
            ["the platform constraints.sdc is not sourced"],
        )


class SynthTest(unittest.TestCase):
    def test_intended(self):
        self.assertEqual(check_design.check_synth(MEMORIES, netlist()), [])

    def test_missing_instances(self):
        problems = check_design.check_synth(MEMORIES, netlist(instances=1))
        self.assertEqual(len(problems), 4)

    def test_missing_macro(self):
        memories = {"memories": MEMORIES["memories"][1:]}
        self.assertEqual(len(check_design.check_synth(memories, netlist())), 1)

    def test_64_bit_refused(self):
        self.assertEqual(
            check_design.check_synth(MEMORIES, netlist(hart=63)),
            ["hart_id_i is not 32 bits: not a 32-bit configuration"],
        )

    def test_probes_kept(self):
        self.assertEqual(
            check_design.check_synth(MEMORIES, netlist(probes=False)),
            ["rvfi_probes_o is gone; upstream has it"],
        )


if __name__ == "__main__":
    unittest.main()
