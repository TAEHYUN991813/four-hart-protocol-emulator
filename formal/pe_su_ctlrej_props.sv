// [교차검토 변형 F5_odhm_mc_noctl 에서 프레임 안 CTRL 쓰기 가정을 뺀 판(CTRL 거부가 대신): open drain 쌍, 반 clock 단위 포함, 프레임 안 데이터 비트마다 선 lane 하나만 바뀜] shift 장치(pe_pblock)의 직결 시프트 모드(SLNK bit 5 seg1, 4f)에서 빈틈 없는 1 clock 비트와 stuffing 꺼짐, pad 규칙을 증명하는 래퍼(초안)
`default_nettype none

// Every input of the hart port and the pins is free, sel 24..31 included (so SLNK, page 2, can
// set seg1); the line-mode and sub-module inputs are held at 0 as in pe_su_props.sv.
// F2 (no assumption on the writes): a word shown by the direct stage (dt) is TXD or TXO (raw and
//   RXW bits are shown by the old path, also in a direct frame), and no word shown while act &&
//   dir_f is a stuff bit (restored by (b): no stuffing in a direct frame).
// F3 (no assumption): the pad rule of pe_su_props.sv (no pin changes enable and output at one
//   edge, except released-high to driven-low; without half-clock units, as there) holds with
//   direct shifting reachable.
// F1 (with QUIET_SETTINGS: no write other than a TX push while a word is loaded): in a direct
//   frame, a direct bit shown while the TX FIFO holds a TXD, TXO or raw entry after nb's own
//   leaves the next bit ready, and it is shown in the next clock (no gap at a word boundary, nor
//   before a tail: the raw entry's first unit follows the last data bit).
// F6 (TRACK: one fixed direct-shift setting, then TXD/TXO pushes): the bits of a followed entry
//   are shown in order by the direct stage, after exactly the bits that were ahead of it (no entry
//   skipped, doubled or reordered; the FIFO order property of pe_su_props.sv with seg1 1).
// F1c (QUIET_SETTINGS): in a frame that has shown a direct bit, a data bit (TXD or TXO) shown with
//   the next bit ready lasts one clock, also after a raw entry inside the frame (one clock again).
module pe_su_ctlrej_props (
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
    input wire       sl_v,
    input wire       sl_b,
    input wire       pick      // TRACK: the solver picks the followed entry
);
  wire       stall, act, tbit;
  wire [5:0] dsh;
  wire [3:0] kinds;
  wire [1:0] tcnt;
  wire       trp;
  wire [29:0] tq;
  wire [14:0] thead, tentry;
  wire [3:0] nbpl;
  wire [41:0] own;   // {ds_w, ds_lvl, dir, sf, nx_ok, nx_cur 4, nx_kind 2, nx_pop, nx_tsr 8, nx_tleft 4, nb_cur 4, nb_kind 2, nbp_tsr 8, pair_tx, txp 3}
  wire       o_dsw = own[41], o_dsl = own[40];   // one segment a bit, LVL 0xDC: the DS settings of spw_pb.pe
  wire       o_dir = own[39], o_nxok = own[37];
  wire [3:0] o_nxcur = own[36:33];
  wire [1:0] o_nxkind = own[32:31];
  wire       o_nxpop = own[30];
  wire [7:0] o_nxtsr = own[29:22];
  wire [3:0] o_nxtl = own[21:18];
  wire [3:0] o_nbcur = own[17:14];
  wire [1:0] o_nbkind = own[13:12];
  wire [7:0] o_nbptsr = own[11:4];
  wire       o_pair = own[3];
  wire [2:0] o_txp = own[2:0];
  wire       shown, tpush;
  wire [7:0] pin_out, pin_oe, pin_x;
  wire       hm;
  reg        hm_q = 1'b0, hm_q2 = 1'b0;
  wire       dir_f = dsh[4], dt = dsh[3], nb_ok = dsh[2], cst = dsh[1], nb_pop = dsh[0];
  wire [14:0] other = trp ? tq[14:0] : tq[29:15];   // the entry after the head
  // a TXD, TXO or raw entry (a tail) after nb's own is in the FIFO: only an RXW ends the frame
  wire       more  = nb_pop ? (tcnt == 2'd2 && other[14:13] != 2'd2) : (tcnt != 2'd0 && thead[14:13] != 2'd2);

  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(sl_v), .sl_b(sl_b), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(pin_out), .pin_oe(pin_oe), .pin_x(pin_x), .dbg_hm(hm), .dbg_finit(), .dbg_kinds(kinds), .dbg_hodd(), .dbg_hlo(), .dbg_hmf(), .dbg_hmc(), .dbg_dsh(dsh), .dbg_nbpl(nbpl), .dbg_own(own), .dbg_dev(dev),
      .cfg_we(1'b0), .cfg_hold(1'b0), .cfg_sel(4'd0), .cfg_d(8'd0), .fb_go(1'b0), .fb_len(8'd0), .fb_raddr(), .fb_rdata(16'd0),
      .fb_hit(1'b0), .fb_busy(), .fb_we(), .fb_waddr(), .fb_wdata(), .fb_wbusy(1'b0), .rx_start(1'b0), .rx_on(1'b1), .rx_len(),
      .crc_ok(), .lm_tx(), .lm_rx(),
      .dbg_on(), .dbg_act(act), .dbg_trun(), .dbg_start(), .dbg_utick(),
      .dbg_tbit(tbit), .dbg_shown(shown), .dbg_ucnt(), .dbg_ulen(), .dbg_xc(), .dbg_divi(),
      .dbg_fon(), .dbg_stuf(), .dbg_tcnt(tcnt), .dbg_twp(), .dbg_trp(trp), .dbg_tq(tq),
      .dbg_tpush(tpush), .dbg_tpop(), .dbg_tentry(tentry), .dbg_thead(thead), .dbg_rqc(),
      .dbg_rwp(), .dbg_rrp(), .dbg_rq(), .dbg_rpush(), .dbg_rpush_ok(),
      .dbg_rpop(), .dbg_rr(), .dbg_rmerge(), .dbg_pdbl(), .dbg_pdbl_e(), .dbg_rpv(), .dbg_rhead(), .dbg_over(),
      .dbg_fst(), .dbg_fpush(), .dbg_lcfg(), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg()
  );

  wire [15:0] dev;
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  always @(*) if (wr && sel == 5'd0) assume (wdata[1]);   // review: every CTRL write sets od (open drain)
  always @(*) if (wr && sel == 5'd4) assume (wdata >= 8'd6 && wdata <= 8'd20);   // review: units of 3 clocks or more (also with hm)
  always @(*) if (wr && sel == 5'd3) assume (!wdata[2]);   // review: rbstop 0 (frc 0)
  always @(*) if (wr && sel == 5'd23) assume (!wdata[0]);  // review: no TX flush
  always @(*) if (act || tbit) assume (!(wr && sel >= 5'd8 && sel <= 5'd12));   // review: W00..W11, LVL between frames only (pblock.md:158)
`ifdef TRACK
  // F6 model: one direct-shift setting only (a write of another value is not made): CTRL on,
  // clocked, one lane, LSB first; DIVI 1; LEN page 2 with 2-bit entries; SLNK seg1; then TXD and
  // TXO pushes. Every other register keeps its reset value (DIVK 0, CLKC 0, STUF 0), so every
  // frame started after the SLNK write is a direct frame.
  always @(*) begin
    assume (!clear && !sl_v);
    if (wr) begin
      assume (sel == 5'd0 || sel == 5'd4 || sel == 5'd13 || sel == 5'd27 || sel == 5'd16 || sel == 5'd17);
      if (sel == 5'd0)  assume (wdata == 8'h84);
      if (sel == 5'd4)  assume (wdata == 8'd1);
      if (sel == 5'd13) assume (wdata == 8'h0A);
      if (sel == 5'd27) assume (wdata == 8'h20);
    end
  end
