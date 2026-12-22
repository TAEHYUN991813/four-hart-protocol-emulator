// 면적 실험 E3(E2s 위에 구분자 탐색, 끝 조건, 고정 선로 상태, 주기 펄스와 쉼 간격):  E1 에 반 clock 출력, tap 주소, 양쪽 edge 표본과 수신 clock recovery 를 더한 판(PE_SU_ABSORB_PLAN 4 절, 시험용 아님)
`default_nettype none

// Shift unit (SU). One per core, used by the hart that the host names as its owner
// (docs/pblock.md). It is not a protocol block: the firmware decides the protocol at tick
// resolution and hands the SU words plus a description of how a bit looks on the pins;
// the SU then moves the bits at clock resolution.
//
// Hart side: one register port. wr writes register sel, rd reads it; both are already
// qualified by the owner hart's execute slot. An access that cannot complete now (a push
// into a full TX FIFO, a pop from an empty RX FIFO, a SYNC read while work is left) raises
// stall and has no effect: the core repeats it in the next tick (blocking form) or sets
// Z=1 (.nb form), like txb/rxb.
//
// TX FIFO entries carry their own {kind, lanes, length}, taken from CTRL/LEN at the push:
//   kind 0 (TXD): drive the bits and receive the samples (full duplex),
//   kind 1 (TXO): drive the bits, do not receive (half-duplex command, address),
//   kind 2 (RXW): release the data lanes and receive wdata + 1 words (read bursts).
// so a lane change or a turnaround lands exactly between two words, even in device mode.
//
// Bit timing (master modes): a unit is DIVI + k/M clocks (k/M from a Bresenham
// accumulator: every unit is DIVI or DIVI + 1 clocks, exactly k carries in M units).
// A bit has two segments. Clocked mode: one unit each, the data lanes change at the start
// of segment 0, the clock pin (CPOL/CPHA) moves between them. Table mode: segment s of a
// bit b lasts W[b][s] units and sets the line by the code LVL[b][s] (0 low, 1 high,
// 2 toggle, 3 keep), which covers WS2812, DShot, 1-Wire slots, Manchester, BMC and NRZI.
// Samples are taken SMP units after the start of segment 1; each sample carries the tags
// of the bit it belongs to (receive or not, lane count, recessive bit sent), so a strobe
// delayed past the bit for round-trip compensation still lands in the right word.
//
// External mode (device role): the clock pin is an input; its sample edge shifts the RX
// lanes in, its launch edge shows the next bit (or the sample edge with EARLY). An
// optional select pin (active low) frames transfers: deselected, the lanes are released
// and the bit counters restart at the next select.
//
// Bit stuffing (one lane): after N equal bits insert the complement (CAN), or after N ones
// a zero (USB, HDLC), or after N zeros a one. RX destuffing with the same rule drops the
// stuff bits and flags a wrong one; RX can also undo NRZI. Read-back compares a sent
// recessive bit with the line at the strobe (arbitration) and can force the output
// recessive after a loss.
//
// Pins: pin_out and pin_oe are flip-flops and follow the rule of the core's pad registers
// (docs/dual_role.md, Pad timing): no pin changes its output and its enable bit at the same
// edge where the state in between would be low.
module pe_su_e3 (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       clear,      // soft reset: every register to its reset value
    // Hart side
    input  wire       wr,
    input  wire       rd,
    input  wire [4:0] sel,
    input  wire [7:0] wdata,
    output reg  [7:0] rdata,
    output wire       stall,
    // Pin side
    input  wire [7:0] pins_in,    // after the two flip-flop synchronizer
    input  wire [7:0] pins_pre,   // the same pins after the first synchronizer flip-flop
    output reg  [7:0] pin_out,
    output reg  [7:0] pin_oe,
    // E1: host preset port (16 setting bytes), frame buffer read and write, frame start
    input  wire       cfg_we,
    input  wire [4:0] cfg_sel,
    input  wire [7:0] cfg_d,
    input  wire       fb_go,
    input  wire [7:0] fb_len,
    output reg  [5:0] fb_raddr,
    input  wire [15:0] fb_rdata,
    output reg        fb_we,
    output reg  [5:0] fb_waddr,
    output reg  [15:0] fb_wdata,
    input  wire       fb_wbusy,
    input  wire       rx_end,
    output reg  [10:0] rx_len,
    output wire       crc_ok,
    input  wire [1:0] pins_neg,   // two pins after a falling-edge synchronizer
    output wire [1:0] pin_x,      // falling-edge part of lanes txp, txp+1 (pin = out ^ x)
    output reg  [3:0] tap_addr,
    output reg        own,
    output reg        done,
    output reg  [1:0] pp_out,
    output reg        pp_act
`ifdef FORMAL
    // Observation ports for formal/pe_su_props.sv only (not present in synthesis).
    , output wire        dbg_on,
    output wire          dbg_act,
    output wire          dbg_trun,
    output wire          dbg_start,
    output wire          dbg_utick,
    output wire          dbg_tbit,
    output wire          dbg_shown,
    output wire [8:0]    dbg_ucnt,
    output wire [8:0]    dbg_ulen,
    output wire          dbg_xc,
    output wire [7:0]    dbg_divi,
    output wire          dbg_fon,
    output wire [7:0]    dbg_stuf,
    output wire [1:0]    dbg_tcnt,
    output wire          dbg_twp,
    output wire          dbg_trp,
    output wire [29:0]   dbg_tq,
    output wire          dbg_tpush,
    output wire          dbg_tpop,
    output wire [14:0]   dbg_tentry,
    output wire [14:0]   dbg_thead,
    output wire [1:0]    dbg_rqc,
    output wire          dbg_rwp,
    output wire          dbg_rrp,
    output wire [15:0]   dbg_rq,
    output wire          dbg_rpush,
    output wire          dbg_rpush_ok,
    output wire          dbg_rpop,
    output wire [7:0]    dbg_rpv,
    output wire [7:0]    dbg_rhead,
    output wire          dbg_over
