// Sixteen small SRAMs and one large one spread over a 500 um die, each
// talking to registers of its own: its read data is registered, the
// registers feed its address and write data and those of its
// neighbours. A sea of registers around them gives the register clock
// tree its own mass. The large SRAM is what sets CTS's macro cluster
// diameter (twice the largest macro side); the small ones are what that
// diameter is then applied to.
module cts_macro_skew #(
    parameter integer N = 16,
    parameter integer SEA = 3000
) (
    input  wire        clk,
    input  wire [31:0] in,
    output wire [31:0] out
);
  wire [33:0] rd[0:N-1];
  reg  [33:0] rd_q[0:N-1];
  reg  [ 7:0] addr_q[0:N-1];
  reg  [33:0] wd_q[0:N-1];
  reg         we_q[0:N-1];
  reg  [SEA-1:0] sea;

  genvar i;
  generate
    for (i = 0; i < N; i = i + 1) begin : g
      fakeram7_256x34 u_ram (
          .clk    (clk),
          .rd_out (rd[i]),
          .we_in  (we_q[i]),
          .ce_in  (1'b1),
          .addr_in(addr_q[i]),
          .wd_in  (wd_q[i])
      );
      always @(posedge clk) begin
        rd_q[i] <= rd[i];
        addr_q[i] <= rd_q[i][7:0] ^ rd_q[(i+1)%N][15:8] ^ in[(i%4)*8 +: 8];
        wd_q[i] <= {rd_q[i][32:0], rd_q[i][33]} ^ rd_q[(i+N-1)%N]
                   ^ {sea[(i*97)%SEA], sea[(i*53+11)%SEA], 32'b0};
        we_q[i] <= rd_q[i][33] ^ in[i%32];
      end
    end
  endgenerate

  wire [38:0] big_rd;
  reg  [38:0] big_rd_q;
  reg  [10:0] big_addr_q;
  reg  [38:0] big_wd_q;
  reg         big_we_q;
  fakeram7_2048x39 u_big (
      .clk    (clk),
      .rd_out (big_rd),
      .we_in  (big_we_q),
      .ce_in  (1'b1),
      .addr_in(big_addr_q),
      .wd_in  (big_wd_q)
  );
  always @(posedge clk) begin
    big_rd_q <= big_rd;
    big_addr_q <= big_rd_q[10:0] ^ rd_q[0][10:0];
    big_wd_q <= {big_rd_q[37:0], big_rd_q[38]} ^ {5'b0, rd_q[N-1]};
    big_we_q <= big_rd_q[38] ^ in[31];
  end

  // Each register of the sea is a different function of two others, so
  // synthesis can merge none of them.
  integer k;
  always @(posedge clk) begin
    sea[0] <= ^in ^ big_rd_q[0];
    for (k = 1; k < SEA; k = k + 1) sea[k] <= sea[k-1] ^ sea[(k*7+3)%SEA];
  end

  reg [31:0] out_q;
  integer j;
  always @(posedge clk) begin
    out_q <= sea[SEA-1:SEA-32] ^ big_rd_q[31:0];
    for (j = 0; j < N; j = j + 1) out_q <= out_q ^ rd_q[j][31:0];
  end
  assign out = out_q;
endmodule
