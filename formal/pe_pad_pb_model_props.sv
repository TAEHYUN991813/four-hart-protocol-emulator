// core pad 단(pe_pad)에서 Protocol Block 이 켠 핀이 다른 core 의 P0~P3 구동에 흔들리지 않고(P1), 다른 core 의 low 는 보이고 high 는 PB 값을 바꾸지 않음(P2)을 clock 양쪽 edge 모델로 확인하는 래퍼
`default_nettype none

// Multiclock model (clk2fflogic) as in pe_pad_props.sv: one solver step is half a clock, the
// inputs change only in the step after a rising edge. The pad inputs are built as in the chip:
// pe_core.v 991 to 1012 (drive_low, drive_high, want_out, want_oe, others_low = own_low |
// other_low) with the two Protocol Blocks of project.v (pb_low1 = (su_oe & ~su_v1) |
// (su1_oe & ~su1_v1), pb_low2 likewise for the second half, pb_oe = su_oe | su1_oe, peer_low =
// c1_low | pb_low1, peer_high = c1_high | (pb_oe & ~pb_low1), peer_oe = c1_oe | pb_oe, pb_flip =
// pb_low1 ^ pb_low2, other_low = c1_low).
// Inputs: core 0's harts (h0_low, h0_high, h0_oe = own_low, own_high, own_oe), core 1 (c1_*),
// the Protocol Block's enables s_oe and its value in the first half (s_v1) and the second half
// (s_v2) of the clock the pads show next, and the same of the second Protocol Block of core 1
// (t_oe, t_v1, t_v2). Soft reset is not modelled (pe_pad_props.sv neither).
//   P1 non-interference: while the Protocol Block enables P4 and P5 and neither core 0's harts
//      nor core 1 nor the second Protocol Block drive or enable them (bits 5:4 of low, high,
//      oe and t_oe all 0), for two clocks in a
//      row, the pad values of P4 and P5 (pin_out ^ pin_x) are the Protocol Block's values in
//      both halves of the clock, whatever core 1 does on P0 to P3.
//   P2 collision: while the Protocol Block enables P4 for two clocks in a row, if core 1 pulls
//      P4 low the pad value of P4 is 0 in both halves; if core 1 only drives P4 high (no low
//      from core 1 or core 0's harts, and the second Protocol Block does not enable P4) the pad value is the Protocol Block's (wired AND).
// Clocks: the pads show at each rising edge what was asked in the clock before, so the
// conditions and expected values are taken from the step before each rising edge.
module pe_pad_pb_model_props (
    input wire       rst_n,
    input wire [7:0] h0_low,
    input wire [7:0] h0_high,
    input wire [7:0] h0_oe,
    input wire [7:0] c1_low,
    input wire [7:0] c1_high,
    input wire [7:0] c1_oe,
    input wire [7:0] s_oe,
    input wire [7:0] s_v1,
    input wire [7:0] s_v2,
    input wire [7:0] t_oe,
    input wire [7:0] t_v1,
    input wire [7:0] t_v2
);
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;

  wire [7:0] c1_low_m = c1_low;          // core 1's low as project.v wires it (control m2 edits this line)
  wire [7:0] pb_low1 = (s_oe & ~s_v1) | (t_oe & ~t_v1);
  wire [7:0] pb_low2 = (s_oe & ~s_v2) | (t_oe & ~t_v2);
  wire [7:0] pb_oe   = s_oe | t_oe;
  wire [7:0] dlow1  = h0_low | c1_low_m | pb_low1;
  wire [7:0] dhigh1 = h0_high | c1_high | (pb_oe & ~pb_low1);
  wire [7:0] want_out = dhigh1 & ~dlow1;
  wire [7:0] want_oe  = h0_oe | c1_oe | pb_oe;
  wire [7:0] pin_out, pin_oe, pin_x;
  pe_pad dut (
      .clk(clk), .rst_n(rst_n), .want_out(want_out), .want_oe(want_oe), .pb_oe(pb_oe),
      .pb_flip(pb_low1 ^ pb_low2), .others_low(h0_low | c1_low_m), .pin_out(pin_out), .pin_oe(pin_oe),
      .pin_x(pin_x)
  );
  wire [7:0] pe = pin_out ^ pin_x;

  reg init = 1'b1;
  always @($global_clock) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  wire [104:0] ins = {rst_n, h0_low, h0_high, h0_oe, c1_low, c1_high, c1_oe, s_oe, s_v1, s_v2, t_oe, t_v1, t_v2};
  reg  [104:0] ins_q;
  reg         clk_q = 1'b0;
  always @($global_clock) begin ins_q <= ins; clk_q <= clk; end
  wire rise = clk && !clk_q;
  always @(*) if (!init && !rise) assume (ins == ins_q);

  // conditions of the clock before (taken from the step before the rising edge)
  wire c_p1  = s_oe[5:4] == 2'b11 && ((h0_low | h0_high | h0_oe | c1_low | c1_high | c1_oe | t_oe) & 8'h30) == 8'd0;
  wire c_oe4 = s_oe[4];
  wire c_lo4 = s_oe[4] && c1_low[4];
  wire c_hi4 = s_oe[4] && !c1_low[4] && c1_high[4] && !h0_low[4] && !t_oe[4];
  reg  c_p1_q, c_oe4_q, c_lo4_q, c_hi4_q, ok_q = 1'b0;
  reg  [7:0] v1_q, v2_q;
  always @($global_clock) begin
    c_p1_q <= c_p1; c_oe4_q <= c_oe4; c_lo4_q <= c_lo4; c_hi4_q <= c_hi4; ok_q <= rst_n;
    v1_q <= s_v1; v2_q <= s_v2;
  end
  // held for the clock that starts at the latest rising edge, and the clock before it
  reg p1_h = 1'b0, p1_p = 1'b0, oe4_h = 1'b0, oe4_p = 1'b0, lo4_h = 1'b0, hi4_h = 1'b0, ok_h = 1'b0, ok_p = 1'b0;
  reg [7:0] v1_h, v2_h;
  always @($global_clock) if (rise) begin
    p1_p <= p1_h; oe4_p <= oe4_h; ok_p <= ok_h;
    p1_h <= c_p1_q; oe4_h <= c_oe4_q; lo4_h <= c_lo4_q; hi4_h <= c_hi4_q; ok_h <= ok_q && rst_n;
    v1_h <= v1_q; v2_h <= v2_q;
  end
  wire       P1N = rise ? (c_p1_q && p1_h) : (p1_h && p1_p);
  wire       OEN = rise ? (c_oe4_q && oe4_h) : (oe4_h && oe4_p);
  wire       LO  = rise ? c_lo4_q : lo4_h;
  wire       HI  = rise ? c_hi4_q : hi4_h;
  wire       V   = rise ? (ok_q && rst_n && ok_h) : (ok_h && ok_p);
  wire [7:0] EV  = rise ? (clk ? v1_q : v2_q) : (clk ? v1_h : v2_h);

  always @(*) if (!init && rst_n && V) begin
    if (P1N) assert (pe[5:4] == EV[5:4]);                       // P1
    if (OEN && LO) assert (!pe[4]);                              // P2, a low from core 1
    if (OEN && HI) assert (pe[4] == EV[4]);                      // P2, a high from core 1 only
  end
endmodule
