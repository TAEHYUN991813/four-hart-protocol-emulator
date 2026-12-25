// shift 장치(pe_pblock)의 lane 쌍 이중 변화 표지(SLNK bit 4 pdbl)가 서고 지워지는 규칙을 증명하는 래퍼
`default_nettype none

// pe_su_props.sv keeps every write below sel 24, so SLNK (page 2 sel 27) cannot be set there and
// pdbl, which needs pair_rx, is out of its reach (its two pdbl mutants survived, 11-26). Here
// every input of the hart port and the pins is free, sel 24..31 included; the line-mode and
// sub-module inputs are held at 0 as in pe_su_props.sv. Only pdbl is checked.
module pe_su_pdbl_props (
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
  wire stall, pdbl, pdbl_e;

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
      .dbg_rpop(), .dbg_rr(), .dbg_rmerge(), .dbg_pdbl(pdbl), .dbg_pdbl_e(pdbl_e), .dbg_rpv(), .dbg_rhead(), .dbg_over(),
      .dbg_fst(), .dbg_fpush(), .dbg_lcfg(), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg()
  );

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  reg ok_q = 1'b0, e_q = 1'b0, c_q = 1'b0, w_q = 1'b0, p_q = 1'b0;
  always @(posedge clk) begin
    ok_q <= rst_n; e_q <= pdbl_e; c_q <= clear; p_q <= pdbl;
    w_q  <= wr && !stall && sel == 5'd27 && wdata[4];   // any page: a superset of the page 2 write
  end
  always @(posedge clk) if (rst_n && !init) begin
    // a double change sets the flag in the next clock unless a clear came
    if (ok_q && e_q && !c_q) assert (pdbl);
    // the flag falls only by clear or a write of sel 27 with bit 4 (page 2 SLNK in the RTL)
    if (ok_q && p_q && !pdbl) assert (c_q || w_q);
    // reachability (control against a vacuous pass): the flag can be set
    cover (pdbl);
  end
endmodule
