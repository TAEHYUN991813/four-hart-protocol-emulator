// 칩 전체(실제 project.v)에서 core 1 과 core 0 hart 의 핀 구동, Protocol Block 출력을 자른 점으로 두고, uio_out[5:4] 가 PB 값을 따르는지(P1)와 core 1 의 low/high 가 P4 에 어떻게 보이는지(P2)를 clock 양쪽 edge 모델로 보는 래퍼
`default_nettype none
// The whole chip (src/, the SRAM macros as blackboxes) with formal cut points (run_formal_pad_pb.sh):
// the Protocol Block u_pblock, the second Protocol Block u_pblock1 (core 1) and core 1 u_core1 are cut,
// so their outputs (su_out, su_x, su_oe, su_flip; su1_*; c1_low, c1_high, c1_oe) are free, and so are core 0's own hart drives (pe_core
// own_low, own_high, own_oe). The cut nets are flip-flops in the chip: the rising-edge ones may
// change only at a rising edge, su_x only at a falling edge and by su_flip (pe_pblock.v pin_x). The
// rest is the real RTL: project.v (the peer and other_low wiring, the Protocol Block value
// su_v1), pe_core.v (drive_low, want_out, want_oe) and pe_pad.v. One solver step is half a
// clock (clk2fflogic). The pads show the Protocol Block's pin value su_out ^ su_x one clock
// later, in the same half, so the expected values are taken two steps back.
//   P1 non-interference: while the Protocol Block enables P4 and P5 and neither core 0's harts
//      nor core 1 nor the second Protocol Block (u_pblock1) drive or enable them, for the two clocks before, uio_out[5:4] is the Protocol
//      Block's value, whatever core 1 does on P0 to P3.
//   P2 collision: while the Protocol Block enables P4 for the two clocks before, if core 1 pulled
//      P4 low in the clock before, uio_out[4] is 0; if core 1 only drove it high (no low from
//      core 1 or core 0's harts, and u_pblock1 does not enable it), uio_out[4] is the Protocol Block's value (wired AND).
// Out of reset (rst_n and rst_s high) and no soft reset over that window.
module pe_pad_pb_props (
    input wire       rst_n,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in
);
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;
  wire [7:0] uo_out, uio_out, uio_oe;
  tt_um_taehyun9999_protocol_emulator dut (.ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out),
      .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  // probe c1_low   dut.c1_low
  // probe c1_high  dut.c1_high
  // probe c1_oe    dut.c1_oe
  // probe h0_low   dut.u_core.own_low
  // probe h0_high  dut.u_core.own_high
  // probe h0_oe    dut.u_core.own_oe
  // probe su_out   dut.su_out
  // probe su_x     dut.su_x
  // probe su_oe    dut.su_oe
  // probe su_flip  dut.su_flip
  // probe su1_out  dut.su1_out
  // probe su1_x    dut.su1_x
  // probe su1_oe   dut.su1_oe
  // probe su1_flip dut.su1_flip
  // probe soft_rst dut.soft_rst
  // probe rst_s    dut.rst_s
  wire [7:0] c1_low, c1_high, c1_oe, h0_low, h0_high, h0_oe, su_out, su_x, su_oe, su_flip;
  wire [7:0] su1_out, su1_x, su1_oe, su1_flip;
  wire       soft_rst, rst_s;

  reg init = 1'b1;
  always @($global_clock) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  reg clk_q = 1'b0;
  wire [95:0] reg_ins = {c1_low, c1_high, c1_oe, h0_low, h0_high, h0_oe, su_out, su_oe, su_flip, su1_out, su1_oe, su1_flip};
  reg  [95:0] reg_q;
  reg  [7:0]  x_q, flip_q, x1_q, flip1_q;
  always @($global_clock) begin clk_q <= clk; reg_q <= reg_ins; x_q <= su_x; flip_q <= su_flip; x1_q <= su1_x; flip1_q <= su1_flip; end
  wire rise = clk && !clk_q, fall = !clk && clk_q;
  // the cut nets are flip-flops in the chip: the rising-edge ones change only at a rising edge, su_x only at a falling edge, by su_flip
  always @(*) if (!init && !rise) assume (reg_ins == reg_q);
  always @(*) if (!init) assume (su_x == (fall ? (x_q ^ flip_q) : x_q));
  always @(*) if (!init) assume (su1_x == (fall ? (x1_q ^ flip1_q) : x1_q));

  // history: the Protocol Block's pin value and the conditions, one and two clocks back
  wire [7:0] pbpin = su_out ^ su_x;
  wire c_p1 = su_oe[5:4] == 2'b11 && ((h0_low | h0_high | h0_oe | c1_low | c1_high | c1_oe | su1_oe) & 8'h30) == 8'd0;
  wire c_lo = su_oe[4] && c1_low[4];
  wire c_hi = su_oe[4] && !c1_low[4] && c1_high[4] && !h0_low[4] && !su1_oe[4];
  wire c_ok = rst_n && rst_s && !soft_rst;
  reg [7:0] pin1, pin2;
  reg [3:0] p1h = 0, oeh = 0, okh = 0;
  reg [1:0] loh = 0, hih = 0;
  reg [3:0] vh = 0;
  always @($global_clock) begin
    pin1 <= pbpin; pin2 <= pin1;
    p1h <= {p1h[2:0], c_p1}; oeh <= {oeh[2:0], su_oe[4]}; okh <= {okh[2:0], c_ok};
    loh <= {loh[0], c_lo}; hih <= {hih[0], c_hi}; vh <= {vh[2:0], !init};
  end
  wire W  = &vh && &okh && c_ok;                 // the last two clocks valid, out of reset
  always @(*) if (!init && W) begin
    if (&p1h) assert (uio_out[5:4] == pin2[5:4]);                  // P1
    if (&oeh && &loh) assert (!uio_out[4]);                         // P2, a low from core 1
    if (&oeh && &hih) assert (uio_out[4] == pin2[4]);               // P2, a high from core 1 only
  end
endmodule
