"""Launch an odb_debug daemon on a placed design and ask it questions."""

import json
import os
import signal
import subprocess
import sys
import time
import unittest

import mcp_server
import odbdebug


def output_file(name):
    """The daemon's output goes to a file, not a pipe: a pipe nobody reads
    fills up and stops the daemon mid-write."""
    return open(os.path.join(os.environ["TEST_TMPDIR"], name + ".log"), "w+b")


def output(f):
    f.seek(0)
    return f.read().decode(errors="replace")


class SmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = os.path.join(os.environ["TEST_TMPDIR"], "odb-debug")
        cls.out = output_file("daemon")
        cls.proc = subprocess.Popen(
            [
                sys.argv[1],
                "ODB_DEBUG_DIR=" + cls.dir,
                "LOG_DIR=" + os.path.join(os.environ["TEST_TMPDIR"], "log"),
                "ODB_DEBUG_IDLE_SECS=0",
            ],
            stdout=cls.out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        info = os.path.join(cls.dir, "daemon.json")
        deadline = time.time() + 600
        while not os.path.exists(info):
            if cls.proc.poll() is not None:
                raise AssertionError("daemon exited early:\n" + output(cls.out))
            if time.time() > deadline:
                raise AssertionError("daemon did not write daemon.json")
            time.sleep(0.5)
        cls.d = odbdebug.Daemon(cls.dir)

    @classmethod
    def tearDownClass(cls):
        os.killpg(cls.proc.pid, signal.SIGTERM)
        cls.proc.wait(timeout=60)
        cls.out.close()

    def test_status(self):
        s = self.d.status()
        self.assertEqual(s["design"], "multiplier")
        self.assertGreater(s["insts"], 0)
        self.assertGreater(s["rows"], 0)
        self.assertTrue(self.d.info["odb"].endswith("3_place.odb"))
        self.assertEqual(len(s["core"]), 4)

    def test_geometry_queries(self):
        self.assertEqual(self.d.macros(), [])
        insts = self.d.tcl(
            "lrange [lmap i [[ord::get_db_block] getInsts] {$i getName}] 0 0"
        )
        cell = self.d.cell_info(insts)
        self.assertEqual(cell["name"], insts)
        self.assertFalse(cell["is_macro"])
        cp = self.d.check_placement()
        self.assertEqual(cp["unplaced"], 0)
        self.assertEqual(cp["inside_macro"], 0)
        dump = self.d.dump_geometry(os.path.join(os.environ["TEST_TMPDIR"], "geom"))
        for f in (
            "summary.txt",
            "rows.txt",
            "macros.txt",
            "blockages.txt",
            "insts.txt",
        ):
            self.assertTrue(os.path.exists(os.path.join(dump["dir"], f)), f)
        self.assertEqual(dump["insts"], self.d.status()["insts"])

    def test_net_info_names_the_driver(self):
        # The first net with a cell output on it, and that output's pin.
        name, driver = self.d.tcl(
            'set r ""; foreach n [[ord::get_db_block] getNets] {'
            " foreach it [$n getITerms] {"
            ' if { $r eq "" && [$it getIoType] eq "OUTPUT" } {'
            ' set r "[$n getName]\t[[$it getInst] getName]/[[$it getMTerm] getName]"'
            " } } }; set r"
        ).split("\t")
        net = self.d.net_info(name)
        self.assertEqual(net["name"], name)
        self.assertEqual(net["driver"], driver)
        self.assertGreater(net["pins"], 1)

    def test_timing_queries(self):
        s = self.d.status()
        if not s["timing"]:
            with self.assertRaises(odbdebug.DaemonError):
                self.d.wns()
            return
        wns = self.d.wns()
        self.assertIn("wns", wns)
        self.assertEqual(len(self.d.worst_paths(3)), 3)
        self.assertIn("Design area", self.d.report("report_design_area"))

    def test_headroom_measures_and_undoes(self):
        # Each headroom tool tries a what-if on the shared session and must
        # leave the design as it found it: the period it measures again at
        # the end is the period it started from. And a floor or a ceiling
        # is never above the period repair left. This daemon loads the
        # flow's liberty, so the measurements must run, not skip.
        self.assertTrue(self.d.status()["timing"])
        start = self.d.period()
        self.assertGreater(start["period"], 0)
        self.assertGreaterEqual(start["endpoints"], 1)
        eps = 1e-3 * start["period"]

        wire = self.d.floor_wire()
        self.assertAlmostEqual(wire["restored"], start["period"], delta=eps)
        self.assertLessEqual(wire["floor"], start["period"] + eps)

        cycles = self.d.floor_cycles()
        if cycles["loops"]:
            self.assertLessEqual(cycles["floor"], start["period"] + eps)
        # exact by default, and the bound that cuts the visit short changes
        # nothing: every flop searched gives the same floor
        self.assertEqual(cycles["scope"], "exact")
        self.assertLessEqual(cycles["visited"], start["endpoints"])
        every = self.d.floor_cycles(start["endpoints"])
        self.assertTrue(every["scope"].startswith("lower bound"))
        self.assertEqual(every["visited"], start["endpoints"])
        if cycles["loops"]:
            self.assertAlmostEqual(every["floor"], cycles["floor"], delta=eps)

        # wires removed: zero wire, then useful skew on it, above the
        # one-flop loop at zero wire, and each undone
        wire_skew = self.d.floor_wire_skew()
        self.assertAlmostEqual(wire_skew["restored"], start["period"], delta=eps)
        self.assertLessEqual(wire_skew["floor"], wire["floor"] + eps)
        cycles_nowire = self.d.floor_cycles_nowire()
        self.assertAlmostEqual(cycles_nowire["restored"], start["period"], delta=eps)
        if cycles_nowire["loops"]:
            self.assertGreaterEqual(wire_skew["floor"], cycles_nowire["floor"] - eps)
            self.assertLessEqual(cycles_nowire["floor"], cycles["floor"] + eps)

        skew = self.d.skew_headroom()
        self.assertAlmostEqual(skew["restored"], start["period"], delta=eps)
        self.assertLessEqual(skew["skew"], start["period"] + eps)
        if skew["hold_slack"] != "" and skew["hold_start"] != "":
            self.assertGreaterEqual(
                skew["hold_slack"], min(0.0, skew["hold_start"]) - eps
            )
        # wires as built: no clock arrival shortens a loop through one flop
        if cycles["loops"]:
            self.assertGreaterEqual(skew["skew"], cycles["floor"] - eps)
        self.assertEqual(skew["capped"], 0)
        # out of time after the first round: the rounds stop there, the
        # answer says so, is no worse than moving nothing, and is undone
        if skew["rounds"] > 1:
            rounds, capped, best, restored = self.d.tcl(
                "set r [hr_skew 0 1 60 {} 1e-6]; list [dict get $r rounds]"
                " [dict get $r capped] [dict get $r skew] [dict get $r restored]"
            ).split()
            self.assertEqual(int(rounds), 1)
            self.assertEqual(int(capped), 1)
            self.assertLessEqual(float(best), start["period"] + eps)
            self.assertAlmostEqual(float(restored), start["period"], delta=eps)

        vt = self.d.vt_headroom()
        self.assertAlmostEqual(vt["restored"], start["period"], delta=eps)
        # the leakage is measured, comes back with the undo, and a swap to
        # a faster VT never lowers it
        self.assertGreater(vt["leakage_start"], 0)
        self.assertAlmostEqual(
            vt["leakage_restored"],
            vt["leakage_start"],
            delta=1e-6 * vt["leakage_start"],
        )
        self.assertGreaterEqual(vt["leakage_vt"], vt["leakage_start"] * (1 - 1e-6))
        self.assertIn("R", vt["vts_in_cones"])
        if vt["swapped_parent"] + vt["swapped_block"] == 0:
            # one VT loaded: nothing faster to swap to, nothing gained
            self.assertAlmostEqual(vt["vt"], start["period"], delta=eps)

        table = self.d.headroom()
        self.assertEqual(
            [r["name"] for r in table["rows"]],
            [
                "period",
                "vt",
                "skew",
                "floor_retime",
                "floor_cycles",
                "floor_wire",
                "floor_wire_skew",
                "floor_cycles_nowire",
            ],
        )
        self.assertAlmostEqual(self.d.period()["period"], start["period"], delta=eps)

    def test_errors_and_stdout(self):
        with self.assertRaises(odbdebug.DaemonError):
            self.d.cell_info("no/such/instance")
        result, out = self.d.tcl_verbose("puts hello; expr 6 * 7")
        self.assertEqual((result, out), ("42", "hello\n"))

    def test_mcp_end_to_end(self):
        r = mcp_server.handle(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "status", "arguments": {}},
            },
            self.dir,
        )
        self.assertFalse(r["result"]["isError"])
        self.assertEqual(
            json.loads(r["result"]["content"][0]["text"])["design"], "multiplier"
        )


