import gzip
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib_stub  # noqa: E402

LIB = b"""library (block) {
  delay_model : table_lookup;
  lu_table_template (template_1) {
    variable_1 : total_output_net_capacitance;
    index_1 ("0.1, 0.2");
  }
  type (bus_8) {
    base_type : array;
    bit_width : 8;
  }
  cell (block) {
    area : 100;
    leakage_power () {
      value : 1.0;
    }
    pin (clk) {
      direction : input;
      capacitance : 0.5;
      clock : true;
    }
    bus (d) {
      bus_type : bus_8;
      direction : input;
      capacitance : 0.7;
      timing () {
        related_pin : "clk";
        timing_type : setup_rising;
        rise_constraint (template_1) {
          values ("1, 2");
        }
      }
      internal_power () { related_pin : "clk"; }
    }
    pin (q) {
      direction : output;
      max_capacitance : 9;
      timing () {
        related_pin : "clk";
        timing_type : rising_edge;
        cell_rise (template_1) {
          values ("1, 2");
        }
      }
    }
  }
}
"""


def _stub(text):
    out = io.BytesIO()
    dropped = lib_stub.stub(io.BytesIO(text), out)
    return out.getvalue(), dropped


class StubTest(unittest.TestCase):
    def test_keeps_pins_and_attributes(self):
        out, _ = _stub(LIB)
        for kept in (
            b"lu_table_template (template_1)",
            b"type (bus_8)",
            b"cell (block)",
            b"area : 100;",
            b"pin (clk)",
            b"clock : true;",
            b"bus (d)",
            b"capacitance : 0.7;",
            b"pin (q)",
            b"max_capacitance : 9;",
        ):
            self.assertIn(kept, out)

    def test_drops_timing_and_power(self):
        out, dropped = _stub(LIB)
        for gone in (
            b"timing ()",
            b"internal_power",
            b"leakage_power",
            b"related_pin",
            b"values",
        ):
            self.assertNotIn(gone, out)
        self.assertEqual(dropped, 18)

    def test_balanced(self):
        out, _ = _stub(LIB)
        self.assertEqual(out.count(b"{"), out.count(b"}"))
        self.assertTrue(out.rstrip().endswith(b"}"))

    def test_attribute_named_like_a_group_is_kept(self):
        out, _ = _stub(b"cell (c) {\n  timing_model_type : abstracted;\n}\n")
        self.assertIn(b"timing_model_type", out)

    def test_group_opening_on_a_later_line_is_refused(self):
        with self.assertRaises(ValueError):
            _stub(b"cell (c) {\n  timing ()\n  {\n  }\n}\n")

    def test_brace_in_string_is_not_counted(self):
        out, _ = _stub(b'cell (c) {\n  function : "{";\n  timing () { x : "}"; }\n}\n')
        self.assertEqual(out, b'cell (c) {\n  function : "{";\n}\n')

    def test_unbalanced_is_refused(self):
        with self.assertRaises(ValueError):
            _stub(b"cell (c) {\n")
        with self.assertRaises(ValueError):
            _stub(b"}\n")

    def test_main_reads_gzip(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "block.lib.gz")
            dst = os.path.join(tmp, "block.lib")
            with gzip.open(src, "wb") as f:
                f.write(LIB)
            lib_stub.main([src, dst])
            with open(dst, "rb") as f:
                self.assertEqual(f.read(), _stub(LIB)[0])


if __name__ == "__main__":
    unittest.main()
