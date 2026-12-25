// shift 장치(pe_pblock)의 성질(reset 뒤와 꺼진 동안 핀 비구동, pad 규칙, FIFO 순서와 무손실, unit 길이, stuffing 뒤 연속 bit 상한)을 증명하는 래퍼
`default_nettype none

// Every input of pe_pblock is free (hart port, pins, clear, reset after the first clock), except
// the line-mode inputs (branch int9_line), held at 0 here: these properties are those of the
// shift unit with its line settings at reset.
// pick_t and pick_r choose, at any push, the one FIFO entry that is followed to its pop.
// With STUFF_PROPS the stuffing property is added under assumptions that keep the
// stuffing configuration fixed during a frame (BMC only).
// With HM_PROPS (run_formal_su_hm.sh, G4 follow-up 1) the hart may also set half-clock units
// (CLKC bit 1) and finit (sel 29, 30), so the one-segment bits of the USB setting are in
// scope; property 4 (whole-clock unit timer) is then checked only while hm is off.
module pe_su_props (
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
    input wire       pick_t,
    input wire       pick_r
);

  wire [7:0]  rdata, pin_out, pin_oe, pin_x;
  // the pin value: rising part ^ falling part (pin_x is 0 without half-clock units)
  wire [7:0]  pv = pin_out ^ pin_x;
  wire        hm_on;
  wire [11:0] finit;
  wire [3:0]  kinds;   // {wkind, nb_kind}
  wire        hodd, hlo, hmf, hmc;
  wire [5:0]  dsh;                  // 4f direct shift state: {seg1, dir_f, dt, nb_ok, cst, nb_pop}
  wire [8:0]  rbp;                  // 4f: {slnk[3:0], rbp_ctrl, rbp_slnk, rbp_clk, rbstop, pair_tx}
  wire        stall;
  wire        on, act, trun, start, utick, tbit, shown, fon, tpush, tpop, rpush, rpush_ok, rpop, over, xc;
  wire        rxn_pop;   // RXN (page 2 sel 29, 4a): the head entry leaves with all its words
  // start: pe_pblock's t_ini since ba4a7119 (the unit timer is loaded: a frame start, or a switch
  // to a master mode inside a loaded word), not only start_m
  wire [8:0]  ucnt, ulen;
  wire [7:0]  divi, stuf, rpv, rhead;
  // the RX FIFO depth of src/pe_pblock.v (`PE_SU_RXD, read before this file; two before B6)
  localparam RXD = `PE_SU_RXD, RXP = $clog2(RXD), RXC = $clog2(RXD + 1);
  wire [1:0]  tcnt;
  wire [RXC-1:0] rqc;
  wire        twp, trp;
  wire [RXP-1:0] rwp, rrp;
  wire [29:0] tq;
  wire [8*RXD-1:0] rq;
  wire [14:0] tentry, thead;

  pe_pblock dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .page_clr(1'b0), .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0), .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0), .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(), .sl_v(1'b0), .sl_b(1'b0), .wr(wr), .rd(rd), .sel(sel), .wdata(wdata),
      .rdata(rdata), .stall(stall), .pins_in(pins_in), .pins_pre(pins_pre), .pins_fin(pins_fin), .pin_out(pin_out), .pin_oe(pin_oe), .pin_x(pin_x), .dbg_hm(hm_on), .dbg_finit(finit), .dbg_kinds(kinds), .dbg_hodd(hodd), .dbg_hlo(hlo), .dbg_hmf(hmf), .dbg_hmc(hmc), .dbg_dsh(dsh), .dbg_rbp(rbp),
      .cfg_we(1'b0), .cfg_hold(1'b0), .cfg_sel(4'd0), .cfg_d(8'd0), .fb_go(1'b0), .fb_len(8'd0), .fb_raddr(), .fb_rdata(16'd0),
      .fb_hit(1'b0), .fb_busy(), .fb_we(), .fb_waddr(), .fb_wdata(), .fb_wbusy(1'b0), .rx_start(1'b0), .rx_on(1'b1), .rx_len(),
      .crc_ok(), .lm_tx(), .lm_rx(),
      .dbg_on(on), .dbg_act(act), .dbg_trun(trun), .dbg_start(start), .dbg_utick(utick),
      .dbg_tbit(tbit), .dbg_shown(shown), .dbg_ucnt(ucnt), .dbg_ulen(ulen), .dbg_xc(xc), .dbg_divi(divi),
      .dbg_fon(fon), .dbg_stuf(stuf), .dbg_tcnt(tcnt), .dbg_twp(twp), .dbg_trp(trp), .dbg_tq(tq),
      .dbg_tpush(tpush), .dbg_tpop(tpop), .dbg_tentry(tentry), .dbg_thead(thead), .dbg_rqc(rqc),
      .dbg_rwp(rwp), .dbg_rrp(rrp), .dbg_rq(rq), .dbg_rpush(rpush), .dbg_rpush_ok(rpush_ok),
      .dbg_rpop(rpop), .dbg_rr(rrs), .dbg_rmerge(rmerge), .dbg_pdbl(), .dbg_pdbl_e(), .dbg_rpv(rpv), .dbg_rhead(rhead), .dbg_over(over), .dbg_rxn_pop(rxn_pop),
      .dbg_fst(l_fst), .dbg_fpush(), .dbg_lcfg(l_cfg), .dbg_txbase(), .dbg_fpos(), .dbg_fleft(), .dbg_fpre(), .dbg_cbits(), .dbg_pres(), .dbg_crcw(), .dbg_cfg()
  );

  // line mode held off: its feeder and settings stay at reset (an invariant for the induction)
  wire [2:0] l_fst;
  wire [7:0] l_cfg;
  always @(*) if (rst_n) assert (l_fst == 3'd0 && l_cfg == 8'd0);

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  // the hart's line settings (sel 24..28) belong to line mode: formal/pe_su_line_props.sv
`ifdef HM_PROPS
  // finit (sel 29, 30) and half-clock units allowed; line settings (24..28) and raw (31) not
  always @(*) if (wr) assume (sel < 5'd24 || sel == 5'd29 || sel == 5'd30);
`else
  always @(*) if (wr) assume (sel < 5'd24);
  // half-clock units (CLK bit 1) stay off here: the pins are pin_out alone; finit (sel 29, 30)
  // stays 0 because no sel above 23 is written
  always @(*) if (wr && sel == 5'd3) assume (!wdata[1]);
  always @(*) if (rst_n) assert (pin_x == 8'd0 && !hm_on && !hmf && !hmc && finit == 12'd0);
`endif
  // SLNK (page 2 sel 27) is never written in either form, so seg1 (4f direct shift) stays 0:
  // stated so the k-induction does not start in a direct-shift state this harness cannot reach (4f, 11-30)
  always @(*) if (rst_n) assert (!dsh[5]);
  // for the same reason SLNK bits 3..0 (pair_rx, pair_tx, sym_rx, sym_tx) stay 0: the CTRL and CLKC
  // refusals that need SLNK pair_tx (rbp_*) then never act, so the CTRL shadow below holds
  always @(*) if (rst_n) assert (rbp[8:5] == 4'd0);
  // no raw entry (kind 3, pushed only at sel 31) anywhere: the word, the precomputed bit, the TX FIFO
  always @(*) if (rst_n) assert (kinds[3:2] != 2'd3 && kinds[1:0] != 2'd3 && tq[29:28] != 2'd3 && tq[14:13] != 2'd3);

  // The hart-side commands, rebuilt from the inputs (not from the unit's own decode).
  wire wr_ok  = wr && !stall;
  wire tflush_w = wr_ok && sel == 5'd23 && wdata[0];   // the TX flush acts one clock later
  wire rflush = wr_ok && sel == 5'd23 && wdata[1];
  wire fclr2  = wr_ok && sel == 5'd21 && wdata[2];

  // Shadow of CTRL: enabled = en and mode != 3, and not in a clear.
  reg [7:0] ctrl_s;
  reg       en_q1, en_q2, seen_en, rst_q, tflush;
  reg [7:0] oe_q, out_q;
  wire      en_s = ctrl_s[7] && ctrl_s[6:5] != 2'd3 && !clear;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ctrl_s <= 8'd0; en_q1 <= 1'b0; en_q2 <= 1'b0; seen_en <= 1'b0; rst_q <= 1'b0; tflush <= 1'b0;
      oe_q <= 8'd0; out_q <= 8'd0;
    end else begin
      if (clear) ctrl_s <= 8'd0;
      else if (wr_ok && sel == 5'd0) ctrl_s <= wdata;
      en_q1   <= en_s;
      en_q2   <= en_q1;
      seen_en <= seen_en | en_s;
      rst_q   <= 1'b1;
      tflush  <= tflush_w && !clear;
      oe_q    <= pin_oe;
      out_q   <= pin_out;
    end
  end

  // Followed TX entry: value, and how many entries are ahead of it.
  reg        tv;
  reg [14:0] tval;
  reg [1:0]  tah;
  wire       tslot = trp + tah[0];
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) tv <= 1'b0;
    else if (clear || tflush) tv <= 1'b0;
    else if (tv) begin
      if (tpop) begin
        if (tah == 2'd0) tv <= 1'b0;
        else tah <= tah - 2'd1;
      end
    end else if (tpush && pick_t) begin
      tv   <= 1'b1;
      tval <= tentry;
      tah  <= tcnt - {1'd0, tpop};
    end
  end

  // Followed RX word. With repeat compression (SMP bit 5) an entry holds 1 + its repeats words,
  // so the words ahead are counted, not the entries: rwords is the words in the FIFO, and a word
  // is followed from the clock it enters (a new entry, rpush_ok, or a repeat, rmerge).
  wire [4*RXD-1:0] rrs;
  wire        rmerge;
  wire [3:0]  rrh = rrs[4*rrp +: 4];
  reg        rv;
  reg [7:0]  rval;
  reg [8:0]  rah;
  // words in the FIFO, and the entry (fslot, k-th from the head, fin: k < rqc) that holds the
  // word rah places from the head; a free slot holds no repeats (asserted below)
  integer     k;
  reg  [8:0]  rwords, rcum;   // up to RXD x 16 words: 256 at RXD 16, so 9 bits
  reg  [RXP-1:0] fslot;
  reg         fin;
  always @(*) begin
    rwords = 9'd0; rcum = 9'd0; fslot = rrp; fin = 1'b0;
    for (k = 0; k < RXD; k = k + 1)
      if (k < rqc) begin
        if (!fin && rah < rcum + 9'd1 + rrs[4*((rrp + k) % RXD) +: 4]) begin
          fin = 1'b1; fslot = (rrp + k) % RXD;
        end
        rcum = rcum + 9'd1 + rrs[4*((rrp + k) % RXD) +: 4];
      end
    rwords = rcum;
  end
  wire [RXP:0] rdist = (rwp >= rrp) ? {1'b0, rwp} - {1'b0, rrp} : {1'b0, rwp} + RXD - {1'b0, rrp};
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) rv <= 1'b0;
    else if (clear || rflush) rv <= 1'b0;
    else if (rv) begin
      if (rpop) begin
        if (rah == 9'd0) rv <= 1'b0;
        else rah <= rah - 9'd1;
      end else if (rxn_pop) begin
        if (rah <= {5'd0, rrh}) rv <= 1'b0;
        else rah <= rah - {5'd0, rrh} - 9'd1;
      end
    end else if ((rpush_ok || rmerge) && pick_r) begin
      rv   <= 1'b1;
      rval <= rpv;
      rah  <= rwords - {8'd0, rpop} - (rxn_pop ? {5'd0, rrh} + 9'd1 : 9'd0);
    end
  end
  reg lost_word;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) lost_word <= 1'b0;
    else lost_word <= rpush && !rpush_ok && !rmerge && !clear && !rflush && !fclr2;

  // Unit timer: el = clocks of the current unit so far, nl = its loaded length.
  reg       pend;
  reg [8:0] el, nl;
  wire [8:0] n9 = {divi == 8'd0, divi};
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) pend <= 1'b0;
    else if (start || utick) begin
      pend <= 1'b1;
      el   <= 9'd1;
      nl   <= start ? n9 : ulen;
    end else if (trun) begin
      el <= el + 9'd1;
      if (st1) nl <= nl + {8'd0, xc};
    end else pend <= 1'b0;
  end
  // The first unit of a frame takes finit's carry (xc right after the start): N + 1 then.
  reg st1;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) st1 <= 1'b0;
    else st1 <= start;
  wire [8:0] nl_e = nl + {8'd0, st1 & xc};

  reg hm_q;   // hm in the clock before: the falling edge of that clock may still flip pin_x
  reg hm_q2;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin hm_q <= 1'b0; hm_q2 <= 1'b0; end
    else begin hm_q <= hm_on; hm_q2 <= hm_q; end
  integer p;
  always @(*) begin
    if (rst_n && !init) begin
      // 1. The unit is on exactly when CTRL, as the hart wrote it, says en and mode != 3
      //    (and no clear). Nothing is driven after reset until the unit is enabled, nor
      //    one clock after it is disabled (the output bit follows one clock later).
      assert (on == en_s);
      if (!seen_en) assert (pin_oe == 8'd0 && pv == 8'd0);
      if (!en_q1) assert (pin_oe == 8'd0);
      if (!en_q1 && !en_q2) assert (pv == 8'd0);

      // 2. Pad rule: no pin changes its enable and output bits at one edge, except
      //    (0, 1) -> (1, 0) (docs/dual_role.md, Pad timing). Checked at the rising edge, where
      //    only pin_out and pin_oe change: the pin level there is pin_out ^ pin_x with pin_x as
      //    the last falling edge left it (pin_x is 0 without half-clock units). This
      //    one-clock model updates the falling-edge pin_x half a clock late, so with
      //    half-clock units on (and two clocks after) the rule is proved in the two-edge model
      //    instead (run_formal_su_pins.sh, P8; 2026-11-25 a counterexample here was this
      //    model's artefact: a simulation sweep of the same CLKC write had no violation).
      if (rst_q && !hm_on && !hm_q && !hm_q2)
        for (p = 0; p < 8; p = p + 1)
          if (oe_q[p] != pin_oe[p] && out_q[p] != pin_out[p])
            assert (!oe_q[p] && (out_q[p] ^ pin_x[p]) && pin_oe[p] && !(pin_out[p] ^ pin_x[p]));

      // 3. FIFOs: counts in range, no pop from empty, no push into full, and the followed
      //    entry leaves with its value after exactly the entries that were ahead of it.
      assert (tcnt <= 2'd2 && rqc <= RXD && rwp < RXD && rrp < RXD);   // RXD (sixteen since B6b): two before B6, a post-hoc change with the depth
      assert ((twp ^ trp) == tcnt[0]);
      assert (rdist == ((rqc == RXD) ? 0 : rqc));
      if (tpop) assert (tcnt != 2'd0);
      if (tpush) assert (tcnt != 2'd2);
      if (rpop || rxn_pop) assert (rqc != 0);
      if (rpush_ok && !rpop && !rxn_pop) assert (rqc != RXD);
      if (rv && rxn_pop && rah <= {5'd0, rrh}) assert (rhead == rval);   // it leaves in an RXN
      if (tv && tpop && tah == 2'd0) assert (thead == tval);
      if (tv) assert (tah < tcnt && tq[15 * tslot +: 15] == tval);
      if (rv && rpop && rah == 9'd0) assert (rhead == rval);   // the followed word leaves with its value
      if (rv) assert (rah < rwords);
      assert (rwords <= RXD * 16);   // each entry holds 1 + up to 15 repeats: 256 at RXD 16, so rwords and rcum need 9 bits
      // where the followed word is: in the entry whose words cover place rah from the head
      // (two entries before B6: the head or the other)
      if (rv) assert (fin && rq[8 * fslot +: 8] == rval);
      // repeats: at most 15 per entry, only in entries that hold a word
      for (k = 0; k < RXD; k = k + 1)
        if (((k + RXD - rrp) % RXD) >= rqc) assert (rrs[4*k +: 4] == 4'd0);
      // A completed RX word is stored, or 'over' records that it was dropped.
      if (lost_word) assert (over);

      // 4. A unit lasts exactly the length loaded at its start, which is N or N + 1
      //    clocks (N without a fraction).
      if (!hm_on) begin
        if (pend && trun) assert (ucnt + el + {8'd0, xc} == nl_e + 9'd1);
        if (pend && utick) assert (el == nl_e);
        if (utick) assert (ulen == n9 || ulen == n9 + 9'd1);
        if (utick && !fon) assert (ulen == n9);
      end
    end
  end

`ifdef HM_UNIT
  // 4h. Half-clock units (docs/pblock.md, Half-clock units): while hm is on, consecutive unit
  //     boundaries are N + carry half clocks apart; N = DIVI (0 = 256, 1 = 2), the carry of
  //     unit u from the accumulator a_0 = finit, a_u = a_(u-1) + k (- M when >= M), on when
  //     0 < k < M. The settings are rebuilt here from the hart's writes, and written only
  //     between frames in this run (with CTRL); finit below M; no raw entry (sel 31 is not
  //     written). Spacing is checked between boundaries with the timer running in between.
  //     A boundary at a unit end (utick) is 2 half clocks after this clock's rising edge,
  //     or 3 when it falls on the falling edge after the next rising edge (hodd).
  reg [7:0] s_divi, s_divk, s_divm, s_divh, s_fl, s_fh;
  reg       s_hm;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin s_divi <= 0; s_divk <= 0; s_divm <= 0; s_divh <= 0; s_fl <= 0; s_fh <= 0; s_hm <= 0; end
    else if (clear) begin s_divi <= 0; s_divk <= 0; s_divm <= 0; s_divh <= 0; s_fl <= 0; s_fh <= 0; s_hm <= 0; end
    else if (wr && !stall)
      case (sel)
        5'd3:  s_hm   <= wdata[1];
        5'd4:  s_divi <= wdata;
        5'd5:  s_divk <= wdata;
        5'd6:  s_divm <= wdata;
        5'd7:  s_divh <= wdata;
        5'd29: s_fl   <= wdata;
        5'd30: s_fh   <= wdata;
        default: ;
      endcase
  wire [11:0] s_k = {s_divh[3:0], s_divk};
  wire [11:0] s_m = {s_divh[7:4], s_divm};
  wire [11:0] s_f = {s_fh[3:0], s_fl};
  wire        s_fon = (s_k != 12'd0) && (s_k < s_m);
  wire [9:0]  s_n = (s_divi == 8'd0) ? 10'd256 : (s_divi == 8'd1) ? 10'd2 : {2'd0, s_divi};
  always @(*) begin
    if (wr && (sel == 5'd0 || sel == 5'd3 || sel == 5'd4 || sel == 5'd5 || sel == 5'd6 ||
               sel == 5'd7 || sel == 5'd29 || sel == 5'd30)) assume (!act && !trun && !start);
    if (s_fon) assume (s_f < s_m);
    // (a device-to-master switch inside a word loads the timer too, t_ini in pe_pblock.v, so mode 2
    // is not excluded here; before that fix it gave a counterexample, plan 22.1)
  end
  reg [12:0] hc;          // half clocks since reset (rising edge of this clock)
  reg [12:0] lb;          // the last boundary seen in this frame
  reg        have_b;
  reg [11:0] acc;         // accumulator after the units started so far
  reg [9:0]  exp_len;     // length of the unit that started at lb
  wire [12:0] bt = hc + (hodd ? 13'd3 : 13'd2);
  wire [12:0] a_add = {1'b0, acc} + {1'b0, s_k};
  wire        a_c = s_fon && (a_add >= {1'b0, s_m});
  wire [11:0] a_nx = a_c ? a_add[11:0] - s_m : a_add[11:0];
  wire [12:0] f_add = {1'b0, s_f} + {1'b0, s_k};
  wire        f_c1 = s_fon && (f_add >= {1'b0, s_m});
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin hc <= 0; have_b <= 0; end
    else begin
      hc <= hc + 13'd2;
      if (start) begin
        have_b <= 1'b0;
        acc <= s_fon ? (f_c1 ? f_add[11:0] - s_m : f_add[11:0]) : 12'd0;   // after unit 1
      end else if (utick && hm_on) begin
        have_b  <= 1'b1;
        lb      <= bt;
        exp_len <= s_n + {9'd0, a_c};
        acc     <= s_fon ? a_nx : 12'd0;
      end
      if (!trun) have_b <= 1'b0;   // a paused timer (no master clocking) restarts the check
    end
  always @(*)
    if (rst_n && !init && hm_on && s_hm && utick && have_b && !start)
      assert (bt - lb == {3'd0, exp_len});
`endif

`ifdef STUFF_PROPS
  // 5. Stuffing: with 'n equal bits' (rule 0) no run of n + 1 equal bits is shown, with
  //    'n ones' (rule 1) no run of n + 1 ones; master modes, one lane, driven words, and
  //    STUF written only between frames.
  always @(*) begin
    if (wr && sel == 5'd14) assume (!act && !trun);
    if (wr && sel == 5'd0) assume (wdata[4:3] == 2'd0 && wdata[6:5] != 2'd2);
    if (wr) assume (sel != 5'd18);
  end
  reg [4:0] grun, gones;
  reg       glast;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      grun <= 5'd0; gones <= 5'd0; glast <= 1'b0;
    end else if (tbit) begin
      grun  <= (act && shown == glast) ? grun + 5'd1 : 5'd1;
      gones <= shown ? ((act ? gones : 5'd0) + 5'd1) : 5'd0;
      glast <= shown;
    end
  end
  wire st_eq   = stuf[7] && stuf[5:4] == 2'd0 && stuf[3:0] >= 4'd2;
  wire st_ones = stuf[7] && stuf[5:4] == 2'd1 && stuf[3:0] >= 4'd2;
  always @(*) begin
    if (rst_n && !init && act) begin
      if (st_eq) assert (grun <= {1'b0, stuf[3:0]});
      if (st_ones) assert (gones <= {1'b0, stuf[3:0]});
    end
  end
`endif

endmodule
