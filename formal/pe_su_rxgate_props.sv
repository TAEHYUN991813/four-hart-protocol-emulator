// shift 장치(pe_pblock)의 수신 문(rx_on, RX-GATE)과 frame rule drop(fr_drop)이 byte 를 막는 안전 성질을 증명하는 래퍼
`default_nettype none

// pe_su_props.sv, pe_su_line_props.sv and pe_su_pin_props.sv hold rx_on at 1 and fr_drop at 0,
// so no property there is about the receive gate (RX-GATE, 77e21a4a) or the frame-rule drop
// (audit 2026-11-26). Here every input of the hart port, the pins and the line mode is free,
// rx_on and fr_drop too. Properties (the receive's own counters, seen from outside):
//   1. rx_on low: rx_len does not grow (no byte reaches the buffer, rx_len or the CRC);
//   2. fr_drop: rx_len does not grow;
//   3. fr_drop: no RX FIFO push, and the RX FIFO holds no more entries after the clock.
// Covers (against a vacuous pass): a word assembled in line-mode receive while rx_on is low, and
// one while fr_drop is high.
module pe_su_rxgate_props (
    input wire       clk,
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
    input wire       rx_start,
    input wire       rx_on,
    input wire       fr_drop
);
  wire        stall, rpush_ok, rpush, lm_rx;
  wire [10:0] rx_len;
  wire [$clog2(`PE_SU_RXD+1)-1:0] rqc;   // RX FIFO depth of src/pe_pblock.v (two before B6)

  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(fr_drop), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(1'b0), .sl_b(1'b0), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(), .pin_oe(),
      .cfg_we(cfg_we), .cfg_hold(1'b0), .cfg_sel(cfg_sel), .cfg_d(cfg_d), .fb_go(fb_go), .fb_len(fb_len), .fb_raddr(),
      .fb_rdata(fb_rdata), .fb_hit(fb_hit), .fb_busy(), .fb_we(), .fb_waddr(),
      .fb_wdata(), .fb_wbusy(fb_wbusy), .rx_start(rx_start), .rx_on(rx_on), .rx_len(rx_len), .crc_ok(), .lm_tx(), .lm_rx(lm_rx),
      .dbg_rpush_ok(rpush_ok), .dbg_rqc(rqc), .dbg_rpush(rpush), .dbg_fst(), .dbg_fpush(), .dbg_lcfg(), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg()
  );

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  reg        ok_q = 1'b0, off_q = 1'b0, drop_q = 1'b0, quiet_q = 1'b0;
  reg [10:0] len_q = 11'd0;
  reg [$clog2(`PE_SU_RXD+1)-1:0] rqc_q = 0;
  always @(posedge clk) begin
    ok_q <= rst_n; off_q <= !rx_on; drop_q <= fr_drop; quiet_q <= !clear && !rx_start;
    len_q <= rx_len; rqc_q <= rqc;
  end
  always @(posedge clk) if (rst_n && !init && ok_q && quiet_q) begin
    if (off_q)  assert (rx_len == len_q);    // 1
    if (drop_q) assert (rx_len == len_q);    // 2
    if (drop_q) assert (rqc <= rqc_q);       // 3, the count
  end
  always @(*) if (rst_n && !init && fr_drop) assert (!rpush_ok);   // 3, the push
  always @(posedge clk) if (rst_n && !init) begin
    cover (lm_rx && rpush && !rx_on);
    cover (rpush && fr_drop);
  end
endmodule
