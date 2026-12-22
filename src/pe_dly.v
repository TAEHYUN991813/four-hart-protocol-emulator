// 핀 P0~P3 의 출력, 출력 enable, 입력에 tap 을 고르는 delay line 과 한 clock 이 몇 tap 인지 재는 보정 회로
`default_nettype none
`ifndef PE_DLY_CELLS
`ifndef SYNTHESIS
`timescale 1ns / 1ps
`endif
`endif

// Calibrated tapped delay lines (branch int5 part D1, docs/dly.md).
// - One tap is two delay cells; a line has NT taps and a tap multiplexer. Pins P0..P3 have
//   three lines each: the output bit, the output enable (both on the tap of one register,
//   so the two pad bits keep their distance of a whole clock: the pad rule of
//   docs/dual_role.md holds behind the lines) and the input, in front of the synchronizers.
// - Eight registers {en, 0, tap[5:0]}: 0..3 the outputs of P0..P3, 4..7 their inputs. tap k
//   selects the signal behind k taps (0 to NT; a larger value means NT). en = 0, the reset
//   and soft reset value, bypasses the line: the pin path is that of the chip without lines
//   plus one multiplexer.
// - Calibration: every 64 clocks a flip-flop toggles into a chain of its own, and all its
//   taps are sampled at the next clock edge. cal is the number of taps the edge has passed
//   in one clock. While cal is outside [CAL_MIN, CAL_MAX] every line is bypassed, whatever
//   the registers hold. A line follows a change of the range (bypassed, or delaying again)
//   only when its input has been still for three clocks, the rule the firmware keeps for its
//   own writes below: the bypass multiplexer then switches between equal levels and the pin
//   shows no short pulse. An input pin is asynchronous: its stillness is seen through two
//   flip-flops, so a change in the clock before the switch is not seen.
// - Firmware: dlyw sel,rs writes a register, dlyr rd,sel reads it, dlyr.cal rd reads
//   {in range, 0, cal}. Both cores have the port; core 0 wins a write of the same register
//   in the same clock.
// A register may only be written while its pin has been still for longer than the line
// (three clocks cover the slow corner): the multiplexer then switches between equal levels.
// - Fine edges (part D2, G4 of the absorption): bit 6 of register 0. While it is set, the
//   output and enable lines of the pins in fine_pins (set by the shift unit SU,
//   e.g. P0 and P1 for a differential pair) are on with the enable bit of register 0 and take one
//   tap for all of them, chosen for each transition (fine_tsel): 0, the tap of register 0
//   (3.33 ns, cal / 6) or the tap of register 1 (6.67 ns, cal / 3). The source changes
//   fine_tsel only between transitions. Registers 0 and 1 then hold the two fine taps.
module pe_dly (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       soft_rst,
    input  wire       we0,       // core 0: dlyw
    input  wire [2:0] sel0,
    input  wire [7:0] wdata0,
    input  wire       rcal0,     // dlyr.cal instead of a register
    output wire [7:0] rdata0,
    input  wire       we1,       // core 1
    input  wire [2:0] sel1,
    input  wire [7:0] wdata1,
    input  wire       rcal1,
    output wire [7:0] rdata1,
    input  wire [3:0] fine_pins, // the pins that take the fine tap (a pair: P0, P1)
    input  wire [1:0] fine_tsel,  // delay of the next transition
    input  wire [3:0] out_in,    // output bits of P0..P3 from the pad registers
    input  wire [3:0] oe_in,     // their output enables
    output wire [3:0] out_dly,
    output wire [3:0] oe_dly,
    input  wire [3:0] pin_in,    // uio_in[3:0]
    output wire [3:0] pin_dly
);

  // Taps per line and the plausible taps per clock. The liberty gives 16.8 (slow) to 37.3
  // (fast); with the delays of a layout (run H4d, SDF) a clock is 16.4 to 39.8 taps, so the
  // upper limit is the last count the chain can tell from "no edge seen" (NT - 1).
  localparam       NT      = 46;
  localparam [5:0] CAL_MIN = 6'd12;
  localparam [5:0] CAL_MAX = 6'd45;

