// shift 장치(pe_pblock) line mode 의 성질(읽기·쓰기 주소 범위, 꺼짐이면 line 동작 없음, hart push 와 feeder push 충돌)을 증명하는 래퍼
`default_nettype none

// Every input of pe_pblock is free, the line-mode inputs too; the settings may be written at any
// time (the RTL refuses a write during a frame, L7).
//   L3 while the feeder reads the buffer, fb_raddr is in [txbase, txbase + ceil(fb_len / 2))
//   L4 a buffer write is issued inside the receive area of that clock: word rx_len / 2 (of the
//      clock before) below TXBASE, or below 64 with TXBASE 0, at buffer word rx_len[6:1]
//   L4b every clock with fb_we whose address or data differs from a write held the clock before is
//      an issue for L4 (a new word may replace a write held by fb_wbusy; that word passed the
//      area check too), so no write content reaches the buffer without the L4 check; a clock that
//      is not an issue holds the same write: the port was busy and address and data are kept
//   L5 with lcfg = 0 and an idle feeder, the feeder stays idle (fb_go is ignored); only with the fast
//      start bit (TXBASE bit 7, 4b R-A) a push in the next clock is allowed if lcfg is no longer 0 then
//      (the fast start pushes in the start clock)
//   L6 a hart push in the clock of a feeder push stalls
//   L1 the entries pushed for a frame = prefix (pre_on: pre_n + 1) + fb_len + CRC entries
//      (crc_tx: ceil((w + 1) / 8)), counted from fb_go to the end of the frame (a push in the
//      clock of fb_go itself counts: the fast start of 4b R-A, TXBASE bit 7); with
//      fb_len[7] and fb_len[6:0] not 0: prefix + 1 (the immediate byte, no CRC); with TAIL on
//      (tail[7]) one more, the tail raw entry, last; with TAIL2 on too (4b R-C) one more after it
//   L2 CRC entries come only after the last buffer byte (phase 4 has no byte left)
//   L7 the line settings do not change from the clock of fb_go to the end of the frame
module pe_su_line_props (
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
    input wire       rx_start
);
  wire [7:0]  rdata, pin_out, pin_oe, lcfg;
  wire        stall, fb_busy, fb_we, crc_ok, fpush, st_req;
  wire [5:0]  fb_raddr, fb_waddr;
  wire [15:0] fb_wdata;
  wire [10:0] rx_len;
  wire [2:0]  fst;
  wire [5:0]  txb;
  wire [7:0]  fpos, fleft, pres, crcw;
  wire [3:0]  fpre;
  wire [5:0]  cbits;
  wire [159:0] cfg;
  wire [3:0]  crace;
  wire [23:0] mm;
  wire        fre, qev;
  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(fre), .q_ev(qev), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(st_req), .sl_v(1'b0), .sl_b(1'b0), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(rdata), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(pin_out), .pin_oe(pin_oe),
      .cfg_we(cfg_we), .cfg_hold(1'b0), .cfg_sel(cfg_sel), .cfg_d(cfg_d), .fb_go(fb_go), .fb_len(fb_len), .fb_raddr(fb_raddr),
      .fb_rdata(fb_rdata), .fb_hit(fb_hit), .fb_busy(fb_busy), .fb_we(fb_we), .fb_waddr(fb_waddr),
      .fb_wdata(fb_wdata), .fb_wbusy(fb_wbusy), .rx_start(rx_start), .rx_on(1'b1), .rx_len(rx_len), .crc_ok(crc_ok), .lm_tx(), .lm_rx(),
      .dbg_fst(fst), .dbg_fpush(fpush), .dbg_lcfg(lcfg), .dbg_txbase(txb), .dbg_fpos(fpos), .dbg_fleft(fleft), .dbg_fpre(fpre), .dbg_cbits(cbits), .dbg_pres(pres), .dbg_crcw(crcw), .dbg_cfg(cfg), .dbg_cfin(cfin), .dbg_crace(crace), .dbg_mm(mm)
  );

  reg init = 1'b1;
  // L4: a write is issued when fb_we rises or a held write was taken and another follows
  reg        we_q = 1'b0, wb_q = 1'b0, ok_q = 1'b0;   // ok_q: the clock before was out of reset, not init, no clear
  reg [10:0] rxl_q = 11'd0;
  reg [5:0]  wa_q = 6'd0;
  reg [15:0] wd_q = 16'd0;
  reg [6:0]  lim_q = 7'd64;
  always @(posedge clk) begin
    we_q <= fb_we; wb_q <= fb_wbusy; rxl_q <= rx_len; lim_q <= (txb == 6'd0) ? 7'd64 : {1'b0, txb};
    ok_q <= rst_n && !init && !clear;
    wa_q <= fb_waddr; wd_q <= fb_wdata;
  end
  wire       w_issue = fb_we && rst_n && !init && ok_q && (!we_q || !wb_q || fb_waddr != wa_q || fb_wdata != wd_q);
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // what the feeder was started with
  reg [5:0] base_l;
  reg [7:0] len_l;
  always @(posedge clk) if (fb_go && !fb_busy) begin base_l <= txb; len_l <= fb_len; end
  wire [5:0] off = fb_raddr - base_l;
  wire [8:0] nw  = ({1'b0, len_l} + 9'd1) >> 1;
  wire       imm_l = len_l[7] && len_l[6:0] != 7'd0;

  // L8 (11-30, 4f): with the absorber free (cac 0) crc_fin is crc, so crc_ok = (crc_fin == cres)
  // differs from the compare of crc only while a nibble is still in the absorber
  wire cfin;
  // CRACE_COVER (11-30, 4f director): can a receive end (fr_end or q_ev; the chip's done is the
  // clock after, su_rxdone) be followed by a clock with a nibble still in the absorber, without
  // eend and without emode 3, the feeder idle in both clocks? Reached (11-30: emode 2 ended by a
  // late middle edge in the clock of the last byte, also with MIDMIN >= 2, ENDGAP > MIDWIN >=
  // MIDMIN and static settings, CRACE_SANE, CRACE_STATIC), so crc_ok compares crc_fin in every mode.
`ifdef CRACE_COVER
  // The chip ends a line-mode receive with the unit's frame end of EDGE emode 2 or 3 or a quiet
  // event (src/project.v su_rxend); emode 0's fr_end is the transmit frame's end. e2_q, q_q: the
  // receive end was an emode 2 frame end or a quiet event.
  reg        e2_q = 1'b0, q_q = 1'b0;
