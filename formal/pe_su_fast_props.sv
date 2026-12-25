// shift 장치(pe_pblock)의 직결 시프트 모드(SLNK bit 5 seg1, 4f)에서 빈틈 없는 1 clock 비트와 stuffing 꺼짐, pad 규칙을 증명하는 래퍼(초안)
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
module pe_su_fast_props (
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

  wire [7:0] stuf_v;
  wire       sup;
  wire       late, on_v;
  wire [15:0] dev;   // {cur_raw, tbl, t_end, ...}
  // a STUF write taken by the hart port, and the state of its clock (for the covers of the taken
  // exceptions of the STUF refusal)
  reg        wst_q = 1'b0, sdf_q = 1'b0, sact_q = 1'b0;
  reg  [7:0] swd_q = 8'd0, sold_q = 8'd0;
  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(sl_v), .sl_b(sl_b), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata), .cfg_late(late),
      .rdata(), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(pin_out), .pin_oe(pin_oe), .pin_x(pin_x), .dbg_hm(hm), .dbg_finit(), .dbg_kinds(kinds), .dbg_hodd(), .dbg_hlo(), .dbg_hmf(), .dbg_hmc(), .dbg_dsh(dsh), .dbg_nbpl(nbpl), .dbg_own(own), .dbg_sup(sup), .dbg_dev(dev),
      .cfg_we(1'b0), .cfg_hold(1'b0), .cfg_sel(4'd0), .cfg_d(8'd0), .fb_go(1'b0), .fb_len(8'd0), .fb_raddr(), .fb_rdata(16'd0),
      .fb_hit(1'b0), .fb_busy(), .fb_we(), .fb_waddr(), .fb_wdata(), .fb_wbusy(1'b0), .rx_start(1'b0), .rx_on(1'b1), .rx_len(),
      .crc_ok(), .lm_tx(), .lm_rx(),
      .dbg_on(on_v), .dbg_act(act), .dbg_trun(), .dbg_start(), .dbg_utick(),
      .dbg_tbit(tbit), .dbg_shown(shown), .dbg_ucnt(), .dbg_ulen(), .dbg_xc(), .dbg_divi(),
      .dbg_fon(), .dbg_stuf(stuf_v), .dbg_tcnt(tcnt), .dbg_twp(), .dbg_trp(trp), .dbg_tq(tq),
      .dbg_tpush(tpush), .dbg_tpop(), .dbg_tentry(tentry), .dbg_thead(thead), .dbg_rqc(),
      .dbg_rwp(), .dbg_rrp(), .dbg_rq(), .dbg_rpush(), .dbg_rpush_ok(),
      .dbg_rpop(), .dbg_rr(), .dbg_rmerge(), .dbg_pdbl(), .dbg_pdbl_e(), .dbg_rpv(), .dbg_rhead(), .dbg_over(),
      .dbg_fst(), .dbg_fpush(), .dbg_lcfg(), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg()
  );

`ifdef SUP_CHECK
  // pst_f suppression (st_sup) not reached with every write free (bounded: BMC depth)
  always @(posedge clk) if (!init && rst_n) assert (!sup);
`endif
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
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
  always @(posedge clk) sd_q <= act && dsh[4] && dsh[5];
  reg wr_q1 = 1'b0, clr_q1 = 1'b0, pair_q = 1'b0, dsw_q = 1'b0;
  reg clr_q2 = 1'b0;
  reg [2:0] txp_q = 3'd0;
  always @(posedge clk) begin wr_q1 <= wr; clr_q1 <= clear; pair_q <= o_pair; txp_q <= o_txp; dsw_q <= o_dsw; clr_q2 <= clr_q1; end
  reg [7:0] oe_q = 8'd0, out_q = 8'd0;
  integer p;
  always @(posedge clk) begin
    ok_q <= rst_n && !init; oe_q <= pin_oe; out_q <= pin_out; hm_q <= hm; hm_q2 <= hm_q;
    d_q  <= act && dir_f && dt && more;
    dt_q <= dt; tb_q <= tbit;
    frd_q <= act && (frd_q || dt);   // this frame has shown a direct bit
  end
  always @(posedge clk) begin
    wst_q <= wr && !stall && sel == 5'd14; swd_q <= wdata; sdf_q <= dir_f; sact_q <= act; sold_q <= stuf_v;
  end
  // STUF refusal with pair_tx, from the rule (not from the RTL refusal wire): a STUF write inside a
  // direct frame (or at the first bit of one) with pair_tx on that makes transmit stuffing active
  // (stx 1, rule not off, n not 0) is not taken and sets cfg_late
  reg srj_q = 1'b0;
  always @(posedge clk)
    srj_q <= wr && !stall && sel == 5'd14 && on_v && ((act && !dev[13]) || tbit) && (act ? dir_f : o_dir) &&
             o_pair && wdata[7] && wdata[5:4] != 2'd3 && wdata[3:0] != 4'd0;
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
    if (ok_q && dt_q) assert (!kinds[3]);
    // restored by (b) (2026-11-30 11:45, after sub2's third review): st_on is 0 in a direct frame,
    // so no stuff bit is shown while act && dir_f, also by the old path and with STUF written
    // inside the frame (no assumption), as the F2 before fb7045b5
    // dir_f can rise inside a frame (a frame that started with seg1, d_cfg turning true), while the old path still
    // shows a stuff bit it made before the switch (STUF cleared inside the frame); that bit ends at
    // the switch's first direct bit (cst <= 0 at dt). So the claim holds from the frame's first
    // direct bit on: no stuff bit after the switch (frd_q: this frame has shown a direct bit)
    if (act && dir_f && frd_q) assert (!cst);
    // F2 (c): the case (b) leaves out (dir_f set, no direct
    // bit yet) holds only the stuff bit that was on the line at the switch: a bit started while
    // the frame ran direct with seg1 on is never a stuff bit (st_on is 0 then), by any path
    if (ok_q && tb_q && sd_q) assert (!cst);
    // reachability of the switch the F2 (b) exception is for: a direct bit shown in a frame that
    // ran on the old path (dir rises inside the frame; the first direct bit; bits before it are
    // kept by O1 below and test_su_fast_rate_*)