`endif
);

  // ------------------------------------------------------------------ register map
  localparam R_CTRL = 5'd0,  R_PINS = 5'd1,  R_PIN2 = 5'd2,  R_CLK  = 5'd3,
             R_DIVI = 5'd4,  R_DIVK = 5'd5,  R_DIVM = 5'd6,  R_DIVH = 5'd7,
             R_W00  = 5'd8,  R_W01  = 5'd9,  R_W10  = 5'd10, R_W11  = 5'd11,
             R_LVL  = 5'd12, R_LEN  = 5'd13, R_STUF = 5'd14, R_SMP  = 5'd15,
             R_TXD  = 5'd16, R_TXO  = 5'd17, R_RXW  = 5'd18, R_RXD  = 5'd19,
             R_STAT = 5'd20, R_FLAG = 5'd21, R_SYNC = 5'd22, R_CMD  = 5'd23;
  localparam M_EXT = 2'd2, M_OFF = 2'd3, M_TBL = 2'd1;
  localparam K_TXO = 2'd1, K_RXO = 2'd2;
  localparam S_EQ = 2'd0, S_ONES = 2'd1, S_ZEROS = 2'd2, S_OFF = 2'd3;

  reg [7:0] ctrl, pins, pin2, clkc, divi, divk_l, divm_l, divh;
  reg [7:0] w00, w01, w10, w11, lvl, len, stuf, smpr;

  wire        en     = ctrl[7];
  wire [1:0]  mode   = ctrl[6:5];   // 0 clocked, 1 table, 2 external clock, 3 off
  wire [1:0]  lanes  = ctrl[4:3];   // 1, 2, 4 lanes for the next pushes; table: 1 = differential
  wire        lsb    = ctrl[2];
  wire        od     = ctrl[1];     // data lanes open drain
  wire        frame  = ctrl[0];     // running out of words is an underrun
  wire [2:0]  txp    = pins[6:4];   // first data lane out
  wire [2:0]  rxp    = pins[2:0];   // first data lane in
  wire        sel_en = pin2[7];
  wire [2:0]  selp   = pin2[6:4];   // select pin, active low (external mode)
  wire        ckoe   = pin2[3];     // drive the clock pin (master modes)
  wire [2:0]  ckp    = pin2[2:0];
  wire        cpol   = clkc[7];
  wire        cpha   = clkc[6];
  wire        early  = clkc[5];     // external mode: launch at the sample edge
  wire        didle  = clkc[4];     // data idle level
  wire        rb_en  = clkc[3];     // read-back compare
  wire        rbstop = clkc[2];     // after a loss the lane 0 output stays recessive
  wire [11:0] divk   = {divh[3:0], divk_l};
  wire [11:0] divm   = {divh[7:4], divm_l};
  wire [2:0]  rxlen  = len[6:4];    // bits per RX word, 0 = 8
  wire [2:0]  wlen   = len[2:0];    // bits per TX entry and per receive-only word, 0 = 8
  wire        stx    = stuf[7];
  wire        srx    = stuf[6];
  wire [1:0]  rule   = stuf[5:4];
  wire [3:0]  stn    = stuf[3:0];
  wire        rnrzi  = smpr[7];     // RX: no transition = 1
  wire [1:0]  smp    = smpr[1:0];   // sample delay in units after the start of segment 1

  wire on  = en && (mode != M_OFF) && !clear;
  wire mst = on && (mode != M_EXT);
  wire ext = on && (mode == M_EXT);
  wire tbl = (mode == M_TBL);
  wire diff = (lanes != 2'd0);

  function [2:0] lcount(input [1:0] l);
    lcount = (l == 2'd0) ? 3'd1 : (l == 2'd1) ? 3'd2 : 3'd4;
  endfunction
  function [3:0] lmask(input [1:0] l);
    lmask = (l == 2'd0) ? 4'b0001 : (l == 2'd1) ? 4'b0011 : 4'b1111;
  endfunction
  // TX entries are stored in send order: lane j of group g is bit g * L + j. The engine
  // takes the next group from the bottom and shifts right.
  function [3:0] take(input [7:0] v, input [1:0] l);
    take = (l == 2'd0) ? {3'd0, v[0]} : (l == 2'd1) ? {2'd0, v[1:0]} : v[3:0];
  endfunction
  function [7:0] shf(input [7:0] v, input [1:0] l);
    shf = (l == 2'd0) ? {1'b0, v[7:1]} : (l == 2'd1) ? {2'b0, v[7:2]} : {4'b0, v[7:4]};
  endfunction
  // MSB first into send order: reverse the L-bit groups of the byte, then drop the 8 - n
  // unused low positions, so the group holding bit n-1 (lane L-1 = the higher bit) is
  // sent first.
  function [7:0] msb_order(input [7:0] v, input [1:0] l, input [3:0] n);
    reg [7:0] r;
    begin
      r = (l == 2'd0) ? {v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7]} :
          (l == 2'd1) ? {v[1:0], v[3:2], v[5:4], v[7:6]} : {v[3:0], v[7:4]};
      msb_order = r >> (4'd8 - n);
    end
  endfunction
  function [7:0] rotl(input [7:0] v, input [2:0] s);
    rotl = (v << s) | (v >> (4'd8 - {1'b0, s}));
  endfunction
  function [7:0] rotr(input [7:0] v, input [2:0] s);
    rotr = (v >> s) | (v << (4'd8 - {1'b0, s}));
  endfunction
  function lv_apply(input [1:0] c, input l);
    lv_apply = (c == 2'd0) ? 1'b0 : (c == 2'd1) ? 1'b1 : (c == 2'd2) ? !l : l;
  endfunction


  // ================================================================== E1 additions
  // settings: 0 fbcfg {fb_tx, fb_rx, crc_tx, crc_rx, init1, xout1, -, -}, 1 crc width-1,
  // 2..5 poly, 6..9 residue, 10 tx base word
  reg [7:0] fbcfg, crcw, txbase, hcfg, rph0, rstep, rwin, riv, hlen, ecfg, equi, fixs, pcfg, gap;
  reg [11:0] hpat;
  reg [19:0] pper;
  reg [31:0] cpoly, cres;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin fbcfg <= 8'd0; crcw <= 8'd0; hlen <= 8'd0; ecfg <= 8'd0; equi <= 8'd0; fixs <= 8'd0; pcfg <= 8'd0; gap <= 8'd0; hpat <= 12'd0; pper <= 20'd0; hcfg <= 8'd0; rph0 <= 8'd0; rstep <= 8'd0; rwin <= 8'd0; riv <= 8'd0; cpoly <= 32'd0; cres <= 32'd0; txbase <= 8'd0; end
    else if (cfg_we)
      case (cfg_sel)
        5'd0: fbcfg <= cfg_d;   5'd1: crcw <= cfg_d;
        5'd2: cpoly[7:0] <= cfg_d;  5'd3: cpoly[15:8] <= cfg_d;
        5'd4: cpoly[23:16] <= cfg_d; 5'd5: cpoly[31:24] <= cfg_d;
        5'd6: cres[7:0] <= cfg_d;   5'd7: cres[15:8] <= cfg_d;
        5'd8: cres[23:16] <= cfg_d; 5'd9: cres[31:24] <= cfg_d;
        5'd10: txbase <= cfg_d;
        5'd11: hcfg <= cfg_d;  5'd12: rph0 <= cfg_d; 5'd13: rstep <= cfg_d;
        5'd14: rwin <= cfg_d;  5'd15: riv <= cfg_d;
        5'd16: hpat[7:0] <= cfg_d; 5'd17: hpat[11:8] <= cfg_d[3:0]; 5'd18: hlen <= cfg_d;
        5'd19: ecfg <= cfg_d; 5'd20: equi <= cfg_d; 5'd21: fixs <= cfg_d;
        5'd22: pper[7:0] <= cfg_d; 5'd23: pper[15:8] <= cfg_d; 5'd24: pper[19:16] <= cfg_d[3:0];
        5'd25: pcfg <= cfg_d; 5'd26: gap[7:0] <= cfg_d;
        default: ;
      endcase
  wire fb_tx = fbcfg[7], fb_rx = fbcfg[6], crc_tx = fbcfg[5], crc_rx = fbcfg[4];
  // ------------------------------------------------------------------ FIFOs
  reg  [14:0] tq0, tq1;   // {kind[1:0], lanes[1:0], len[2:0], data[7:0]}
  reg         twp, trp;
  reg  [1:0]  tcnt;
  wire        tempty = (tcnt == 2'd0);
  wire        tfull  = tcnt[1];
  wire [14:0] thead  = trp ? tq1 : tq0;

  reg  [7:0]  rq0, rq1;
  reg         rwp, rrp;
  reg  [1:0]  rqc;
  wire        rempty = (rqc == 2'd0);
  wire        rfull  = rqc[1];
  wire [7:0]  rhead  = rrp ? rq1 : rq0;

  wire        tx_wsel = (sel == R_TXD) || (sel == R_TXO) || (sel == R_RXW);
  wire        idle;
  assign stall = (wr && tx_wsel && (tfull || fpush)) || (rd && (sel == R_RXD) && rempty) ||
                 (rd && (sel == R_SYNC) && !idle);
  wire        wr_ok = wr && !stall;
  wire        rd_ok = rd && !stall;
  wire        fpush;
  wire [14:0] fentry;
  wire        tpush_h = wr_ok && tx_wsel && !fpush;
  wire        tpush = tpush_h || fpush;
  wire [1:0]  tkind = (sel == R_TXD) ? 2'd0 : (sel == R_TXO) ? K_TXO : K_RXO;
  // Table mode shifts one bit per table bit, whatever CTRL.lanes says (that is the
  // differential flag there).
  wire [1:0]  tlanes = tbl ? 2'd0 : lanes;
  wire [3:0]  tn8    = (wlen == 3'd0) ? 4'd8 : {1'b0, wlen};
  // Bit order is fixed at the push (like the lanes and the length); a receive-only entry
  // keeps its word count as it is.
  wire [7:0]  tdata  = (lsb || tkind == K_RXO) ? wdata : msb_order(wdata, tlanes, tn8);
  wire [14:0] tentry = {tkind, tlanes, wlen, tdata};
  wire        tflush_w = wr_ok && (sel == R_CMD) && wdata[0];
  reg         tflush;         // the TX flush acts one clock after the CMD write
  wire        rflush = wr_ok && (sel == R_CMD) && wdata[1];
  wire        rpop   = rd_ok && (sel == R_RXD);
  wire        tpop;
  wire        rpush;          // RX stage 2: a word is complete (or a partial one flushed)
  wire [7:0]  rpv;
  reg         rp_v;           // RX stage 3: that word, one clock later, into the FIFO
  reg  [7:0]  rp_d;
  wire        rspace = !rfull || rpop;

  // ------------------------------------------------------------------ engine state
  reg        act;        // a word is loaded: master running, or device with a word
  reg        ph;         // segment 0 or 1 of the bit
  reg        cst;        // the bit shown is a stuff bit
  reg        wdrv;       // the word drives the data lanes (kept after the word: idle direction)
  reg  [1:0] wkind, wl;
  reg  [3:0] wn;         // bits per word of the loaded entry
  reg  [3:0] cur;        // lane values of the bit shown (lane 0 = cur[0])
  reg        dlevel;     // table mode: line level of lane 0
  reg  [7:0] tsr;        // bits of the word after cur
  reg  [3:0] tleft;      // how many
  reg  [7:0] rrep;       // further words of a receive-only entry
  reg  [3:0] run;        // TX stuffing: length of the run up to the previous bit
  reg        rlast;
  reg  [8:0] ucnt;       // clocks left in the unit, 1 = last
  reg        ulast;      // ucnt == 1, kept as a flip-flop (no compare on the pin path)
  reg        xc;         // the unit takes one more clock at ucnt == 1 (the fraction's carry)
  reg  [11:0] facc;
  reg  [12:0] mk;        // M - k
  reg        fon;        // fraction on: 0 < k < M
  reg  [7:0] scnt;       // units left in the segment, 1 = last
  reg        slast;      // scnt == 1
  reg        dsel_q, dfirst, ck_q, wr_q;
  // next bit, precomputed one clock ahead (the transition edge only selects it)
  reg        nb_ok, nb_drv;
  reg  [3:0] nb_cur;
  reg  [1:0] nb_wl;
  // sample strobe line: stage j fires after j + 1 more units; tags rx, rec, lanes
  reg  [2:0] dlv, dlr, dlc;
  reg  [5:0] dll;
  reg        stb, stb_r, stb_c;
  reg  [1:0] stb_l;
  // RX stage 1 (captured sample) and assembly
  reg        sv, s_r, s_c;
  reg  [1:0] s_l;
  reg  [3:0] s_v;
  reg  [7:0] rsr;
  reg  [3:0] rcnt;
  reg  [3:0] rrun;
  reg        rlb, rprev;
  // sticky flags
  reg        under, over, lost, serr;

  wire dl_any  = |dlv;
  wire rx_idle = !dl_any && !stb && !sv && (rcnt == 4'd0) && !rp_v;
  assign idle  = tempty && !act && rx_idle;

  // ------------------------------------------------------------------ unit timer
  wire        trun   = mst && (act || dl_any);
  // E2 G4: with hcfg[7] the unit counts half clocks: hcnt holds half clocks to the boundary
  reg  [9:0]  hcnt;
  wire        h_on   = hcfg[7];
  wire        h_end  = hcnt <= 10'd2;
  wire        h_fall = hcnt == 10'd2;
  wire        utick  = trun && (h_on ? h_end : (ulast && !xc));
  wire [12:0] f_add  = {1'b0, facc} + {1'b0, divk};
  wire [12:0] f_sub  = {1'b0, facc} - mk;              // facc + k - M
  wire        f_c    = fon && !f_sub[12];
  wire [8:0]  ulen   = {divi == 8'd0, divi} + {8'd0, f_c};
  wire        seg_end = utick && slast;

  // ------------------------------------------------------------------ next bit
  wire [2:0] cL     = lcount(wl);
  wire       st_on  = stx && (rule != S_OFF) && (stn != 4'd0) && act && wdrv && (wl == 2'd0);
  wire       b0     = cur[0];
  wire [3:0] run_i  = (run == 4'd15) ? 4'd15 : run + 4'd1;
  wire [3:0] run_a  = (rule == S_EQ)   ? ((run != 4'd0 && b0 == rlast) ? run_i : 4'd1) :
                      (rule == S_ONES) ? (b0 ? run_i : 4'd0) : (!b0 ? run_i : 4'd0);
  wire       need_st = st_on && (run_a == stn);
  wire       st_v   = (rule == S_EQ) ? !b0 : (rule == S_ZEROS);

  wire [1:0] hk  = thead[14:13];
  wire [1:0] hl  = thead[12:11];
  wire [3:0] hn  = (thead[10:8] == 3'd0) ? 4'd8 : {1'b0, thead[10:8]};
  wire [7:0] hd  = thead[7:0];
  wire [2:0] hL  = lcount(hl);

  reg        nx_ok, nx_st, nx_pop, nx_drv;
  reg  [3:0] nx_cur, nx_tleft, nx_wn;
  reg  [7:0] nx_tsr, nx_rrep;
  reg  [1:0] nx_kind, nx_wl;
  always @* begin
    nx_ok    = 1'b1;
    nx_st    = 1'b0;
    nx_pop   = 1'b0;
    nx_drv   = wdrv;
    nx_cur   = cur;
    nx_tsr   = tsr;
    nx_tleft = tleft;
    nx_rrep  = rrep;
    nx_kind  = wkind;
    nx_wl    = wl;
    nx_wn    = wn;
    if (act && need_st) begin
      // The stuff bit goes before the rest of the word (or the next word, or the end).
      nx_cur = {3'd0, st_v};
      nx_st  = 1'b1;
    end else if (act && tleft != 4'd0) begin
      nx_cur   = take(tsr, wl);
      nx_tsr   = shf(tsr, wl);
      nx_tleft = (tleft > {1'b0, cL}) ? tleft - {1'b0, cL} : 4'd0;
    end else if (act && wkind == K_RXO && rrep != 8'd0) begin
      nx_cur   = 4'hF;
      nx_tleft = (wn > {1'b0, cL}) ? wn - {1'b0, cL} : 4'd0;
      nx_rrep  = rrep - 8'd1;
    end else if (!tempty) begin
      nx_pop   = 1'b1;
      nx_kind  = hk;
      nx_wl    = hl;
      nx_wn    = hn;
      nx_drv   = (hk != K_RXO);
      nx_cur   = (hk == K_RXO) ? 4'hF : take(hd, hl);
      nx_tsr   = shf(hd, hl);
      nx_tleft = (hn > {1'b0, hL}) ? hn - {1'b0, hL} : 4'd0;
      nx_rrep  = (hk == K_RXO) ? hd : 8'd0;
    end else begin
      nx_ok = 1'b0;
    end
  end

  // ------------------------------------------------------------------ transitions
  // The decision comes from the precomputed register only, so the stuffing compare and the
  // FIFO head stay off the path into the pin flip-flops. It cannot be stale: between the
  // precompute and the transition only a push (nb_ok was 0: the frame ends, the next one
  // starts) or a TX flush (which blocks the transition) can change the FIFO.
  wire go       = nb_ok;
  // rx_idle_q: the RX pipeline was empty one clock ago. While the master engine is
  // stopped nothing new enters it, so this is the same as rx_idle, from a flip-flop.
  reg  rx_idle_q;
  wire start_m  = mst && !act && go && rx_idle_q && !wr_q;
  wire m_seg1   = mst && act && seg_end && !ph;
  wire m_bit    = mst && act && seg_end && ph && go;
  wire m_stop   = mst && act && seg_end && ph && !go;

  // The clock pin's second synchronizer stage is here, after the pin mux: ck_in has the
  // timing of pins_in[ckp], but the 8-way mux is in front of a flip-flop.
  reg  ck_in;
  wire rise     = ck_in && !ck_q;
  wire fall     = !ck_in && ck_q;
  wire lead     = cpol ? fall : rise;
  wire trail    = cpol ? rise : fall;
  wire e_smp    = cpha ? trail : lead;
  wire e_lau    = early ? e_smp : (cpha ? lead : trail);
  // The select pin, like the clock pin, takes its second synchronizer stage here, after
  // the pin mux: the timing of pins_in[selp] with the mux in front of a flip-flop.
  reg  sel_r;
  wire sel_act  = !sel_en || sel_r;
  wire dsel     = ext && sel_act;
  wire d_start  = dsel && !dsel_q && !wr_q;            // select: show the first bit
  wire d_on     = dsel && dsel_q;
  wire d_off    = dsel_q && !dsel;
  wire d_lau    = d_on && e_lau && !dfirst;
  wire d_bit    = (d_lau && go) || (d_start && go);
  wire d_stop   = d_lau && !go;
  wire d_smp    = d_on && e_smp;

  wire t_bit    = (start_m || m_bit || d_bit) && !tflush;   // cur takes the precomputed bit
  wire t_end    = m_stop || d_stop || d_off || tflush || !on;
  assign tpop   = t_bit && nx_pop;

  // ------------------------------------------------------------------ output pins
  wire [1:0] c_lvl0 = lvl[1:0], c_lvl1 = lvl[3:2], c_lvl2 = lvl[5:4], c_lvl3 = lvl[7:6];
  wire [1:0] code_s0n = nb_cur[0] ? c_lvl2 : c_lvl0;   // segment 0 of the next bit
  wire [1:0] code_s1  = cur[0] ? c_lvl3 : c_lvl1;      // segment 1 of this bit
  wire       o_lev = t_bit  ? lv_apply(code_s0n, act ? dlevel : didle) :
                     t_end  ? didle :
                     m_seg1 ? lv_apply(code_s1, dlevel) : (act ? dlevel : didle);
  wire       o_sel = d_start || (dsel_q && dsel);
  wire       frc   = lost && rbstop && mst;
  // What the pins should show for one state of the engine: a = a word is loaded, c = its
  // lane values, dr = it drives the lanes, l = its lane count, p = segment, lv = table
  // level. The four candidates (new bit, end, segment 1, hold) come from flip-flops only;
  // the transition signals (late) only pick one of them in front of the pad staging.
  reg [15:0] pv_bit, pv_end, pv_seg1, pv_hold, pv_k;
  reg        ca, cdr, cp, clv_in, crel, cclv;
  reg [3:0]  cc, cv;
  reg [1:0]  cl, cln;
  reg [7:0]  cm, cd, cck;
  integer    k;
  always @* begin
    pv_bit = 16'd0; pv_end = 16'd0; pv_seg1 = 16'd0; pv_hold = 16'd0;
    for (k = 0; k < 4; k = k + 1) begin
      case (k)
        0: begin ca = 1'b1; cc = nb_cur; cdr = nb_drv; cl = nb_wl; cp = 1'b0;
                 clv_in = lv_apply(code_s0n, act ? dlevel : didle); end
        1: begin ca = 1'b0; cc = cur; cdr = wdrv; cl = wl; cp = 1'b0; clv_in = didle; end
        2: begin ca = act; cc = cur; cdr = wdrv; cl = wl; cp = 1'b1; clv_in = lv_apply(code_s1, dlevel); end
        default: begin ca = act; cc = cur; cdr = wdrv; cl = wl; cp = ph; clv_in = act ? dlevel : didle; end
      endcase
      cln  = tbl ? {1'b0, diff} : (ca ? cl : lanes);
      cv   = tbl ? {2'b00, !(clv_in | frc), clv_in | frc} : (ca ? {cc[3:1], cc[0] | frc} : {4{didle}});
      crel = (ext && !o_sel) || !cdr;
      cm   = on ? rotl({4'd0, lmask(cln)}, txp) : 8'd0;
      cd   = rotl({4'd0, cv}, txp);
      cclv = cpol ^ (ca && (cp ^ cpha));
      cck  = (mst && ckoe) ? (8'd1 << ckp) & ~cm : 8'd0;
      pv_k = {(crel ? 8'd0 : (od ? cm & ~cd : cm)) | cck,
              ((crel || od) ? 8'd0 : cm & cd) | (cclv ? cck : 8'd0)};
      case (k)
        0: pv_bit = pv_k;
        1: pv_end = pv_k;
        2: pv_seg1 = pv_k;
        default: pv_hold = pv_k;
      endcase
    end
  end
  wire [15:0] pv_sel  = t_bit ? pv_bit : t_end ? pv_end : m_seg1 ? pv_seg1 : pv_hold;
  wire [7:0] want_oe  = pv_sel[15:8];
  wire [7:0] want_out = pv_sel[7:0];
  // Pad rule, as in pe_core: release -> high moves the output first, high -> release the
  // enable first; the state in between is released with the output bit at 1.
  wire [7:0] up_first   = ~pin_oe & ~pin_out & want_oe & want_out;
  wire [7:0] down_first =  pin_oe &  pin_out & ~want_oe;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pin_out <= 8'd0;
      pin_oe  <= 8'd0;
    end else begin
      pin_out <= want_out | down_first;
      pin_oe  <= want_oe & ~up_first;
    end
  end

  // ------------------------------------------------------------------ RX path
  wire [7:0] rin   = rotr(pins_in, rxp);
  wire       smp_e = stb || d_smp;
  // RX stage 2: NRZI, destuffing, assembly
  wire [2:0] sL     = lcount(s_l);
  wire       sbit   = rec_v ? rec_b : s_v[0];
  wire       nrz    = rnrzi ? (sbit == rprev) : sbit;
  wire       ds_on  = srx && (rule != S_OFF) && (stn != 4'd0) && (s_l == 2'd0);
  wire       is_st  = ds_on && (rrun == stn);
  wire [3:0] rrun_i = (rrun == 4'd15) ? 4'd15 : rrun + 4'd1;
  wire [3:0] rrun_a = (rule == S_EQ)   ? ((rrun != 4'd0 && nrz == rlb) ? rrun_i : 4'd1) :
                      (rule == S_ONES) ? (nrz ? rrun_i : 4'd0) : (!nrz ? rrun_i : 4'd0);
  wire       st_bad = is_st && ((rule == S_EQ) ? (nrz == rlb) : (rule == S_ONES) ? nrz : !nrz);
  wire [3:0] rdv    = ((s_l == 2'd0) ? {3'd0, nrz} : s_v) & lmask(s_l);
  wire       rec_v, rec_b;
  wire       take_b = ((sv && s_r) || rec_v) && !is_st;
  // Words are built right aligned: MSB first shifts left, LSB first puts the lanes at
  // their final position rcnt, so a finished word needs no alignment.
  wire [7:0] rsr_n  = lsb ? (rsr | ({4'd0, rdv} << rcnt[2:0]))
                          : ((rsr << sL) | {4'd0, rdv});
  wire [3:0] rcnt_n = rcnt + {1'b0, sL};
  wire [3:0] rxl8   = (rxlen == 3'd0) ? 4'd8 : {1'b0, rxlen};
  wire       r_done = take_b && (rcnt_n >= rxl8);
  // A partial word is pushed when the stream ends (master idle, device deselected).
  wire       r_fl   = !sv && !smp_e && (rcnt != 4'd0) && !act && !dl_any && !stb && !dsel_q;
  assign rpv   = r_done ? rsr_n : rsr;
  assign rpush = r_done || r_fl;

  // ------------------------------------------------------------------ registers
  integer j;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ctrl <= 8'd0; pins <= 8'd0; pin2 <= 8'd0; clkc <= 8'd0; divi <= 8'd0; divk_l <= 8'd0;
      divm_l <= 8'd0; divh <= 8'd0; w00 <= 8'd0; w01 <= 8'd0; w10 <= 8'd0; w11 <= 8'd0;
      lvl <= 8'd0; len <= 8'd0; stuf <= 8'd0; smpr <= 8'd0;
    end else if (clear) begin
      ctrl <= 8'd0; pins <= 8'd0; pin2 <= 8'd0; clkc <= 8'd0; divi <= 8'd0; divk_l <= 8'd0;
      divm_l <= 8'd0; divh <= 8'd0; w00 <= 8'd0; w01 <= 8'd0; w10 <= 8'd0; w11 <= 8'd0;
      lvl <= 8'd0; len <= 8'd0; stuf <= 8'd0; smpr <= 8'd0;
    end else if (wr_ok) begin
      case (sel)
        R_CTRL: ctrl   <= wdata;
        R_PINS: pins   <= wdata;
        R_PIN2: pin2   <= wdata;
        R_CLK:  clkc   <= wdata;
        R_DIVI: divi   <= wdata;
        R_DIVK: divk_l <= wdata;
        R_DIVM: divm_l <= wdata;
        R_DIVH: divh   <= wdata;
        R_W00:  w00    <= wdata;
        R_W01:  w01    <= wdata;
        R_W10:  w10    <= wdata;
        R_W11:  w11    <= wdata;
        R_LVL:  lvl    <= wdata;
        R_LEN:  len    <= wdata;
        R_STUF: stuf   <= wdata;
        R_SMP:  smpr   <= wdata;
        default: ;
      endcase
    end
  end

  // TX FIFO
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      tq0 <= 15'd0; tq1 <= 15'd0;
      twp <= 1'b0; trp <= 1'b0; tcnt <= 2'd0;
    end else if (clear || tflush) begin
      twp <= 1'b0; trp <= 1'b0; tcnt <= 2'd0;
    end else begin
      if (tpush) begin
        if (twp) tq1 <= fpush ? fentry : tentry;
        else tq0 <= fpush ? fentry : tentry;
        twp <= twp + 1'b1;
      end
      if (tpop) trp <= trp + 1'b1;
      if (tpush && !tpop) tcnt <= tcnt + 2'd1;
      if (tpop && !tpush) tcnt <= tcnt - 2'd1;
    end
  end

  // RX FIFO
  wire rpush_ok = rp_v && rspace && !fb_rx;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      rq0 <= 8'd0; rq1 <= 8'd0;
      rwp <= 1'b0; rrp <= 1'b0; rqc <= 2'd0;
    end else if (clear || rflush) begin
      rwp <= 1'b0; rrp <= 1'b0; rqc <= 2'd0;
    end else begin
      if (rpush_ok) begin
        if (rwp) rq1 <= rp_d;
        else rq0 <= rp_d;
        rwp <= rwp + 1'b1;
      end
      if (rpop) rrp <= rrp + 1'b1;
      if (rpush_ok && !rpop) rqc <= rqc + 2'd1;
      if (rpop && !rpush_ok) rqc <= rqc - 2'd1;
    end
  end

  // Engine, unit timer, strobes, RX, flags
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      act <= 1'b0; ph <= 1'b0; cst <= 1'b0; wdrv <= 1'b1; wkind <= 2'd0; wl <= 2'd0; wn <= 4'd0;
      cur <= 4'd0; dlevel <= 1'b0; tsr <= 8'd0; tleft <= 4'd0; rrep <= 8'd0; run <= 4'd0;
      rlast <= 1'b0; ucnt <= 9'd0; facc <= 12'd0; mk <= 13'd0; fon <= 1'b0; scnt <= 8'd0;
      ulast <= 1'b0; slast <= 1'b0; tflush <= 1'b0; rx_idle_q <= 1'b0; xc <= 1'b0;
      dsel_q <= 1'b0; dfirst <= 1'b0; ck_q <= 1'b0; wr_q <= 1'b0; sel_r <= 1'b0; ck_in <= 1'b0;
      nb_ok <= 1'b0; nb_drv <= 1'b0; nb_cur <= 4'd0; nb_wl <= 2'd0;
      dlv <= 3'd0; dlr <= 3'd0; dlc <= 3'd0; dll <= 6'd0;
      stb <= 1'b0; stb_r <= 1'b0; stb_c <= 1'b0; stb_l <= 2'd0;
      sv <= 1'b0; s_r <= 1'b0; s_c <= 1'b0; s_l <= 2'd0; s_v <= 4'd0;
      rsr <= 8'd0; rcnt <= 4'd0; rrun <= 4'd0; rlb <= 1'b0; rprev <= 1'b0;
      rp_v <= 1'b0; rp_d <= 8'd0;
      under <= 1'b0; over <= 1'b0; lost <= 1'b0; serr <= 1'b0;
    end else if (clear) begin
      act <= 1'b0; ph <= 1'b0; cst <= 1'b0; wdrv <= 1'b1; tleft <= 4'd0; rrep <= 8'd0;
      run <= 4'd0; dlevel <= 1'b0; ucnt <= 9'd0; facc <= 12'd0; scnt <= 8'd0;
      ulast <= 1'b0; slast <= 1'b0; tflush <= 1'b0; rx_idle_q <= 1'b0; xc <= 1'b0;
      dsel_q <= 1'b0; dfirst <= 1'b0; wr_q <= 1'b0; nb_ok <= 1'b0;
      dlv <= 3'd0; stb <= 1'b0; sv <= 1'b0; rsr <= 8'd0; rcnt <= 4'd0; rrun <= 4'd0;
      rp_v <= 1'b0;
      under <= 1'b0; over <= 1'b0; lost <= 1'b0; serr <= 1'b0;
    end else begin
      wr_q   <= wr_ok;
      tflush <= tflush_w;
      rx_idle_q <= rx_idle && !act;
      ck_q  <= ck_in;
      ck_in <= pins_pre[ckp];
      sel_r <= !pins_pre[selp];
      mk   <= {1'b0, divm} - {1'b0, divk};
      fon  <= (divk != 12'd0) && (divk < divm);
      nb_ok  <= nx_ok;
      nb_cur <= nx_cur;
      nb_drv <= nx_drv;
      nb_wl  <= nx_wl;

      // bits: load, segment 1, end
      if (t_bit) begin
        act    <= 1'b1;
        ph     <= 1'b0;
        cur    <= nb_cur;
        wdrv   <= nb_drv;
        wl     <= nb_wl;
        cst    <= nx_st;
        wkind  <= nx_kind;
        wn     <= nx_wn;
        tsr    <= nx_tsr;
        tleft  <= nx_tleft;
        rrep   <= nx_rrep;
        run    <= (act && st_on) ? run_a : 4'd0;
        rlast  <= b0;
        scnt   <= tbl ? (nb_cur[0] ? w10 : w00) : 8'd1;
        slast  <= tbl ? ((nb_cur[0] ? w10 : w00) == 8'd1) : 1'b1;
        dlevel <= o_lev;
      end else if (t_end) begin
        // also wins over a segment change in the same clock (a TX flush)
        act    <= 1'b0;
        ph     <= 1'b0;
        dlevel <= didle;
      end else if (m_seg1) begin
        ph     <= 1'b1;
        scnt   <= tbl ? (cur[0] ? w11 : w01) : 8'd1;
        slast  <= tbl ? ((cur[0] ? w11 : w01) == 8'd1) : 1'b1;
        dlevel <= o_lev;
      end else if (utick) begin
        scnt  <= scnt - 8'd1;
        slast <= (scnt == 8'd2);
      end
      if (m_stop && frame) under <= 1'b1;
      if (d_stop && frame) under <= 1'b1;

      // unit timer: starts with the frame, runs while a word or a strobe is pending
      if (start_m) begin
        // Unit u lasts N + floor(u k / M) - floor((u - 1) k / M) clocks, from u = 1: the
        // first unit has no carry (k < M) and the accumulator already holds 1 k.
        ucnt  <= {divi == 8'd0, divi};
        ulast <= (divi == 8'd1);
        xc    <= 1'b0;
        facc  <= fon ? divk : 12'd0;
      end else if (utick) begin
        // the next unit is N clocks, plus one at its end when the fraction carries
        ucnt  <= {divi == 8'd0, divi};
        ulast <= (divi == 8'd1);
        xc    <= f_c;
        if (fon) facc <= f_c ? f_sub[11:0] : f_add[11:0];
      end else if (trun) begin
        if (ulast && xc) begin
          xc    <= 1'b0;
        end else begin
          ucnt  <= ucnt - 9'd1;
          ulast <= (ucnt == 9'd2);
        end
      end

      // device select and first launch
      if (d_start) begin
        dsel_q <= 1'b1;
        dfirst <= cpha && !early;
      end else if (!dsel) begin
        dsel_q <= 1'b0;
        dfirst <= 1'b0;
      end else if (d_on && e_lau) begin
        dfirst <= 1'b0;
      end

      // sample strobes (master): one per bit at the start of segment 1, SMP units later
      if (!mst) begin
        dlv <= 3'd0;
        stb <= 1'b0;
      end else begin
        stb <= 1'b0;
        if (utick) begin
          for (j = 0; j < 3; j = j + 1) begin
            if (m_seg1 && smp != 2'd0 && j == smp - 2'd1) begin
              dlv[j]       <= 1'b1;
              dlr[j]       <= (wkind != K_TXO);
              dlc[j]       <= wdrv && cur[0];
              dll[2*j +: 2] <= tbl ? 2'd0 : wl;
            end else if (j < 2) begin
              dlv[j]       <= dlv[j+1];
              dlr[j]       <= dlr[j+1];
              dlc[j]       <= dlc[j+1];
              dll[2*j +: 2] <= dll[2*j+2 +: 2];
            end else begin
              dlv[j] <= 1'b0;
            end
          end
          if (m_seg1 && smp == 2'd0) begin
            stb   <= 1'b1;
            stb_r <= (wkind != K_TXO);
            stb_c <= wdrv && cur[0];
            stb_l <= tbl ? 2'd0 : wl;
          end else if (dlv[0]) begin
            stb   <= 1'b1;
            stb_r <= dlr[0];
            stb_c <= dlc[0];
            stb_l <= dll[1:0];
          end
        end
      end

      // RX stage 1: capture the lanes with the tags of the bit they belong to
      sv <= smp_e;
      if (smp_e) begin
        s_v <= rin[3:0];
        if (stb) begin
          s_r <= stb_r;
          s_c <= stb_c && rb_en;
          s_l <= stb_l;
        end else begin
          s_r <= !(act && wkind == K_TXO);
          s_c <= 1'b0;
          s_l <= act ? wl : lanes;
        end
      end

      // RX stage 2
      if (start_m || d_start) begin
        rsr <= 8'd0; rcnt <= 4'd0; rrun <= 4'd0; rlb <= 1'b0; rprev <= didle;
      end else begin
        if (sv && s_r) begin
          rprev <= s_v[0];
          if (ds_on) begin
            rrun <= rrun_a;
            rlb  <= nrz;
          end
          if (st_bad) serr <= 1'b1;
        end
        if (r_done || r_fl) begin
          rsr  <= 8'd0;
          rcnt <= 4'd0;
        end else if (take_b) begin
          rsr  <= rsr_n;
          rcnt <= rcnt_n;
        end
      end
      if (sv && s_c && !s_v[0]) lost <= 1'b1;
      // RX stage 3: the word goes into the FIFO, or is dropped and recorded
      rp_v <= rpush && !rflush;
      rp_d <= rpv;
      if (rp_v && !rspace) over <= 1'b1;
      if (rflush) begin
        rsr <= 8'd0; rcnt <= 4'd0;
      end

      // flags: write 1 to clear
      if (wr_ok && sel == R_FLAG) begin
        if (wdata[3]) under <= 1'b0;
        if (wdata[2]) over  <= 1'b0;
        if (wdata[1]) lost  <= 1'b0;
        if (wdata[0]) serr  <= 1'b0;
      end
    end
  end

  // ------------------------------------------------------------------ read port
  wire [7:0] stat = {act, idle, tfull, tempty, rfull, rempty, dsel_q, 1'b0};
  always @* begin
    case (sel)
      R_CTRL: rdata = ctrl;
      R_PINS: rdata = pins;
      R_PIN2: rdata = pin2;
      R_CLK:  rdata = clkc;
      R_DIVI: rdata = divi;
      R_DIVK: rdata = divk_l;
      R_DIVM: rdata = divm_l;
      R_DIVH: rdata = divh;
      R_W00:  rdata = w00;
      R_W01:  rdata = w01;
      R_W10:  rdata = w10;
      R_W11:  rdata = w11;
      R_LVL:  rdata = lvl;
      R_LEN:  rdata = len;
      R_STUF: rdata = stuf;
      R_SMP:  rdata = smpr;
      R_RXD:  rdata = rhead;
      R_STAT, R_SYNC: rdata = stat;
      R_FLAG: rdata = {4'd0, under, over, lost, serr};
      default: rdata = {2'b0, tcnt, 2'b0, rqc};
    endcase
  end

`ifdef FORMAL
  assign dbg_on       = on;
  assign dbg_act      = act;
  assign dbg_trun     = trun;
  assign dbg_start    = start_m;
  assign dbg_utick    = utick;
  assign dbg_tbit     = t_bit;
  assign dbg_shown    = nb_cur[0];
  assign dbg_ucnt     = ucnt;
  assign dbg_ulen     = ulen;
  assign dbg_xc       = xc;
  assign dbg_divi     = divi;
  assign dbg_fon      = fon;
  assign dbg_stuf     = stuf;
  assign dbg_tcnt     = tcnt;
  assign dbg_twp      = twp;
  assign dbg_trp      = trp;
  assign dbg_tq       = {tq1, tq0};
  assign dbg_tpush    = tpush;
  assign dbg_tpop     = tpop;
  assign dbg_tentry   = tentry;
  assign dbg_thead    = thead;
  assign dbg_rqc      = rqc;
  assign dbg_rwp      = rwp;
  assign dbg_rrp      = rrp;
  assign dbg_rq       = {rq1, rq0};
  assign dbg_rpush    = rp_v;
  assign dbg_rpush_ok = rpush_ok;
  assign dbg_rpop     = rpop;
  assign dbg_rpv      = rp_d;
  assign dbg_rhead    = rhead;
  assign dbg_over     = over;