`ifndef PE_DLY_CELLS
`ifndef SYNTHESIS
  // RTL simulation only: the delay of one tap in ps. 770 is the typical corner (two
  // sg13cmos5l_dlygate4sd3_1, liberty, docs/dly.md); a test may write it (536 fast, 1188 slow).
  integer tap_ps;
  initial tap_ps = 770;
`endif
`endif

  // ---- registers ----
  reg  [7:0]  en_q;     // bit 7 of the eight registers
  reg  [47:0] tap_q;    // their tap fields, register k in [6k+5:6k]
  reg         fine_q;   // bit 6 of register 0
  reg  [5:0]  ftap_q;   // the tap fine_tsel chose, one clock later
  integer k;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      en_q  <= 8'd0;
      tap_q <= 48'd0;
      fine_q <= 1'b0;
      ftap_q <= 6'd0;
    end else if (soft_rst) begin
      en_q  <= 8'd0;
      tap_q <= 48'd0;
      fine_q <= 1'b0;
      ftap_q <= 6'd0;
    end else begin
      if (we0 && sel0 == 3'd0) fine_q <= wdata0[6];
      else if (we1 && sel1 == 3'd0) fine_q <= wdata1[6];
      ftap_q <= (fine_tsel == 2'd1) ? tap_q[5:0] : (fine_tsel == 2'd2) ? tap_q[11:6] : 6'd0;
      for (k = 0; k < 8; k = k + 1) begin
        // Core 0's write wins over core 1's of the same register in the same clock.
        if (we0 && sel0 == k[2:0]) begin
          en_q[k]        <= wdata0[7];
          tap_q[6*k+:6]  <= wdata0[5:0];
        end else if (we1 && sel1 == k[2:0]) begin
          en_q[k]        <= wdata1[7];
          tap_q[6*k+:6]  <= wdata1[5:0];
        end
      end
    end
  end

  // ---- calibration ----
  // cal_src toggles once in 64 clocks (cal_cnt = 0), so one edge at a time travels down
  // the chain, which has settled long before. At the next clock edge (cal_cnt = 1) cs_m
  // samples the taps: a tap the edge has passed shows the new level, the others the old
  // one (a tap in transition may be metastable; cs_s is the second stage). cal = the taps
  // before the first one that differs from tap 1, NT if none differs (no edge seen, or a
  // chain shorter than a clock: out of range either way).
  reg  [5:0]    cal_cnt;
  reg           cal_src;
  wire [NT:1]   cal_t;
  reg  [NT:1]   cs_m, cs_s;
  reg  [5:0]    cal;
  reg           cal_ok;
  pe_dly_chain #(.NT(NT)) u_cal (.a(cal_src), .t(cal_t));

  reg [5:0] cnt;
  integer j;
  always @* begin
    cnt = NT[5:0];
    for (j = NT; j >= 2; j = j - 1)
      if (cs_s[j] != cs_s[1]) cnt = j[5:0] - 6'd1;
  end

  // Line inputs still for three clocks (no change at the last two edges). Outputs: the pad
  // bits out_in, oe_in against their values one clock ago (*_p) and a flag of the edge
  // before (chg1). Inputs: uio_in through three flip-flops (in_m, in_s, in_t); the change is
  // read from the two resolved stages (in_s against in_t, not the first stage in_m, whose
  // value may be metastable and would reach on_q through logic: cdc_check CDC-3, director
  // decision 2026-11-26), one clock later than before, so the inputs keep one more clock of
  // history (chg2) and are still for four clocks. With fine edges line 0 also switches P1 (oon).
  reg  [3:0] out_p, oe_p, in_m, in_s, in_t, chg2;
  reg  [7:0] chg1;
  wire [3:0] ochg = (out_in ^ out_p) | (oe_in ^ oe_p);
  wire       fine = fine_q && (fine_pins != 4'd0);   // fine_on below
  // line 0's tap register is the fine tap of every pin in fine_pins: their changes hold it
  wire [7:0] chg  = {in_s ^ in_t, ochg[3:2], ochg[1], ochg[0] | (fine && |(ochg[3:1] & fine_pins[3:1]))};
  wire [7:0] still = ~(chg | chg1 | {chg2, 4'd0});

  // on_q: the lines that delay, straight from flip-flops to the bypass multiplexers. A
  // register write that turns a line off, and a soft reset, bypass one clock later; a line
  // turns on, and follows cal_ok, only while its input is still.
  reg [7:0] on_q;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      cal_cnt <= 6'd0;
      cal_src <= 1'b0;
      cs_m    <= {NT{1'b0}};
      cs_s    <= {NT{1'b0}};
      cal     <= 6'd0;
      cal_ok  <= 1'b0;
      on_q    <= 8'd0;
      out_p   <= 4'd0;
      oe_p    <= 4'd0;
      in_m    <= 4'd0;
      in_s    <= 4'd0;
      in_t    <= 4'd0;
      chg2    <= 4'd0;
      chg1    <= 8'd0;
    end else begin
      out_p   <= out_in;
      oe_p    <= oe_in;
      in_m    <= pin_in;
      in_s    <= in_m;
      in_t    <= in_s;
      chg2    <= chg1[7:4];
      chg1    <= chg;
      cal_cnt <= cal_cnt + 6'd1;
      if (cal_cnt == 6'd0) cal_src <= !cal_src;
      if (cal_cnt == 6'd1) cs_m <= cal_t;
      cs_s    <= cs_m;
      if (cal_cnt == 6'd3) begin
        cal    <= cnt;
        cal_ok <= (cnt >= CAL_MIN) && !(cnt > CAL_MAX);
      end
      on_q    <= (soft_rst ? 8'd0 : en_q) & ((still & {8{cal_ok}}) | (~still & on_q));
    end
  end

  assign rdata0 = rcal0 ? {cal_ok, 1'b0, cal} :
                  {en_q[sel0], fine_q && sel0 == 3'd0, tap_q[6*sel0+:6]};
  assign rdata1 = rcal1 ? {cal_ok, 1'b0, cal} :
                  {en_q[sel1], fine_q && sel1 == 3'd0, tap_q[6*sel1+:6]};

  // Bit 6 is kept in register 0 only. With fine edges on, P0 and P1 take ftap_q and the
  // enable of register 0; fine_on changes only when the firmware writes register 0 or the
  // host changes the mode, while the pins are still.
  wire        fine_on = fine;
  wire [3:0]  fp      = fine_on ? fine_pins : 4'd0;
  wire [23:0] otap = {fp[3] ? ftap_q : tap_q[23:18], fp[2] ? ftap_q : tap_q[17:12],
                      fp[1] ? ftap_q : tap_q[11:6],  fp[0] ? ftap_q : tap_q[5:0]};
  wire [3:0]  oon  = {fp[3] ? on_q[0] : on_q[3], fp[2] ? on_q[0] : on_q[2],
                      fp[1] ? on_q[0] : on_q[1], on_q[0]};

  // ---- pin lines ----
  genvar i;
  generate
    for (i = 0; i < 4; i = i + 1) begin : g_pin
      pe_dly_line #(.NT(NT)) u_out (.a(out_in[i]), .tap(otap[6*i+:6]), .on(oon[i]), .y(out_dly[i]));
      pe_dly_line #(.NT(NT)) u_oe  (.a(oe_in[i]),  .tap(otap[6*i+:6]), .on(oon[i]), .y(oe_dly[i]));
      pe_dly_line #(.NT(NT)) u_in  (.a(pin_in[i]), .tap(tap_q[6*i+24+:6]), .on(on_q[i+4]),
                                    .y(pin_dly[i]));
    end
  endgenerate

endmodule

// One line: a chain of NT taps, a tap multiplexer built from four-input multiplexer cells
// (three levels; with still select inputs a change of an input that is not selected does
// not reach the output), and the bypass multiplexer as a cell of its own, so that the
// bypassed path is one cell whatever synthesis does with the rest.
module pe_dly_line #(
    parameter NT = 46
) (
    input  wire       a,
    input  wire [5:0] tap,
    input  wire       on,
    output wire       y
);
  wire [NT:1] t;
  pe_dly_chain #(.NT(NT)) u_chain (.a(a), .t(t));

  // Tap k at input k; inputs NT+1 to 47 and the fourth input of the last level (tap values
  // 48 to 63) take tap NT.
  wire [47:0] x = {{(47-NT){t[NT]}}, t, a};
  wire [11:0] m1;
  wire [2:0]  m2;
  wire        m3;
  genvar g;
  generate
    for (g = 0; g < 12; g = g + 1) begin : g_m1
      pe_dly_mux4 u_m (.d(x[4*g+:4]), .s(tap[1:0]), .y(m1[g]));
    end
    for (g = 0; g < 3; g = g + 1) begin : g_m2
      pe_dly_mux4 u_m (.d(m1[4*g+:4]), .s(tap[3:2]), .y(m2[g]));
    end
  endgenerate
  pe_dly_mux4 u_m3 (.d({t[NT], m2}), .s(tap[5:4]), .y(m3));
  pe_dly_mux2 u_byp (.d0(a), .d1(m3), .s(on), .y(y));
endmodule

// A chain of NT taps; t[k] is the input behind k taps.
module pe_dly_chain #(
    parameter NT = 46
) (
    input  wire        a,
    output wire [NT:1] t
);
  genvar i;
  generate
    for (i = 1; i <= NT; i = i + 1) begin : g_t
      if (i == 1) begin : g_first
        pe_dly_tap u_t (.a(a), .dlyo(t[1]));
      end else begin : g_next
        pe_dly_tap u_t (.a(t[i-1]), .dlyo(t[i]));
      end
    end
  endgenerate
endmodule

// One tap. PE_DLY_CELLS (set by src/config.json for the hardening flow): two delay cells
// of the library. The flow must not resize, remove or buffer them: the instance names
// dlyc0, dlyc1, dlyx, dlyb and the net names dlym, dlyo are what RSZ_DONT_TOUCH_RX in
// src/config.json matches. Any other synthesis (formal, FPGA): a wire, so cal reads NT and
// every line stays bypassed. RTL simulation: pe_dly.tap_ps picoseconds.
module pe_dly_tap (
    input  wire a,
    output wire dlyo
);
`ifdef PE_DLY_CELLS
  wire dlym;
  (* keep *) sg13cmos5l_dlygate4sd3_1 dlyc0 (.A(a), .X(dlym));
  (* keep *) sg13cmos5l_dlygate4sd3_1 dlyc1 (.A(dlym), .X(dlyo));
`elsif SYNTHESIS
  assign dlyo = a;
`else
  assign #(pe_dly.tap_ps / 1000.0) dlyo = a;
`endif
endmodule

module pe_dly_mux4 (
    input  wire [3:0] d,
    input  wire [1:0] s,
    output wire       y
);
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_mux4_1 dlyx (.A0(d[0]), .A1(d[1]), .A2(d[2]), .A3(d[3]), .S0(s[0]), .S1(s[1]),
                                     .X(y));
`else
  assign y = d[s];
`endif
endmodule

module pe_dly_mux2 (
    input  wire d0,
    input  wire d1,
    input  wire s,
    output wire y
);
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_mux2_1 dlyb (.A0(d0), .A1(d1), .S(s), .X(y));
`else
  assign y = s ? d1 : d0;
`endif
endmodule
