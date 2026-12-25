// pelper(v4) 읽기열의 증명: 두 정수부가 같으면 읽은 값이 어느 한 clock 의 per 와 같고, 코어는 잇단 pelper 를 두 clock 마다 멈춤 없이 실행함
`default_nettype none

// 1. The launcher. A hart reads one byte of the estimate in every second clock (module 2),
//    while per goes on changing at the reference edges, at least 8 clocks apart (the shortest
//    supported period, src/pe_pel.v).
//      integer, fraction, integer:          with equal integers {integer, fraction} is
//                                           per[15:0] of one clock from the first to the last read
//      hi, integer, fraction, integer, hi:  with both pairs equal {hi, integer, fraction} is
//                                           the whole per of one such clock
module pe_pelper_per_props (
    input wire              clk,
    input wire              rst_n,
    input wire              soft_rst,
    input wire [7:0]        pins_sync,
    input wire [2:0]        ref_pin,
    input wire              ref_pol,
    input wire              arm,
    input wire signed [7:0] arm_off
);
`ifndef STEP
`define STEP 2     // clocks from one read to the next
`endif
  wire [22:0] per;
  wire        edge_hit;
  pe_pel dut (
      .clk(clk), .rst_n(rst_n), .soft_rst(soft_rst), .pins_sync(pins_sync), .ref_pin(ref_pin),
      .ref_pol(ref_pol), .arm(arm), .arm_hart(2'd0), .arm_pin(3'd0), .arm_val(1'b0), .arm_oe(1'b0),
      .arm_off(arm_off), .fire(), .fire_hart(), .fire_pin(), .fire_val(), .fire_oe(), .busy(),
      .locked(), .err(), .period_q(per), .dbg_pend(), .dbg_arm_acc(), .dbg_seen(), .dbg_per_v(),
      .dbg_age(), .dbg_tsl(), .dbg_tsl_now(), .dbg_per_int(), .dbg_ph_int(), .dbg_rem(),
      .dbg_edge(edge_hit), .dbg_dph()
  );

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  always @(*) if (!init) assume (rst_n);

  // Clocks since the last reference edge, and the estimate of the last 4 * STEP clocks:
  // h[i] is per i clocks ago.
  reg  [3:0]  since = 4'd8;
  always @(posedge clk) since <= edge_hit ? 4'd1 : (since[3] ? since : since + 4'd1);
`ifndef ANY_EDGE
  always @(*) if (rst_n) assume (!edge_hit || since[3]);
`endif
  localparam N = 4 * `STEP;
  reg  [22:0] q [1:N];
  reg  [5:0]  age = 6'd0;     // clocks of history since the reset
  wire [22:0] h [0:N];
  assign h[0] = per;
  genvar g;
  generate for (g = 1; g <= N; g = g + 1) begin : g_h
    assign h[g] = q[g];
    always @(posedge clk) q[g] <= h[g - 1];
  end endgenerate
  always @(posedge clk) age <= init ? 6'd0 : (age == N) ? age : age + 6'd1;

  wire [15:0] v3 = {h[2 * `STEP][15:8], h[`STEP][7:0]};
  wire [22:0] v5 = {h[4 * `STEP][22:16], h[3 * `STEP][15:8], h[2 * `STEP][7:0]};
`ifdef NO_COMPARE
  wire        eq3 = 1'b1, eq5 = 1'b1;
`else
  wire        eq3 = h[2 * `STEP][15:8] == h[0][15:8];
  wire        eq5 = h[4 * `STEP][22:16] == h[0][22:16] && h[3 * `STEP][15:8] == h[`STEP][15:8];
