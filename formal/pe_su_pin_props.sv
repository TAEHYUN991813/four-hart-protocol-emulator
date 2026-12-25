// shift 장치(pe_pblock) 핀의 rising 부분(pin_out)과 falling 부분(pin_x)이 같은 edge 에 함께 바뀌지 않음(glitch 없음)을 clock 양쪽 edge 모델로 증명하는 래퍼
`default_nettype none

// Multiclock model (clk2fflogic): every solver step is half a clock; clk is driven here and
// alternates, so a rising and a falling edge are different steps. The hart and line inputs
// change only in the step after a rising edge: in the chip every pe_pblock input is a rising-edge
// flip-flop output (hart, host, frame buffer) or a pin after the rising-edge synchronizer.
//   P1 no pin has its rising-edge part and its falling-edge part changing in the same step
//      (pin = pin_out ^ pin_x has no glitch)
//   P2 pin_out and pin_oe change only at rising edges, pin_x only at falling edges
//   P6 at a falling edge pin_x flips exactly the pins of pin_flip (the output project.v uses
//      for the pads: su_v1 = pin_out ^ pin_x ^ pin_flip and pe_pad's pb_flip)
//   P7 with the half-clock units off in this clock and the one before (CLK bit 1), pin_flip is
//      0: no falling-edge output without the setting
//   P8 pad rule on the pin (enable, pin_out ^ pin_x) at each edge: never both bits change,
//      except (0, 1) -> (1, 0) (docs/dual_role.md, Pad timing); with any CLKC write, also
//      half-clock units turned off inside a frame (the one-clock model of
//      run_formal_su.sh cannot order the two edges, plan 22.1)
module pe_su_pin_props (
    input wire       rst_n,
    input wire       clear,
    input wire       wr,
    input wire       rd,
    input wire [4:0] sel,
    input wire [7:0] wdata,
    input wire [7:0] pins_in,
    input wire [7:0] pins_pre,
    input wire [7:0] pins_fin,
    input wire       cfg_we,
    input wire [3:0] cfg_sel,
    input wire [7:0] cfg_d,
    input wire       fb_go,
    input wire [7:0] fb_len,
    input wire [15:0] fb_rdata,
    input wire       fb_hit,
    input wire       fb_wbusy,
    input wire       rx_start
);
  reg clk = 1'b0;
  always @($global_clock) clk <= !clk;
  wire [7:0] rdata, pin_out, pin_oe, pin_x, pf;
  wire       hm;
  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(1'b0), .sl_b(1'b0), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(rdata), .stall(), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(pin_out), .pin_oe(pin_oe),
      .pin_x(pin_x), .cfg_we(cfg_we), .cfg_hold(1'b0), .cfg_sel(cfg_sel), .cfg_d(cfg_d), .fb_go(fb_go), .fb_len(fb_len),
      .fb_raddr(), .fb_rdata(fb_rdata), .fb_hit(fb_hit), .fb_busy(), .fb_we(), .fb_waddr(), .fb_wdata(),
      .fb_wbusy(fb_wbusy), .rx_start(rx_start), .rx_on(1'b1), .rx_len(), .crc_ok(), .lm_tx(), .lm_rx(), .cfg_late(),
      .pin_flip(pf), .dbg_hm(hm)
  );

  reg init = 1'b1;
  always @($global_clock) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  // inputs move only in the step after a rising edge (clk is 1 in that step)
  wire [77:0] ins = {rst_n, clear, wr, rd, sel, wdata, pins_in, pins_pre, cfg_we, cfg_sel, cfg_d,
                     fb_go, fb_len, fb_rdata, fb_hit, fb_wbusy, rx_start};
  reg  [77:0] ins_q;
  reg         clk_q = 1'b0;
  always @($global_clock) begin ins_q <= ins; clk_q <= clk; end
  always @(*) if (!init && !(clk && !clk_q)) assume (ins == ins_q);

  reg [7:0] po_q, px_q, oe_q, pf_q;
  always @($global_clock) begin po_q <= pin_out; px_q <= pin_x; oe_q <= pin_oe; pf_q <= pf; end
  wire [7:0] pv = pin_out ^ pin_x, pv_q = po_q ^ px_q;
  integer p;
  // hm during the clock before the latest rising edge (xpend, so pin_flip, is registered then)
  reg hm_s = 1'b0, hm_c = 1'b0, run_c = 1'b0;
  always @($global_clock) begin
    hm_s <= hm;
    if (clk && !clk_q) begin hm_c <= hm_s; run_c <= rst_n; end
  end
  // in the step of a rising edge the registers above still hold the clock before; use the
  // step before it directly there
  wire hm_p  = (clk && !clk_q) ? hm_s : hm_c;
  wire run_p = (clk && !clk_q) ? rst_n : run_c;
  always @(*) if (!init && rst_n) begin
    assert (((pin_out ^ po_q) & (pin_x ^ px_q)) == 8'd0);                  // P1
    if (!(clk && !clk_q)) assert (pin_out == po_q && pin_oe == oe_q);      // P2 rising only
    if (!(!clk && clk_q)) assert (pin_x == px_q);                          // P2 falling only
    if (!clk && clk_q) assert (pin_x == (px_q ^ pf_q));                    // P6
    if (run_p && !hm_p && !hm) assert (pf == 8'd0);                        // P7
    for (p = 0; p < 8; p = p + 1)                                          // P8
      if (oe_q[p] != pin_oe[p] && pv_q[p] != pv[p])
        assert (!oe_q[p] && pv_q[p] && pin_oe[p] && !pv[p]);
  end
endmodule
