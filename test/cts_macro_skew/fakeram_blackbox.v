// The flow's view of the two ASAP7 FakeRAMs: ports, no body. The
// platform's LEF and Liberty make them macros.
(* blackbox *)
module fakeram7_256x34 (
    input  wire        clk,
    input  wire        we_in,
    input  wire        ce_in,
    input  wire [ 7:0] addr_in,
    input  wire [33:0] wd_in,
    output wire [33:0] rd_out
);
endmodule

(* blackbox *)
module fakeram7_2048x39 (
    input  wire        clk,
    input  wire        we_in,
    input  wire        ce_in,
    input  wire [10:0] addr_in,
    input  wire [38:0] wd_in,
    output wire [38:0] rd_out
);
endmodule
