// shift 장치(pe_pblock)에서 rbstop 과 pair_tx 가 리셋 뒤 어떤 쓰기로도 함께 켜지지 않음(4f 거부)을 증명하는 래퍼
`default_nettype none

// Every input of the hart port and the pins is free, sel 24..31 included (SLNK on page 2, CTRL,
// CLKC, LEN for the page), and clear; the line-mode and sub-module inputs are held at 0 as in
// pe_su_props.sv. Checked: from reset, rbstop (CLKC bit 2) and pair_tx (SLNK bit 2 in table
// mode) are never on together, also with en 0 (pair_tx does not depend on en). Covers: each of
// the three refusals (CLKC, SLNK, CTRL) is reached, and each setting is reachable alone.
module pe_su_rbp_props (
    input wire       clk,
    input wire       rst_n,
    input wire       clear,
    input wire       wr,
    input wire       rd,
    input wire [4:0] sel,
    input wire [7:0] wdata,
    input wire [7:0] pins_in,
    input wire [7:0] pins_pre,
    input wire [7:0] pins_fin
);
  wire       stall;
  wire [8:0] rbp;   // {slnk[3:0], rbp_ctrl, rbp_slnk, rbp_clk, rbstop, pair_tx}

  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(1'b0), .sl_b(1'b0), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(), .pin_oe(), .pin_x(), .dbg_hm(), .dbg_finit(), .dbg_kinds(), .dbg_hodd(), .dbg_hlo(), .dbg_hmf(), .dbg_hmc(),
      .cfg_we(1'b0), .cfg_hold(1'b0), .cfg_sel(4'd0), .cfg_d(8'd0), .fb_go(1'b0), .fb_len(8'd0), .fb_raddr(), .fb_rdata(16'd0),
      .fb_hit(1'b0), .fb_busy(), .fb_we(), .fb_waddr(), .fb_wdata(), .fb_wbusy(1'b0), .rx_start(1'b0), .rx_on(1'b1), .rx_len(),
      .crc_ok(), .lm_tx(), .lm_rx(),
      .dbg_on(), .dbg_act(), .dbg_trun(), .dbg_start(), .dbg_utick(),
      .dbg_tbit(), .dbg_shown(), .dbg_ucnt(), .dbg_ulen(), .dbg_xc(), .dbg_divi(),
      .dbg_fon(), .dbg_stuf(), .dbg_tcnt(), .dbg_twp(), .dbg_trp(), .dbg_tq(),
      .dbg_tpush(), .dbg_tpop(), .dbg_tentry(), .dbg_thead(), .dbg_rqc(),
      .dbg_rwp(), .dbg_rrp(), .dbg_rq(), .dbg_rpush(), .dbg_rpush_ok(),
      .dbg_rpop(), .dbg_rr(), .dbg_rmerge(), .dbg_pdbl(), .dbg_pdbl_e(), .dbg_rpv(), .dbg_rhead(), .dbg_over(),
      .dbg_fst(), .dbg_fpush(), .dbg_lcfg(), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg(),
      .dbg_rbp(rbp)
  );

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  always @(*) if (rst_n) assert (!(rbp[1] && rbp[0]));
`ifdef COVERS
  always @(posedge clk) if (rst_n && !init) begin
    cover (rbp[4]);
    cover (rbp[3]);
    cover (rbp[2]);
    cover (rbp[1]);
    cover (rbp[0]);
  end
`endif
endmodule
