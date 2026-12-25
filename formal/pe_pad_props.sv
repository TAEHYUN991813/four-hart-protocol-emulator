// core pad 단(pe_pad)이 Protocol Block 의 반 clock 전이를 wired AND 뜻 그대로 내고(hart 가 누른 핀은 0 유지), enable 순서 규칙을 지키며, 한 edge 에 두 FF 가 함께 바뀌지 않음을 clock 양쪽 edge 모델로 증명하는 래퍼
`default_nettype none

// Multiclock model (clk2fflogic): one solver step is half a clock; clk alternates. The inputs
// change only in the step after a rising edge: in the chip they come from rising-edge
// flip-flops (harts, the other core, the Protocol Block's pin_out, pin_oe, xpend and its
// pin_x read after the falling edge it changed at, see project.v).
// Inputs per clock: the others' drive (h_low, h_high, h_oe: harts and the other core) and the
// Protocol Block's enables s_oe with its value in the first half (s_v1) and in the second
// half (s_v2) of the clock that the pads show next.
//   P1 no pin has pin_out and pin_x changing in the same step (no glitch)
//   P2 pin_out and pin_oe change only at rising edges, pin_x only at falling edges
//   P3 in each half clock the pin value pin_out ^ pin_x is the wired AND of the others' drive
//      and the Protocol Block's value of that half, on every pin the pad rule did not stage
//      at that rising edge (a pin somebody else pulls low stays low)
//   P4 in a step where pin_x flips, pin_oe does not change (the enable order stays with the
//      rising-edge pad rule)
//   P5 a pin the pad rule staged at the latest rising edge shows the rule's value in both
//      halves of that clock: released (pin_oe 0) with output 1, and pin_x does not flip it
module pe_pad_props (
    input wire       rst_n,
    input wire [7:0] h_low,
    input wire [7:0] h_high,
    input wire [7:0] h_oe,
    input wire [7:0] s_oe,
    input wire [7:0] s_v1,
    input wire [7:0] s_v2
);
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;

  wire [7:0] want_out = (h_high | (s_oe & s_v1)) & ~(h_low | (s_oe & ~s_v1));
  wire [7:0] want_oe  = h_oe | s_oe;
  wire [7:0] want2    = (h_high | (s_oe & s_v2)) & ~(h_low | (s_oe & ~s_v2));
  wire [7:0] pin_out, pin_oe, pin_x;
  pe_pad dut (
      .clk(clk), .rst_n(rst_n), .want_out(want_out), .want_oe(want_oe), .pb_oe(s_oe),
      .pb_flip(s_v1 ^ s_v2), .others_low(h_low), .pin_out(pin_out), .pin_oe(pin_oe), .pin_x(pin_x)
  );
  wire [7:0] pe = pin_out ^ pin_x;

  reg init = 1'b1;
  always @($global_clock) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  wire [55:0] ins = {rst_n, h_low, h_high, h_oe, s_oe, s_v1, s_v2[6:0]};
  reg  [55:0] ins_q;
  reg  [7:0]  v2b_q;
  reg         clk_q = 1'b0;
  always @($global_clock) begin ins_q <= ins; v2b_q <= s_v2; clk_q <= clk; end
  wire rise = clk && !clk_q, fall = !clk && clk_q;
  always @(*) if (!init && !rise) assume (ins == ins_q && s_v2 == v2b_q);

  // what the pads must show after a rising edge: the values of the step before it
  wire [7:0] staged = (~pin_oe & ~pe & want_oe & want_out) | (pin_oe & pe & ~want_oe);
  reg  [7:0] w1_q, w2_q, stg_q;
  reg        ok_q = 1'b0, valid = 1'b0;
  reg  [7:0] po_q, px_q, oe_q;
  always @($global_clock) begin
    w1_q <= want_out; w2_q <= want2; stg_q <= staged; ok_q <= rst_n;
    po_q <= pin_out; px_q <= pin_x; oe_q <= pin_oe;
  end
  // E1, E2, M hold for the clock that starts at the latest rising edge
  reg [7:0] e1_h, e2_h, m_h;
  always @($global_clock) if (rise) begin e1_h <= w1_q; e2_h <= w2_q; m_h <= ~stg_q; valid <= ok_q && rst_n; end
  wire [7:0] E1 = rise ? w1_q : e1_h, E2 = rise ? w2_q : e2_h, M = rise ? ~stg_q : m_h;
  wire       V  = rise ? (ok_q && rst_n) : valid;

  always @(*) if (!init && rst_n) begin
    assert (((pin_out ^ po_q) & (pin_x ^ px_q)) == 8'd0);                        // P1
    if (!rise) assert (pin_out == po_q && pin_oe == oe_q);                       // P2
    if (!fall) assert (pin_x == px_q);                                           // P2
    if (fall && pin_x != px_q) assert (pin_oe == oe_q);                          // P4
    if (V && clk) assert (((pe ^ E1) & M) == 8'd0);                              // P3 first half
    if (V && !clk) assert (((pe ^ E2) & M) == 8'd0);                             // P3 second half
    if (V) assert ((~M & (pin_oe | ~pe)) == 8'd0);                               // P5
  end
endmodule
