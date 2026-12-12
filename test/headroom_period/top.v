// Two register-to-register paths, r1 -> r1 (a toggle) and r1 -> r2, and
// an input-to-register path d -> r2 that shares r2's data pin with r1's.
module top (
    input  clk,
    input  d,
    output q
);
  wire a, c;
  DFFHQNx1_ASAP7_75t_R r1 (
      .CLK(clk),
      .D  (a),
      .QN (a)
  );
  NAND2xp33_ASAP7_75t_R g (
      .A(a),
      .B(d),
      .Y(c)
  );
  DFFHQNx1_ASAP7_75t_R r2 (
      .CLK(clk),
      .D  (c),
      .QN (q)
  );
endmodule
