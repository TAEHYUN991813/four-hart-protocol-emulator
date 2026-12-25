// shift 장치(pe_pblock)의 RXN(page 2 sel 29: 머리 칸의 반복 수 반환 + 칸 소비 + SNAP)이 사본을 잃거나 겹치지 않음을 증명하는 래퍼
`default_nettype none

// Every input of the hart port and the pins is free (sel 24..31 and the page bits included);
// the line-mode and sub-module inputs are held at 0 as in pe_su_pdbl_props.sv. A shadow count of
// the words accepted and not yet read (a push or a merge adds 1, an RXD read takes 1, an RXN
// read takes 1 + the repeats it returns, clear and RX flush empty it) must equal the copies the
// FIFO holds (entries plus their repeats), so no copy is lost or doubled whatever comes between
// or with an RXN (merge, push, flush, clear); SNAP holds the head value an RXN took. Covers: an
// RXN in the clock of a merge, an RXN of an entry with repeats (15 repeats need more clocks than
// the cover depth; test_rxn_batch_pop reads one).
module pe_su_rxn_props (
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
  // the RX FIFO depth of src/pe_pblock.v (`PE_SU_RXD, read before this file)
  localparam RXD = `PE_SU_RXD, RXP = $clog2(RXD), RXC = $clog2(RXD + 1);
  wire       stall, rpush_ok, rpop, rmerge, rxn_pop, rxn_rd, snap_v;
  wire [RXP-1:0] rrp, rwp;
  wire [RXC-1:0] rqc;
  wire [1:0] rhead_h;
  wire [4*RXD-1:0] rr;
  wire [7:0] rhead, rdata;
  wire [9:0] snap;

  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(1'b0), .sl_b(1'b0), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(rdata), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(), .pin_oe(), .pin_x(), .dbg_hm(), .dbg_finit(), .dbg_kinds(), .dbg_hodd(), .dbg_hlo(), .dbg_hmf(), .dbg_hmc(),
      .cfg_we(1'b0), .cfg_hold(1'b0), .cfg_sel(4'd0), .cfg_d(8'd0), .fb_go(1'b0), .fb_len(8'd0), .fb_raddr(), .fb_rdata(16'd0),
      .fb_hit(1'b0), .fb_busy(), .fb_we(), .fb_waddr(), .fb_wdata(), .fb_wbusy(1'b0), .rx_start(1'b0), .rx_on(1'b1), .rx_len(),
      .crc_ok(), .lm_tx(), .lm_rx(),
      .dbg_on(), .dbg_act(), .dbg_trun(), .dbg_start(), .dbg_utick(),
      .dbg_tbit(), .dbg_shown(), .dbg_ucnt(), .dbg_ulen(), .dbg_xc(), .dbg_divi(),
      .dbg_fon(), .dbg_stuf(), .dbg_tcnt(), .dbg_twp(), .dbg_trp(), .dbg_tq(),
      .dbg_tpush(), .dbg_tpop(), .dbg_tentry(), .dbg_thead(), .dbg_rqc(rqc),
      .dbg_rwp(rwp), .dbg_rrp(rrp), .dbg_rq(), .dbg_rpush(), .dbg_rpush_ok(rpush_ok),
      .dbg_rpop(rpop), .dbg_rr(rr), .dbg_rmerge(rmerge), .dbg_pdbl(), .dbg_pdbl_e(), .dbg_rpv(), .dbg_rhead(rhead), .dbg_over(),
      .dbg_rxn_pop(rxn_pop), .dbg_rxn_rd(rxn_rd), .dbg_snap(snap), .dbg_snap_v(snap_v), .dbg_rhead_h(rhead_h),
      .dbg_fst(), .dbg_fpush(), .dbg_lcfg(), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg()
  );

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  wire [3:0] rr_h = rr[4*rrp +: 4];
  // copies the FIFO holds: each entry plus its repeats (a free slot holds no repeats, below)
  integer i;
  reg  [9:0] rsum;
  always @(*) begin
    rsum = 10'd0;
    for (i = 0; i < RXD; i = i + 1) rsum = rsum + {6'd0, rr[4*i +: 4]};
  end
  wire [9:0] held = {{(10-RXC){1'b0}}, rqc} + rsum;
  // entries from the read pointer to the write pointer
  wire [RXP:0] dist = (rwp >= rrp) ? {1'b0, rwp} - {1'b0, rrp} : {1'b0, rwp} + RXD - {1'b0, rrp};
  wire       rflush = wr && !stall && sel == 5'd23 && wdata[1];
  reg  [9:0] shadow = 10'd0;
  reg        ok_q = 1'b0, f_pop = 1'b0, f_rd = 1'b0, f_cl = 1'b0;
  reg  [9:0] f_head = 10'd0;
  always @(posedge clk) begin
    ok_q <= rst_n;
    f_pop <= rxn_pop; f_rd <= rxn_rd; f_head <= {rhead_h, rhead}; f_cl <= clear || rflush;
    if (!rst_n || clear || rflush) shadow <= 10'd0;
    else shadow <= shadow + {9'd0, rpush_ok} + {9'd0, rmerge} - {9'd0, rpop && !stall}
                   - (rxn_pop ? 10'd1 + {6'd0, rdata[3:0]} : 10'd0);
  end
  always @(*) if (rst_n && !init && ok_q) begin
    // FIFO shape (strengthens the induction): at most RXD (sixteen since B6b) entries (two before B6, a post-hoc
    // change with the depth), the pointers in range and agreeing with the count, a free slot
    // keeps no repeats
    assert (rqc <= RXD && rwp < RXD && rrp < RXD);
    assert (dist == ((rqc == RXD) ? 0 : rqc));
    for (i = 0; i < RXD; i = i + 1)
      if ((((i + RXD - rrp) % RXD)) >= rqc) assert (rr[4*i +: 4] == 4'd0);
    assert (shadow == held);
    if (rxn_rd) assert (rdata[7] == (rqc == 0) && rdata[3:0] == rr_h);
    // bits 6..4: the bit count of a tail entry (LMOD rtail, 4d+), else 0
    if (rxn_rd && !rhead_h[0]) assert (rdata[6:4] == 3'd0);
    if (rxn_pop) assert (rqc != 0);
    if (f_pop && !f_cl) assert (snap_v && snap == f_head);
    if (f_rd && !f_pop && !f_cl) assert (!snap_v);
    if (f_cl) assert (!snap_v && snap == 10'd0);
    // a full FIFO takes a push only in the clock a pop frees the head (B6 boundary: forced here,
    // the SpaceWire stimuli never met it)
    if (rqc == RXD && rpush_ok) assert (rxn_pop || (rpop && !stall && rr_h == 4'd0));
    cover (rxn_pop && rmerge);
    cover (rxn_pop && rr_h != 4'd0);
    cover (rqc == RXD && rpush_ok);
  end
endmodule
