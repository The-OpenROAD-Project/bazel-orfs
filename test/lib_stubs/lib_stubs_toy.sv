// A block with a combinational path from inputs to y and a register path
// to q, so its abstract liberty has both kinds of arcs.
module StubToyBlock (
    input  logic       clock,
    input  logic [7:0] a,
    input  logic [7:0] b,
    input  logic [7:0] d,
    output logic [7:0] y,
    output logic [7:0] q
);
  assign y = a + b;
  always_ff @(posedge clock) q <= d ^ a;
endmodule

// Two blocks, their y and q each driving a bank of flops, so place's
// repair_design has nets driven by both kinds of macro output pin.
module StubToyTop (
    input  logic       clock,
    input  logic [7:0] in_a,
    input  logic [7:0] in_b,
    input  logic [7:0] in_d,
    output logic [7:0] out
);
  logic [7:0] y0, q0, y1, q1;
  logic [7:0] bank_y[256];
  logic [7:0] bank_q[256];
  logic [7:0] fold;

  StubToyBlock u0 (
      .clock(clock),
      .a(in_a),
      .b(in_b),
      .d(in_d),
      .y(y0),
      .q(q0)
  );

  always_ff @(posedge clock) begin
    for (int i = 0; i < 256; i++) begin
      bank_y[i] <= {bank_y[i][6:0], bank_y[i][7]} ^ y0 ^ 8'(i);
      bank_q[i] <= {bank_q[i][6:0], bank_q[i][7]} ^ q0 ^ 8'(i);
    end
  end

  always_comb begin
    fold = '0;
    for (int i = 0; i < 256; i++) fold = fold ^ bank_y[i] ^ bank_q[i];
  end

  StubToyBlock u1 (
      .clock(clock),
      .a(fold),
      .b(y0),
      .d(q0),
      .y(y1),
      .q(q1)
  );

  assign out = y1 ^ q1;
endmodule