`endif


  // ================================================================== E1: TX buffer feeder
  // Bytes of the frame (fb_len from fb_go) go into the TX FIFO as TXD entries of 8 bits,
  // then (crc_tx) the CRC state, w + 1 bits, as entries of up to 8 bits.
  reg  [7:0] fleft;
  reg  [7:0] fpos;
  reg        fvalid;       // fb_rdata holds the word of fpos
  reg  [2:0] cleft;        // CRC entries left
  reg  [5:0] cbits;        // CRC bits left
  reg  [31:0] crc;
  wire [7:0] fbyte = fpos[0] ? fb_rdata[7:0] : fb_rdata[15:8];
  wire       f_byte = fb_tx && fleft != 8'd0 && fvalid && !tfull;
  wire       f_crc  = fb_tx && fleft == 8'd0 && cleft != 3'd0 && !tfull && !act_crc_hold;
  wire       act_crc_hold = 1'b0;
  wire [3:0] cn = cbits > 6'd8 ? 4'd8 : cbits[3:0];
  wire [7:0] cbyte = crc[7:0] ^ {8{fbcfg[2]}};
  assign fpush  = f_byte || f_crc;
  assign fentry = f_byte ? {2'd0, 2'd0, 3'd0, lsb ? fbyte : msb_order(fbyte, 2'd0, 4'd8)}
                         : {2'd0, 2'd0, cn[2:0], cbyte};
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin fleft <= 8'd0; fpos <= 8'd0; fvalid <= 1'b0; cleft <= 3'd0; cbits <= 6'd0; fb_raddr <= 6'd0; end
    else if (clear) begin fleft <= 8'd0; fvalid <= 1'b0; cleft <= 3'd0; end
    else if (fb_go) begin
      fleft <= fb_len; fpos <= 8'd0; fvalid <= 1'b0; fb_raddr <= txbase[5:0];
      cbits <= {1'b0, crcw[4:0]} + 6'd1; cleft <= crc_tx ? (crcw[4:3] + 3'd1) : 3'd0;
    end else begin
      fvalid <= 1'b1;
      if (f_byte) begin
        fleft <= fleft - 8'd1; fpos <= fpos + 8'd1;
        if (fpos[0]) begin fb_raddr <= fb_raddr + 6'd1; fvalid <= 1'b0; end
      end
      if (f_crc) begin cleft <= cleft - 3'd1; cbits <= cbits - {2'd0, cn}; end
    end
  end

  // ================================================================== E1: CRC on the bit stream
  // TX: the bit taken by the engine (not a stuff bit, from a buffer byte); RX: a data bit.
  wire tx_cbit_v = crc_tx && t_bit && !nx_st && nb_drv && fleft_was;
  reg  fleft_was;
  wire rx_cbit_v = crc_rx && take_b;
  wire cb  = rx_cbit_v ? nrz : nb_cur[0];
  wire [31:0] th = ~(32'hFFFF_FFFE << crcw[4:0]);
  assign crc_ok = crc == cres;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin crc <= 32'd0; fleft_was <= 1'b0; end
    else if (fb_go || (fb_rx && rx_end)) begin crc <= fbcfg[3] ? th : 32'd0; fleft_was <= 1'b1; end
    else begin
      if (f_crc) crc <= crc >> 8;   // fixed shift: the last entry's unused bits do not matter
      else if (tx_cbit_v || rx_cbit_v) crc <= (crc >> 1) ^ ((crc[0] ^ cb) ? cpoly : 32'd0);
      if (fleft == 8'd0 && fb_tx) fleft_was <= 1'b0;
    end
  end

  // ================================================================== E1: RX buffer writer
  reg [7:0] rlo;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin fb_we <= 1'b0; fb_waddr <= 6'd0; fb_wdata <= 16'd0; rx_len <= 11'd0; rlo <= 8'd0; end
    else if (clear || rx_end) begin rx_len <= rx_end ? rx_len : 11'd0; fb_we <= rx_end && rx_len[0]; end
    else begin
      if (!fb_wbusy) fb_we <= 1'b0;
      if (fb_rx && rp_v) begin
        rx_len <= rx_len == 11'd2047 ? rx_len : rx_len + 11'd1;
        if (rx_len < 11'd64) begin
          if (rx_len[0]) begin fb_we <= 1'b1; fb_waddr <= rx_len[6:1]; fb_wdata <= {rlo, rp_d}; end
          else rlo <= rp_d;
        end
      end
    end
  end


  // ================================================================== E2 G4: half-clock edge and tap address
  always @(posedge clk or negedge rst_n)
    if (!rst_n) hcnt <= 10'd0;
    else if (start_m) hcnt <= {1'b0, divi, 1'b0} + {9'd0, f_c};
    else if (trun && h_on) hcnt <= h_end ? hcnt - 10'd2 + {1'b0, divi, 1'b0} + {9'd0, f_c} : hcnt - 10'd2;
  reg  [1:0] xpend, xq;
  wire [7:0] wrot = rotr(want_out, txp);
  wire [7:0] prot = rotr(pin_out, txp);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin xpend <= 2'd0; tap_addr <= 4'd0; end
    else begin
      xpend <= (h_on && h_fall && t_bit) ? (wrot[1:0] ^ prot[1:0]) : 2'd0;
      if (t_bit) tap_addr <= {h_fall, facc[2:0]};
    end
  always @(negedge clk or negedge rst_n)
    if (!rst_n) xq <= 2'd0;
    else xq <= xq ^ xpend;
  assign pin_x = xq;

  // ================================================================== E2 G5: receive clock recovery
  // samples of lane rxp at both clock edges (pins_neg is the falling-edge synchronizer)
  wire [1:0] p0 = {pins_in[(rxp + 3'd1) & 3'd7], pins_in[rxp]};
  wire [1:0] q_e = pins_neg, q_l = p0;
  reg  [1:0] q_pv;
  reg  [4:0] q_ph;
  reg  [5:0] q_since;
  wire [1:0] rcm  = hcfg[5:4];
  wire       q_ch0  = q_e[0] != q_pv[0];
  wire       q_ch1  = q_l[0] != q_e[0];
  wire [4:0] q_stp  = rstep[4:0], q_md = rph0[4:0] ^ 5'd0, q_mod = rstep[7:5] == 3'd0 ? 5'd25 : {rstep[7:5], 2'b00};
  wire [4:0] q_pha = q_ch0 ? rph0[4:0] : (q_ph + q_stp >= q_mod ? q_ph + q_stp - q_mod : q_ph + q_stp);
  wire [4:0] q_phb = q_ch1 ? rph0[4:0] : (q_pha + q_stp >= q_mod ? q_pha + q_stp - q_mod : q_pha + q_stp);
  wire       wlo_a = q_pha >= {1'b0, rwin[3:0]}, whi_a = q_pha < {rwin[7:4], 1'b0};
  wire       wlo_b = q_phb >= {1'b0, rwin[3:0]}, whi_b = q_phb < {rwin[7:4], 1'b0};
  wire       q_da  = rcm == 2'd1 && wlo_a && whi_a;
  wire       q_db  = rcm == 2'd1 && wlo_b && whi_b;
  wire       iv_a = rcm == 2'd2 && q_ch0 && q_since + 6'd1 >= {2'b0, riv[3:0]} && q_since + 6'd1 <= {1'b0, riv[7:4], 1'b1};
  wire       iv_b = rcm == 2'd2 && q_ch1 && q_since + 6'd2 >= {2'b0, riv[3:0]} && q_since + 6'd2 <= {1'b0, riv[7:4], 1'b1};
  wire       q_gl   = rcm == 2'd2 && (q_ch0 || q_ch1) && q_since < {3'd0, hcfg[2:0]};
  wire       ds_a = rcm == 2'd3 && ((^q_e) != (^q_pv));
  wire       ds_b = rcm == 2'd3 && ((^q_l) != (^q_e));
  wire   rec_raw = (q_da || q_db || iv_a || iv_b || ds_a || ds_b) && !q_gl && fb_rx;
  reg    in_data;
  assign rec_v = rec_raw && in_data;
  assign rec_b = (q_db || iv_b || ds_b) ? q_l[0] : q_e[0];
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin q_pv <= 2'd0; q_ph <= 5'd0; q_since <= 6'd0; end
    else begin
      q_pv   <= q_l;
      q_ph   <= q_phb;
      q_since <= (q_ch0 || q_ch1) && !q_gl ? 6'd0 : (q_since >= 6'd62 ? q_since : q_since + 6'd2);
    end


  // ================================================================== E3 G6: delimiter hunt and end of frame
  reg  [6:0]  alt;
  reg  [11:0] hist;
  reg         hlast;
  reg  [5:0]  lowc, quiet;
  wire        hunt_hit = alt >= hlen[6:0] && ((hist ^ hpat) & ~(12'hFFF << ecfg[3:0])) == 12'd0;
  wire        e_low = ecfg[7] && lowc == equi[5:0];
  wire        e_qui = ecfg[6] && quiet == {equi[7:6], equi[3:0]};
  wire        e_sel = ecfg[5] && !pins_in[selp];
  wire        ended = e_low || e_qui || e_sel;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin alt <= 7'd0; hist <= 12'd0; hlast <= 1'b0; lowc <= 6'd0; quiet <= 6'd0; in_data <= 1'b0; own <= 1'b0; done <= 1'b0; end
    else if (clear) begin in_data <= 1'b0; own <= 1'b0; done <= 1'b0; end
    else begin
      done <= 1'b0;
      if (fb_rx && !in_data && rec_raw) begin
        own  <= 1'b1;
        hist <= {hist[10:0], rec_b};
        alt  <= (rec_b != hlast) ? (alt == 7'd127 ? alt : alt + 7'd1) : 7'd0;
        hlast <= rec_b;
        if (hunt_hit) in_data <= 1'b1;
      end
      if (in_data) begin
        lowc  <= (q_e == 2'b00 && q_l == 2'b00) ? lowc + 6'd1 : 6'd0;
        quiet <= rec_raw ? 6'd0 : quiet + 6'd1;
        if (ended) begin in_data <= 1'b0; own <= 1'b0; done <= 1'b1; alt <= 7'd0; end
      end
    end

  // ================================================================== E3 G7: fixed line state at the end (SE0, idle)
  reg  [3:0] fixn;
  reg        fixon;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin fixn <= 4'd0; fixon <= 1'b0; end
    else if (m_stop && fixs[7]) begin fixon <= 1'b1; fixn <= fixs[5:2]; end
    else if (fixon && utick) begin fixn <= fixn - 4'd1; if (fixn == 4'd1) fixon <= 1'b0; end

  // ================================================================== E3 G8: periodic pulse and gap after a frame
  reg  [19:0] tmr;
  reg  [3:0]  pw;
  reg         gapping;
  wire        busy_l = act || !tempty || fleft != 8'd0;
  wire        pp_fire = pcfg[7] && !busy_l && !gapping && tmr == pper;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin tmr <= 20'd0; pw <= 4'd0; gapping <= 1'b0; pp_out <= 2'd0; pp_act <= 1'b0; end
    else if (clear) begin tmr <= 20'd0; pw <= 4'd0; gapping <= 1'b0; pp_act <= 1'b0; end
    else begin
      tmr <= (pp_fire || (gapping && tmr == {12'd0, gap}) || (pcfg[6] && m_stop)) ? 20'd0 : tmr + 20'd1;
      if (m_stop && gap != 8'd0) gapping <= 1'b1;
      else if (gapping && tmr == {12'd0, gap}) gapping <= 1'b0;
      if (pp_fire) begin pw <= pcfg[3:0]; pp_act <= 1'b1; pp_out <= pcfg[5:4]; end
      else if (pw != 4'd0) begin pw <= pw - 4'd1; if (pw == 4'd1) begin pp_act <= 1'b0; pp_out <= fixon ? fixs[1:0] : 2'd0; end end
      else pp_out <= fixon ? fixs[1:0] : 2'd0;
    end

endmodule
