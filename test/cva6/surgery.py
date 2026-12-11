"""SYNTH_VERILOG_SURGERY for CVA6: the I-cache's RAMs, as upstream simulates them.

surgery.py --shape <words>x<bits> [--shape ...] --out-dir <dir> <files...>

Copies each Verilog file into <dir> under its own name, with two edits.
Both keep the function upstream simulates; neither adds a register.

1. tc_sram_wrapper_cache_techno (common/local/util): the techno cut, where
   cva6_icache's sram_cache puts its RAMs. Upstream wraps its one
   statement, an instance of pulp's tc_sram, in `synthesis translate_off`
   and `translate_on`, and says in the file that the wrapper is "to be
   replaced by the wrapper of the technology used". Synthesis honours the
   pragmas, so without this the module is empty: the I-cache has no RAMs
   and its read data is undriven. The edit deletes the two pragma lines,
   so synthesis reads what simulation reads: tc_sram, at the wrapper's
   parameters. (Upstream's own synthesis recipe, pd/synth, keeps the
   pragmas too and treats the RAMs as black boxes for a technology's
   macros.) Checked by a miter against tc_sram itself (BUILD.bazel:
   techno_cut_*).

2. tc_sram (vendor/pulp-platform/tech_cells_generic): the array moves into
   a module of its own, one per shape, so AUTO_MEMORIES makes a macro of
   it: a memory converts only when it is a module and nothing else. The
   read address register, the mux that picks it and the reset stay in
   tc_sram; the module holds the array, a write port with byte enables and
   a read port whose data register is tc_sram's rdata_q, both enabled
   only out of reset, as tc_sram writes and loads them. tc_sram reads the
   array every cycle, at the new address on a read and at the last read
   address otherwise, writes included, so the macro is one read and one
   write port (1R1W), not one read-write port. The ports follow firtool's
   R0_/W0_ names, which AUTO_MEMORIES reads as the macro's pins. Checked
   by a miter against upstream's tc_sram (BUILD.bazel:
   tc_sram_array_*).

   The rewritten tc_sram covers what cva6 instantiates: one port, latency
   1, SimInit "none" (simulation initialisation only), and the shapes
   given with --shape. Anything else stops elaboration with $error.

Each edited module must be token for token, comments and whitespace aside,
the one upstream has at the pinned commit (UPSTREAM below): a bump that
changes either stops here rather than being edited blind.
"""

import argparse
import hashlib
import os
import re
import sys

# sha256 of each module's tokens (tokens()) at cva6 742dc82.
UPSTREAM = {
    "tc_sram_wrapper_cache_techno": "cd8412a8bf610ab80263b38e8963c07d1e1c6b3e3c93bd1c3994fc7cd9138e7e",
    "tc_sram": "fe5b691c359f21934e42772641951a61832216d598fec838abec9fe83608b3c5",
}


def tokens(text):
    """The Verilog text without comments, whitespace collapsed."""
    text = re.sub(r"//[^\n]*", "", text)
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return " ".join(text.split())


def digest(text):
    return hashlib.sha256(tokens(text).encode()).hexdigest()


def fail(message):
    sys.exit("cva6 surgery: " + message)


def find_module(name, text):
    found = list(
        re.finditer(r"^module\s+%s\b.*?^endmodule\b" % name, text, re.M | re.S)
    )
    if len(found) > 1:
        fail("%s is defined %d times in one file" % (name, len(found)))
    return found[0] if found else None


def lift_translate_off(module):
    """Step 1: the techno cut with its two pragma lines deleted."""
    pragma = re.compile(r"^[ \t]*// synthesis translate_(off|on)[ \t]*\n", re.M)
    found = list(pragma.finditer(module))
    if [m.group(1) for m in found] != ["off", "on"]:
        fail("tc_sram_wrapper_cache_techno: translate pragmas are not one off, one on")
    off, on = found
    note = (
        "// SYNTH_VERILOG_SURGERY (test/cva6/surgery.py): translate_off and\n"
        "// translate_on deleted: synthesis reads the tc_sram simulation reads.\n"
    )
    return (
        module[: off.start()]
        + note
        + module[off.end() : on.start()]
        + module[on.end() :]
    )


def array_name(words, bits):
    return "tc_sram_array_%dx%d" % (words, bits)


def array_module(words, bits):
    """Step 2's array: one shape, firtool port names, 1R1W, byte enables."""
    aw = max((words - 1).bit_length(), 1)
    lanes = (bits + 7) // 8
    return """
// SYNTH_VERILOG_SURGERY (test/cva6/surgery.py): tc_sram's array, %(words)d
// words of %(bits)d bits, a module of its own for AUTO_MEMORIES.
module %(name)s (
  input  logic              R0_clk,
  input  logic              R0_en,
  input  logic [%(a)d:0]       R0_addr,
  output logic [%(b)d:0]      R0_data,
  input  logic              W0_clk,
  input  logic              W0_en,
  input  logic [%(a)d:0]       W0_addr,
  input  logic [%(b)d:0]      W0_data,
  input  logic [%(l)d:0]       W0_mask
);
  logic [%(b)d:0] mem [%(w)d:0];
  always_ff @(posedge R0_clk) begin
    if (R0_en) R0_data <= mem[R0_addr];
  end
  always_ff @(posedge W0_clk) begin
    if (W0_en) begin
      for (int unsigned j = 0; j < %(lanes)d; j++) begin
        if (W0_mask[j]) mem[W0_addr][j*8+:8] <= W0_data[j*8+:8];
      end
    end
  end
endmodule
""" % {
        "name": array_name(words, bits),
        "words": words,
        "bits": bits,
        "a": aw - 1,
        "b": bits - 1,
        "l": lanes - 1,
        "w": words - 1,
        "lanes": lanes,
    }


