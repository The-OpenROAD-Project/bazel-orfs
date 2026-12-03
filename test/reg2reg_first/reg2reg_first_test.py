"""SETUP_REPAIR_REG2REG_FIRST repairs reg2reg even when the ports are worse.

reg2reg_first's ports carry budgets no repair can meet, so every boundary
endpoint is worse than the register-to-register paths, and
TNS_END_PERCENT is 1. Global route is its only setup repair.

- Negative control, the flow as it is (base): both of global route's
  setup repairs work the worst endpoints, the ports, and leave reg2reg
  where it was before any repair (norepair).
- The hook on (on): each repair runs once per path group, reg2reg first,
  and reg2reg ends better than before any repair. The ports stay worse:
  their budgets cannot be met.
- Off, the flow's command lines are the ones it had: no -path_group.
"""

import re
import sys
import unittest

LOGS = sys.argv[1:]

SLACK = re.compile(r"^reg2reg_first: (\w+) (\S+)$", re.MULTILINE)

GROUPS = ["reg2reg", "gated_clock", "in2reg", "reg2out", "in2out"]

# ps: reg2reg's gain from the hook's repair, at least
GAIN = 15.0

# a repair's final progress row; its last column is the worst endpoint
FINAL = re.compile(r"^\s*final \|.*\| (\S+)$", re.MULTILINE)


def _log(variant):
    found = [p for p in LOGS if p.endswith("/%s/5_1_grt.log" % variant)]
    if not found:
        raise AssertionError("no %s grt log among %s" % (variant, LOGS))
    with open(found[0]) as f:
        return f.read()


def _slacks(log):
    slacks = {k: float(v) for k, v in SLACK.findall(log)}
    for k in ["reg2reg", "in2reg", "reg2out", "in2out"]:
        assert k in slacks, "no %s slack in the log: %s" % (k, slacks)
    return slacks


def _repairs(log):
    return [line for line in log.splitlines() if line.startswith("repair_timing ")]


class Reg2RegFirstTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.logs = {v: _log(v) for v in ["base", "on", "norepair"]}
        cls.slacks = {v: _slacks(log) for v, log in cls.logs.items()}
        for v, s in sorted(cls.slacks.items()):
            print(v, s, file=sys.stderr)

    def _ports(self, variant):
        s = self.slacks[variant]
        return min(s["in2reg"], s["reg2out"], s["in2out"])

    def test_ports_worse_than_reg2reg(self):
        # the premise: the boundary endpoints are the worst, before and
        # after either repair
        for v in ["norepair", "base", "on"]:
            self.assertLess(self._ports(v), self.slacks[v]["reg2reg"], v)
        before = self.slacks["norepair"]["reg2reg"]
        self.assertLess(before, -GAIN, "reg2reg must violate before repair")

    def _gain(self, variant):
        return self.slacks[variant]["reg2reg"] - self.slacks["norepair"]["reg2reg"]

    def test_off_works_the_ports(self):
        # negative control: the flow as it is ends both setup repairs on a
        # port, the worst endpoint, not on a register's data pin
        finals = FINAL.findall(self.logs["base"])
        self.assertEqual(len(finals), 2, finals)
        for worst in finals:
            self.assertNotIn("/", worst, finals)

    def test_on_repairs_reg2reg(self):
        # off, reg2reg moves only by what the port repair's sizing does to
        # cells it shares; on, reg2reg is worked
        on, off = self._gain("on"), self._gain("base")
        self.assertGreaterEqual(on, GAIN, self.slacks)
        self.assertGreaterEqual(on, 2 * off, self.slacks)

    def test_off_command_lines(self):
        repairs = _repairs(self.logs["base"])
        self.assertEqual(len(repairs), 2, repairs)
        for line in repairs:
            self.assertNotIn("-path_group", line)
        self.assertNotIn("-setup", repairs[0].split())
        self.assertIn("vt_swap reroute", repairs[1])

    def test_on_command_lines(self):
        repairs = _repairs(self.logs["on"])
        helper = [line for line in repairs if "vt_swap reroute" not in line]
        wns = [line for line in repairs if "vt_swap reroute" in line]
        groups = ["-path_group %s" % g for g in GROUPS]
        self.assertEqual(len(helper), len(GROUPS) + 1, helper)
        for line, group in zip(helper, groups):
            self.assertIn("-setup", line.split())
            self.assertIn(group, line)
        self.assertIn("-hold", helper[-1].split())
        self.assertNotIn("-path_group", helper[-1])
        self.assertEqual(len(wns), len(GROUPS), wns)
        for line, group in zip(wns, groups):
            self.assertIn(group, line)
        # the helper's passes come before the OPT_POST_GRT_WNS pass
        self.assertLess(repairs.index(helper[-1]), repairs.index(wns[0]))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