`ifndef QUIET_SETTINGS
`ifndef TRACK
    cover (ok_q && dt && act && !dir_f);   // needs a write inside the frame (free model only)
    cover (ok_q && dt && act && !dir_f && cst);   // the bit that ends at the switch is a stuff bit (free model only)
`endif
`endif
    // F3: pad rule (pe_su_props.sv P-pad): enable and output of a pin change together only
    // from released high (0, 1) to driven low (1, 0)
    // checked without half-clock units, as in pe_su_props.sv (the falling-edge part pin_x
    // follows half a clock late in this one-clock model); direct mode has no half-clock units
    if (ok_q && !hm && !hm_q && !hm_q2)
      for (p = 0; p < 8; p = p + 1)
        if (oe_q[p] != pin_oe[p] && out_q[p] != pin_out[p])
          assert (!oe_q[p] && (out_q[p] ^ pin_x[p]) && pin_oe[p] && !(pin_out[p] ^ pin_x[p]));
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
    // O1 (ownership at a switch): the first bit a frame shows
    // from the direct stage while it ran on the old path (dir rises inside the frame) is the very
    // next bit the old path had made: nb (with nbp and whether it pops the FIFO head) is the
    // peek of the engine state, so the bit, the rest of its word and the head belong to one path
    // only (no bit or entry taken by both, none dropped). With no write in the clock before
    // (a setting write changes the peek's grouping, wcfg).
    if (ok_q && !wr_q1 && !clr_q1 && tbit && o_dir && act && !dir_f && nb_ok)
      assert (o_nbcur == o_nxcur && o_nbkind == o_nxkind && nb_pop == o_nxpop &&
              o_nbptsr == o_nxtsr && nbpl == o_nxtl && o_nxok);
`ifndef QUIET_SETTINGS
`ifndef TRACK
    cover (ok_q && tbit && o_dir && act && !dir_f && nb_ok);   // needs a write inside the frame (free model only)
`endif
`endif
    // F5: with
    // pair_tx (table mode lane pair) and one segment a bit (W00 = W10 = 1, W01 = W11 = 0, in this
    // and the clock before; LVL free), the two lanes txp and txp + 1 never change together at one
    // edge while both are driven: also at the first bit after pair_tx is turned on (SLNK or a mode
    // write, inside or between frames), at a frame's first bit, between frames, after a raw entry
    // and with setting writes or data pushes in any clock. Left out: (i) an edge to a raw entry's
    // own lane values (kinds[3:2] == 3 after the edge: the user's line state, docs/pblock.md pair_tx);
    // (ii) a clear in the two clocks before (a soft reset of the unit, not a bit); (iii) half-clock
    // units (as F3) and a change of txp (the pair moves). No assumption on the writes: rbstop with
    // pair_tx is refused by the unit (proved from reset by run_formal_su_rbp.sh).
    if (ok_q && !clr_q1 && !clr_q2 && o_pair && pair_q && o_txp == txp_q && !hm && !hm_q &&
        kinds[3:2] != 2'd3 && o_dsw && dsw_q)
      if (oe_q[txp_q] && oe_q[txp_q + 3'd1] && pin_oe[o_txp] && pin_oe[o_txp + 3'd1])
        assert (!((out_q[txp_q] != pin_out[o_txp]) && (out_q[txp_q + 3'd1] != pin_out[o_txp + 3'd1])));
`ifndef QUIET_SETTINGS
`ifndef TRACK
    cover (ok_q && o_pair && !pair_q && o_dsw);   // pair_tx turned on with the one-segment table (free model only)
`endif
`endif
    // reachability (against a vacuous pass): direct bits shown in two clocks in a row
    cover (dt && d_q);
    if (ok_q && srj_q) assert (stuf_v == sold_q && late);
`ifndef QUIET_SETTINGS
`ifndef TRACK
    // the taken exceptions of the STUF refusal are reached: a write that turns transmit stuffing on
    // inside a direct frame, and STUF 0 inside a frame off the direct path
    cover (ok_q && wst_q && sact_q && sdf_q && swd_q[7] && swd_q != sold_q && stuf_v == swd_q);
    cover (ok_q && wst_q && sact_q && !sdf_q && swd_q == 8'd0 && sold_q != 8'd0 && stuf_v == 8'd0);
    cover (ok_q && srj_q);   // the refused write with pair_tx is reached (free model only)
`endif
`endif
  end
endmodule