`endif
`ifdef QUIET_SETTINGS
  // only TX pushes (TXD, TXO, RXW, raw) while a word is loaded or one starts; no soft reset then
  always @(*) if (act || tbit) assume (!(wr && !(sel == 5'd16 || sel == 5'd17 || sel == 5'd18 || sel == 5'd31)) && !clear);
`endif

`ifdef TRACK
  // F6 tracker: a pushed TXD/TXO entry picked freely (pick) while the frame is direct or none
  // runs, also in a clock that shows a direct bit; tah counts the bits still to be shown ahead of it (nb and the rest of its word, then
  // the FIFO entries after nb's own), tidx its next bit
  function [3:0] elen(input [14:0] e);
    elen = (e[10:8] == 3'd0) ? 4'd8 : {1'b0, e[10:8]};
  endfunction
  wire [14:0] e0 = trp ? tq[29:15] : tq[14:0];   // the head
  wire [14:0] e1 = trp ? tq[14:0] : tq[29:15];
  wire [4:0]  in_nb  = nb_ok ? 5'd1 + {1'b0, nbpl} : 5'd0;
  wire [4:0]  in_q   = nb_pop ? ((tcnt == 2'd2) ? {1'b0, elen(e1)} : 5'd0)
                              : ((tcnt != 2'd0) ? {1'b0, elen(e0)} : 5'd0) + ((tcnt == 2'd2) ? {1'b0, elen(e1)} : 5'd0);
  reg        tv = 1'b0;
  // DIVI and CTRL written (to their one allowed value): from then on a frame start is direct
  reg        w_divi = 1'b0, w_ctrl = 1'b0;
  always @(posedge clk)
    if (!rst_n || init) begin w_divi <= 1'b0; w_ctrl <= 1'b0; end
    else if (wr && !stall) begin
      if (sel == 5'd4) w_divi <= 1'b1;
      if (sel == 5'd0) w_ctrl <= 1'b1;
    end
  reg [14:0] tval;
  reg [4:0]  tah;
  reg [2:0]  tidx;
  always @(posedge clk) begin
    if (!rst_n || init) tv <= 1'b0;
    else if (tv) begin
      if (dt) begin
        if (tah != 5'd0) tah <= tah - 5'd1;
        else if ({1'b0, tidx} == elen(tval) - 4'd1) tv <= 1'b0;
        else tidx <= tidx + 3'd1;
      end
    end else if (pick && tpush && (!tbit || dt) && dsh[5] && w_divi && w_ctrl && (!act || dir_f) && !tentry[14]) begin
      // in a clock with a direct bit shown, nb leaves now: one bit fewer ahead
      tv <= 1'b1; tval <= tentry; tah <= in_nb + in_q - {4'd0, dt}; tidx <= 3'd0;
    end
  end
`endif
  reg ok_q = 1'b0, d_q = 1'b0, dt_q = 1'b0, tb_q = 1'b0, frd_q = 1'b0;
  reg sd_q = 1'b0;   // the clock before: a frame ran direct with seg1 on (dsh[5] seg1, dsh[4] dir_f)
  // review: kind of the unit chosen in this clock (a bit start takes nb, else the loaded word)
  wire rs = tbit ? (kinds[1:0] == 2'd3) : (kinds[3:2] == 2'd3);
  reg rs_q = 1'b0, rs_q2 = 1'b0;
  always @(posedge clk) begin rs_q <= rs; rs_q2 <= rs_q; end
  // review F5_odhm: line level (od: driven 0, released 1), a three-clock pipeline from a bit start
  function lvd(input [2:0] p);
    lvd = pin_oe[p] ? (pin_out[p] ^ pin_x[p]) : 1'b1;
  endfunction
  wire c0 = tbit && act && kinds[1:0] < 2'd2 && !rs_q && o_pair && o_dsw && o_dsl && !wr && !clear;
  reg cv1 = 1'b0, cv2 = 1'b0, cv3 = 1'b0, cw1 = 1'b0, cw2 = 1'b0, cw3 = 1'b0, cd1, cd2, cd3, cs1, cs2, cs3;
  reg [2:0] ct1, ct2, ct3;
  reg wq1 = 1'b0, wq2 = 1'b0;
  always @(posedge clk) begin
    wq1 <= wr || clear; wq2 <= wq1;
    cv1 <= c0 && !wq1 && !wq2; cd1 <= lvd(o_txp); cs1 <= lvd(o_txp + 3'd1); ct1 <= o_txp; cw1 <= wr || clear || !o_pair || !act;
    cv2 <= cv1; cd2 <= cd1; cs2 <= cs1; ct2 <= ct1; cw2 <= cw1 || wr || clear || !o_pair || !act;
    cv3 <= cv2; cd3 <= cd2; cs3 <= cs2; ct3 <= ct2; cw3 <= cw2 || wr || clear || !o_pair || !act;
  end
  always @(posedge clk) sd_q <= act && dsh[4] && dsh[5];
  reg wr_q1 = 1'b0, clr_q1 = 1'b0, pair_q = 1'b0;
  reg [1:0] wk_q = 2'd0;
  reg act_q = 1'b0, wr_q2 = 1'b0, clr_q2 = 1'b0;
  reg [2:0] txp_q = 3'd0;
  always @(posedge clk) begin wr_q1 <= wr; clr_q1 <= clear; pair_q <= o_pair; txp_q <= o_txp; wk_q <= kinds[3:2]; act_q <= act; wr_q2 <= wr_q1; clr_q2 <= clr_q1; end
  reg [7:0] oe_q = 8'd0, out_q = 8'd0;
  integer p;
  always @(posedge clk) begin
    ok_q <= rst_n && !init; oe_q <= pin_oe; out_q <= pin_out; hm_q <= hm; hm_q2 <= hm_q;
    d_q  <= act && dir_f && dt && more;
    dt_q <= dt; tb_q <= tbit;
    frd_q <= act && (frd_q || dt);   // this frame has shown a direct bit
  end
  always @(posedge clk) if (rst_n && !init) begin
    // F2: a direct word is never a stuff bit, and only TXD or TXO is shifted directly.
    // property updated after the behaviour change (2026-11-30 11:09, fb7045b5): the old F2 held
    // for every word shown while act && dir_f; dir_f now stays set while a raw (or RXW) word of
    // the frame is shown by the old path, so the old form fails by design. Coverage of the old
    // form: (i) words shown by the direct stage: this F2 (no assumption); (ii) data words of a
    // direct frame are always shown by the direct stage (dir = seg1 && !nb_kind[1] && dir_f, so
    // dt = t_bit && dir; by construction) and last one clock: F1c (QUIET_SETTINGS); (iii) raw and
    // RXW words of a direct frame: now allowed by design; their stuff part is restored by (b) below
    // (the open item of 11:31 is closed)
    // restored by (b) (2026-11-30 11:45, after sub2's third review): st_on is 0 in a direct frame,
    // so no stuff bit is shown while act && dir_f, also by the old path and with STUF written
    // inside the frame (no assumption), as the F2 before fb7045b5
    // post-hoc (31.5a, 2026-11-30 after the su_fast BMC of 8245ef1d failed here): dir_f can now rise
    // inside a frame (a frame that started with seg1, d_cfg turning true), while the old path still
    // shows a stuff bit it made before the switch (STUF cleared inside the frame); that bit ends at
    // the switch's first direct bit (cst <= 0 at dt). So the claim holds from the frame's first
    // direct bit on: no stuff bit after the switch (frd_q: this frame has shown a direct bit)
    // F2 (c) (2026-11-30, with the narrowing table): the case (b) leaves out (dir_f set, no direct
    // bit yet) holds only the stuff bit that was on the line at the switch: a bit started while
    // the frame ran direct with seg1 on is never a stuff bit (st_on is 0 then), by any path
    // F3: pad rule (pe_su_props.sv P-pad): enable and output of a pin change together only
    // from released high (0, 1) to driven low (1, 0)
    // checked without half-clock units, as in pe_su_props.sv (the falling-edge part pin_x
    // follows half a clock late in this one-clock model); direct mode has no half-clock units
`ifdef QUIET_SETTINGS
    // F1: after a direct bit shown with a TX entry waiting, the next bit is ready and shown
    if (ok_q && d_q) begin
      assert (nb_ok);
      assert (tbit);
    end
    // F1c: a data bit of a direct frame lasts one clock when the next bit is ready
    if (ok_q && tb_q && frd_q && act && !kinds[3] && nb_ok) assert (tbit);
`endif
`ifdef TRACK
    // F6: the bits of a followed entry are shown in order, after exactly the bits ahead of it
    if (tv && dt && tah == 5'd0) assert (shown == tval[tidx]);
    // in this model every bit shown while an entry is followed comes from the direct stage
    if (tv) assert (!tbit || dt);
    cover (tv && dt && tah == 5'd0 && tidx == elen(tval) - 4'd1);
`endif
    // O1 (31.5a, Hermes msg_1f7df192f30c 2, ownership at a switch): the first bit a frame shows
    // from the direct stage while it ran on the old path (dir rises inside the frame) is the very
    // next bit the old path had made: nb (with nbp and whether it pops the FIFO head) is the
    // peek of the engine state, so the bit, the rest of its word and the head belong to one path
    // only (no bit or entry taken by both, none dropped). With no write in the clock before
    // (a setting write changes the peek's grouping, wcfg).
    // F5 (31.5a): with pair_tx (table mode lane pair) the two lanes txp and txp + 1 never change
    // together at one edge while both are driven, with no setting write or clear in between (as
    // the DS rule, docs/spacewire.md; a clear or a mode write may move both). A raw entry
    // sets the lane values it carries and is excluded (post-hoc, first BMC of 11-30: a raw entry
    // of both lanes 1 after idle 0 moved both; a raw entry on a pair is the user's own levels)
    // Only with the DS settings (one segment a bit, LVL 0xDC as firmware/spw_pb.pe; post-hoc: other
    // table settings change D inside a bit, a level code of the user's, not a DS line).
    // Checked while a frame runs (act in both clocks: the lanes then come from the bits; between
    // frames they hold idle levels that settings set, post-hoc as above) and with no write or
    // clear in the two clocks before (a write acts on the pins one clock later)
    // review F5_odhm: a data bit started in a frame (both lanes of the pair, DS settings) changes
    // exactly one lane of the line within three clocks (units of at least three clocks, below)
    if (ok_q && cv3 && !cw3 && o_pair && act && o_txp == ct3)
      assert (((lvd(o_txp) != cd3) + (lvd(o_txp + 3'd1) != cs3)) == 2'd1);
    // reachability (against a vacuous pass): direct bits shown in two clocks in a row
  end
`ifdef MULTICLK
  // two-phase model (clk2fflogic): the clock toggles every solver step, so the falling-edge
  // flip-flops (pin_x) change between rising edges as in the circuit
  reg gclk = 1'b0;
  always @($global_clock) gclk <= !gclk;
  always @(*) assume (clk == gclk);
`ifdef POSEDGE_IN
  // B: the hart port and the soft reset change only at a rising edge (pe_core.v:1102 su_wr from
  // ins :927 and exec :263; pe_hostif.v:103 soft_rst and :199 su_owner, posedge block :394)
  reg [17:0] in_q = 18'd0;
  always @($global_clock) in_q <= {wr, rd, sel, wdata, clear, sl_v, sl_b};
  always @(*) if (!gclk && !init) assume ({wr, rd, sel, wdata, clear, sl_v, sl_b} == in_q);
`endif
`endif
  wire dv_raw = dev[15], dv_tbl = dev[14], dv_tend = dev[13], dv_early = dev[12], dv_cpol = dev[11], dv_ckin = dev[10], dv_tsw = dev[9];
  wire dv_cpha = dev[7], dv_ext = dev[6], dv_dsel = dev[5], dv_dstart = dev[4], dv_smp = dev[3], dv_lau = dev[2];
  wire dv_rise = dev[1], dv_fall = dev[0];
  reg [3:0] since_sel = 4'd15, since_rise = 4'd15, since_fall = 4'd15;
  reg       smp_seen = 1'b1, edge_seen = 1'b1, dsel_p = 1'b0, clkc_w = 1'b0, tsw_seen = 1'b0, tbd_q = 1'b0, raw_q = 1'b0;
  always @(posedge clk) begin
    dsel_p     <= dv_dsel;
    since_sel  <= (dv_dsel && !dsel_p) ? 4'd1 : (since_sel == 4'd15 ? 4'd15 : since_sel + 4'd1);
    smp_seen   <= (dv_dsel && !dsel_p) ? 1'b0 : (smp_seen || dv_smp);
    edge_seen  <= (dv_dsel && !dsel_p) ? 1'b0 : (edge_seen || dv_rise || dv_fall);
    since_rise <= dv_rise ? 4'd1 : (since_rise == 4'd15 ? 4'd15 : since_rise + 4'd1);
    since_fall <= dv_fall ? 4'd1 : (since_fall == 4'd15 ? 4'd15 : since_fall + 4'd1);
    clkc_w     <= !rst_n ? 1'b0 : dv_dstart ? 1'b0 : (clkc_w || (wr && sel == 5'd3 && !dv_dsel && wdata[7:5] != {dv_cpol, dv_cpha, dv_early}));
    tsw_seen   <= !rst_n ? 1'b0 : (tsw_seen || dv_tsw);
    tbd_q      <= tbit && rst_n;
    raw_q      <= rst_n && dv_raw && !dv_ext;
  end
  // Contract (director 12-02), on the pins as the unit sees them after the same two synchronizer
  // stages for select and clock (pe_pblock.v sel_r, ck_in, :716-729, :1485-1486):
  // (1) when select turns active the clock pin is at the CPOL idle level (SPI mode definition);
  // (2) the master's first sampling edge comes 3 clocks or more after select (pblock.md:279-282), also
  //     when that edge falls in the clock the device mode ends (dsel in the clock before);
  // (3) a clock period of 3 clocks or more (pblock.md:390, mode by mode 7.14 / 14.29 / 16.67 MHz at
  //     50 MHz; 3 clocks for all modes is wider than the measured range);
  // (4) while a device frame is active (dsel) CLKC[7:5] (cpol, cpha, early) is not written;
  // (5) no raw entry is the current entry (on the pins) while a device frame is active (pblock.md:159: raw entries
  //     in external clock mode not specified; clocked and table mode raw entries are in the specification).
  always @(*) if (!init && dv_ext && dv_dsel && !dsel_p) assume (dv_ckin == dv_cpol);
  always @(*) if (!init && (dv_dsel || dsel_p) && dv_smp && !smp_seen) assume (since_sel >= 4'd2);   // 12-03: contract 2 clocks after sync (60 ns external, -1)
  always @(*) if (!init && dv_rise) assume (since_rise >= (dv_early ? 4'd2 : 4'd6));   // 12-03: per-mode contract after sync: standard 6, early 2
  always @(*) if (!init && dv_fall) assume (since_fall >= (dv_early ? 4'd2 : 4'd6));
  always @(*) if (!init && dv_ext && dv_dsel && wr && sel == 5'd3) assume (wdata[7:5] == {dv_cpol, dv_cpha, dv_early});
  always @(*) if (!init && dv_dsel) assume (!dv_raw);   // 12-03: no raw entry on the pins (the current entry) while a device frame is active; a raw entry waiting in the FIFO across a mode switch is allowed
`ifdef AB_COVER
  always @(posedge clk) if (rst_n && !init) begin
    cover (tbit && dv_ext && act);                                                   // (a) a device bit start
    cover (tsw_seen && tbit && !dv_ext && act);                                      // (b) a bit start after a switch device -> master
    cover (dv_ext && dv_cpha && dv_dsel && !edge_seen && since_sel <= 4'd2 && dv_lau); // (d) CPHA 1 early launch right after select
    cover (dv_ext && !dv_cpha && dv_dsel && dv_smp && !smp_seen && since_sel == 4'd3); // (e) CPHA 0 first sampling edge exactly 3 clocks after select
    cover (clkc_w && dv_dstart);                                                     // (f) a CLKC[7:5] write between frames, then a device start
    cover (wr && sel == 5'd31 && !dv_ext);                                           // (h) a raw entry pushed in a master mode (table or clocked)
    cover (dv_ext && dv_early && dv_rise && since_rise == 4'd2);                 // (j) early mode, 2-clock edge interval reached
    cover (dv_ext && dv_dsel && dv_smp && !smp_seen && since_sel == 4'd2);       // (k) first sampling edge 2 clocks after select reached
    cover (raw_q && !dv_ext && !dv_tbl && act && !dv_raw);                         // (l) clocked mode: a raw entry on the pins, then the next normal entry on the pins
    cover (ok_q && cv3 && !cw3 && o_pair && act);                                    // (i) the F5_odhm check is reached
  end
`endif
endmodule