class RelativeDirTest(unittest.TestCase):
    def test_a_relative_dir_is_relative_to_where_bazel_run_was_invoked(self):
        # bazel run starts the daemon from its runfiles tree and says where
        # the user was in BUILD_WORKING_DIRECTORY.
        cwd = os.path.join(os.environ["TEST_TMPDIR"], "user_cwd")
        os.makedirs(cwd)
        out = output_file("daemon_rel")
        proc = subprocess.Popen(
            [
                sys.argv[1],
                "ODB_DEBUG_DIR=tmp/odb-debug",
                "LOG_DIR=" + os.path.join(os.environ["TEST_TMPDIR"], "log_rel"),
                "ODB_DEBUG_IDLE_SECS=0",
                "GUI_TIMING=0",
            ],
            env=dict(os.environ, BUILD_WORKING_DIRECTORY=cwd),
            stdout=out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            info = os.path.join(cwd, "tmp/odb-debug/daemon.json")
            deadline = time.time() + 120
            while not os.path.exists(info):
                if proc.poll() is not None:
                    raise AssertionError("daemon exited early:\n" + output(out))
                if time.time() > deadline:
                    raise AssertionError("daemon did not write " + info)
                time.sleep(0.5)
            d = odbdebug.Daemon(os.path.join(cwd, "tmp/odb-debug"))
            self.assertEqual(d.status()["design"], "multiplier")
        finally:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=60)
            out.close()


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