`ifdef CRACE_STATIC
  // settings static during a receive: once EDGE emode 2 or 3 is active (unit on), no unit or line
  // setting write and no clear (firmware sets EDGE and turns the unit on last)
  reg        on_l = 1'b0;
  always @(posedge clk) if (rst_n && !init && (crace[0] || crace[1])) on_l <= 1'b1;
  always @(*) if (on_l || crace[0] || crace[1]) assume (!wr && !cfg_we && !clear);
`ifdef CRACE_SANE
  // emode 2 timing as docs/pblock.md asks: MIDMIN at least 2 (one middle edge a clock), a legal
  // interval (up to MIDWIN) does not end the frame: ENDGAP > MIDWIN >= MIDMIN
  always @(*) if (crace[0]) assume (mm[23:16] >= 8'd2 && mm[15:8] >= mm[23:16] && mm[7:0] > mm[15:8]);
`endif
`endif
  always @(posedge clk) begin
    e2_q <= rst_n && !init && !clear && fre && crace[0] && !fb_busy;
    q_q  <= rst_n && !init && !clear && qev && !fb_busy;
  end
  always @(*) if (rst_n && !init) cover (e2_q && !fb_busy && crace[3] && !crace[2] && !crace[1]);   // C1: emode 2 end
  always @(*) if (rst_n && !init) cover (q_q && !fb_busy && crace[3] && !crace[2] && !crace[1]);    // C2: quiet event
  always @(*) if (rst_n && !init) cover (e2_q && !fb_busy);                                         // control: an emode 2 end
  always @(*) if (rst_n && !init) cover (q_q && !fb_busy);                                          // control: a quiet event
`ifdef CRACE_ASSERT
  always @(*) if (rst_n && !init) assert (!((e2_q || q_q) && !fb_busy && crace[3] && !crace[2] && !crace[1]));
`endif
`endif
  always @(*) if (rst_n && !init) assert (cfin);
  always @(*) if (rst_n && !init) begin
    // invariants of the feeder that make L3 inductive: bytes taken + bytes left = the
    // frame length, the read word follows the byte position, a frame in phase 3 has a byte
    if (fst == 3'd3) assert ({1'b0, fpos} + {1'b0, fleft} == {1'b0, len_l} && fleft != 8'd0 && !imm_l &&
                             fb_raddr == base_l + fpos[6:1]);
    if (fst == 3'd1 || fst == 3'd2) assert (fpos == 8'd0 && fleft == len_l && fb_raddr == base_l);
    if (fst == 3'd5) assert (fpos == 8'd0 && fleft == len_l && imm_l);
    if (fst == 3'd3) assert ({3'b000, off} < nw);                       // L3
    if (w_issue) assert (rxl_q[10:1] < {3'd0, lim_q} && fb_waddr == rxl_q[6:1]);   // L4
    if (fb_we && ok_q && !w_issue) assert (we_q && wb_q && fb_waddr == wa_q && fb_wdata == wd_q);   // L4b
    if (fpush && wr && (sel == 5'd16 || sel == 5'd17 || sel == 5'd18 || sel == 5'd31)) assert (stall);  // L6
  end
  // L1, L2: entries of this frame, counted by the wrapper
  reg  [9:0] cnt;
  reg        pon_l, ctx_l, tl_l, tl2_l;
  reg  [3:0] pn_l;
  reg  [5:0] wb_l;          // CRC bits, w + 1
  always @(posedge clk) begin
    if (fb_go && !fb_busy) begin
      cnt <= {9'd0, fpush && !st_req}; pon_l <= lcfg[1]; ctx_l <= lcfg[5]; pn_l <= pres[7:4]; wb_l <= {1'b0, crcw[4:0]} + 6'd1; tl_l <= cfg[151]; tl2_l <= cfg[159];
    end else if (fpush) cnt <= cnt + 10'd1;
  end
  wire [9:0] pre_cnt = pon_l ? {6'd0, pn_l} + 10'd1 : 10'd0;
  wire [9:0] crc_cnt = ctx_l ? ({4'd0, wb_l} + 10'd7) >> 3 : 10'd0;
  wire [9:0] crc_sent = ({4'd0, wb_l} - {4'd0, cbits}) >> 3;
  reg        busy_q = 1'b0, clr_q = 1'b0;
  always @(posedge clk) begin busy_q <= rst_n && fst != 3'd0; clr_q <= clear || !rst_n; end
  always @(*) if (rst_n && !init) begin
    // invariants per phase (they make L1 inductive)
    if (fst != 3'd0) assert (pon_l == lcfg[1] && ctx_l == lcfg[5] && pn_l == pres[7:4] &&
                             wb_l == {1'b0, crcw[4:0]} + 6'd1);
    if (fst == 3'd1 || fst == 3'd2 || fst == 3'd3 || fst == 3'd5) assert (cbits == wb_l);
    if (fst == 3'd1) assert (pon_l && cnt == {6'd0, pn_l} - {6'd0, fpre} && fpre != 4'd0 && fpre <= pn_l);
    if (fst == 3'd2) assert (pon_l && cnt == {6'd0, pn_l});
    if (fst == 3'd3) assert (cnt == pre_cnt + {2'd0, fpos});
    if (fst == 3'd5) assert (cnt == pre_cnt);
    if (fst != 3'd0) assert (tl_l == cfg[151] && tl2_l == cfg[159]);
    if (fst == 3'd6) assert (tl_l && cnt == pre_cnt + (imm_l ? 10'd1 : {2'd0, len_l} + crc_cnt));   // tail still to push
    if (fst == 3'd7) assert (tl_l && tl2_l && cnt == pre_cnt + (imm_l ? 10'd1 : {2'd0, len_l} + crc_cnt) + 10'd1);   // TAIL2 still to push
    if (fst == 3'd4) assert (ctx_l && fleft == 8'd0 && !imm_l && cbits != 6'd0 && cbits <= wb_l &&
                             ((wb_l - cbits) & 6'd7) == 6'd0 && cnt == pre_cnt + {2'd0, len_l} + crc_sent);  // L2
    if (busy_q && fst == 3'd0 && !clr_q) assert (cnt == pre_cnt + (imm_l ? 10'd1 : {2'd0, len_l} + crc_cnt) + {9'd0, tl_l} + {9'd0, tl_l && tl2_l});    // L1
  end
  // L7: a frame keeps its settings
  reg  [159:0] cfg_q;
  reg          hold_q = 1'b0;
  always @(posedge clk) begin cfg_q <= cfg; hold_q <= rst_n && !clear && (fb_busy || (fb_go && lcfg[7])); end
  always @(*) if (rst_n && !init && hold_q && !clear) assert (cfg == cfg_q);                  // L7
  reg off_q = 1'b0;   // the last clock had lcfg = 0 and an idle feeder
  always @(posedge clk) off_q <= rst_n && lcfg == 8'd0 && fst == 3'd0;
  // L5, two cases by the fast start bit (TXBASE bit 7 as stored, cfg[31]; ADV is 1 here). The bit of
  // this clock is the one the RTL's f_e0 uses: a write of TXBASE takes effect at the edge, like lcfg,
  // so a bit written in the clock before counts as set here, as it does for the start.
  //   fast 0: the property as before, no push in the clock after an idle clock with lcfg 0;
  //   fast 1: a push in this clock is allowed when lcfg is no longer 0 (the start pushes in its own
  //   clock with the settings written since; 4b R-A).
  wire fast_s = cfg[31];
  always @(*) if (rst_n && !init && off_q && !fast_s) assert (fst == 3'd0 && !fpush);                     // L5 (fast 0)
  always @(*) if (rst_n && !init && off_q && fast_s) assert (fst == 3'd0 && (!fpush || lcfg != 8'd0));   // L5 (fast 1)
endmodule