`endif
  reg         in3, in5;
  integer i;
  always @(*) begin
    in3 = 1'b0; in5 = 1'b0;
    for (i = 0; i <= 2 * `STEP; i = i + 1) if (v3 == h[i][15:0]) in3 = 1'b1;
    for (i = 0; i <= 4 * `STEP; i = i + 1) if (v5 == h[i]) in5 = 1'b1;
    if (age == N) begin
      if (eq3) assert (in3);
      if (eq5) assert (in5);
    end
  end
endmodule

// 2. The core. Three words of the pelper group (dlyr.cal with any ins[2:0]) at P, P + 1 and
//    P + 2 of either hart: executed two clocks apart whatever the pins, the FIFOs, the other
//    hart, the shared SRAM and the launcher do, and each rd gets the byte of its own clock.
//    The host leaves the run bit set and sends neither a soft reset nor an injected word.
module pe_pelper_core_props (
    input wire         clk,
    input wire         rst_n,
    input wire         run_other,
    input wire [15:0]  ins_free,
    input wire [7:0]   dly_rdata,
    input wire [7:0]   pins_in,
    input wire [153:0] z             // every other input of the core
);
  (* anyconst *) wire        hart;
  (* anyconst *) wire [9:0]  p;
  (* anyconst *) wire [2:0]  rd0, rd1, rd2, sel0, sel1, sel2;
  always @(*) assume (p[8:0] <= 9'd508 && rd0 != rd1 && rd0 != rd2 && rd1 != rd2);

  wire         slot;
  wire [9:0]   fetch_addr, pc0, pc1;
  wire [1:0]   halted;
  wire [127:0] rf;
  wire [2:0]   dly_sel;
  wire         dly_rcal, dly_we;
  reg  [9:0]   addr_q;
  always @(posedge clk) addr_q <= fetch_addr;
  wire [15:0]  ins = addr_q == p         ? {5'b11110, rd0, 5'b01001, sel0} :
                     addr_q == p + 10'd1 ? {5'b11110, rd1, 5'b01001, sel1} :
                     addr_q == p + 10'd2 ? {5'b11110, rd2, 5'b01001, sel2} : ins_free;

  pe_core dut (
      .clk(clk), .rst_n(rst_n), .soft_rst(1'b0), .soft_rst_next(1'b0),
      .run(hart ? {1'b1, run_other} : {run_other, 1'b1}), .start1(z[9:0]),
      .fetch_addr(fetch_addr), .fetch_ins(ins), .pins_in(pins_in), .gpi(z[14:10]),
      .in_empty(z[15]), .in_data(z[23:16]), .out_full(z[24]), .pin_empty(z[25]),
      .pin_data(z[33:26]), .pout_full(z[34]), .peer_low(z[42:35]), .peer_high(z[50:43]),
      .peer_oe(z[58:51]), .pb_oe(z[66:59]), .pb_flip(z[74:67]), .other_low(z[82:75]),
      .peer_gpo_we(z[83]), .peer_gpo(z[89:84]), .peer_sel_we(z[90]), .peer_sel_pin(z[93:91]),
      .peer_sel_pol(z[94]), .peer_sel_oe(z[95]), .dm_skip(z[96]), .dm_io(z[97]),
      .dm_io_rdata(z[105:98]), .dm_gnt(z[106]), .dm_rdata(z[114:107]), .tx_busy(z[115]),
      .rx_own(z[116]), .rx_done(z[117]), .rx_crc_ok(z[118]), .rx_len(z[129:119]),
      .pel_fire(z[130]), .pel_fire_hart(z[131]), .pel_fire_pin(z[134:132]), .pel_fire_val(z[135]),
      .pel_fire_oe(z[136]), .pel_busy(z[137]), .su_own(z[139:138]), .su_rdata(z[147:140]),
      .su_stall(z[148]), .inj_req(1'b0), .inj_hart(1'b0), .inj_word(16'd0),
      .dly_we(dly_we), .dly_sel(dly_sel), .dly_rcal(dly_rcal), .dly_rdata(dly_rdata),
      .halted(halted), .pc0(pc0), .pc1(pc1), .dbg_slot(slot), .dbg_rf(rf)
  );

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  always @(*) if (!init) assume (rst_n);

  // at: the hart executes the word at P in this clock; at_q[i], d_q[i]: i + 1 clocks ago
  wire         at = rst_n && slot == hart && !halted[hart] && (hart ? pc1 : pc0) == p;
  reg  [5:0]   at_q = 6'd0;
  reg  [2:0]   age = 3'd0;    // the word executed is that of the PC from the third clock on
  reg  [7:0]   d_q [0:5];
  integer i;
  always @(posedge clk) begin
    age <= init ? 3'd0 : (age == 3'd3) ? age : age + 3'd1;
    at_q <= {at_q[4:0], at && age == 3'd3};
    d_q[0] <= dly_rdata;
    for (i = 1; i < 6; i = i + 1) d_q[i] <= d_q[i - 1];
  end
  wire [63:0] r = hart ? rf[127:64] : rf[63:0];
  always @(*) if (rst_n) begin
    if (at && age == 3'd3) assert (dly_rcal && !dly_we && dly_sel == sel0);
    if (at_q[1]) assert (dly_rcal && !dly_we && dly_sel == sel1);
    if (at_q[3]) assert (dly_rcal && !dly_we && dly_sel == sel2);
    if (at_q[5]) begin
      assert (slot == hart && !halted[hart] && (hart ? pc1 : pc0) == p + 10'd3);
      assert (r[8 * rd0 +: 8] == d_q[5]);
      assert (r[8 * rd1 +: 8] == d_q[3]);
      assert (r[8 * rd2 +: 8] == d_q[1]);
    end
  end
`ifdef REACH
  always @(*) if (rst_n) assert (!at_q[5]);
`endif
endmodule
`default_nettype wire
