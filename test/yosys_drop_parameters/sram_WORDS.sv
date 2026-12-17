// A memory module whose depth is the parameter WORDS, black-boxed as
// AUTO_MEMORIES makes it a macro, and instantiated at its default.
module sram #(parameter WORDS = 6) (input logic clk, input logic we, input logic [WORDS-1:0] addr, input logic [7:0] d, output logic [7:0] q);
  logic [7:0] mem [2**WORDS];
  always_ff @(posedge clk) begin if (we) mem[addr] <= d; q <= mem[addr]; end
endmodule

module top (input logic clk, input logic we, input logic [5:0] addr, input logic [7:0] d, output logic [7:0] q);
  sram u_sram (.clk, .we, .addr, .d, .q);
endmodule
