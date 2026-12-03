// A block whose ports carry budgets no repair can meet, with a
// register-to-register path behind them that repair can improve: the
// multiplier from ra and rb into rp. Every port path is one wire or one
// gate; the budgets in constraints.sdc are negative, so every boundary
// endpoint is worse than any register-to-register one and stays so.
module reg2reg_first (
    input  logic        clk,
    input  logic [15:0] a,
    input  logic [15:0] b,
    input  logic [ 7:0] x,
    output logic [31:0] p,
    output logic [ 7:0] y
);
  logic [15:0] ra, rb;
  logic [31:0] rp;
  always_ff @(posedge clk) begin
    ra <= a;
    rb <= b;
    rp <= ra * rb;
  end
  assign p = rp;
  assign y = ~x;
endmodule
