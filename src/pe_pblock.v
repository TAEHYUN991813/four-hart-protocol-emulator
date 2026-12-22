// 펌웨어가 레지스터와 FIFO 로 설정해 clock 단위로 bit 를 내고 받는 범용 shift 장치(SU)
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
// Line mode (branch int9_line, PE_SU_ABSORB_PLAN step 1): with the line settings that the
// host writes through the preset port (cfg_*), the unit takes a frame from the frame buffer
// and gives received bytes to it, without the hart moving bytes:
//   - transmit: at a taken fb_go (go_ok: see the rule below the busy flag) the feeder pushes pre_n copies of byte pre_b and then pre_last
//     (pre_on), the fb_len bytes of the buffer from word txbase (byte 2k in [15:8]), then the
//     CRC bits (crc_tx), as TXD entries of 8 bits (the CRC's last entry has the rest);
//     with fb_len[7] set and fb_len[6:0] not 0 the frame is one byte instead: after the
//     prefix, byte fb_len[1:0] of the immediate table, without buffer bytes and without CRC
//     (128 stays a buffer length);
//   - receive: the words the RX FIFO would take go to the buffer instead (fb_rx), two bytes
//     a word from word 0, up to 64 bytes stored; rx_len counts them (up to 2047);
//   - CRC: one w + 1 bit LFSR (w, generator, all-ones start, inverted output and the residue
//     after a good frame are settings, reflected form: the state shifts right and bit 0 is
//     the next bit on the line). It takes the buffer bytes after crc_skip bytes, two bits a
//     clock, in line order (LSB first with CTRL.lsb, else MSB first); crc_ok compares the
//     state with the residue. The one LFSR serves both directions: a frame uses crc_tx or
//     crc_rx (the chip never transmits and receives a frame at once).
// Every line setting is 0 after reset and soft reset, and then the unit is the shift unit
// above, bit for bit.
// The line settings do not change while a frame is fed: a write in the clock of fb_go or while
// fb_busy is not taken and sets the sticky flag cfg_late (cleared by a write to setting 15),
// so the frame uses the settings it started with, whatever the writer does (formal L7).
// The hart reaches the immediate table at sel 24..27 and lcfg at sel 28 with the same rule;
// a host write and a hart write of lcfg in one clock: the host's is kept.
// The table has no host setting: the host's frame start (pe_hostif FRAME_TX) takes lengths up
// to 128 only, so only the hart sends immediate-byte frames (the old USB handshake was hart-only too).
//
// Pins: pin_out and pin_oe are flip-flops and follow the rule of the core's pad registers
// (docs/dual_role.md, Pad timing): no pin changes its output and its enable bit at the same
// edge where the state in between would be low.
// Lane pair and symbol link (G12, page 2 sel 27 SLNK {0, 0, 0, 0, pair_rx, pair_tx, sym_rx,
// sym_tx}, ADV 1 only):
//   - pair_tx (table mode): two lanes, txp and txp + 1. Lane txp takes the table level as with
//     one lane; lane txp + 1 changes at every bit start where lane txp keeps its level, so
//     exactly one of the two lanes changes per bit (one segment a bit, W[b][1] = 0). Both lanes
//     keep their levels between frames (lane txp does not go to the idle level); do not use
//     rel_idle with it.
//   - pair_rx: a bit is the value of lane rxp, sampled when lane rxp XOR lane rxp + 1 changes
//     (any speed below one change a clock); the samples of the engine's own strobes are not
//     used, the start of a frame does not restart the word, and a partial word stays until
//     more bits come or the RX FIFO is flushed. Use it with emode 0.
//   - sym_rx: the received one-lane bits (after NRZI and destuffing) go to the symbol layer
//     instead of being put into words; its symbols go into the RX FIFO, bits 7..0 as the word
//     and bits 9..8 with it (page 2 sel 28 reads those of the RX FIFO head). A start of sym_rx
//     and an RX flush restart the symbol layer's history (s_sync).
//   - sym_tx: while no line-mode frame is fed (fb_busy 0), each bit the symbol layer shows is
//     pushed into the TX FIFO as a one-bit TXD entry (a hart push in that clock stalls, as for
//     the feeder). With pair_rx, idle does not cover the pair's bits (see rx_idle).
//   - seg1 (bit 5, 4f): direct shift mode, one clock a bit (see "direct shift" below); bit 6
//     (dmis, read: sticky, write 1 clears, also cleared by clear): a direct frame met an entry of
//     a kind it does not shift (RXW) and ended before it.
// ADV (user decision 2026-11-26): 1 = the core 0 Protocol Block with the G5 to G12 functions
// (edge timing, pages 1 and 2, the sub-module ports); 0 = the G4 functions only, for a second
// Protocol Block: the page is always 0 (LEN bits 7 and 3 read 0, their writes are dropped), so
// the page 1 and 2 registers and the edge state are never written and synthesis removes them.
// RX FIFO depth in entries (B6, 16 since B6b): the one place it is set (2 to 31; the count read
// of sel 16 to 18 and 23 carries 5 bits); a script may override it with -D for a measurement build
`ifndef PE_SU_RXD
`define PE_SU_RXD 16
`endif
module pe_pblock #(
    parameter ADV = 1
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       clear,      // soft reset: every register to its reset value
    input  wire       page_clr,   // the owner hart changes: LEN bits 7 and 3 (page) back to 0
    // page 2 window to the shared sub-modules (PE_SU_ABSORB_PLAN 28.1): XIDX[7:6] module,
    // XIDX[5:0] its register; the top decodes x_idx and returns the register in x_rd
    output wire       x_we,
    output wire [7:0] x_idx,
    output wire [7:0] x_wd,
    input  wire [7:0] x_rd,
    // frame rules (shared pe_frule, G10): the received words, their place in the frame, the
    // frame edges and two lane samples out; drop, rearm, hits and the lane event back
    output wire       fr_v,
    output wire [7:0] fr_d,
    output reg [10:0] fr_idx,
    output wire       fr_start,
    output wire       fr_end,
    output wire [1:0] fr_ln,
    input  wire       fr_drop,
    input  wire [3:0] fr_hit,
    input  wire       fr_rearm,
    input  wire       fr_lev,
    output wire       fr_now,     // EDGE bit 4 (eend): the frame end is the receive end in the same clock
    output wire       q_ev,       // SPMH bit 6 (qevt): a quiet run at level 0 outside a frame, one clock
    // pulse (shared pe_pulse, G8): frame state out; between frames the pulse drives lanes
    // txp and txp + 1 with p_val while p_drv, and p_hold keeps a new frame from starting
    output wire       pl_tx_act,
    output wire       pl_tx_end,
    output wire       pl_rx_frame,
    output wire       pl_idle_ok,
    input  wire       p_drv,
    input  wire [1:0] p_val,
    input  wire       p_hold,
    // symbol layer (pe_sym, G12): received one-lane bits out (sb_v, sb), s_sync restarts its
    // history; its symbols back into the RX FIFO (sy_v, sy_d); on transmit it shows the next
    // bit (sl_v, sl_b) and st_req takes it into the TX FIFO as a one-bit entry
    output wire       sb_v,
    output wire       sb,
    output wire       s_sync,
    input  wire       sy_v,
    input  wire [9:0] sy_d,
    output wire       st_req,
    input  wire       sl_v,
    input  wire       sl_b,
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
    input  wire [7:0] pins_fin,   // the same pins after two falling-edge flip-flops: half a clock newer than pins_in
    output reg  [7:0] pin_out,
    output reg  [7:0] pin_oe,
    output reg  [7:0] pin_x,      // falling-edge part: the pin's value is pin_out ^ pin_x
    output wire [7:0] pin_flip,   // pins that pin_x flips at the next falling edge (xpend)
    output wire [3:0] fine_pins,  // CLK bit 0: the pins P0..P3 whose delay lines take fine_tsel
    output reg  [1:0] fine_tsel,  // fine delay of the next transition: the fraction residue
    // Line mode: host preset port, frame start, frame buffer read and write
    input  wire       cfg_we,
    input  wire       cfg_hold,   // another unit uses the frame buffer or a receive is armed: settings wait
    input  wire [3:0] cfg_sel,
    input  wire [7:0] cfg_d,
    input  wire       fb_go,
    input  wire [7:0] fb_len,
    output reg  [5:0] fb_raddr,
    input  wire [15:0] fb_rdata,
    input  wire       fb_hit,     // fb_rdata holds the word of fb_raddr
    output wire       fb_busy,    // a frame is being fed
    output reg        fb_we,
    output reg  [5:0] fb_waddr,
    output reg  [15:0] fb_wdata,
    input  wire       fb_wbusy,
    input  wire       rx_start,   // a received frame begins: rx_len and the CRC restart
    input  wire       rx_on,      // the receive is open: bytes reach the buffer, rx_len and the CRC only now
    output reg  [10:0] rx_len,
    output wire       crc_ok,
    output wire       lm_tx,      // line settings: the unit takes frames from the buffer (fb_tx)
    output wire       lm_rx,      // line settings: received words go to the buffer (fb_rx)
    output wire       rx_lock,    // line settings: an armed receive locks the buffer (TXBASE bit 6)
    output wire       rx_eok,     // EDGE emode 2 or 3 is on: a line-mode receive has an end (the chip arms only then)
    output reg        cfg_late    // a setting write came during a frame and was not taken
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
    output wire [$clog2(`PE_SU_RXD+1)-1:0] dbg_rqc,   // entries in the RX FIFO, 0 to RXD
    output wire [$clog2(`PE_SU_RXD)-1:0] dbg_rwp,
    output wire [$clog2(`PE_SU_RXD)-1:0] dbg_rrp,
    output wire [8*`PE_SU_RXD-1:0] dbg_rq,           // entry i at bits 8i + 7 .. 8i
    output wire          dbg_rpush,
    output wire          dbg_rpush_ok,
    output wire          dbg_rpop,
    output wire [4*`PE_SU_RXD-1:0] dbg_rr,           // repeats of entry i at bits 4i + 3 .. 4i (repeat compression)
    output wire          dbg_rmerge,
    output wire          dbg_pdbl,     // pair double change: the sticky flag and this clock's event
    output wire          dbg_pdbl_e,
    output wire [7:0]    dbg_rpv,
    output wire [7:0]    dbg_rhead,
    output wire          dbg_rxn_pop,  // RXN (page 2 sel 29) takes the head entry
    output wire          dbg_rxn_rd,
    output wire [9:0]    dbg_snap,
    output wire          dbg_snap_v,
    output wire [1:0]    dbg_rhead_h,
    output wire          dbg_over,
    output wire [2:0]    dbg_fst,
    output wire          dbg_fpush,
    output wire [7:0]    dbg_lcfg,
    output wire [5:0]    dbg_txbase,
    output wire [7:0]    dbg_fpos,
    output wire [7:0]    dbg_fleft,
    output wire [3:0]    dbg_fpre,
    output wire [5:0]    dbg_cbits,
    output wire [7:0]    dbg_pres,
    output wire [7:0]    dbg_crcw,
    output wire [159:0]  dbg_cfg,
    output wire          dbg_hm,
    output wire [11:0]   dbg_finit,
    output wire [3:0]    dbg_kinds,
    output wire          dbg_hodd,
    output wire          dbg_hmf,
    output wire          dbg_hmc,
    output wire          dbg_hlo,
    output wire [5:0]    dbg_dsh,     // direct shift (4f): {seg1, dir_f, dt, nb_ok, cst, nb_pop}
    output wire [3:0]    dbg_nbpl,    // direct shift (4f): nbp_tleft, the bits left of nb's word
    output wire          dbg_cfin,    // crc_fin is crc whenever the absorber is free (cac 0)
    output wire [3:0]    dbg_crace,   // {absorber busy, eend, e3, emode 2}: for the cover of a done with a nibble left
    output wire [23:0]   dbg_mm,      // {MIDMIN, MIDWIN, ENDGAP}
    output wire [8:0]    dbg_rbp,     // 4f: {slnk[3:0], rbp_ctrl, rbp_slnk, rbp_clk, rbstop, pair_tx}
    output wire [41:0]   dbg_own,     // harness: {ds_w, ds_lvl, dir, sf, nx_ok, nx_cur, nx_kind, nx_pop, nx_tsr, nx_tleft, nb_cur, nb_kind, nbp_tsr, pair_tx, txp}
    output wire [15:0]   dbg_dev,     // harness: {cur_raw, tbl, t_end, early, cpol, ck_in, t_sw, sel_en, cpha, ext, dsel, d_start, e_smp, e_lau, rise, fall}
    output wire          dbg_sup      // harness: st_sup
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
  localparam K_TXO = 2'd1, K_RXO = 2'd2, K_RAW = 2'd3;
  localparam R_RAW = 5'd31;   // raw entry: lane values held for 1 + wdata[6:2] units (see the TX FIFO)
  localparam S_EQ = 2'd0, S_ONES = 2'd1, S_ZEROS = 2'd2, S_OFF = 2'd3;

  reg [7:0] ctrl, pins, pin2, clkc, divi, divk_l, divm_l, divh;
  reg [7:0] w00, w01, w10, w11, lvl, len, stuf, smpr;
  reg [11:0] finit;      // unit timer: the fraction accumulator at the start (sel 29, 30), below M

  wire        en     = ctrl[7];
  wire [1:0]  mode   = ctrl[6:5];   // 0 clocked, 1 table, 2 external clock, 3 off
  wire [1:0]  lanes  = ctrl[4:3];   // 1, 2, 4 lanes for the next pushes; table: 1 = differential
  wire        lsb    = ctrl[2];
  wire        od     = ctrl[1];     // data lanes open drain
  wire        frame  = ctrl[0];     // running out of words is an underrun
  wire [2:0]  txp    = pins[6:4];   // first data lane out
  wire [2:0]  rxp    = pins[2:0];   // first data lane in
  wire        rel_idle = pins[7];   // between frames the data lanes are released, their output at the idle level
  wire        lead1    = pins[3];   // with rel_idle: the lanes are enabled at the idle level one clock before the first bit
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
  wire        hm     = clkc[1];     // half-clock units (see the unit timer)
  reg  [3:0]  fsel;                 // sel 30 [7:4]: the pins of the fine edges
  assign      fine_pins = clkc[0] ? fsel : 4'd0;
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
  wire        pz     = smpr[6];     // table differential pair: both lanes 0 between frames (IDLE-LVL)

  // ------------------------------------------------------------------ line settings
  // 0 lcfg {fb_tx, fb_rx, crc_tx, crc_rx, crc_init1, crc_xout, pre_on, len0_off}, 1 crc width - 1,
  // 2..5 generator [31:0], 6..9 residue [31:0], 10 txbase {fast (bit 7, 4b R-A), rx_lock (bit 6, 4c M2), word [5:0]}, 11 {pre_n, crc_skip},
  // 12 pre_b, 13 pre_last, 14 tail {on, raw entry bits 6..0: units - 1 [6:2], lane 1, lane 0}: a raw
  // entry the feeder pushes after the frame's last entry (LM-TAIL); immediate table (hart sel 24..27)
  reg  [7:0]  lcfg, crcw, txbase, pres, pre_b, pre_last, tail;
  // TAIL2 (4b R-C, hart page 2 sel 28, write only: a read there gives the RX FIFO head's bits 9..8):
  // {on, raw entry bits 6..0}, a second raw entry the feeder pushes after the tail entry, so a frame
  // ends on two line states (both lanes low for two units, then one lane high for one); ADV 0 has no page 2
  reg  [7:0]  tail2;
  wire        tail2_on = (ADV != 0) && tail2[7];
  reg  [31:0] cpoly, cres, itab;
  wire        fb_tx  = lcfg[7], fb_rx = lcfg[6], crc_tx = lcfg[5], crc_rx = lcfg[4];
  assign lm_tx = fb_tx;
  assign lm_rx = fb_rx;
  assign rx_lock = (ADV != 0) && txbase[6];   // the chip drops FRAME_W and hart buffer stores while armed (4c M2)
  wire        crc_i1 = lcfg[3], crc_xo = lcfg[2], pre_on = lcfg[1], len0_off = lcfg[0];
  wire [3:0]  pre_n  = pres[7:4], crc_skip = pres[3:0];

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

  reg  [3:0]  slnk;                    // page 2 sel 27 SLNK (lane pair and symbol link, G12)
  reg         seg1_r, dmis;            // SLNK bit 5 (direct shift mode) and bit 6 (its sticky kind miss flag)
  wire        seg1   = (ADV != 0) && seg1_r;
  wire        sym_tx = slnk[0], sym_rx = slnk[1], pair_tx = slnk[2] && tbl, pair_rx = slnk[3];
  // LMOD (page 2 sel 26, ADV 1 only; 4d): a write takes wdata[7:4] {llan, ckfr, e3u2, vln},
  // wdata[3:0] is ignored; a read gives {LMOD[7:4], fr_hit[3:0]}. All 0 after reset and clear.
  reg  [3:0]  lmod;
  wire        llan = (ADV != 0) && lmod[3];   // line lanes: feeder entries and emode 3 samples take CTRL.lanes
  wire        ckfr = (ADV != 0) && lmod[2];   // the clock pin shows "a driving word is loaded" (frame enable)
  wire        e3u2 = (ADV != 0) && lmod[1];   // emode 3: a bit is two units (2 x DIVI half clocks)
  wire        vln  = (ADV != 0) && lmod[0];   // emode 3: lane rxp + 2 is the frame-valid lane
  // LMOD write bits 2..0 (4d+, write only: a read of bits 3..0 gives fr_hit): k, the EDGE time
  // prescale. c_since (emode 2 and 3) and rx_h (emode 3) count units of 2^k half clocks.
  reg  [3:0]  lmodl;
  wire [2:0]  pk   = (ADV != 0) ? lmodl[2:0] : 3'd0;
  // LMOD write bit 3 (4d+, write only): rtail, the unfinished RX word at an EDGE frame end is
  // pushed with its bit count (RXN bits 6..4) instead of dropped
  wire        rtail = (ADV != 0) && lmodl[3];

  // ------------------------------------------------------------------ FIFOs
  reg  [14:0] tq0, tq1;   // {kind[1:0], lanes[1:0], len[2:0], data[7:0]}
  reg         twp, trp;
  reg  [1:0]  tcnt;
  wire        tempty = (tcnt == 2'd0);
  wire        tfull  = tcnt[1];
  wire [14:0] thead  = trp ? tq1 : tq0;

  // RX FIFO: RXD entries (B6; two before), entry i in rqv[8i +: 8], rqhv[2i +: 2], rrv[4i +: 4];
  // the pointers count 0 to RXD - 1 and wrap there (RXD need not be a power of two)
  localparam RXD = `PE_SU_RXD, RXP = $clog2(RXD), RXC = $clog2(RXD + 1);
  reg  [8*RXD-1:0] rqv;
  reg  [RXP-1:0] rwp, rrp;
  reg  [RXC-1:0] rqc;
  wire [4:0]  rqc5   = rqc;            // the count in the default read: bits 3..0 and bit 6 (B6b)
  wire        rempty = (rqc == {RXC{1'b0}});
  wire        rfull  = (rqc == RXD);
  wire [7:0]  rhead  = rqv[8*rrp +: 8];
  reg  [2*RXD-1:0] rqhv;               // bits 9..8 of a symbol word (sym_rx), else 0
  wire [1:0]  rhead_h = rqhv[2*rrp +: 2];
  wire [RXP-1:0] rtp = (rwp == 0) ? RXD - 1 : rwp - 1'b1;   // the tail
  wire [RXP-1:0] rwp_n = (rwp == RXD - 1) ? {RXP{1'b0}} : rwp + 1'b1;
  wire [RXP-1:0] rrp_n = (rrp == RXD - 1) ? {RXP{1'b0}} : rrp + 1'b1;

  wire        tx_wsel = (sel == R_TXD) || (sel == R_TXO) || (sel == R_RXW) || (sel == R_RAW);
  wire        idle;
  wire        fpush;              // the line feeder pushes (a hart push then stalls)
  wire        fpush_s;            // the same without the go-clock push (f_e0 never meets a hart push)
  assign stall = (wr && tx_wsel && (tfull || fpush_s)) || (rd && (sel == R_RXD) && rempty) ||
                 (rd && (sel == R_SYNC) && !idle);
  wire        wr_ok = wr && !stall;
  wire        rd_ok = rd && !stall;
  wire        tpush = (wr_ok && tx_wsel) || fpush;
  wire [1:0]  tkind = (sel == R_TXD) ? 2'd0 : (sel == R_TXO) ? K_TXO : (sel == R_RAW) ? K_RAW : K_RXO;
  // Table mode shifts one bit per table bit, whatever CTRL.lanes says (that is the
  // differential flag there).
  wire [1:0]  tlanes = tbl ? 2'd0 : lanes;
  wire [3:0]  tn8    = (wlen == 3'd0) ? 4'd8 : {1'b0, wlen};
  // Bit order is fixed at the push (like the lanes and the length); a receive-only entry
  // keeps its word count as it is.
  wire [7:0]  tdata  = (lsb || tkind == K_RXO || tkind == K_RAW) ? wdata : msb_order(wdata, tlanes, tn8);
  wire [14:0] tentry = {tkind, tlanes, (tkind == K_RAW) ? 3'd1 : wlen, tdata};
  wire        tflush_w = wr_ok && (sel == R_CMD) && wdata[0];
  reg         tflush;         // the TX flush acts one clock after the CMD write
  wire        rflush = wr_ok && (sel == R_CMD) && wdata[1];
  wire        rpop   = rd_ok && (sel == R_RXD);
  wire        tpop;
  wire        rpush;          // RX stage 2: a word is complete (or a partial one flushed)
  wire [7:0]  rpv;
  reg         rp_v;           // RX stage 3: that word, one clock later, into the FIFO
  reg  [7:0]  rp_d;
  reg  [1:0]  rp_h;           // bits 9..8 of a symbol word (sym_rx)
  // Repeat compression (SMP bit 5, rpt; 31.6 of the absorption plan): a word equal to the last one
  // in the RX FIFO (still unread) adds a repeat to that entry instead of taking a new one, up to 15;
  // a read of RXD takes a repeat first and frees the entry with its last copy. The words the
  // harts read, and their order, are the same as with rpt off.
  wire        rpt    = smpr[5];
  reg  [4*RXD-1:0] rrv;                // repeats still in each entry
  wire [3:0]  rr_h   = rrv[4*rrp +: 4];  // of the head
  wire [3:0]  rr_t   = rrv[4*rtp +: 4];  // of the last entry written (the tail)
  // RXN (page 2 sel 29, 4a): one read returns the head entry's repeats and takes the whole
  // entry (1 + repeats words) in the same clock, its value into SNAP (sel 30, 31): a snapshot
  // and its consumption in one transaction, so no merge, flush or other pop can come between.
  wire        rxn_rd = rd_ok && (sel == 5'd29) && (ADV != 0) && len[3] && !len[7];
  wire        rxn_pop = rxn_rd && !rempty;
  wire        rpop_e = (rpop && (rr_h == 4'd0)) || rxn_pop;   // the read frees the head entry
  wire        rspace = !rfull || rpop_e;
  reg  [9:0]  snap;
  reg         snap_v;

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
  reg  [1:0] nb_kind;
  reg  [1:0] nb_wl;
  // direct shift mode (SLNK bit 5 seg1, 4f): what is left of nb's word, and whether nb's entry is
  // still the FIFO head (taken by a peek, popped when nb is shown)
  reg  [7:0] nbp_tsr;
  reg  [3:0] nbp_tleft;
  reg        nb_pop;
  reg        dir_f;      // the frame runs in direct shift mode (decided at its start, kept for the frame)
  reg        sf;         // the frame started with seg1 (a later seg1 write acts at the next frame)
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
  reg        f_serr;   // a stuffing error since rx_start (SPVH bit 4 sbad)
  reg        under, over, lost, serr, fend, flev;   // fend: an emode 2 frame ended (G5); flev: frame-rule lane event (G10)

  wire dl_any  = |dlv;
  // pair_rx receives at the line's pace, unrelated to the frames sent: it does not hold a start
  // e3_d (4f): with seg1 the EDGE emode 3 receiver, like pair_rx, runs at the line's pace (at DIVI 1
  // a sample every clock) and does not hold a transmit start, nor is its word restarted by one
  wire e3_d;
  wire rx_idle = !dl_any && !stb && (pair_rx || e3_d || (!sv && (rcnt == 4'd0) && !rp_v));
  assign idle  = tempty && !act && rx_idle;

  // ------------------------------------------------------------------ unit timer
  wire        trun   = mst && (act || dl_any);
  // Half-clock units (hm): a unit is N + carry half clocks (DIVI below 2 counts as 2), so a
  // boundary can fall on a falling edge. hrem is the half clocks from this clock's rising
  // edge to the next boundary; the unit ticks in the clock before the boundary (hrem 2: at
  // the next rising edge, hrem 3: at the falling edge after it, h_fall).
  // The units of a frame are counted by one timer: hm_f holds CLKC bit 1 from the start of
  // the frame (it follows CLKC while no word is loaded), so a CLKC write inside a frame takes
  // effect at the next frame; switching timers inside a unit would end that unit by the other
  // timer's state (a bit of one clock, stuffing late: defect 5, plan 22.1, 2026-11-25).
  reg         hm_f;
  wire        hme    = act ? hm_f : hm;
  // The timer (ucnt or hrem) is loaded when a frame starts, and also when a loaded word
  // starts being clocked by this side: a switch from device (external clock) to a master mode
  // inside a word would otherwise run on the state the timer was left in (plan 22.1).
  reg         mst_q;
  wire        start_m;             // declared before its first use (assigned below)
  wire        t_ini  = start_m || (mst && !mst_q && act);
  reg  [9:0]  hrem;
  reg         hlo, hodd;     // hrem <= 3, hrem == 3, kept as flip-flops
  wire        utick  = trun && (hme ? hlo : (ulast && !xc));
  wire        h_fall = hme && hodd;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin hm_f <= 1'b0; mst_q <= 1'b0; end
    else begin hm_f <= hme; mst_q <= mst; end
  wire [12:0] f_add  = {1'b0, facc} + {1'b0, divk};
  wire [12:0] f_sub  = {1'b0, facc} - mk;              // facc + k - M
  wire        f_c    = fon && !f_sub[12];
  wire [8:0]  ulen   = {divi == 8'd0, divi} + {8'd0, f_c};
  wire        seg_end = utick && slast;
  // the first unit of a frame: the accumulator starts at finit, so it takes a carry when
  // finit + k >= M (finit 0: no carry and the accumulator holds k, as before finit)
  wire [12:0] f0_add = {1'b0, finit} + {1'b0, divk};
  wire [12:0] f0_sub = {1'b0, finit} - mk;
  wire        f0_c   = fon && !f0_sub[12];
  // acc_rs: a raw entry with bit 7 starts at this boundary and restarts the fraction (as at
  // the start of a frame), e.g. the end of a USB packet on the bit grid
  wire        acc_rs;
  wire [9:0]  hn_base = (divi == 8'd0) ? 10'd256 : (divi == 8'd1) ? 10'd2 : {2'd0, divi};
  wire [9:0]  hr_n   = t_ini ? hn_base + {9'd0, f0_c} :
                       utick ? hrem - 10'd2 + hn_base + {9'd0, acc_rs ? f0_c : f_c} : hrem - 10'd2;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin hrem <= 10'd0; hlo <= 1'b0; hodd <= 1'b0; end
    else if (clear) begin hrem <= 10'd0; hlo <= 1'b0; hodd <= 1'b0; end
    else if (t_ini || trun) begin hrem <= hr_n; hlo <= (hr_n <= 10'd3); hodd <= (hr_n == 10'd3); end

  // ------------------------------------------------------------------ next bit
  wire [2:0] cL     = lcount(wl);
  // no stuffing in a direct frame (dir_f, 4f): a STUF write inside it acts at the next frame; with
  // seg1 written 0 inside the frame stuffing may act at once (as the rest of the frame does), and
  // with seg1 0 the term is 1 whatever dir_f holds (equivalence with the unit before 4f)
  // pst_f: pair_tx together with transmit stuffing at the frame's first bit. Transmit stuffing and
  // pair_tx are set between frames and the writes that would make the pair inside a frame are
  // refused (stuf_rej, stp_*); if the pair still holds inside a frame without pst_f, that frame
  // sends no stuff bit (a stuff bit on the lane pair would change both lanes) and cfg_late is set
  // at each bit start where this holds (st_sup).
  reg        pst_f;
  wire       st_onr = stx && (rule != S_OFF) && (stn != 4'd0) && act && wdrv && (wl == 2'd0) && (wkind != K_RAW) &&
                      !(seg1 && act && dir_f);
  wire       st_on  = st_onr && (!pair_tx || pst_f);
  wire       b0     = cur[0];
  wire [3:0] run_i  = (run == 4'd15) ? 4'd15 : run + 4'd1;
  wire [3:0] run_a  = (rule == S_EQ)   ? ((run != 4'd0 && b0 == rlast) ? run_i : 4'd1) :
                      (rule == S_ONES) ? (b0 ? run_i : 4'd0) : (!b0 ? run_i : 4'd0);
  wire       need_st = st_on && (run_a == stn);
  wire       st_v   = (rule == S_EQ) ? !b0 : (rule == S_ZEROS);

  // fast start (TXBASE bit 7, 4b R-A): in the clock of a taken start the entry the feeder pushes
  // is already the head of the next-bit precompute (the FIFO is empty then), one clock early
  wire        f_e0;
  wire [14:0] fentry;
  wire [14:0] nhead = f_e0 ? fentry : thead;
  wire [1:0] hk  = nhead[14:13];
  wire [1:0] hl  = nhead[12:11];
  wire [3:0] hn  = (nhead[10:8] == 3'd0) ? 4'd8 : {1'b0, nhead[10:8]};
  wire [7:0] hd  = nhead[7:0];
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
    end else if (act && wkind == K_RAW && rrep != 8'd0) begin
      // a raw entry held for more units (G7): the same lane values, no fraction restart
      nx_cur   = {2'b00, cur[1:0]};
      nx_rrep  = rrep - 8'd1;
    end else if (!tempty || f_e0) begin
      nx_pop   = 1'b1;
      nx_kind  = hk;
      nx_wl    = hl;
      nx_wn    = hn;
      nx_drv   = (hk != K_RXO);
      // a raw entry: {restart the fraction, units - 1 [6:2], lane 1, lane 0}: 1 to 32 units
      nx_cur   = (hk == K_RXO) ? 4'hF : (hk == K_RAW) ? {hd[7], 1'b0, hd[1:0]} : take(hd, hl);
      nx_tsr   = shf(hd, hl);
      nx_tleft = (hk == K_RAW) ? 4'd0 : (hn > {1'b0, hL}) ? hn - {1'b0, hL} : 4'd0;
      nx_rrep  = (hk == K_RXO) ? hd : (hk == K_RAW) ? {3'd0, hd[6:2]} : 8'd0;
    end else begin
      nx_ok = 1'b0;
    end
  end

  // Direct shift (SLNK bit 5 seg1, 4f, PE_SU_ABSORB_PLAN 31.5, 31.5a): with a unit of one clock
  // (DIVI 1, no half-clock units, no fraction) a bit may last one clock. The precompute above
  // peeks at the state of the bit shown, so two bits in a row would show the same bit; here nb
  // is a stage of its own: when nb is shown (t_bit), the bit after it is computed from what is
  // left of nb's word (nbp_*) or from the next FIFO entry, all flip-flops, and the pins still
  // take only nb. Only for one segment a bit (clocked mode, or table mode with W00 = W10 = 1,
  // W01 = W11 = 0), no stuffing, master modes, and TXD or TXO entries. A raw entry (TAIL, TAIL2,
  // or one the hart pushes) goes on in the same frame without an idle clock: the stage takes its
  // first unit, the old path holds it (a raw unit is two clocks at DIVI 1, as before 4f), and the
  // data after it is direct again. An RXW entry ends the direct frame before it (dmis) and goes
  // out in the next frame.
  // Between frames nb and nbp follow the peek above, so the first bit is the same; the entry
  // nb peeked is popped when it is shown (nb_pop), the entries after it as they are taken.
  wire        st_cfg = stx && (rule != S_OFF) && (stn != 4'd0);
  wire        d_cfg  = seg1 && mst && (divi == 8'd1) && !hme && !fon && !st_cfg &&
                       (!tbl || (w00 == 8'd1 && w10 == 8'd1 && w01 == 8'd0 && w11 == 8'd0));
  // Turning seg1 on takes effect at the next frame start; turning it off ends direct shifting at
  // once (the peek above then gives the same next bit and pop, so the frame goes on at two clocks
  // a bit), and with seg1 0 nothing here has an effect. A next bit of another kind (a raw unit,
  // or an RXW word after a mode write within the frame) is shown by the old path; the frame stays
  // direct (dir_f), and the data after it is one clock a bit again.
  // In a frame that started with seg1 (sf), d_cfg turning true (a bit-time setting write, e.g.
  // DIVI 1) makes the next bit start direct in the same clock, before dir_f follows: nb was made
  // by the peek during the slower bit before, as at a frame start (31.5a).
  wire        dir    = seg1 && !nb_kind[1] && (act ? (dir_f || (sf && d_cfg)) : (d_cfg && nb_ok));   // nb is TXD or TXO
  wire [14:0] dhead  = nb_pop ? (trp ? tq0 : tq1) : thead;   // the entry after nb's
  wire        dh_v   = nb_pop ? tcnt[1] : !tempty;
  wire        d_more = (nbp_tleft != 4'd0);
  // a raw entry (e.g. TAIL, TAIL2) stays in the frame: the stage takes its first unit as the peek
  // would, nb is then raw, dir falls for its units and the old path holds it (two clocks a unit
  // at DIVI 1); the bits after it come from the peek, and dir rises again with the next data bit
  wire        dh_raw = !d_more && dh_v && (dhead[14:13] == K_RAW);
  wire        dh_ok  = dh_v && (dhead[14:13] != K_RXO);   // TXD, TXO or raw
  wire [2:0]  dcL    = lcount(nb_wl);
  wire [1:0]  dhl    = dhead[12:11];
  wire [3:0]  dhn    = (dhead[10:8] == 3'd0) ? 4'd8 : {1'b0, dhead[10:8]};
  wire [2:0]  dhL    = lcount(dhl);
  wire        nn_ok    = d_more || dh_ok;
  wire        nn_pop   = !d_more && dh_ok;
  wire [3:0]  nn_cur   = d_more ? take(nbp_tsr, nb_wl) : dh_raw ? {dhead[7], 1'b0, dhead[1:0]} : take(dhead[7:0], dhl);
  wire [7:0]  nn_tsr   = d_more ? shf(nbp_tsr, nb_wl) : shf(dhead[7:0], dhl);
  wire [3:0]  nn_tleft = d_more ? ((nbp_tleft > {1'b0, dcL}) ? nbp_tleft - {1'b0, dcL} : 4'd0) :
                                  dh_raw ? 4'd0 : ((dhn > {1'b0, dhL}) ? dhn - {1'b0, dhL} : 4'd0);
  wire [1:0]  nn_kind  = d_more ? nb_kind : dhead[14:13];
  wire [1:0]  nn_wl    = d_more ? nb_wl : dhl;
  wire        d_miss   = !d_more && dh_v && (dhead[14:13] == K_RXO);   // with a direct bit shown: dmis

  // ------------------------------------------------------------------ transitions
  // The decision comes from the precomputed register only, so the stuffing compare and the
  // FIFO head stay off the path into the pin flip-flops. It cannot be stale: between the
  // precompute and the transition only a push (nb_ok was 0: the frame ends, the next one
  // starts) or a TX flush can change the FIFO. A flush blocks the transition in its clock
  // (tflush) and empties nb_ok in that clock too: the FIFO empties at the end of the clock,
  // so the precompute of that clock still sees the old head; with nb_ok 0 none of the flushed
  // entry's bits goes out (property P_FL, test_su_flush).
  wire go       = nb_ok;
  // rx_idle_q: the RX pipeline was empty one clock ago. While the master engine is
  // stopped nothing new enters it, so this is the same as rx_idle, from a flip-flop.
  reg  rx_idle_q;
  wire start_c  = mst && !act && go && rx_idle_q && !wr_q && !p_hold;
  // With rel_idle and lead1 a frame starts one clock after pre rises: pre rises when a frame
  // could start (start_c, which also checks that no write came the clock before) and holds
  // the lanes enabled at the idle level until the start. The start then waits only for a
  // setting write of the clock before (wcfg_q: the precomputed bit was made with the old
  // settings), not for a TX push, so with no setting write the lead is exactly one clock.
  reg  pre, wcfg_q;
  // fast start: the start's own clock enables (f_e0 has !act; the rest as start_c)
  wire pre_e0   = f_e0 && mst && rx_idle_q && !wr_q && !p_hold;
  wire pre_set  = rel_idle && lead1 && (start_c || pre_e0) && !pre;   // this clock enables, a later one starts
  assign start_m  = (rel_idle && lead1) ? (pre && mst && !act && go && rx_idle_q && !wcfg_q && !p_hold) : start_c;
  // Table mode: W[b][1] = 0 makes a bit of one segment (segment 1 is skipped, so the bit has
  // no sample strobe either); NRZI at one unit a bit (USB full speed) needs it. A raw entry is
  // one segment too. Only with a unit of at least two clocks (four half clocks): the next bit
  // is precomputed one clock ahead (stuffing, the FIFO head), so a bit must last two clocks;
  // with a shorter unit W = 0 keeps its old meaning (256 units) and a raw bit has two segments.
  // Decided when the bit starts (with its unit) and kept for the bit: a setting write within
  // the bit must not end it early (formal stuffing property, 2026-11-24).
  wire unit2    = hme ? (divi == 8'd0 || divi >= 8'd4) : (divi != 8'd1);
  // A receive-only bit (RXW) has the segments of a bit 1 in table mode (4d+): its wdata is the
  // word count, not bit values, so nb_cur/cur bits of an RXO word do not choose W.
  wire nb_one = nb_cur[0] || (nb_kind == K_RXO);
  wire cu_one = cur[0] || (wkind == K_RXO);
  wire one_seg_n = (unit2 && ((tbl && ((nb_one ? w11 : w01) == 8'd0)) || (nb_kind == K_RAW))) || dir;
  reg  one_seg;
  wire seg_last = ph || one_seg;
  wire m_seg1   = mst && act && seg_end && !seg_last;
  wire m_bit    = mst && act && seg_end && seg_last && go;
  wire m_stop   = mst && act && seg_end && seg_last && !go;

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
  assign acc_rs = m_bit && !tflush && (nb_kind == K_RAW) && nb_cur[3];
  wire t_end    = m_stop || d_stop || d_off || tflush || !on;
  wire dt       = t_bit && dir;   // a direct bit is shown: nb takes the bit after it
  wire st_sup   = t_bit && act && st_onr && pair_tx && !pst_f;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) pst_f <= 1'b0;
    else if (clear) pst_f <= 1'b0;
    else if (t_bit && !act) pst_f <= pair_tx && st_cfg;   // the frame's first bit: before a write in this clock
  // A CTRL write that switches the mode between clocked, table and device while a frame runs or
  // a bit starts in this clock is not taken and sets cfg_late (4f, director 2026-12-01; the kind
  // labels of the engine are not defined across such a switch). Taken: the same mode again, en 0
  // or mode 3 (off: the stop path), device -> master (pblock.md "Other settings written while a
  // frame is active", t_ini), and a write in the clock a frame ends (t_end without t_bit: act is
  // 0 from the next clock, when the write applies). A refused write changes no CTRL bit.
  wire ctrl_rej = wr_ok && (sel == R_CTRL) && on && ((act && !t_end) || t_bit) && (wdata[6:5] != mode) &&
                  wdata[7] && (wdata[6:5] != M_OFF) && !(mode == M_EXT);
  // STUF is set between frames. Inside a frame that is not on the direct path (dir_f; in the clock
  // a frame's first bit starts: dir), a STUF write is not taken and sets cfg_late when it
  // (a) turns an enable on (stx 0 -> 1 or srx 0 -> 1), or (b) changes rule or n while stx or srx
  // is on after it (the two share rule and n). Taken: a write after which stx and srx are both off
  // (rule and n are then unused), the same value, any write inside a direct frame without pair_tx
  // (it acts at the next frame, or after seg1 is cleared), the clock the frame ends, and every
  // write between frames. A refused write changes no STUF bit.
  wire stuf_bad = (!stuf[7] && wdata[7]) || (!stuf[6] && wdata[6]) ||
                  ((wdata[7] || wdata[6]) && (wdata[5:0] != stuf[5:0]));
  // Inside a direct frame with pair_tx, a STUF write that makes transmit stuffing active (stx 1,
  // rule not off, n not 0) is not taken either: the frame can leave the direct path inside the
  // frame (seg1 cleared), and a stuff bit on the lane pair would change both lanes.
  wire stuf_txa = wdata[7] && (wdata[5:4] != S_OFF) && (wdata[3:0] != 4'd0);
  wire stuf_rej = wr_ok && (sel == R_STUF) && on && ((act && !t_end) || t_bit) &&
                  (!(act ? dir_f : dir) ? stuf_bad : (pair_tx && stuf_txa));
  assign tpop   = dt ? nb_pop : (t_bit && nx_pop);

  // ------------------------------------------------------------------ output pins
  wire [1:0] c_lvl0 = lvl[1:0], c_lvl1 = lvl[3:2], c_lvl2 = lvl[5:4], c_lvl3 = lvl[7:6];
  wire [1:0] code_s0n = nb_cur[0] ? c_lvl2 : c_lvl0;   // segment 0 of the next bit
  wire [1:0] code_s1  = cur[0] ? c_lvl3 : c_lvl1;      // segment 1 of this bit
  // pair_tx: the levels before a bit are the pad's (the output registers, pin_out ^ pin_x, as
  // the lanes were last driven), not the engine's own record, so the next bit changes exactly one
  // lane of what the pins show also after a raw entry, whose lane values the engine does not
  // record as a bit, and when pair_tx is turned on (SLNK or a mode write); lane txp keeps its
  // level between frames (a change there would be a bit).
  // With open drain (od) the output register is 0 also where a lane is driven, so there the level
  // is the line's: driven 0, released 1 (the pull-up). A boundary on a falling edge (hft, half-
  // clock units) moves the outputs at that edge but the enables only at the rising edge after it
  // (the pad rule below); for that clock the enables are read from the deferred value (oe_def,
  // def_v), not from pin_oe, so the level is the one the pad takes.
  reg  [7:0] oe_def;     // the enables a falling-edge boundary deferred to the next rising edge
  reg        def_v;      // oe_def holds them (the clock after hft)
  wire [7:0] oe_eff  = def_v ? oe_def : pin_oe;
  wire       pd_ref  = (od && !oe_eff[txp]) || (pin_out[txp] ^ pin_x[txp]);
  wire       ps_ref  = (od && !oe_eff[txp + 3'd1]) || (pin_out[txp + 3'd1] ^ pin_x[txp + 3'd1]);
  wire       dlev    = pair_tx ? pd_ref : dlevel;
  wire       didle_p = pair_tx ? pd_ref : didle;
  wire       o_lev = t_bit  ? lv_apply(code_s0n, act ? dlev : didle_p) :
                     t_end  ? didle_p :
                     m_seg1 ? lv_apply(code_s1, dlev) : (act ? dlev : didle_p);
  wire       o_sel = d_start || (dsel_q && dsel);
  wire       frc   = lost && rbstop && mst;
  // What the pins should show for one state of the engine: a = a word is loaded, c = its
  // lane values, dr = it drives the lanes, l = its lane count, p = segment, lv = table
  // level. The four candidates (new bit, end, segment 1, hold) come from flip-flops only;
  // the transition signals (late) only pick one of them in front of the pad staging.
  reg [15:0] pv_bit, pv_end, pv_seg1, pv_hold, pv_k;
  reg        ca, cdr, cp, clv_in, crel, cclv, craw, csl;
  // pair_tx: lane txp + 1 changes at a bit start where lane txp keeps its level (both taken from
  // the pad, pd_ref and ps_ref above)
  wire       lv_prev = act ? dlev : didle_p;
  reg [3:0]  cc, cv;
  reg [1:0]  cl, cln;
  reg [7:0]  cm, cd, cck;
  integer    k;
  always @* begin
    pv_bit = 16'd0; pv_end = 16'd0; pv_seg1 = 16'd0; pv_hold = 16'd0;
    for (k = 0; k < 4; k = k + 1) begin
      case (k)
        0: begin ca = 1'b1; cc = nb_cur; cdr = nb_drv; cl = nb_wl; cp = 1'b0;
                 clv_in = lv_apply(code_s0n, act ? dlev : didle_p); end
        1: begin ca = 1'b0; cc = cur; cdr = wdrv; cl = wl; cp = 1'b0; clv_in = didle_p; end
        2: begin ca = act; cc = cur; cdr = wdrv; cl = wl; cp = 1'b1; clv_in = lv_apply(code_s1, dlev); end
        default: begin ca = act; cc = cur; cdr = wdrv; cl = wl; cp = ph; clv_in = act ? dlev : didle_p; end
      endcase
      cln  = tbl ? {1'b0, diff || pair_tx} : (ca ? cl : lanes);
      csl  = (k == 0) ? ps_ref ^ (clv_in == lv_prev) : ps_ref;
      craw = ca && ((k == 0) ? (nb_kind == K_RAW) : (wkind == K_RAW));
      cv   = craw ? {2'b00, cc[1:0]} :
             tbl ? {2'b00, pair_tx ? csl : (pz && !ca) ? 1'b0 : !(clv_in | frc), clv_in | frc} : (ca ? {cc[3:1], cc[0] | frc} : {4{didle}});
      crel = (ext && !o_sel) || !cdr || (rel_idle && !ca && !pre && !pre_set);
      cm   = on ? rotl({4'd0, lmask(cln)}, txp) : 8'd0;
      cd   = rotl({4'd0, cv}, txp);
      // ckfr: the clock pin is high (CPOL 0) while a driving word is loaded, low between frames;
      // it moves at the edges of the data lanes (frame enable, e.g. a transmit enable)
      cclv = cpol ^ (ckfr ? (ca && cdr) : (ca && (cp ^ cpha)));
      cck  = (mst && ckoe) ? (8'd1 << ckp) & ~cm : 8'd0;
      pv_k = {(crel ? 8'd0 : (od ? cm & ~cd : cm)) | cck,
              (((crel && !rel_idle) || od) ? 8'd0 : cm & cd) | (cclv ? cck : 8'd0)};
      case (k)
        0: pv_bit = pv_k;
        1: pv_end = pv_k;
        2: pv_seg1 = pv_k;
        default: pv_hold = pv_k;
      endcase
    end
  end
  wire [15:0] pv_sel  = t_bit ? pv_bit : t_end ? pv_end : m_seg1 ? pv_seg1 : pv_hold;
  // a pulse between frames (pe_pulse): lanes txp and txp + 1 take p_val, enabled
  wire       p_on     = p_drv && !act && on;   // only while the unit is on, not in a soft reset (por KIND, 85e8a8c3, f68dbbba)
  wire [7:0] p_m      = rotl(8'h03, txp);
  wire [7:0] p_d      = rotl({6'd0, p_val}, txp);
  wire [7:0] want_oe  = p_on ? (pv_sel[15:8] | p_m) : pv_sel[15:8];
  wire [7:0] want_out = p_on ? ((pv_sel[7:0] & ~p_m) | (p_d & p_m)) : pv_sel[7:0];
  assign pl_tx_act   = act;
  assign pl_tx_end   = act && t_end;
  reg         c_data;                // emode 2: past the sync
  assign pl_rx_frame = c_data;
  assign pl_idle_ok  = !act && !pre;
  // Pad rule, as in pe_core: release -> high moves the output first, high -> release the
  // enable first; the state in between is released with the output bit at 1.
  // The pin's value is pe = pin_out ^ pin_x (pin_x changes only on falling edges). With a
  // boundary on a falling edge (h_fall) the rising edge keeps the pins and xpend flips the
  // changing ones at the falling edge after it; enables change on rising edges only.
  wire [7:0] pe         = pin_out ^ pin_x;
  wire [7:0] up_first   = ~pin_oe & ~pe & want_oe & want_out;
  wire [7:0] down_first =  pin_oe &  pe & ~want_oe;
  // rel_idle: a lane driven low that is released towards a high idle level drops its enable
  // first and takes the idle level one clock later (one bit per edge, like down_first)
  wire [7:0] rel_first  =  pin_oe & ~pe & ~want_oe & want_out;
  wire [7:0] tgt        = (want_out | down_first) & ~rel_first;
  wire       hft        = utick && h_fall;
  reg  [7:0] xpend;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pin_out <= 8'd0;
      pin_oe  <= 8'd0;
      xpend   <= 8'd0;
      oe_def  <= 8'd0;
      def_v   <= 1'b0;
    end else begin
      pin_out <= (hft ? pe : tgt) ^ pin_x;
      // a boundary on a falling edge changes the enables at the rising edge after it
      pin_oe  <= hft ? pin_oe : (want_oe & ~up_first);
      xpend   <= hft ? (tgt ^ pe) : 8'd0;
      oe_def  <= want_oe & ~up_first;
      def_v   <= hft;
    end
  end
  assign pin_flip = xpend;
  // Fine edges: a boundary that ends unit u is (f + u k) mod M M-ths of a unit step before the
  // ideal grid (the units are rounded down), and facc holds that residue during unit u. The
  // delay lines delay the next transition by fine_tsel steps (pe_dly: 0, register 0 tap,
  // register 1 tap; firmware sets them to 1/M and 2/M of a half clock, so M up to 3). Two
  // flip-flops here, the pad register and pe_dly's own one put the change three clocks after
  // the boundary before: after that transition has left the lines, before the next enters
  // (units of at least 4 half clocks). Between frames the value is finit's residue.
  // After a fraction restart (acc_rs) the next boundaries are whole half clocks from the
  // restarting edge, so they keep its delay (tap_frz) to keep their exact spacing (USB: SE0
  // stays 17 half clocks). In that frozen part, a boundary that ends the frame (no next bit)
  // takes the value between frames. (Elsewhere nx_ok can be 0 for a while within a unit when
  // the next word is pushed late but in time, so it is not used there.)
  reg  [1:0] tap_q;
  reg        tap_frz;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin tap_q <= 2'd0; fine_tsel <= 2'd0; tap_frz <= 1'b0; end
    else begin
      tap_frz   <= act && (tap_frz || acc_rs);
      tap_q     <= !act ? finit[1:0] : tap_frz ? (nx_ok ? tap_q : finit[1:0]) : facc[1:0];
      fine_tsel <= tap_q;
    end
  always @(negedge clk or negedge rst_n)
    if (!rst_n) pin_x <= 8'd0;
    else pin_x <= pin_x ^ xpend;

  // ------------------------------------------------------------------ RX path
  wire [7:0] rin   = rotr(pins_in, rxp);
  // pair_rx: a sample when lane rxp XOR lane rxp + 1 changes
  reg        xr_q, sym_rx_q;
  wire       pr_e  = pair_rx && ((rin[0] ^ rin[1]) != xr_q);
  // Both lanes changed between two samples (same sample clock): their XOR is the same, so no
  // bit is taken and one is lost. Not decided here which; SLNK bit 4 (pdbl, sticky, write 1 to
  // clear, cleared by clear) tells the firmware (pair double change, 11-26). Lane rxp + 1's last
  // level is xr_q ^ r0_q.
  reg        r0_q, pdbl;
  wire       p_dbl = pair_rx && (rin[0] != r0_q) && (rin[1] != (xr_q ^ r0_q));
  // emode 3 (edge-resynchronized sampling, G5-b): one sample per bit from the RX bit timer below
  wire       e3, ev3, v3;
  // emode 2 with SMP rnrzi (4d+ 3): the emode 2 bits (one at each middle edge) go through the RX
  // bit path as the emode 3 bits do: rnrzi (no change = 1) on the data, destuffing, start
  // pattern, rxlen words
  wire       e2r, e2_mid;
  wire       smp_e = pair_rx ? pr_e : e3 ? ev3 : e2r ? e2_mid : (stb || d_smp);
  // RX stage 2: NRZI, destuffing, assembly
  wire [2:0] sL     = lcount(s_l);
  wire       nrz    = rnrzi ? (s_v[0] == rprev) : s_v[0];
  wire       ds_on  = srx && (rule != S_OFF) && (stn != 4'd0) && (s_l == 2'd0);
  wire       is_st  = ds_on && (rrun == stn);
  wire [3:0] rrun_i = (rrun == 4'd15) ? 4'd15 : rrun + 4'd1;
  wire [3:0] rrun_a = (rule == S_EQ)   ? ((rrun != 4'd0 && nrz == rlb) ? rrun_i : 4'd1) :
                      (rule == S_ONES) ? (nrz ? rrun_i : 4'd0) : (!nrz ? rrun_i : 4'd0);
  wire       st_bad = is_st && ((rule == S_EQ) ? (nrz == rlb) : (rule == S_ONES) ? nrz : !nrz);
  wire [3:0] rdv    = ((s_l == 2'd0) ? {3'd0, nrz} : s_v) & lmask(s_l);
  wire       sp_ok;                 // G6 start pattern: no pattern, or it has matched (page 3)
  wire       take_b = sv && s_r && !is_st && sp_ok;
  // Words are built right aligned: MSB first shifts left, LSB first puts the lanes at
  // their final position rcnt, so a finished word needs no alignment.
  wire [7:0] rsr_n  = lsb ? (rsr | ({4'd0, rdv} << rcnt[2:0]))
                          : ((rsr << sL) | {4'd0, rdv});
  wire [3:0] rcnt_n = rcnt + {1'b0, sL};
  wire [3:0] rxl8   = (rxlen == 3'd0) ? 4'd8 : {1'b0, rxlen};
  wire       r_done = take_b && (rcnt_n >= rxl8);
  // A partial word is pushed when the stream ends (master idle, device deselected).
  wire       r_fl   = !sv && !smp_e && (rcnt != 4'd0) && !act && !dl_any && !stb && !dsel_q && !pair_rx && !e3 && !e2r;
  // rtail: at an emode 3 frame end the unfinished word (with a bit taken in that clock) is pushed;
  // the FIFO entry is marked (bit 8, RXH bit 0) and its bit count kept in r_tln (RXN bits 6..4)
  wire       r_tl;
  wire [3:0] r_tlc  = take_b ? rcnt_n : rcnt;
  reg  [2:0] r_tln;
  assign rpv   = (take_b && (r_done || r_tl)) ? rsr_n : rsr;
  assign rpush = r_done || r_fl || r_tl;
  assign sb_v   = sym_rx && take_b && (s_l == 2'd0);
  assign sb     = nrz;
  assign s_sync = sym_rx && (!sym_rx_q || rflush);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin xr_q <= 1'b0; sym_rx_q <= 1'b0; r0_q <= 1'b0; end
    else begin xr_q <= rin[0] ^ rin[1]; sym_rx_q <= sym_rx && !clear; r0_q <= rin[0]; end

  // ------------------------------------------------------------------ edge timing (G5)
  // Page 1 (LEN bit 7) of sel 24..28: EDGE {emode[1:0], inv, 0, glitch[3:0]}, ECNT {scale[2:0],
  // n[4:0]}, MIDMIN, MIDWIN, ENDGAP. The watched lane is rxp. Each clock brings two samples of
  // it, ea (rising-edge synchronizer, older) and eb (falling-edge synchronizer, half a clock
  // newer), so edges are timed in half clocks (the b sample of a clock is time 2c + 1).
  // emode 1, edge interval sum: from the first edge, the half clocks to the n-th edge after it
  // (n = 0 counts as 32), shifted right by scale and saturated at 0xFFFF, go into the RX FIFO
  // as two words, low byte first; the next sum starts at the first edge after that clock.
  // emode 2, interval classification receive: an edge at least MIDMIN half clocks after the
  // last middle edge is the next middle edge, and the level after it is the bit (Manchester
  // style, any half-bit length); sooner edges are cell boundaries, and sooner than glitch they
  // are noise. Hunting, middle edges more than MIDWIN apart restart the count; after at least
  // n alternating bits the first repeated bit ends the sync and the next bits are data, put
  // into words of rxlen bits in the CTRL bit order. In data a middle edge later than MIDWIN, or
  // ENDGAP half clocks without an edge, ends the frame (an unfinished word is dropped) and
  // the unit hunts again. MIDMIN should be at least 2 (one middle edge per clock).
  wire [1:0]  page   = ADV ? {len[3], len[7]} : 2'd0;   // 0 table and LCFG, 1 edge settings, 2 sub-module window, 3 start pattern and quiet watch (G6)
  wire        pg     = (page == 2'd1);
  wire        pg2    = (page == 2'd2);
  // rbstop (CLKC bit 2) together with pair_tx (SLNK bit 2 in table mode) is not supported (4f,
  // director 2026-12-01): after a read-back loss lane txp is forced recessive (frc) while lane
  // txp + 1 follows the bit, so one bit start can move both lanes (F5 counterexample C5). The
  // write that would complete the pair is not taken, no bit of it, and sets cfg_late: CLKC with
  // rbstop while pair_tx is on, SLNK with pair_tx in table mode while rbstop is on, CTRL into
  // table mode with SLNK pair_tx while rbstop is on. A write that keeps or turns either off is
  // taken.
  wire rbp_clk  = wr_ok && (sel == R_CLK) && wdata[2] && pair_tx;
  wire rbp_slnk = wr_ok && pg2 && (sel == 5'd27) && wdata[2] && tbl && rbstop;
  wire rbp_ctrl = wr_ok && (sel == R_CTRL) && (wdata[6:5] == M_TBL) && !tbl && slnk[2] && rbstop;
  wire rbp_rej  = rbp_clk || rbp_slnk || rbp_ctrl;
  // Transmit stuffing together with pair_tx is set between frames: inside a frame (as ctrl_rej) a
  // write that turns pair_tx on while transmit stuffing is active (st_cfg) is not taken, no bit of
  // it, and sets cfg_late: SLNK with pair_tx in table mode, CTRL into table mode with SLNK pair_tx
  // (F5 counterexample: STUF on in a direct frame without pair_tx, then SLNK turning pair_tx on and
  // clearing seg1; the stuff bit after it moved both lanes). The STUF side is stuf_rej. A write that
  // keeps pair_tx as it is or turns it off is taken.
  wire stp_in   = on && ((act && !t_end) || t_bit);
  wire stp_slnk = wr_ok && pg2 && (sel == 5'd27) && stp_in && wdata[2] && tbl && !pair_tx && st_cfg;
  wire stp_ctrl = wr_ok && (sel == R_CTRL) && stp_in && wdata[7] && (wdata[6:5] == M_TBL) && !tbl && slnk[2] && st_cfg;
  wire stp_rej  = stp_slnk || stp_ctrl;
  // ADV 0 (the second Protocol Block) refuses the settings of functions it does not have and sets
  // cfg_late: the page bits of LEN (bits 7 and 3; its other bits are taken), the fine bit of CLKC
  // (bit 0, fine edges; its other bits are taken), the fine pins of FINIT_H (sel 30 bits 7..4;
  // finit[11:8] is taken) and ITAB0..3 and LCFG (sel 24..28, line mode: never taken). A refused bit
  // reads 0. A write that asks for none of them (0 in those bits) does not set cfg_late.
  wire adv0_rej = (ADV == 0) && wr_ok && (((sel == R_CLK) && wdata[0]) ||
                  ((sel == R_LEN) && (wdata[7] || wdata[3])) || ((sel == 5'd30) && (wdata[7:4] != 4'd0)) ||
                  ((sel[4:3] == 2'b11) && (sel[2:0] <= 3'd4) && (wdata != 8'd0)));
  wire slnk_we  = wr_ok && pg2 && (sel == 5'd27) && !rbp_slnk && !stp_slnk;
  always @(posedge clk or negedge rst_n)   // pdbl (above, next to the pair receive)
    if (!rst_n) pdbl <= 1'b0;
    else if (clear || (ADV == 0)) pdbl <= 1'b0;
    else if (p_dbl) pdbl <= 1'b1;
    else if (slnk_we && wdata[4]) pdbl <= 1'b0;
  reg  [7:0]  xidx;                    // page 2 sel 24 XIDX; sel 25 XDAT reads or writes x_rd / x_wd and steps it
  assign x_we  = wr_ok && pg2 && (sel == 5'd25);
  assign x_idx = xidx;
  assign x_wd  = wdata;
  wire        x_step = pg2 && (sel == 5'd25) && (wr_ok || rd_ok);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) xidx <= 8'd0;
    else if (clear || (ADV == 0)) xidx <= 8'd0;   // ADV 0: no page 2, held at 0
    else if (wr_ok && pg2 && sel == 5'd24) xidx <= wdata;
    else if (x_step) xidx <= xidx + 8'd1;
  // Page 3 (G6): start pattern and quiet watch. sel 24 SPVL, 25 {sp_on, 0, 0, 0, SPV[11:8]},
  // 26 SPML, 27 {0 x4, SPM[11:8]}, 28 QIET n.
  // Start pattern: with sp_on the RX pipeline puts every received bit group (after NRZI, before
  // destuffing; lane values as the word would take them) into a 12-bit history, newest at bit
  // 0; words are built only after the sample with (history ^ SPV) & SPM == 0, and that sample is
  // not data. The match is undone by an RX flush, a frame end (fr_end) and sp_on low.
  // Quiet watch: QIET n not 0 sets FLAG bit 7 (sticky, write 1 to clear) when lane rxp has kept
  // its level for n clocks in a row, inside or outside a frame. The count runs from the last
  // change or from the time QIET became non-zero (it is held at 0 while QIET is 0), whichever is
  // later; lowering QIET below the count sets the flag in the next clock. SPMH bit 4 (qpair) watches
  // lane rxp XOR lane rxp + 1 instead (a pair whose two lanes may change alternately); SPMH bit 5
  // (qarm1) counts only from the first change after QIET became non-zero (QUIET-PAIR, 11-26 re-map).
  wire        pg3 = (page == 2'd3);
  reg  [7:0]  spvl, spvh, spml, spmh, qiet;
  wire        sp_on = spvh[7];
  // SPVH bit 6 (se_on, 4b): in emode 2 and 3 the sync ends only on a repeated bit equal to SPVH
  // bit 5 (se_val); a repeat of the other value restarts the hunt. ADV 0 has no page 3.
  wire        se_on = (ADV != 0) && spvh[6], se_val = spvh[5];
  // SPVH bit 4 (sbad, 4b row 16): a frame with a stuffing error (FLAG serr's condition, sticky
  // from rx_start) gives crc_ok 0 whatever its CRC. ADV 0 has no page 3.
  wire        sbad  = (ADV != 0) && spvh[4];
  wire [11:0] spv = {spvh[3:0], spvl}, spm = {spmh[3:0], spml};
  reg  [11:0] sp_hist;
  reg         sp_m, q_last, qflag, q_armd;
  wire        qpair = spmh[4], qarm1 = spmh[5];
  wire        qevt  = (ADV != 0) && spmh[6];   // quiet event (B, 4b): ADV 0 has no page 3
  // SPMH bit 7 (rbw, 4b R-B): the receive writer writes every byte in its clock (a byte at an
  // even position as {byte, 0}), so an odd last byte needs no write after the frame end
  wire        rbw   = (ADV != 0) && spmh[7];
  wire        q_src = qpair ? (rin[0] ^ rin[1]) : rin[0];
  wire        q_go  = !qarm1 || q_armd;   // counting allowed
  reg  [7:0]  q_cnt;
  wire [11:0] sp_next = (sp_hist << sL) | {8'd0, rdv};
  wire        sp_hit  = sv && s_r && !sp_m && (((sp_next ^ spv) & spm) == 12'd0);
  assign sp_ok = !sp_on || sp_m;
  // Quiet event (SPMH bit 6, 4b B): in the clock the count reaches QIET (the flag rises at its
  // end), with the watched source at 0 and no frame in data, q_ev is 1 for that clock only; the
  // top level ends an armed receive on it with length 0 (a long low line, such as a bus reset).
  assign q_ev  = qevt && qiet != 8'd0 && q_go && ({1'b0, q_cnt} + 9'd1 == {1'b0, qiet}) &&
                 q_src == q_last && !q_src && !c_data;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      spvl <= 8'd0; spvh <= 8'd0; spml <= 8'd0; spmh <= 8'd0; qiet <= 8'd0;
    end else if (clear || (ADV == 0)) begin   // ADV 0: no page 3, held at 0
      spvl <= 8'd0; spvh <= 8'd0; spml <= 8'd0; spmh <= 8'd0; qiet <= 8'd0;
    end else if (wr_ok && pg3 && sel[4:3] == 2'b11)
      case (sel[2:0])
        3'd0: spvl <= wdata;
        3'd1: spvh <= wdata;
        3'd2: spml <= wdata;
        3'd3: spmh <= wdata;
        3'd4: qiet <= wdata;
        default: ;
      endcase
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin sp_hist <= 12'd0; sp_m <= 1'b0; q_last <= 1'b0; q_cnt <= 8'd0; qflag <= 1'b0; q_armd <= 1'b0; end
    else if (clear) begin sp_hist <= 12'd0; sp_m <= 1'b0; q_cnt <= 8'd0; qflag <= 1'b0; q_armd <= 1'b0; end
    else begin
      if (!sp_on || rflush || fr_end) begin sp_m <= 1'b0; sp_hist <= 12'd0; end
      else begin
        if (sv && s_r) sp_hist <= sp_next;
        if (sp_hit) sp_m <= 1'b1;
      end
      q_last <= q_src;
      q_armd <= (qiet == 8'd0) ? 1'b0 : (q_armd || q_src != q_last);
      q_cnt  <= (qiet == 8'd0 || q_src != q_last || !q_go) ? 8'd0 : (q_cnt == 8'hFF) ? 8'hFF : q_cnt + 8'd1;   // held at 0 while the watch is off
      if (wr_ok && sel == R_FLAG && wdata[7]) qflag <= 1'b0;
      else if (qiet != 8'd0 && q_go && {1'b0, q_cnt} + 9'd1 >= {1'b0, qiet} && q_src == q_last) qflag <= 1'b1;
    end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin slnk <= 4'd0; seg1_r <= 1'b0; end
    else if (clear || (ADV == 0)) begin slnk <= 4'd0; seg1_r <= 1'b0; end   // ADV 0: held at 0
    else if (slnk_we) begin slnk <= wdata[3:0]; seg1_r <= wdata[5]; end
  // dmis (SLNK bit 6): set when a direct frame ends before an RXW entry; a set wins over a
  // write 1 in the same clock, like pdbl; 0 (and read 0) while seg1 is 0
  always @(posedge clk or negedge rst_n)
    if (!rst_n) dmis <= 1'b0;
    else if (clear || (ADV == 0)) dmis <= 1'b0;
    else if (dt && d_miss) dmis <= 1'b1;
    else if (!seg1 || (slnk_we && wdata[6])) dmis <= 1'b0;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) lmod <= 4'd0;
    else if (clear || (ADV == 0)) lmod <= 4'd0;
    else if (wr_ok && pg2 && sel == 5'd26) lmod <= wdata[7:4];
  always @(posedge clk or negedge rst_n)
    if (!rst_n) lmodl <= 4'd0;
    else if (clear || (ADV == 0)) lmodl <= 4'd0;
    else if (wr_ok && pg2 && sel == 5'd26) lmodl <= wdata[3:0];
  reg  [7:0]  edgr, ecnt, midmin, midwin, endgap;
  wire [1:0]  emode  = edgr[7:6];
  wire        e_act  = on && (emode != 2'd0);
  assign rx_eok = e_act && emode[1];   // emode 2 or 3: the receive frame ends (fr_end, q_ev)
  wire [7:0]  fin_r  = rotr(pins_fin, rxp);
  wire        ea     = rin[0] ^ edgr[5];
  wire        eb     = fin_r[0] ^ edgr[5];
  reg         elast;                 // eb of the previous clock
  wire        e0     = ea ^ elast;   // an edge between the last b sample and this a sample
  wire        e1     = eb ^ ea;      // an edge between this a and b samples
  reg         e_on;                  // a sum is running
  reg  [4:0]  e_k;                   // edges counted after the first
  // half clocks H from the first edge to the last b sample, kept as H mod 2^scale (e_lo) and
  // floor(H / 2^scale) saturated at 0xFFFF (e_hs); a clock adds 2, or 1 when the sum ends at a
  reg  [6:0]  e_lo;
  reg  [15:0] e_hs;
  reg         e_push, e_hi;          // a word goes to the FIFO stage this clock; the high byte follows
  reg  [7:0]  e_word, e_hib;
  wire [5:0]  e_n    = (ecnt[4:0] == 5'd0) ? 6'd32 : {1'b0, ecnt[4:0]};
  wire        e_endA = e_on && e0 && ({1'b0, e_k} + 6'd1 == e_n);
  wire        e_endB = e_on && e1 && ({1'b0, e_k} + {5'd0, e0} + 6'd1 == e_n);
  wire        e_one  = !e_on && e0 && e1 && (e_n == 6'd1);   // first edge at a, the n-th at b
  wire        e_s0   = (ecnt[7:5] == 3'd0);
  wire [7:0]  e_unit = 8'd1 << ecnt[7:5];                     // 2^scale
  wire [1:0]  e_d    = e_endA ? 2'd1 : 2'd2;                  // half clocks added this clock
  wire [7:0]  e_tmp  = {1'b0, e_lo} + {6'd0, e_d};
  wire        e_cy   = !e_s0 && (e_tmp >= e_unit);           // scale >= 1: at most one carry
  wire [16:0] e_hn   = {1'b0, e_hs} + (e_s0 ? {15'd0, e_d} : {16'd0, e_cy});
  wire [15:0] e_hns  = e_hn[16] ? 16'hFFFF : e_hn[15:0];
  wire [6:0]  e_lon  = e_s0 ? 7'd0 : e_cy ? e_tmp[6:0] - e_unit[6:0] : e_tmp[6:0];
  wire [15:0] e_res  = e_one ? {15'd0, e_s0} : e_hns;        // e_one: H = 1
  reg  [7:0]  c_since;               // units (2^k half clocks) from the last middle edge to the a sample
  // Prescale (LMOD k): c_ps is the half clocks from that restart to the a sample, mod 2^k. With
  // k = 0 it is not used and c_since counts half clocks as before.
  reg  [6:0]  c_ps;
  wire        pk0    = (pk == 3'd0);
  wire [6:0]  pmask  = (7'd1 << pk) - 7'd1;
  wire        c_cyb  = pk0 || (c_ps == pmask);                         // the b sample starts a unit
  reg  [4:0]  c_alt;                 // alternating bits so far (hunting)
  reg         c_last;                // the last bit
  reg  [7:0]  c_sr;
  reg  [3:0]  c_cnt;
  wire [7:0]  c_s1   = (c_since == 8'hFF || !c_cyb) ? c_since : c_since + 8'd1;   // at the b sample
  wire        c_m0   = e0 && (c_since >= midmin);
  wire [7:0]  c_s1m  = c_m0 ? {7'd0, pk0} : c_s1;   // a restart at a: one half clock at b
  wire        c_m1   = e1 && (c_s1m >= midmin);
  wire        c_mid  = c_m0 || c_m1;
  wire        c_bit  = c_m1 ? eb : ea;
  assign e2_mid = c_mid;
  wire [7:0]  c_gap  = c_m1 ? c_s1m : c_since;
  wire        c_late = c_mid && (c_gap > midwin);
  wire        c_gl   = (e0 && !c_m0 && c_since < {4'd0, edgr[3:0]}) || (e1 && !c_m1 && c_s1m < {4'd0, edgr[3:0]});
  wire        c_quiet = !e0 && !e1 && (c_since >= endgap);
  // emode 3, edge-resynchronized sampling: a bit is one unit of the unit timer settings (DIVI
  // half clocks, 0 = 256, 1 = 2, plus the k/M fraction carry as on transmit), counted in half
  // clocks (rx_h) with its own fraction (rx_f). Every edge of the watched lane restarts the bit
  // at that sample with rx_h = 0 and rx_f = finit: the bits after an edge are DIVI half clocks
  // until the fraction carries (finit + j k >= M at bit j), so finit sets where the longer bits
  // fall (DIVI 8, k/M 1/3, finit 0: 8, 8, 9); the sample at rx_h = DIVI / 2 (whole half clocks)
  // gives the bit, the level of the lane.
  // Hunting and the frame end are those of emode 2 on these bits (ECNT n alternating bits then
  // a repeated one; ENDGAP half clocks without an edge, or a rule's rearm), without MIDMIN,
  // MIDWIN and glitch; the data bits go through the RX pipeline (NRZI, destuffing, words of
  // rxlen bits), and an unfinished word at the frame end is dropped.
  assign e3 = e_act && (emode == 2'd3);
  assign e3_d = seg1 && e3;
  assign e2r = (ADV != 0) && e_act && (emode == 2'd2) && rnrzi;
  // e3u2 (LMOD bit 5): a bit is two units, 2 x DIVI half clocks, sampled at DIVI half clocks (its
  // middle), the bit of the clocked mode with half-clock units (CLKC bit 1). rx_h9 is the tenth
  // bit of the half-clock count, used only with e3u2: without it the count and its wrap are
  // those of the 9-bit count before 4d.
  reg  [8:0]  rx_h;
  reg         rx_h9;
  reg  [11:0] rx_f;
  wire [9:0]  rx_hf  = e3u2 ? hn_base : {1'b0, hn_base[9:1]};   // DIVI / 2 (DIVI 0 = 256: 128, DIVI 1 = 2: 1)
  // The fraction changes only at a bit end or an edge, and a bit is at least two half clocks, so
  // at most one of the two samples of a clock ends a bit: the carry, the length and the next
  // fraction come once from rx_f (when the a sample restarted the bit, the b sample cannot end it).
  wire [12:0] rx_fs  = {1'b0, rx_f} - mk;
  wire        rx_cy  = fon && !rx_fs[12];
  wire [9:0]  rx_bl  = (e3u2 ? {hn_base[8:0], 1'b0} : hn_base) + {9'd0, rx_cy};   // DIVI half clocks (0 = 256, 1 = 2), x 2 with e3u2, + carry
  wire [11:0] rx_fn  = rx_cy ? rx_fs[11:0] : fon ? rx_f + divk : rx_f;
  // cy: this sample starts a unit of 2^k half clocks (always with k = 0); between, the count holds
  function [22:0] rx_step(input [9:0] h, input [11:0] fr, input ed, input cy);   // {sample, h, f}
    reg [9:0] h1;
    begin
      h1 = e3u2 ? h + 10'd1 : {1'b0, h[8:0] + 9'd1};
      if (ed) rx_step = {1'b0, 10'd0, finit};
      else if (!cy) rx_step = {1'b0, h, fr};
      else if (h1 >= rx_bl) rx_step = {1'b0, 10'd0, rx_fn};
      else rx_step = {h1 == rx_hf, h1, fr};
    end
  endfunction
  wire [22:0] rx_a = rx_step({e3u2 && rx_h9, rx_h}, rx_f, e0, pk0 || (c_ps == 7'd0));
  wire [22:0] rx_b = rx_step(rx_a[21:12], rx_a[11:0], e1, e0 ? pk0 : c_cyb);
  assign ev3 = e3 && (rx_a[22] || rx_b[22]);
  assign v3  = rx_b[22] ? eb : ea;
  // vln (LMOD bit 4): lane rxp + 2, sampled with the bit (the same a or b sample), says whether
  // the bit belongs to a frame. A bit is data while the lane is 1 at it or at the bit before; two
  // bits in a row at 0 end the frame (ENDGAP is not used). The sync ends only at a bit with the
  // lane at 1, and after a frame that ended otherwise (a rule's rearm) not before such an end.
  wire        v_ln   = rx_b[22] ? fin_r[2] : rin[2];
  reg         v_prev, c_wait;
  wire        v_lo2  = vln && ev3 && !v_ln && !v_prev;
  // the valid-low stop acts one clock later (v_lo2_q: the receive sample path does not reach the
  // frame end, fr_end and the core in one clock); the samples of the clock of v_lo2 and of the next
  // clock are not data
  reg         v_lo2_q;
  wire        v_hold = vln && (!v_ln || c_wait);   // hunting: the sync may not end at this bit
  wire        h_mid  = e3 ? ev3 : c_mid;     // hunting: a bit
  wire        h_bit  = e3 ? v3 : c_bit;
  wire        h_late = !e3 && c_late;
  wire        h_gl   = !e3 && c_gl;
  wire        h_r0   = e3 ? e0 : c_m0;       // c_since restarts at an edge (emode 3) or a middle edge
  wire        h_r1   = e3 ? e1 : c_m1;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin rx_h <= 9'd0; rx_h9 <= 1'b0; rx_f <= 12'd0; end
    else if (clear || !e3) begin rx_h <= 9'd0; rx_h9 <= 1'b0; rx_f <= finit; end
    else begin rx_h <= rx_b[20:12]; rx_h9 <= rx_b[21]; rx_f <= rx_b[11:0]; end
  wire [3:0]  c_cnt1 = c_cnt + 4'd1;
  // next c_since and c_ps: a restart at b leaves one half clock to the next a sample, at a two;
  // otherwise two more half clocks; c_since saturates at 255
  wire        c_rs   = h_r0 || h_r1;
  wire [7:0]  c_psum = {1'b0, (c_rs || pk0) ? 7'd0 : c_ps} + (h_r1 ? 8'd1 : 8'd2);
  wire [7:0]  c_inc  = c_psum >> pk;
  wire [8:0]  c_nx   = {1'b0, c_rs ? 8'd0 : c_since} + {1'b0, c_inc};
  // A rearm from the frame rules ends the frame one clock later (fr_rq): fr_end goes to the rules'
  // rf_end, and the rules give a rearm in their rf_end clock, so taking fr_rearm here in the same
  // clock was a combinational loop (2050ed26 to 8101a224; tools/loop_check.py).
  reg         fr_rq;
  // EDGE bit 4 (eend, 4b A1): the lane rule's report event (fr_lev, which does not depend on
  // fr_end) also ends the frame in its own clock, one clock before a rearm would (fr_rq).
  wire        eend   = (ADV != 0) && edgr[4];
  wire        c_stop = h_late || (c_quiet && !vln) || fr_rq || (eend && fr_lev) || v_lo2_q;
  wire        c_end  = e_act && emode[1] && c_data && c_stop;   // the frame ends (or a rule rearmed)
  assign r_tl = rtail && (e3 || e2r) && c_end && !fb_rx && !sym_rx && !r_done && (r_tlc != 4'd0);
  // SLNK bit 7 (cviol, 4d+): a receive code violation inside an EDGE frame (c_data): in emode 2 a
  // late middle edge (past MIDWIN, it also ends the frame) or a glitch edge (EDGE bits 3..0); in
  // emode 3 an edge less than glitch units after the edge before. Sticky; write 1 to clear.
  wire [7:0]  c_glt  = {4'd0, edgr[3:0]};
  wire        c_v3   = (e0 && c_since < c_glt) || (e1 && (e0 ? {7'd0, pk0} : c_s1) < c_glt);
  wire        c_viol = (ADV != 0) && e_act && c_data && !v_lo2_q && (e3 ? c_v3 : (emode == 2'd2) && (c_late || c_gl));
  reg         cviol;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) cviol <= 1'b0;
    else if (clear || (ADV == 0)) cviol <= 1'b0;
    else if (c_viol) cviol <= 1'b1;
    else if (slnk_we && wdata[7]) cviol <= 1'b0;
  assign fr_now = eend;
  reg         c_data_q;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin c_data_q <= 1'b0; fr_rq <= 1'b0; end
    else begin c_data_q <= c_data; fr_rq <= fr_rearm && !clear; end
  assign fr_start = emode[1] ? (c_data && !c_data_q) : (emode == 2'd0) && (start_m || d_start);
  assign fr_end   = emode[1] ? c_end : (emode == 2'd0) && act && t_end;
  assign fr_ln    = {rin[1], rin[0]} ^ {2{edgr[5]}};
  wire [7:0]  c_srn  = lsb ? (c_sr | ({7'd0, c_bit} << c_cnt[2:0])) : {c_sr[6:0], c_bit};
  // page 1 settings: hart writes of sel 24..28 while LEN bit 7 is set (ADV 0: held at 0, see adv0_rej)
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      edgr <= 8'd0; ecnt <= 8'd0; midmin <= 8'd0; midwin <= 8'd0; endgap <= 8'd0;
    end else if (clear || (ADV == 0)) begin
      edgr <= 8'd0; ecnt <= 8'd0; midmin <= 8'd0; midwin <= 8'd0; endgap <= 8'd0;
    end else if (wr_ok && pg && sel[4:3] == 2'b11)
      case (sel[2:0])
        3'd0: edgr   <= wdata;
        3'd1: ecnt   <= wdata;
        3'd2: midmin <= wdata;
        3'd3: midwin <= wdata;
        3'd4: endgap <= wdata;
        default: ;
      endcase

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      elast <= 1'b0; e_on <= 1'b0; e_k <= 5'd0; e_lo <= 7'd0; e_hs <= 16'd0;
      e_push <= 1'b0; e_hi <= 1'b0; e_word <= 8'd0; e_hib <= 8'd0;
      c_since <= 8'hFF; c_data <= 1'b0; c_alt <= 5'd0; c_last <= 1'b0; c_sr <= 8'd0; c_cnt <= 4'd0;
      v_prev <= 1'b0; c_wait <= 1'b0; c_ps <= 7'd0; v_lo2_q <= 1'b0;
    end else begin
      elast  <= eb;
      e_push <= 1'b0;
      // emode 2
      if (clear || !e_act || !emode[1]) begin
        c_since <= 8'hFF; c_data <= 1'b0; c_alt <= 5'd0; c_sr <= 8'd0; c_cnt <= 4'd0;
        v_prev <= 1'b0; c_wait <= 1'b0; c_ps <= 7'd0; v_lo2_q <= 1'b0;
      end else begin
        if (ev3) v_prev <= v_ln;
        v_lo2_q <= v_lo2 && c_data;
        if (v_lo2) c_wait <= 1'b0;
        else if (c_data && c_stop && !v_lo2_q) c_wait <= vln;
        c_since <= c_nx[8] ? 8'hFF : c_nx[7:0];
        c_ps    <= c_psum[6:0] & pmask;
        if (!c_data) begin
          if (h_mid) begin
            c_last <= h_bit;
            if (h_late) c_alt <= 5'd1;
            else if (h_bit != c_last) c_alt <= (c_alt == 5'd31) ? 5'd31 : c_alt + 5'd1;
            else if (c_alt >= ecnt[4:0] && (!se_on || h_bit == se_val) && !v_hold) begin c_data <= 1'b1; c_sr <= 8'd0; c_cnt <= 4'd0; end
            else c_alt <= 5'd0;
          end else if (h_gl) c_alt <= 5'd0;
        end else if (c_stop) begin
          c_data <= 1'b0; c_alt <= 5'd0; c_sr <= 8'd0; c_cnt <= 4'd0;
        end else if (c_mid && !e3) begin
          if (c_cnt1 >= rxl8) begin
            e_push <= 1'b1; e_word <= c_srn; c_sr <= 8'd0; c_cnt <= 4'd0;
          end else begin
            c_sr <= c_srn; c_cnt <= c_cnt1;
          end
        end
      end
      // emode 1
      if (clear || !e_act || emode != 2'd1) begin
        e_on <= 1'b0; e_k <= 5'd0; e_lo <= 7'd0; e_hs <= 16'd0; e_hi <= 1'b0;
      end else if (e_hi) begin
        e_push <= 1'b1; e_word <= e_hib; e_hi <= 1'b0;
      end else if (e_endA || e_endB || e_one) begin
        e_push <= 1'b1; e_word <= e_res[7:0]; e_hib <= e_res[15:8]; e_hi <= 1'b1;
        e_on <= 1'b0; e_k <= 5'd0; e_lo <= 7'd0; e_hs <= 16'd0;
      end else if (e_on) begin
        e_lo <= e_lon; e_hs <= e_hns;
        e_k <= e_k + {4'd0, e0} + {4'd0, e1};
      end else if (e0 || e1) begin
        e_on <= 1'b1;
        e_lo <= (e0 && !e_s0) ? 7'd1 : 7'd0;   // H = 1 when the first edge is at a
        e_hs <= (e0 && e_s0) ? 16'd1 : 16'd0;
        e_k  <= {4'd0, e0 && e1};
      end
    end

  // ------------------------------------------------------------------ registers
  integer j;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ctrl <= 8'd0; pins <= 8'd0; pin2 <= 8'd0; clkc <= 8'd0; divi <= 8'd0; divk_l <= 8'd0;
      divm_l <= 8'd0; divh <= 8'd0; w00 <= 8'd0; w01 <= 8'd0; w10 <= 8'd0; w11 <= 8'd0;
      lvl <= 8'd0; len <= 8'd0; stuf <= 8'd0; smpr <= 8'd0; finit <= 12'd0; fsel <= 4'd0;
    end else if (clear) begin
      ctrl <= 8'd0; pins <= 8'd0; pin2 <= 8'd0; clkc <= 8'd0; divi <= 8'd0; divk_l <= 8'd0;
      divm_l <= 8'd0; divh <= 8'd0; w00 <= 8'd0; w01 <= 8'd0; w10 <= 8'd0; w11 <= 8'd0;
      lvl <= 8'd0; len <= 8'd0; stuf <= 8'd0; smpr <= 8'd0; finit <= 12'd0; fsel <= 4'd0;
    end else begin
      if (wr_ok)
      case (sel)
        R_CTRL: if (!ctrl_rej && !rbp_ctrl && !stp_ctrl) ctrl <= wdata;
        R_PINS: pins   <= wdata;
        R_PIN2: pin2   <= wdata;
        R_CLK:  if (!rbp_clk) clkc <= (ADV != 0) ? wdata : (wdata & 8'hFE);   // ADV 0: no fine bit
        R_DIVI: divi   <= wdata;
        R_DIVK: divk_l <= wdata;
        R_DIVM: divm_l <= wdata;
        R_DIVH: divh   <= wdata;
        R_W00:  w00    <= wdata;
        R_W01:  w01    <= wdata;
        R_W10:  w10    <= wdata;
        R_W11:  w11    <= wdata;
        R_LVL:  lvl    <= wdata;
        R_LEN:  len    <= ADV ? wdata : (wdata & 8'h77);   // ADV 0: no page bits
        R_STUF: if (!stuf_rej) stuf <= wdata;
        R_SMP:  smpr   <= wdata;
        5'd29:  finit[7:0]  <= wdata;
        5'd30:  begin finit[11:8] <= wdata[3:0]; fsel <= ADV ? wdata[7:4] : 4'd0; end   // ADV 0: no fine pins
        default: ;
      endcase
      // a new owner starts on page 0 (it wins over a LEN write of the old owner in that clock)
      if (page_clr) begin len[7] <= 1'b0; len[3] <= 1'b0; end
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
  assign fr_v = rp_v;
  assign fr_d = rp_d;
  // place of the word in the frame: 0 for the first word after fr_start, +1 per word
  always @(posedge clk or negedge rst_n)
    if (!rst_n) fr_idx <= 11'd0;
    else if (clear || fr_start) fr_idx <= 11'd0;
    else if (rp_v && fr_idx != 11'h7FF) fr_idx <= fr_idx + 11'd1;
  wire [9:0]  r_tail   = {rqhv[2*rtp +: 2], rqv[8*rtp +: 8]};
  wire        rmerge   = rpt && rp_v && !fb_rx && !fr_drop && !rempty && ({rp_h, rp_d} == r_tail) &&
                         (rr_t != 4'd15) && !(rpop_e && rqc == 1);   // not into an entry leaving now
  wire rpush_ok = rp_v && rspace && !fb_rx && !fr_drop && !rmerge;   // a frame rule drops the rest of the frame
  // SNAP: the value an RXN read took; snap_v 0 after reset, clear, an RX flush and an RXN read
  // of an empty FIFO
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin snap <= 10'd0; snap_v <= 1'b0; end
    else if (clear || rflush) begin snap <= 10'd0; snap_v <= 1'b0; end
    else if (rxn_pop) begin snap <= {rhead_h, rhead}; snap_v <= 1'b1; end
    else if (rxn_rd) snap_v <= 1'b0;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      rqv <= {8*RXD{1'b0}}; rqhv <= {2*RXD{1'b0}};
      rwp <= {RXP{1'b0}}; rrp <= {RXP{1'b0}}; rqc <= {RXC{1'b0}}; rrv <= {4*RXD{1'b0}};
    end else if (clear || rflush) begin
      rwp <= {RXP{1'b0}}; rrp <= {RXP{1'b0}}; rqc <= {RXC{1'b0}}; rrv <= {4*RXD{1'b0}};
    end else begin
      if (rxn_pop)   // the whole entry leaves: its repeats go with it
        rrv[4*rrp +: 4] <= 4'd0;
      if (rpush_ok) begin
        rqv[8*rwp +: 8] <= rp_d; rqhv[2*rwp +: 2] <= rp_h; rrv[4*rwp +: 4] <= 4'd0;
        rwp <= rwp_n;
      end
      // a repeat taken by a read and one added by rmerge to the same entry (one entry held)
      // cancel
      if (rmerge && !(rpop && !rpop_e && rqc == 1))
        rrv[4*rtp +: 4] <= rr_t + 4'd1;
      if (rpop && !rpop_e && !(rmerge && rqc == 1))
        rrv[4*rrp +: 4] <= rr_h - 4'd1;
      if (rpop_e) rrp <= rrp_n;
      if (rpush_ok && !rpop_e) rqc <= rqc + 1'b1;
      if (rpop_e && !rpush_ok) rqc <= rqc - 1'b1;
    end
  end

  // Engine, unit timer, strobes, RX, flags
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      act <= 1'b0; ph <= 1'b0; cst <= 1'b0; wdrv <= 1'b1; wkind <= 2'd0; wl <= 2'd0; wn <= 4'd0;
      cur <= 4'd0; dlevel <= 1'b0; tsr <= 8'd0; tleft <= 4'd0; rrep <= 8'd0; run <= 4'd0;
      rlast <= 1'b0; ucnt <= 9'd0; facc <= 12'd0; mk <= 13'd0; fon <= 1'b0; scnt <= 8'd0;
      ulast <= 1'b0; slast <= 1'b0; tflush <= 1'b0; pre <= 1'b0; wcfg_q <= 1'b0; one_seg <= 1'b0; rx_idle_q <= 1'b0; xc <= 1'b0;
      dsel_q <= 1'b0; dfirst <= 1'b0; ck_q <= 1'b0; wr_q <= 1'b0; sel_r <= 1'b0; ck_in <= 1'b0;
      nb_ok <= 1'b0; nb_drv <= 1'b0; nb_cur <= 4'd0; nb_wl <= 2'd0; nb_kind <= 2'd0;
      nb_pop <= 1'b0; nbp_tsr <= 8'd0; nbp_tleft <= 4'd0; dir_f <= 1'b0; sf <= 1'b0;
      dlv <= 3'd0; dlr <= 3'd0; dlc <= 3'd0; dll <= 6'd0;
      stb <= 1'b0; stb_r <= 1'b0; stb_c <= 1'b0; stb_l <= 2'd0;
      sv <= 1'b0; s_r <= 1'b0; s_c <= 1'b0; s_l <= 2'd0; s_v <= 4'd0;
      rsr <= 8'd0; rcnt <= 4'd0; rrun <= 4'd0; rlb <= 1'b0; rprev <= 1'b0;
      rp_v <= 1'b0; rp_d <= 8'd0; rp_h <= 2'd0; r_tln <= 3'd0;
      under <= 1'b0; over <= 1'b0; lost <= 1'b0; serr <= 1'b0; fend <= 1'b0; flev <= 1'b0; f_serr <= 1'b0;
    end else if (clear) begin
      act <= 1'b0; ph <= 1'b0; cst <= 1'b0; wdrv <= 1'b1; tleft <= 4'd0; rrep <= 8'd0;
      run <= 4'd0; dlevel <= 1'b0; ucnt <= 9'd0; facc <= 12'd0; scnt <= 8'd0;
      ulast <= 1'b0; slast <= 1'b0; tflush <= 1'b0; pre <= 1'b0; wcfg_q <= 1'b0; one_seg <= 1'b0; rx_idle_q <= 1'b0; xc <= 1'b0;
      dsel_q <= 1'b0; dfirst <= 1'b0; wr_q <= 1'b0; nb_ok <= 1'b0; dir_f <= 1'b0; sf <= 1'b0;
      dlv <= 3'd0; stb <= 1'b0; sv <= 1'b0; rsr <= 8'd0; rcnt <= 4'd0; rrun <= 4'd0;
      rp_v <= 1'b0;
      under <= 1'b0; over <= 1'b0; lost <= 1'b0; serr <= 1'b0; fend <= 1'b0; flev <= 1'b0; f_serr <= 1'b0;
    end else begin
      wr_q   <= wr_ok;
      tflush <= tflush_w;
      wcfg_q <= wr_ok && !tx_wsel;
      if (t_bit) one_seg <= one_seg_n;
      else if (t_end) one_seg <= 1'b0;
      pre    <= pre_set || (pre && rel_idle && lead1 && mst && !act && go && !start_m);
      rx_idle_q <= rx_idle && !act;
      ck_q  <= ck_in;
      ck_in <= pins_pre[ckp];
      sel_r <= !pins_pre[selp];
      mk   <= {1'b0, divm} - {1'b0, divk};
      fon  <= (divk != 12'd0) && (divk < divm);
      nb_ok  <= tflush ? 1'b0 : (dt ? nn_ok : nx_ok);
      nb_cur <= dt ? nn_cur : nx_cur;
      nb_kind <= dt ? nn_kind : nx_kind;
      nb_drv <= dt ? 1'b1 : nx_drv;
      nb_wl  <= dt ? nn_wl : nx_wl;
      nb_pop <= dt ? nn_pop : nx_pop;
      nbp_tsr   <= dt ? nn_tsr : nx_tsr;
      nbp_tleft <= dt ? nn_tleft : nx_tleft;
      // latched for the frame: a raw or RXW bit inside it (dir 0 for that bit only) does not end
      // direct shifting, so the data after it is one clock a bit again. In a frame that started
      // with seg1 (sf), a bit-time setting write that makes d_cfg true (e.g. DIVI 1) switches to
      // direct shifting at the next bit start without ending the frame (a rate change that keeps
      // the line, 31.5a); a seg1 write inside a frame still acts at the next frame.
      dir_f  <= act ? (seg1 && (dir_f || (d_cfg && sf))) : (seg1 && d_cfg && nb_ok);
      sf     <= act ? (sf && seg1) : seg1;

      // bits: load, segment 1, end
      if (t_bit) begin
        act    <= 1'b1;
        ph     <= 1'b0;
        cur    <= nb_cur;
        wdrv   <= nb_drv;
        wl     <= nb_wl;
        // direct: what is left after the bit shown is nbp (the peek's state is one bit behind)
        cst    <= dt ? 1'b0 : nx_st;
        wkind  <= dt ? nb_kind : nx_kind;
        wn     <= nx_wn;
        tsr    <= dt ? nbp_tsr : nx_tsr;
        tleft  <= dt ? nbp_tleft : nx_tleft;
        rrep   <= dt ? 8'd0 : nx_rrep;
        run    <= (act && st_on) ? run_a : 4'd0;
        rlast  <= b0;
        scnt   <= tbl ? (nb_one ? w10 : w00) : 8'd1;
        slast  <= tbl ? ((nb_one ? w10 : w00) == 8'd1) : 1'b1;
        // a raw entry: the table code goes on from the lane 0 value it puts on the pin
        dlevel <= (nb_kind == K_RAW) ? nb_cur[0] : o_lev;
      end else if (t_end) begin
        // also wins over a segment change in the same clock (a TX flush)
        act    <= 1'b0;
        ph     <= 1'b0;
        dlevel <= didle_p;
      end else if (m_seg1) begin
        ph     <= 1'b1;
        scnt   <= tbl ? (cu_one ? w11 : w01) : 8'd1;
        slast  <= tbl ? ((cu_one ? w11 : w01) == 8'd1) : 1'b1;
        dlevel <= o_lev;
      end else if (utick) begin
        scnt  <= scnt - 8'd1;
        slast <= (scnt == 8'd2);
      end
      if (m_stop && frame) under <= 1'b1;
      if (d_stop && frame) under <= 1'b1;

      // unit timer: starts with the frame, runs while a word or a strobe is pending
      if (t_ini) begin
        // Unit u lasts N + floor((f + u k) / M) - floor((f + (u - 1) k) / M) clocks, from
        // u = 1, with f = finit (below M): with f = 0 the first unit has no carry (k < M).
        ucnt  <= {divi == 8'd0, divi};
        ulast <= (divi == 8'd1);
        xc    <= f0_c;
        facc  <= !fon ? 12'd0 : f0_c ? f0_sub[11:0] : f0_add[11:0];
      end else if (utick) begin
        // the next unit is N clocks, plus one at its end when the fraction carries
        ucnt  <= {divi == 8'd0, divi};
        ulast <= (divi == 8'd1);
        xc    <= acc_rs ? f0_c : f_c;
        if (fon) facc <= acc_rs ? (f0_c ? f0_sub[11:0] : f0_add[11:0]) : f_c ? f_sub[11:0] : f_add[11:0];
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
        if (pair_rx) begin
          s_r <= 1'b1;
          s_c <= 1'b0;
          s_l <= 2'd0;
        end else if (e3) begin
          // llan: the lanes of CTRL.lanes from the same sample as the bit (inv is not applied)
          s_v <= llan ? (rx_b[22] ? fin_r[3:0] : rin[3:0]) : {3'd0, v3};
          s_r <= c_data && !c_end && !v_lo2 && !v_lo2_q;   // the bit that ends the sync is not data, nor a bit taken as the frame ends
          s_c <= 1'b0;
          s_l <= llan ? lanes : 2'd0;
        end else if (e2r) begin
          // the level after the middle edge (as the emode 2 word bits); the sync bits are not data
          s_v <= {3'd0, c_bit};
          s_r <= c_data && !c_end;
          s_c <= 1'b0;
          s_l <= 2'd0;
        end else if (stb) begin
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
      if ((start_m || d_start) && !pair_rx && !e3_d) begin
        rsr <= 8'd0; rcnt <= 4'd0; rrun <= 4'd0; rlb <= 1'b0; rprev <= didle;
      end else begin
        if (sv && (s_r || e3 || e2r)) begin   // emode 3 (and 2 with rnrzi): NRZI and the stuffing run also follow the sync bits
          rprev <= s_v[0];
          if (ds_on) begin
            rrun <= rrun_a;
            rlb  <= nrz;
          end
          if (st_bad && s_r) serr <= 1'b1;
          if (st_bad && s_r) f_serr <= 1'b1;
        end
        if (r_done || r_fl || ((e3 || e2r) && c_end)) begin   // emode 3: an unfinished word at the end is dropped (or pushed by rtail)
          rsr  <= 8'd0;
          rcnt <= 4'd0;
        end else if (take_b) begin
          rsr  <= rsr_n;
          rcnt <= rcnt_n;
        end
      end
      if (sv && s_c && !s_v[0]) lost <= 1'b1;
      if (rx_start && fb_rx) f_serr <= 1'b0;   // a new frame (after the set above: it wins)
      // RX stage 3: the word goes into the FIFO, or is dropped and recorded
      rp_v <= (sym_rx ? sy_v : (e_act && !e3 && !e2r) ? e_push : rpush) && !rflush;
      rp_d <= sym_rx ? sy_d[7:0] : (e_act && !e3 && !e2r) ? e_word : rpv;
      rp_h <= sym_rx ? sy_d[9:8] : {1'b0, r_tl};
      if (r_tl) r_tln <= r_tlc[2:0];
      if (rp_v && !rspace && !fb_rx && !fr_drop && !rmerge) over <= 1'b1;
      if (rflush) begin
        rsr <= 8'd0; rcnt <= 4'd0;
      end

      // flags: write 1 to clear
      if (wr_ok && sel == R_FLAG) begin
        if (wdata[3]) under <= 1'b0;
        if (wdata[2]) over  <= 1'b0;
        if (wdata[1]) lost  <= 1'b0;
        if (wdata[0]) serr  <= 1'b0;
        if (wdata[5]) fend  <= 1'b0;
        if (wdata[6]) flev  <= 1'b0;
      end
      if (c_end) fend <= 1'b1;   // an end in the clock of a clear write is kept
      if (fr_lev) flev <= 1'b1;
    end
  end

  // ------------------------------------------------------------------ read port
  wire [7:0] stat = {act, idle, tfull, tempty, rfull, rempty, dsel_q, c_data};   // bit 0: emode 2 frame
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
      5'd29:  rdata = pg2 ? {rempty, (rtail && rhead_h[0] && !sym_rx) ? r_tln : 3'd0, rr_h} : finit[7:0];
      5'd30:  rdata = pg2 ? snap[7:0] : {fsel, finit[11:8]};
      R_RXD:  rdata = rhead;
      R_STAT, R_SYNC: rdata = stat;
      R_FLAG: rdata = {qflag, flev, fend, cfg_late, under, over, lost, serr};
      5'd24:  rdata = pg ? edgr   : pg2 ? xidx : pg3 ? spvl : itab[7:0];
      5'd25:  rdata = pg ? ecnt   : pg2 ? x_rd : pg3 ? spvh : itab[15:8];
      5'd26:  rdata = pg ? midmin : pg2 ? {lmod, fr_hit} : pg3 ? spml : itab[23:16];
      5'd27:  rdata = pg ? midwin : pg2 ? {cviol, dmis && seg1, seg1, pdbl, slnk} : pg3 ? spmh : itab[31:24];
      5'd28:  rdata = pg ? endgap : pg2 ? {6'd0, rhead_h} : pg3 ? qiet : lcfg;
      5'd31:  rdata = pg2 ? {snap_v, 5'd0, snap[9:8]} : {1'b0, rqc5[4], tcnt, rqc5[3:0]};
      default: rdata = {1'b0, rqc5[4], tcnt, rqc5[3:0]};   // tx count stays at bits 5..4
    endcase
  end

`ifdef FORMAL
  assign dbg_on       = on;
  assign dbg_hodd     = hodd;
  assign dbg_hmf      = hm_f;
  assign dbg_hmc      = hm;      // CLKC bit 1 as written
  assign dbg_hlo      = hlo;
  assign dbg_act      = act;
  assign dbg_trun     = trun;
  assign dbg_start    = t_ini;     // the unit timer is loaded (a frame start or a switch to master)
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
  assign dbg_rq       = rqv;
  assign dbg_rpush    = rp_v;
  assign dbg_rpush_ok = rpush_ok;
  assign dbg_rpop     = rpop;
  assign dbg_rr       = rrv;
  assign dbg_rmerge   = rmerge;
  assign dbg_pdbl     = pdbl;
  assign dbg_pdbl_e   = p_dbl;
  assign dbg_rpv      = rp_d;
  assign dbg_rhead    = rhead;
  assign dbg_rxn_pop  = rxn_pop;
  assign dbg_rxn_rd   = rxn_rd;
  assign dbg_snap     = snap;
  assign dbg_snap_v   = snap_v;
  assign dbg_rhead_h  = rhead_h;
  assign dbg_over     = over;
  assign dbg_dsh      = {seg1, dir_f, dt, nb_ok, cst, nb_pop};
  assign dbg_nbpl     = nbp_tleft;
`endif


  // ================================================================== line mode
  // A frame keeps its settings: writes are taken only between frames (see the header).
  wire        cfg_ok = cfg_we && !fb_go && !fb_busy && !cfg_hold;
  wire        hl_we  = wr_ok && (ADV != 0) && (page == 2'd0) && (sel[4:3] == 2'b11) && (sel[2:0] <= 3'd4);   // hart sel 24..28, page 0 (ADV 0: adv0_rej)
  wire        hl_ok  = hl_we && !fb_go && !fb_busy && !cfg_hold;
  wire        t2_we  = wr_ok && (ADV != 0) && pg2 && (sel == 5'd28);   // TAIL2, by the same rule
  wire        t2_ok  = t2_we && !fb_go && !fb_busy && !cfg_hold;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) cfg_late <= 1'b0;
    else if (clear) cfg_late <= 1'b0;
    else if ((cfg_we && !cfg_ok) || (hl_we && !hl_ok) || (t2_we && !t2_ok) || ctrl_rej || rbp_rej || stuf_rej || stp_rej || st_sup || adv0_rej) cfg_late <= 1'b1;
    else if (cfg_ok && cfg_sel == 4'd15) cfg_late <= 1'b0;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      lcfg <= 8'd0; crcw <= 8'd0; txbase <= 8'd0; pres <= 8'd0; pre_b <= 8'd0; pre_last <= 8'd0; tail <= 8'd0;
      cpoly <= 32'd0; cres <= 32'd0; itab <= 32'd0; tail2 <= 8'd0;
    end else if (clear) begin
      lcfg <= 8'd0; crcw <= 8'd0; txbase <= 8'd0; pres <= 8'd0; pre_b <= 8'd0; pre_last <= 8'd0; tail <= 8'd0;
      cpoly <= 32'd0; cres <= 32'd0; itab <= 32'd0; tail2 <= 8'd0;
    end else begin
      if (t2_ok) tail2 <= wdata;
      if (ADV == 0) tail2 <= 8'd0;   // no page 2: held at 0
      if (hl_ok)
        case (sel[2:0])
          3'd0: itab[7:0]   <= wdata;
          3'd1: itab[15:8]  <= wdata;
          3'd2: itab[23:16] <= wdata;
          3'd3: itab[31:24] <= wdata;
          default: lcfg     <= wdata;
        endcase
      if (cfg_ok)
      case (cfg_sel)
        4'd0:  lcfg  <= cfg_d;
        4'd1:  crcw  <= cfg_d;
        4'd2:  cpoly[7:0]   <= cfg_d;
        4'd3:  cpoly[15:8]  <= cfg_d;
        4'd4:  cpoly[23:16] <= cfg_d;
        4'd5:  cpoly[31:24] <= cfg_d;
        4'd6:  cres[7:0]    <= cfg_d;
        4'd7:  cres[15:8]   <= cfg_d;
        4'd8:  cres[23:16]  <= cfg_d;
        4'd9:  cres[31:24]  <= cfg_d;
        4'd10: txbase <= cfg_d;
        4'd11: pres   <= cfg_d;
        4'd12: pre_b  <= cfg_d;
        4'd13: pre_last <= cfg_d;
        4'd14: tail     <= cfg_d;
        default: ;
      endcase
    end
  end

  // CRC absorber: one byte at a time, four bits a clock in line order, the first four in the clock
  // that takes the byte, so a byte is absorbed in two clocks (31.5 B2: at least twice the fastest
  // line rate, 2 lanes at one bit a clock = a byte every 4 clocks)
  reg  [31:0] crc;
  reg  [7:0]  cab;            // bits still to absorb, next one at cab[0]
  reg  [2:0]  cac;            // nibbles left (0: free)
  wire        ca_free = (cac == 3'd0);
  function [31:0] adv(input [31:0] c, input b, input [31:0] p);
    adv = (c >> 1) ^ ((c[0] ^ b) ? p : 32'd0);
  endfunction
  function [31:0] adv4(input [31:0] c, input [3:0] b, input [31:0] p);
    adv4 = adv(adv(adv(adv(c, b[0], p), b[1], p), b[2], p), b[3], p);
  endfunction
  // line order of a byte: LSB first as it is, MSB first reversed
  function [7:0] lorder(input [7:0] v);
    lorder = lsb ? v : {v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7]};
  endfunction
  wire [31:0] crc_th = ~(32'hFFFF_FFFE << crcw[4:0]);
  // crc_fin: the CRC of every byte taken, with the second nibble of the last byte counted while
  // it is still in the absorber (cac is 0 or 1). A receive end can come in the clock after the
  // last byte in the modes that end a frame in the clock of the end condition (eend, EDGE emode 3
  // with bits of one clock ended by ENDGAP, emode 2 with a late middle edge; test_su_linemode_rx_crc_1clk,
  // _rx_crc_e2_end_fast), so crc_ok always compares crc_fin; with cac 0 it is crc, as before.
  wire [31:0] crc_fin = ca_free ? crc : adv4(crc, cab[3:0], cpoly);
  assign crc_ok = (crc_fin == cres) && !(sbad && f_serr);

  // transmit feeder: 0 idle, 1 prefix copies, 2 prefix last, 3 buffer bytes, 4 CRC entries,
  // 5 the immediate byte, 6 the tail entry (tail[7]), 7 the second tail entry (TAIL2)
  reg  [2:0]  fst;
  reg  [3:0]  fpre;
  reg  [7:0]  fleft, fpos;
  reg  [5:0]  cbits;          // CRC bits still to send
  // busy from fb_go until the frame's last bit has left the pins (the feeder, the TX FIFO and
  // the engine), as the old line units' busy: a start during it is ignored, like theirs
  reg         txl;
  assign fb_busy = (fst != 3'd0) || txl;
  // A start is taken only between frames, with a length that fits the 128-byte buffer, not
  // while a received byte waits for its buffer write, and (len0_off) not with length 0;
  // otherwise it is ignored, as the old line units ignored theirs (mapping X3, X4).
  // fb_len[7] with fb_len[6:0] not 0 is an immediate-byte frame, so every length is taken.
  wire        go_ok = fb_go && fb_tx && !fb_busy && !fb_we &&
                      !(len0_off && fb_len == 8'd0);
  wire        imm_n  = fb_len[7] && (fb_len[6:0] != 7'd0);
  wire        imm_l  = fleft[7] && (fleft[6:0] != 7'd0);     // fleft keeps fb_len until phase 3
  wire [7:0]  fbyte  = fpos[0] ? fb_rdata[7:0] : fb_rdata[15:8];
  wire        f_room = !tfull;
  wire        f_pre  = (fst == 3'd1 || fst == 3'd2) && f_room;
  wire        f_buf  = (fst == 3'd3) && f_room && fb_hit && ca_free;
  wire        f_crc  = (fst == 3'd4) && f_room && ca_free;
  wire        f_one  = (fst == 3'd5) && f_room;
  wire        f_tail = (fst == 3'd6) && f_room;
  wire        f_tail2 = (fst == 3'd7) && f_room && tail2_on;
  // a symbol-layer bit between line-mode frames: a one-bit TXD entry, bit 0 is the bit
  // direct shift: a full FIFO whose head is popped in this clock takes the bit too (one-bit entries
  // at one a clock need both entries: nb's, still the head, and the one after it)
  wire        s_push = sym_tx && sl_v && (f_room || (dt && nb_pop)) && !fb_busy;
  // fast start (line setting 10 TXBASE bit 7, 4b R-A): with the prefix on, the first prefix entry
  // goes into the TX FIFO in the clock of the start itself (not one clock later from phase 1 or 2),
  // and the next-bit precompute takes it in that clock, so the first bit leaves two clocks after
  // the start (one with lead1 enabling the lanes) instead of six. Only when nothing else is in
  // the way: the FIFO empty, no word loaded or precomputed, no symbol-layer push, no hart push.
  wire        fast   = (ADV != 0) && txbase[7];
  assign f_e0 = go_ok && fast && pre_on && tempty && !act && !nb_ok && !s_push && !(wr && tx_wsel);
  wire [2:0]  f_end  = tail[7] ? 3'd6 : 3'd0;   // the state after a frame's last entry
  wire [7:0]  ibyte  = itab >> {fleft[1:0], 3'd0};
  wire [3:0]  cn     = (cbits > 6'd8) ? 4'd8 : cbits[3:0];
  wire [7:0]  fb_ent = f_e0 ? (pre_n != 4'd0 ? pre_b : pre_last) :
                      f_pre ? (fst == 3'd1 ? pre_b : pre_last) : f_one ? ibyte : fbyte;
  assign st_req = s_push;
  assign fpush_s = f_pre || f_buf || f_crc || f_one || f_tail || f_tail2 || s_push;
  assign fpush  = fpush_s || f_e0;
  // llan (LMOD bit 7, LM-LANES): the prefix, buffer and CRC entries take CTRL.lanes (the tail already
  // does); with two lanes the CRC width + 1 must be even
  wire [1:0]  f_ln   = llan ? tlanes : 2'd0;
  assign fentry = (f_tail || f_tail2) ? {K_RAW, tlanes, 3'd1, 1'b0, f_tail2 ? tail2[6:0] : tail[6:0]} :
                  f_crc ? {2'd0, f_ln, cn[2:0], crc[7:0] ^ {8{crc_xo}}} :
                  s_push ? {2'd0, 2'd0, 3'd1, 7'd0, sl_b}
                         : {2'd0, f_ln, 3'd0, lsb ? fb_ent : msb_order(fb_ent, f_ln, 4'd8)};
  wire        f_absorb = f_buf && crc_tx && (fpos >= {4'd0, crc_skip});
  wire [7:0]  ca_byte  = lorder(f_absorb ? fbyte : rp_d);   // the byte taken, in line order

  // receive writer
  reg  [7:0]  rlo;
  wire        r_byte   = fb_rx && rx_on && rp_v && !fr_drop;   // nothing changes after the frame end until the next open (RX-GATE)
  wire        r_absorb = r_byte && crc_rx && (rx_len >= {7'd0, crc_skip}) && ca_free;
  // The receive store ends where the transmit area begins: words 0 to TXBASE - 1, the whole
  // buffer (64 words, 128 bytes) with TXBASE 0 (RX-STORE128). An odd last byte is written at the
  // frame end with a 0 low byte (RX-FLUSH, rfl: pending until the write port is free); with
  // SPMH bit 7 (rbw) every byte is written in its clock instead and there is no flush.
  wire [6:0]  r_lim    = (txbase[5:0] == 6'd0) ? 7'd64 : {1'b0, txbase[5:0]};
  wire        r_room   = (rx_len[10:1] < {3'd0, r_lim});
  reg         rfl;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      fst <= 3'd0; fpre <= 4'd0; fleft <= 8'd0; fpos <= 8'd0; cbits <= 6'd0; fb_raddr <= 6'd0; txl <= 1'b0;
      crc <= 32'd0; cab <= 8'd0; cac <= 3'd0;
      fb_we <= 1'b0; fb_waddr <= 6'd0; fb_wdata <= 16'd0; rx_len <= 11'd0; rlo <= 8'd0; rfl <= 1'b0;
    end else if (clear) begin
      fst <= 3'd0; cac <= 3'd0; fb_we <= 1'b0; rx_len <= 11'd0; txl <= 1'b0; rfl <= 1'b0;
    end else begin
      // CRC state
      if (go_ok) begin
        crc <= crc_i1 ? crc_th : 32'd0; cac <= 3'd0;
      end else if (rx_start && fb_rx) begin
        crc <= crc_i1 ? crc_th : 32'd0; cac <= 3'd0;
      end else if (f_absorb || r_absorb) begin
        crc <= adv4(crc, ca_byte[3:0], cpoly); cab <= {4'd0, ca_byte[7:4]}; cac <= 3'd1;
      end else if (f_crc) begin
        crc <= crc >> 8;      // the last entry's unused bits do not matter
      end else if (!ca_free) begin
        crc <= adv4(crc, cab[3:0], cpoly); cab <= cab >> 4; cac <= cac - 3'd1;
      end
      // the frame is on the line until the feeder, the FIFO and the engine are all idle
      if (go_ok) txl <= 1'b1;
      else if (fst == 3'd0 && tempty && !act) txl <= 1'b0;
      // feeder
      if (go_ok) begin
        // f_e0: the state after the first prefix entry, as phase 1 or 2 would leave it
        fst   <= (pre_on && !f_e0) ? (pre_n != 4'd0 ? 3'd1 : 3'd2) :
                 (f_e0 && pre_n > 4'd1) ? 3'd1 :
                 (f_e0 && pre_n == 4'd1) ? 3'd2 :
                 imm_n ? 3'd5 : (fb_len != 8'd0 ? 3'd3 : (crc_tx ? 3'd4 : f_end));
        fpre  <= f_e0 ? pre_n - {3'd0, pre_n != 4'd0} : pre_n;
        fleft <= fb_len; fpos <= 8'd0; fb_raddr <= txbase[5:0];
        cbits <= {1'b0, crcw[4:0]} + 6'd1;
      end else begin
        if (f_pre && fst == 3'd1) begin
          fpre <= fpre - 4'd1;
          if (fpre == 4'd1) fst <= 3'd2;
        end else if (f_pre) begin
          fst <= imm_l ? 3'd5 : (fleft != 8'd0) ? 3'd3 : (crc_tx ? 3'd4 : f_end);
        end
        if (f_one) fst <= f_end;
        if (f_tail) fst <= tail2_on ? 3'd7 : 3'd0;
        if (f_tail2) fst <= 3'd0;
        if (f_buf) begin
          fleft <= fleft - 8'd1; fpos <= fpos + 8'd1;
          if (fpos[0]) fb_raddr <= fb_raddr + 6'd1;
          if (fleft == 8'd1) fst <= crc_tx ? 3'd4 : f_end;
        end
        if (f_crc) begin
          cbits <= cbits - {2'd0, cn};
          if (cbits <= 6'd8) fst <= f_end;
        end
      end
      // receive writer
      if (!fb_wbusy) fb_we <= 1'b0;
      if (rx_start && fb_rx) begin rx_len <= 11'd0; rfl <= 1'b0; end
      else if (r_byte) begin
        rx_len <= (rx_len == 11'd2047) ? rx_len : rx_len + 11'd1;
        if (r_room) begin
          if (rx_len[0]) begin fb_we <= 1'b1; fb_waddr <= rx_len[6:1]; fb_wdata <= {rlo, rp_d}; end
          else begin
            rlo <= rp_d;
            if (rbw) begin fb_we <= 1'b1; fb_waddr <= rx_len[6:1]; fb_wdata <= {rp_d, 8'h00}; end
          end
        end
      end else if (fb_rx && rx_on && fr_end && rx_len[0] && r_room && !rbw) rfl <= 1'b1;
      else if (rfl && !fb_we) begin
        rfl <= 1'b0;
        if (r_room) begin fb_we <= 1'b1; fb_waddr <= rx_len[6:1]; fb_wdata <= {rlo, 8'h00}; end
      end
    end
  end

`ifdef FORMAL
  assign dbg_fst   = fst;
  assign dbg_fpush = fpush;
  assign dbg_lcfg  = lcfg;
  assign dbg_txbase = txbase[5:0];
  assign dbg_fpos   = fpos;
  assign dbg_fleft  = fleft;
  assign dbg_fpre   = fpre;
  assign dbg_cbits  = cbits;
  assign dbg_pres   = pres;
  assign dbg_crcw   = crcw;
  assign dbg_hm     = hme;
  assign dbg_finit  = finit;
  assign dbg_kinds  = {wkind, nb_kind};
  assign dbg_cfin   = (cac != 3'd0) || (crc_fin == crc);
  assign dbg_crace  = {!ca_free, eend, e3, e_act && (emode == 2'd2)};
  assign dbg_mm     = {midmin, midwin, endgap};
  assign dbg_cfg    = {tail2, tail, itab, lcfg, crcw, cpoly, cres, txbase, pres, pre_b, pre_last};
  assign dbg_rbp    = {slnk, rbp_ctrl, rbp_slnk, rbp_clk, rbstop, pair_tx};
  assign dbg_own    = {w00 == 8'd1 && w10 == 8'd1 && w01 == 8'd0 && w11 == 8'd0, lvl == 8'hDC,
                       dir, sf, nx_ok, nx_cur, nx_kind, nx_pop, nx_tsr, nx_tleft, nb_cur, nb_kind, nbp_tsr, pair_tx, txp};
  assign dbg_dev    = {(act && wkind == K_RAW), tbl, t_end, early, cpol, ck_in, (mst && !mst_q && act), sel_en, cpha, ext, dsel, d_start, e_smp, e_lau, rise, fall};
  assign dbg_sup    = st_sup;
`endif
endmodule