def tc_sram_module(shapes):
    """Step 2's tc_sram: the ports and parameters upstream has, the array outside."""
    branches = []
    for i, (words, bits) in enumerate(shapes):
        branches.append(
            """  %(kw)sif (NumWords == %(words)d && DataWidth == %(bits)d) begin : gen_%(words)dx%(bits)d
    %(name)s i_array (
        .R0_clk(clk_i), .R0_en(rst_ni), .R0_addr(raddr), .R0_data(rdata_o[0]),
        .W0_clk(clk_i), .W0_en(rst_ni && req_i[0] && we_i[0]), .W0_addr(addr_i[0]),
        .W0_data(wdata_i[0]), .W0_mask(be_i[0]));
  end"""
            % {
                "kw": "" if i == 0 else "else ",
                "words": words,
                "bits": bits,
                "name": array_name(words, bits),
            }
        )
    return """module tc_sram #(
  parameter int unsigned NumWords     = 32'd1024,
  parameter int unsigned DataWidth    = 32'd128,
  parameter int unsigned ByteWidth    = 32'd8,
  parameter int unsigned NumPorts     = 32'd2,
  parameter int unsigned Latency      = 32'd1,
  parameter              SimInit      = "none",
  parameter bit          PrintSimCfg  = 1'b0,
  parameter              ImplKey      = "none",
  parameter int unsigned AddrWidth = (NumWords > 32'd1) ? $clog2(NumWords) : 32'd1,
  parameter int unsigned BeWidth   = (DataWidth + ByteWidth - 32'd1) / ByteWidth,
  parameter type         addr_t    = logic [AddrWidth-1:0],
  parameter type         data_t    = logic [DataWidth-1:0],
  parameter type         be_t      = logic [BeWidth-1:0]
) (
  input  logic                 clk_i,
  input  logic                 rst_ni,
  input  logic  [NumPorts-1:0] req_i,
  input  logic  [NumPorts-1:0] we_i,
  input  addr_t [NumPorts-1:0] addr_i,
  input  data_t [NumPorts-1:0] wdata_i,
  input  be_t   [NumPorts-1:0] be_i,
  output data_t [NumPorts-1:0] rdata_o
);
  // SYNTH_VERILOG_SURGERY (test/cva6/surgery.py): upstream's tc_sram with
  // its array in a module of its own. The read address register and the
  // mux that picks it stay here; the array's read data register is
  // upstream's rdata_q, loaded every cycle out of reset.
  if (NumPorts != 1 || Latency != 1 || ByteWidth != 8 || SimInit != "none") begin : gen_unsupported
    $error("cva6 surgery: tc_sram rewritten for 1 port, latency 1, bytes of 8, SimInit none");
  end
  addr_t r_addr_q;
  addr_t raddr;
  assign raddr = (req_i[0] && !we_i[0]) ? addr_i[0] : r_addr_q;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      r_addr_q <= '0;
    end else if (req_i[0] && !we_i[0]) begin
      r_addr_q <= addr_i[0];
    end
  end
%(branches)s else begin : gen_unsupported_shape
    $error("cva6 surgery: tc_sram has no array module for this shape");
  end
endmodule""" % {
        "branches": "\n".join(branches)
    }


def shape(text):
    m = re.fullmatch(r"(\d+)x(\d+)", text)
    if not m:
        raise argparse.ArgumentTypeError("a shape is <words>x<bits>: " + text)
    return int(m.group(1)), int(m.group(2))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shape", type=shape, action="append", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()

    edits = {
        "tc_sram_wrapper_cache_techno": lift_translate_off,
        "tc_sram": lambda module: tc_sram_module(args.shape)
        + "\n"
        + "".join(array_module(w, b) for w, b in args.shape).rstrip("\n"),
    }
    done = {name: 0 for name in edits}
    for path in args.files:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for name, edit in edits.items():
            module = find_module(name, text)
            if module is None:
                continue
            if digest(module.group(0)) != UPSTREAM[name]:
                fail(
                    "%s in %s is not the one at the pinned commit;"
                    " upstream changed it, update the surgery" % (name, path)
                )
            text = text[: module.start()] + edit(module.group(0)) + text[module.end() :]
            done[name] += 1
        with open(
            os.path.join(args.out_dir, os.path.basename(path)), "w", encoding="utf-8"
        ) as f:
            f.write(text)
    for name, count in done.items():
        if count != 1:
            fail("%s found in %d files, not one" % (name, count))


if __name__ == "__main__":
    main()
