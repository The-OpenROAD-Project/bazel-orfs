"""Miters of surgery.py, one per step, at a small shape.

Each check runs the surgery itself on upstream's files, at 4 words of 9
bits (two byte lanes, the last one bit wide, as the I-cache tag's is),
and proves a top holding one instance of the module the step edits equal
to a top over the reference (miter.py, by register correspondence). Each negative control
changes the surgery's output and must be refuted with a counterexample.
"""

load("@rules_python//python:defs.bzl", "py_test")

WORDS = 4
BITS = 9

UPSTREAM_TECHNO_CUT = "@cva6//:common/local/util/tc_sram_wrapper_cache_techno.sv"
UPSTREAM_TC_SRAM = "@cva6//:vendor/pulp-platform/tech_cells_generic/src/rtl/tc_sram.sv"

def lec_top(name, module):
    """A genrule writing lec_top: one instance of `module` at the small shape.

    Args:
        name: the genrule's name; it writes <name>.sv.
        module: the module lec_top instantiates.
    """
    aw = 2  # address bits for WORDS = 4
    lanes = (BITS + 7) // 8
    text = """module lec_top (
    input  logic clk_i,
    input  logic rst_ni,
    input  logic [0:0] req_i,
    input  logic [0:0] we_i,
    input  logic [{a}:0] addr_i,
    input  logic [{b}:0] wdata_i,
    input  logic [{l}:0] be_i,
    output logic [{b}:0] rdata_o
);
  {module} #(.NumWords({words}), .DataWidth({bits}), .NumPorts(1), .Latency(1)) dut (
      .clk_i, .rst_ni, .req_i, .we_i, .addr_i, .wdata_i, .be_i, .rdata_o);
endmodule
""".format(a = aw - 1, b = BITS - 1, l = lanes - 1, module = module, words = WORDS, bits = BITS)
    native.genrule(
        name = name,
        outs = [name + ".sv"],
        cmd = "cat > $@ <<'EOF'\n" + text + "EOF",
    )

def _miter_test(name, expect, gold, gate, renames):
    """A miter.py test of gate against gold.

    Args:
        name: the test's name.
        expect: "equivalent", or "different" for a negative control.
        gold: the reference's files.
        gate: the files checked against it.
        renames: miter.py --rename rules.
    """
    py_test(
        name = name,
        size = "small",
        srcs = ["miter.py"],
        main = "miter.py",
        args = [
                   "$(rootpath @yosys)",
                   "$(rootpath @sv-elab//src/yosys_plugin:slang.so)",
                   expect,
                   "--gold",
               ] + ["$(rootpaths %s)" % f for f in gold] + ["--gate"] + ["$(rootpaths %s)" % f for f in gate] +
               ["--rename=" + r for r in renames],
        data = {f: True for f in gold + gate}.keys() + [
            "@sv-elab//src/yosys_plugin:slang.so",
            "@yosys",
        ],
    )

def surgery_lec(name, gold_module, gate_module, gold, gate, controls, renames = []):
    """Equivalence of gate against gold, and each control refuted.

    Args:
        name: prefix of the tests.
        gold_module: the module gold's lec_top instantiates.
        gate_module: the module gate's lec_top instantiates.
        gold: the reference's files.
        gate: the surgery's files; the sed controls edit the first.
        controls: control name -> sed expression applied to gate[0].
        renames: miter.py --rename rules, SIDE:REGEX=REPL, that name one
          side's registers as the other names them.
    """
    gold_top = ":%s_gold_top" % name
    gate_top = ":%s_gate_top" % name
    lec_top(name + "_gold_top", gold_module)
    lec_top(name + "_gate_top", gate_module)
    _miter_test(name + "_test", "equivalent", [gold_top] + gold, [gate_top] + gate, renames)
    for control, expr in controls.items():
        # Each control must change the file, or it controls nothing.
        native.genrule(
            name = "%s_control_%s" % (name, control),
            srcs = [gate[0]],
            outs = ["%s_control_%s.sv" % (name, control)],
            cmd = "sed %s $< > $@ && ! cmp -s $< $@" % expr,
        )
        _miter_test(
            "%s_%s_test" % (name, control),
            "different",
            [gold_top] + gold,
            [gate_top, ":%s_control_%s" % (name, control)] + gate[1:],
            renames,
        )
