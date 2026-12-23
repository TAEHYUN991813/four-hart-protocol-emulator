// 외부 호스트가 프로그램 적재, 실행 제어, 데이터 교환에 쓰는 SPI 슬레이브
`default_nettype none

// SPI slave, mode 0, MSB first, SCK at most clk/8. All inputs are asynchronous and
// are synchronized here. One transaction is one command byte plus its data bytes.
//   0x01 CTRL      w: bit0 run hart0, bit1 run hart1, bit2 soft reset (both cores), bit3
//                  run hart2, bit4 run hart3 (core 1, branch int5)
//   0x02 START1    w: hart 1 start address, applied by the next soft reset. One byte is
//                  an address below 256; a second byte makes the first one bits 9:8
//                  (bit 8 alone up to branch int4, so the old two-byte form is the same)
//   0x04 START3    w: hart 3 start address, the same way (branch int5)
//   0x05 STATUS2   r: STATUS with the hart fields of core 1: flags {halted[3:2], run[3:2],
//                  ...}, pc2, pc3, {late3, in1 count, late2, out1 count}, byte 5 ID 0x51,
//                  byte 6 {0 x2, steal, wdrop, pc3[9], pc2[9], pc3[8], pc2[8]}; the other
//                  bytes as STATUS (branch int5)
//   0x14, 0x15, 0x16, 0x17, 0x22, 0x23: PROG_W, PROG_R, DATA_W, DATA_R, FIFO_W, FIFO_R
//                  of core 1, the same way as 0x10 to 0x13, 0x20, 0x21 (branch int5)
//   0x03 STATUS    r: flags, pc0, pc1, {late1, in count, late0, out count},
//                  {pel err, 0, capture count[5:0]}, ID 0x50,
//                  {0 x2, steal, wdrop, pc1[9], pc0[9], pc1[8], pc0[8]},
//                  {triggered, deep, 0 x4, capture count[9:8]}, capture count[7:0],
//                  {0 x7, trigger index[8]}, trigger index[7:0], the RTL revision
//                  (byte 11, RTL_REV below; 0x50 on an RTL from before this byte), then
//                  0x50 up to byte 15
//                  flags = {halted[1:0], run[1:0], eth busy, pel locked, capture state[1:0]}
//                  lateN: sticky, a twait of hart N came after its period had ended
//                  steal: sticky, a hart waited a tick because the host or a line unit
//                  took the shared SRAM at its edge (cleared by soft reset)
//                  wdrop: sticky, a PROG_W word or a DATA_W byte was dropped because a
//                  hart of that core was running (either core; cleared by soft reset)
//   0x10 PROG_W    w: address (0 to 255), then hi, lo pairs with auto increment up to
//                  word 1023 (a program of more than 256 words is written from 0),
//                  written only while both harts of the core are stopped (else wdrop)
//   0x11 PROG_R    w: address (0 to 255), then r: hi, lo pairs, the same way. Only
//                  while both harts of the core are stopped: a running core owns the
//                  memory port, and the pairs are then the words it fetches
//   0x12 DATA_W    w: address (0x00 to 0x1F or 0xA0 to 0xFF, as for ld/st), then bytes
//                  with auto increment, written only
//                  while both harts are stopped (settings for the firmware; else wdrop)
//   0x13 DATA_R    w: address, then r: bytes with auto increment, at any time (0 outside
//                  the data memory)
//   0x18 DATA_RD   w: address, one dummy byte (answered 0x00), then r: bytes as DATA_R. The
//                  first byte then has a whole SPI byte for its read-ahead, as the later
//                  ones have, in place of one SCK period (v3 draft, docs/host_read_steal.md)
//   0x1C           DATA_RD of core 1
//   0x20 FIFO_W    w: bytes for the core
//   0x21 FIFO_R    r: bytes from the core
//   0x30 CAP_CFG   w: pin mask, {pre[2:0], deep, prescale[3:0]}, then optionally trigger
//                  mask, trigger value, {0 x3, falling, rising, edge pin[2:0]}. The second
//                  byte clears the trigger mask and edge; bytes after the fifth are ignored
//   0x31 CAP_ARM   no data
//   0x32 CAP_R     w: word address (0 to 63), then r: hi, lo pairs with auto increment
//                  (capture entries {pins, dt} in words 0 to 31, or the frame buffer).
//                  A word holds an entry when the last default capture wrote it and
//                  nothing wrote that frame buffer word since (pe_capture capview); it
//                  is then read from the capture SRAM like the deep entries.
//                  A first byte with bit 7 set selects the deep memory: its bit 0 is bit 8
//                  of the entry, a second byte bits 7 to 0 (entry 0 = oldest kept)
//   0x36 CAP_RD    as CAP_R with one dummy byte (answered 0x00) after the address byte or
//                  bytes: the first frame buffer word is read ahead too (v3 draft)
//   0x33 CAP_STOP  no data
//   0x34 PEL_R     r: period estimate of the launcher, hi (integer, mod 256) then lo
//                  (fraction /256) pairs, repeating
//   0x40 FRAME_W     w: word address, then hi, lo pairs with auto increment. Frame byte
//                  2k is the hi byte of word k (k 0 to 63). Shares the capture memory; written
//                  only while capture is idle and the transmitter is not busy
//   0x41 FRAME_TX    w: frame length in bytes after the SFD (max 128, a larger value
//                  is ignored), starts sending
//   0x42 LINE_CFG   w: reserved: the byte is taken and ignored (no flip-flop)
//   0x43 RX_ARM   w: bit0 1 = arm the receiver of the selected unit for one frame (ignored
//                  while transmitting or while the capture is not idle), 0 = cancel
//   0x44 RX_STATUS   r: {receiving, done, fcs ok, 0, 0, len[10:8]}, len[7:0] pairs, repeating.
//                  len counts the bytes after the SFD; the first 128 are read with CAP_R
//   0x45 RX_MATCH   w: reserved: the bytes that follow are taken and ignored (no flip-flop)
//   0x50 DBG_W     w: register (0 to 15) of the debug unit (pe_dbg), then bytes with auto
//                  increment (branch int6)
//   0x51 DBG_R     w: register, then r: bytes with auto increment
//   0x48 MBIST     w: cfg {0 x3, alg, allbg, macro[2:0]} starts the self test of one SRAM
//                  macro (pe_mbist, docs/mbist.md), then r: the result bytes as MBIST_R.
//                  Refused (nothing starts) while any run bit of CTRL is set or a test
//                  runs. While a test runs CTRL keeps the run bits 0 and PROG_W, DATA_W
//                  are dropped (wdrop), as if a hart of that core ran
//   0x49 MBIST_R   r: result bytes 0 to 11 of pe_mbist with auto increment (bytes 12 to
//                  15 are 0, then byte 0 again)
//   0x46 SU_OWN    w: bit 0 = the hart that owns the shift unit of core 0 (pe_pblock, docs/pblock.md):
//                  0 hart 0 (after reset), 1 hart 1; bit 1 = the hart that owns the shift
//                  unit of core 1: 0 hart 2 (after reset), 1 hart 3; the other bits are
//                  ignored. Taken at once (the SU keeps its state); a soft reset keeps it
//                  (branch int7)
//   0x47 LINE_W    w: setting address a (0 to 15), then data bytes: each byte goes to line
//                  setting a of the shift unit of core 0 and a steps by 1 (pe_pblock cfg port,
//                  docs/pblock.md "Line mode"); a write while a frame is fed is dropped by the
//                  unit, which sets its cfg_late flag (PE_SU_ABSORB_PLAN 31.1)
module pe_hostif (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        sck,
    input  wire        cs_n,
    input  wire        mosi,
    output wire        miso,
    output reg  [3:0]  run,
    output reg         soft_rst,
    output wire        soft_rst_next,
    output reg  [9:0]  start1,
    output reg  [9:0]  start3,
    output wire        hcore,      // the core of the PROG, DATA and FIFO command (0x14..0x17, 0x22, 0x23: 1)
    output reg  [9:0]  prog_addr,
    output wire [9:0]  prog_raddr,
    output wire        prog_we,
    output wire [15:0] prog_wdata,
    input  wire [15:0] prog_rdata,
    output wire        prog_rd,
    // Shared SRAM of the core (pe_shm): an access that must happen at this edge (x_*),
    // and the word the host reads next (p_*), which pe_shm reads ahead at a free edge so
    // that the access itself needs no edge of a hart.
    output wire        x_req,
    output wire        x_we,
    output wire [8:0]  x_word,
    output wire [15:0] x_wdata,
    output wire [15:0] x_bm,
    input  wire [15:0] x_rdata,
    output wire        p_req,
    output wire [8:0]  p_word,
    input  wire        fb_ok,      // a frame buffer write is taken now (FRAME_W)
    input  wire        steal,
    output wire        in_push,
    output wire [7:0]  in_data,
    input  wire        in_full,
    input  wire [2:0]  in_count,
    input  wire [2:0]  in_count1,  // core 1 (STATUS2); in_full, out_* follow hcore
    input  wire [2:0]  out_count1,
    output wire        x_core,     // the shared SRAM access is core 1's (DATA_W/R of 0x16, 0x17)
    input  wire [7:0]  out_data,
    input  wire        out_empty,
    output wire        out_pop,
    input  wire [2:0]  out_count,
    output reg  [7:0]  cap_mask,
    output reg  [3:0]  cap_prescale,
    output wire        cap_arm,
    output wire        cap_stop,
    output reg         cap_deep,
    output reg  [2:0]  cap_pre,
    output reg  [7:0]  cap_tmask,
    output reg  [7:0]  cap_tval,
    output reg  [4:0]  cap_tedge,
    output reg  [8:0]  cap_addr,
    output wire [8:0]  cap_draddr,
    input  wire [15:0] cap_drdata,
    input  wire        cap_view,   // word cap_draddr[5:0] holds a default-mode entry
    input  wire [9:0]  cap_count,
    input  wire [1:0]  cap_state,
    input  wire        cap_deep_on,
    input  wire        cap_trig,
    input  wire [8:0]  cap_tpos,
    output wire        frame_we,
    output wire [15:0] frame_wdata,
    output reg  [7:0]  tx_len,
    output wire        tx_start,
    input  wire        tx_busy,
    output wire        rx_arm,
    output wire        rx_cancel,
    input  wire        rx_own,
    input  wire        rx_done,
    input  wire        rx_crc_ok,
    input  wire [10:0] rx_len,
    input  wire [3:0]  halted,
    input  wire [3:0]  late,
    input  wire [9:0]  pc0,
    input  wire [9:0]  pc1,
    input  wire [9:0]  pc2,
    input  wire [9:0]  pc3,
    input  wire        pel_locked,
    input  wire        pel_err,
    input  wire [15:0] pel_period,
    // v2 C2: pin contention flags; CONT_R (0x35) sends them, each sent byte clears them
    input  wire [7:0]  cont_in,
    output wire        cont_take,
    // Debug unit registers (pe_dbg): DBG_W writes register dbg_addr, DBG_R reads it.
    output wire        dbg_we,
    output wire [3:0]  dbg_addr,
    output wire [7:0]  dbg_wdata,
    input  wire [7:0]  dbg_rdata,
    // SRAM self test (pe_mbist): start pulse with its configuration byte, result bytes.
    output wire        mb_start,
    output wire [7:0]  mb_cfg,
    output wire [3:0]  mb_idx,
    input  wire [7:0]  mb_byte,
    input  wire        mb_busy,
    // Shift units (pe_pblock): the owner hart of core 0's (bit 0) and of core 1's (bit 1), from
    // SU_OWN, and the line settings of core 0's (LINE_W): a write pulse with the setting
    // address and the byte.
    output reg  [1:0]  su_owner,
    output reg         lw_we,
    output reg  [3:0]  lw_sel,
    output reg  [7:0]  lw_d
);

  localparam S_CMD = 6'd0, S_CTRL = 6'd1, S_START1 = 6'd2, S_STATUS = 6'd3, S_PW_ADDR = 6'd4,
             S_PW_HI = 6'd5, S_PW_LO = 6'd6, S_PR_ADDR = 6'd7, S_PR_HI = 6'd8, S_PR_LO = 6'd9,
             S_FIFO_W = 6'd10, S_FIFO_R = 6'd11, S_CAP_MASK = 6'd12, S_CAP_PRE = 6'd13,
             S_CR_ADDR = 6'd14, S_CR_DATA = 6'd15, S_EW_ADDR = 6'd16, S_EW_HI = 6'd17,
             S_EW_LO = 6'd18, S_ETX = 6'd19, S_ECFG = 6'd20, S_PEL_HI = 6'd21, S_PEL_LO = 6'd22,
             S_ERXC = 6'd23, S_ERXS_HI = 6'd24, S_ERXS_LO = 6'd25, S_EMAC = 6'd26,
             S_DW_ADDR = 6'd27, S_DW = 6'd28, S_DR_ADDR = 6'd29, S_DR = 6'd30,
             S_START1B = 6'd31, S_DBG_A = 6'd32, S_DBG_W = 6'd33, S_DBG_R = 6'd34,
             S_MBIST = 6'd35, S_MBIST_R = 6'd36, S_SU_OWN = 6'd37, S_LW_ADDR = 6'd38, S_LW = 6'd39,
             S_CONT = 6'd40,   // v2 C2
             S_DRD_ADDR = 6'd41, S_DRD_DUMMY = 6'd42,    // v3: DATA_RD
             S_CRD_ADDR = 6'd43, S_CRD_DUMMY = 6'd44;    // v3: CAP_RD

  // Revision of this RTL, STATUS byte 11. An RTL from before the byte answers 0x50
  // there, so 0x50 is never used as a revision. 0x01: branch int5b (reset synchronizer,
  // wdrop). 0x02: delay lines of P0 to P3 and dlyw/dlyr (branch int5 part D1). 0x03: fine USB edges
  // (part D2: bit 6 of delay line register 0).
  // 0x04: branch int6 (debug unit, SRAM self test, tick generators, ISA additions).
  // 0x05: fixes where int6 features meet (CS_N high for four clocks ends a transaction, .h
  // write masks, debug steps and injections around the self test, run aligned to the hart's
  // tick) and delay lines that follow the calibration range only while their pin is still.
  // 0x06: branch int7 (shift unit, relay paths, delay line fixes of panel round 2).
  // 0x07: branch int8_su: the submitted RTL (0x05, with the area reduction) and the shift
  // unit of int7 only (SU_OWN 0x46), without the relay paths and the delay line fixes.
  // 0x08: branch int9_line: absorption into the Protocol Block (line mode, half-clock units,
  // pad stage pe_pad, USB full speed with generic settings: G4 and its follow-ups).
  // 0x09: int9_line from f82386ac (G4 follow-ups 2 and 3).
  // 0x0A: int9_line from the commit after 8101a224 (G5-a edge timing, G8 pulse, G10 frame rules and G12 lane pair and symbol link in the chip).
  // 0x0B: int9_line from the commit after 06f17f6b (4c R-3: in line mode RX_ARM, arm or cancel,
  // clears done, fcs ok and len of RX_STATUS, and fcs ok reads 1 only with done).
  // 0x0E: v2 (C1 pelsel.oe open-drain launch, C2 pin contention flags read by CONT_R 0x35).
  // 0x0F: v3 draft (DATA_RD 0x18, 0x1C and CAP_RD 0x36: host reads with a dummy byte).
  // 0x10: v4 (pelper: the firmware reads the launcher's period estimate).
  localparam [7:0] RTL_REV = 8'h10;

  reg [2:0] sck_s, cs_s;
  // CS_N ends a transaction only after four clocks high in a row: a shorter high pulse (a
  // glitch on the line) is ignored, so the bytes after it are not taken as a new command.
  reg [1:0] cs_hi;
  reg [1:0] mosi_s;
  wire      sck_rise = (sck_s[2:1] == 2'b01);
  wire      sck_fall = (sck_s[2:1] == 2'b10);
  wire      selected = !(cs_s[1] && cs_hi == 2'd3);

  reg [5:0] state;
  reg [2:0] bitcnt;
  // The received byte is the shift register itself: rx_byte is read only while byte_valid
  // is 1, the clock after the eighth bit, and the next bit cannot come before the clock
  // after that (sck_rise needs two clocks).
  reg [7:0] rx_sr;
  reg [7:0] tx_sr, hi_byte;
  wire [7:0] rx_byte = rx_sr;
  reg       byte_valid, load;
  reg [3:0] stat_idx;   // STATUS byte index, also the CAP_CFG byte index
  reg       cap_lo;
  reg       cap_vq;      // the word now addressed holds an entry: read the SRAM
  reg       arm_r, stop_r;
  reg       out_sent;
  reg       eth_start_r;
  reg       rx_arm_r, rx_cancel_r;
  reg       wdrop;       // sticky: a PROG_W or DATA_W write was dropped (hart running)
  // One flag of the command, read only in the states that command enters: hcore (0x10 to
  // 0x17, 0x18, 0x1C, 0x20 to 0x23), STATUS2 (0x05), START3 (0x04), DBG_R (0x51), and for
  // CAP_R and CAP_RD (0x32, 0x36, cleared there) the deep memory, set by the first address byte.
  reg       cmdf;
  assign    hcore     = cmdf;
  wire      hstat2    = cmdf;   // STATUS2: the hart fields of core 1
  wire      hstart3   = cmdf;   // START3 (shares the START1 states)
  wire      dbg_rd    = cmdf;   // DBG_R (shares the address state of DBG_W)
  wire      cap_rdeep = cmdf;   // CAP_R reads the deep memory

  // Program and data writes of a core wait until both its harts are stopped.
  // A self test of an SRAM (mb_busy) holds the memories the same way.
  wire run_any = (hcore ? |run[3:2] : |run[1:0]) || mb_busy;

  assign miso       = tx_sr[7];
  assign dbg_we     = byte_valid && (state == S_DBG_W);
  assign dbg_addr   = stat_idx;
  assign dbg_wdata  = rx_byte;
  // soft_rst is registered from this byte, so it is known one cycle ahead.
  assign soft_rst_next = selected && byte_valid && state == S_CTRL && rx_byte[2];
  assign prog_we    = byte_valid && (state == S_PW_LO) && !run_any;
  assign prog_wdata = {hi_byte, rx_byte};
  // Program memory serves the host only during PROG_R with both harts stopped. The
  // memory is synchronous, so it gets the address prog_addr takes at this edge; the
  // word is then ready when tx_sr loads it one clock later, as before.
  assign prog_rd    = (state == S_PR_ADDR || state == S_PR_HI || state == S_PR_LO) && !run_any;
  assign prog_raddr = (selected && byte_valid && state == S_PR_ADDR) ? {2'b0, rx_byte} :
                      (selected && byte_valid && state == S_PR_LO) ? prog_addr + 10'd1 :
                      prog_addr;
  // Data memory and frame buffer in the shared SRAM. ld/st byte address a -> SRAM byte:
  // data memory (0x00-0x1F, 0xA0-0xFF) at a[6:0], frame buffer (0x20-0x9F) at
  // 0x200 + a - 0x20; frame buffer word k (FRAME_W, CAP_R) is SRAM word 256 + k.
  function [9:0] smap(input [7:0] a);
    smap = ((a[7:5] == 3'd0) || (a >= 8'hA0)) ? {3'b000, a[6:0]} : {2'b10, a - 8'h20};
  endfunction
  function hram(input [7:0] a);
    hram = (a[7:5] == 3'd0) || (a >= 8'hA0);
  endfunction
  // Each SPI byte is answered one clock after byte_valid, so the SRAM access is at the
  // byte_valid edge: DATA_R reads the byte the next tx byte carries (the address byte, or
  // the one after the last), DATA_W writes the data byte (only data memory addresses,
  // only while both harts are stopped), FRAME_W writes the word (only while fb_ok), CAP_R
  // reads frame buffer word cap_draddr unless that word holds a capture entry (cap_view).
  // DATA_RD and CAP_RD make no access at their address byte: the one for the first byte or
  // word is at the byte_valid of the dummy byte, with the address latched before it.
  wire        drd_d  = (state == S_DRD_DUMMY);
  wire        crd_d  = (state == S_CRD_DUMMY);
  wire [7:0]  dr_nx  = prog_addr[7:0] + {7'd0, !drd_d};
  wire [7:0]  dr_a   = (state == S_DR_ADDR) ? rx_byte : dr_nx;
  wire        dr_go  = selected && byte_valid && (state == S_DR_ADDR || state == S_DR || drd_d) && hram(dr_a);
  wire        dw_go  = byte_valid && (state == S_DW) && !run_any && hram(prog_addr[7:0]);
  wire        ew_go  = byte_valid && (state == S_EW_LO) && fb_ok;
  wire        cr_go  = selected && byte_valid && !cap_rdeep && !cap_view &&
                       ((state == S_CR_ADDR && !rx_byte[7]) || (state == S_CR_DATA && cap_lo) || crd_d);
  wire [9:0]  dr_b   = smap(dr_a);
  wire [9:0]  dw_b   = smap(prog_addr[7:0]);
  // A PROG_W word or DATA_W byte that prog_we or dw_go leaves out because a hart runs.
  wire        w_lost = byte_valid && run_any && ((state == S_PW_LO) || (state == S_DW && hram(prog_addr[7:0])));
  assign x_req   = dr_go || dw_go || ew_go || cr_go;
  assign x_core  = hcore && (state == S_DR_ADDR || state == S_DR || state == S_DW_ADDR || state == S_DW || drd_d);
  assign x_we    = dw_go || ew_go;
  assign x_word  = dw_go ? dw_b[9:1] : ew_go ? {3'b100, prog_addr[5:0]} : dr_go ? dr_b[9:1] :
                   {3'b100, cap_draddr[5:0]};
  assign x_wdata = dw_go ? {rx_byte, rx_byte} : {hi_byte, rx_byte};
  assign x_bm    = dw_go ? (prog_addr[0] ? 16'h00FF : 16'hFF00) : 16'hFFFF;
  // Read-ahead: the next DATA_R byte is known one SPI byte early, the first one when 7
  // address bits are in (both bytes of a word), the next CAP_R word one word early. The
  // first byte of DATA_RD and word of CAP_RD: from the clock after the address byte on.
  wire [7:0]  pr_a   = (state == S_DR_ADDR) ? {rx_sr[6:0], 1'b0} : dr_nx;
  wire [9:0]  pr_b   = smap(pr_a);
  assign p_req   = selected && (((state == S_DR_ADDR && bitcnt == 3'd7) || state == S_DR || drd_d) && hram(pr_a) ||
                                ((state == S_CR_DATA || crd_d) && !cap_rdeep));
  assign p_word  = (state == S_CR_DATA || crd_d) ? {3'b100, cap_addr[5:0] + {5'd0, !crd_d}} : pr_b[9:1];
  assign in_push    = byte_valid && (state == S_FIFO_W) && !in_full;
  assign in_data    = rx_byte;
  // Pop only after a byte has really been shifted out, so raising CS never loses data.
  assign out_pop    = byte_valid && (state == S_FIFO_R) && out_sent;
  assign cap_arm    = arm_r;
  // The capture memory is synchronous like the program memory: it gets the entry (deep)
  // or word (default) cap_addr takes at this edge, so the word is ready when tx_sr loads
  // it one clock later. cap_vq takes capview of the same word at the same edge.
  assign cap_draddr = (selected && byte_valid && state == S_CR_ADDR) ?
                        (cap_rdeep ? {cap_addr[8], rx_byte} : {3'd0, rx_byte[5:0]}) :
                      (selected && byte_valid && state == S_CR_DATA && cap_lo) ?
                        (cap_rdeep ? cap_addr + 9'd1 : {3'd0, cap_addr[5:0] + 6'd1}) :
                      cap_addr;
  wire [15:0] cap_word = (cap_rdeep || cap_vq) ? cap_drdata : x_rdata;
  assign cap_stop   = stop_r;
  // The frame write address reuses prog_addr[5:0] (64 words); PROG_W/PROG_R always set
  // their own.
  assign frame_we     = byte_valid && (state == S_EW_LO);
  assign frame_wdata  = {hi_byte, rx_byte};
  assign tx_start  = eth_start_r;
  assign rx_arm     = rx_arm_r;
  assign rx_cancel  = rx_cancel_r;
  // MBIST starts only with every hart stopped; pe_mbist ignores a start while it is busy.
  assign mb_start   = byte_valid && (state == S_MBIST) && (run == 4'd0);
  assign mb_cfg     = rx_byte;
  assign mb_idx     = stat_idx;
  // v2 C2: the flags go into the send register at load; they are cleared in that clock
  assign cont_take  = load && (state == S_CONT);

  reg [7:0] tx_next;
  always @* begin
    case (state)
      S_STATUS: begin
        case (stat_idx)
          4'd0:    tx_next = hstat2 ? {halted[3:2], run[3:2], tx_busy, pel_locked, cap_state} :
                             {halted[1:0], run[1:0], tx_busy, pel_locked, cap_state};
          4'd1:    tx_next = hstat2 ? pc2[7:0] : pc0[7:0];
          4'd2:    tx_next = hstat2 ? pc3[7:0] : pc1[7:0];
          4'd3:    tx_next = hstat2 ? {late[3], in_count1, late[2], out_count1} :
                             {late[1], in_count, late[0], out_count};
          4'd5:    tx_next = hstat2 ? 8'h51 : 8'h50;
          4'd4:    tx_next = {pel_err, 1'b0, cap_count[5:0]};
          4'd6:    tx_next = hstat2 ? {2'd0, steal, wdrop, pc3[9], pc2[9], pc3[8], pc2[8]} :
                             {2'd0, steal, wdrop, pc1[9], pc0[9], pc1[8], pc0[8]};
          4'd7:    tx_next = {cap_trig, cap_deep_on, 4'd0, cap_count[9:8]};
          4'd8:    tx_next = cap_count[7:0];
          4'd9:    tx_next = {7'd0, cap_tpos[8]};
          4'd10:   tx_next = cap_tpos[7:0];
          4'd11:   tx_next = RTL_REV;
          default: tx_next = 8'h50;
        endcase
      end
      S_PR_HI:   tx_next = prog_rdata[15:8];
      S_PR_LO:   tx_next = prog_rdata[7:0];
      S_DR:      tx_next = !hram(prog_addr[7:0]) ? 8'h00 : prog_addr[0] ? x_rdata[7:0] : x_rdata[15:8];
      S_FIFO_R:  tx_next = out_empty ? 8'h00 : out_data;
      S_CR_DATA: tx_next = cap_lo ? cap_word[7:0] : cap_word[15:8];
      S_PEL_HI:  tx_next = pel_period[15:8];
      S_PEL_LO:  tx_next = pel_period[7:0];
      S_CONT:    tx_next = cont_in;
      S_ERXS_HI: tx_next = {rx_own, rx_done, rx_crc_ok, 2'b00, rx_len[10:8]};
      S_ERXS_LO: tx_next = rx_len[7:0];
      S_DBG_R:   tx_next = dbg_rdata;
      S_MBIST_R: tx_next = mb_byte;
      default:   tx_next = 8'h00;
    endcase
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sck_s        <= 3'd0;
      cs_s         <= 3'b111;
      cs_hi        <= 2'd3;
      mosi_s       <= 2'd0;
      state        <= S_CMD;
      bitcnt       <= 3'd0;
      rx_sr        <= 8'd0;
      tx_sr        <= 8'd0;
      hi_byte      <= 8'd0;
      byte_valid   <= 1'b0;
      load         <= 1'b0;
      stat_idx     <= 4'd0;
      cap_lo       <= 1'b0;
      cap_vq       <= 1'b0;
      arm_r        <= 1'b0;
      stop_r       <= 1'b0;
      out_sent     <= 1'b0;
      eth_start_r  <= 1'b0;
      rx_arm_r     <= 1'b0;
      rx_cancel_r  <= 1'b0;
      tx_len      <= 8'd0;
      run          <= 4'd0;
      soft_rst     <= 1'b0;
      start1       <= 10'd0;
      start3       <= 10'd0;
      cmdf         <= 1'b0;
      wdrop        <= 1'b0;
      prog_addr    <= 10'd0;
      cap_mask     <= 8'hFF;
      cap_prescale <= 4'd0;
      cap_deep     <= 1'b0;
      cap_pre      <= 3'd0;
      cap_tmask    <= 8'd0;
      cap_tval     <= 8'd0;
      cap_tedge    <= 5'd0;
      cap_addr     <= 9'd0;
      su_owner     <= 2'b00;
      lw_we        <= 1'b0;
      lw_sel       <= 4'd0;
      lw_d         <= 8'd0;
    end else begin
      sck_s      <= {sck_s[1:0], sck};
      cs_s       <= {cs_s[1:0], cs_n};
      cs_hi      <= !cs_s[1] ? 2'd0 : (cs_hi == 2'd3) ? 2'd3 : cs_hi + 2'd1;
      mosi_s     <= {mosi_s[0], mosi};
      byte_valid <= 1'b0;
      load       <= byte_valid;
      cap_vq     <= cap_view;
      soft_rst   <= 1'b0;
      arm_r      <= 1'b0;
      stop_r     <= 1'b0;
      eth_start_r <= 1'b0;
      lw_we       <= 1'b0;
      if (lw_we) lw_sel <= lw_sel + 4'd1;   // the next data byte goes to the next setting
      rx_arm_r    <= 1'b0;
      rx_cancel_r <= 1'b0;
      if (soft_rst) wdrop <= 1'b0;
      else if (w_lost) wdrop <= 1'b1;

      if (!selected) begin
        state  <= S_CMD;
        bitcnt <= 3'd0;
        tx_sr  <= 8'd0;
      end else begin
        if (sck_rise) begin
          rx_sr  <= {rx_sr[6:0], mosi_s[1]};
          bitcnt <= bitcnt + 3'd1;
          if (bitcnt == 3'd7) byte_valid <= 1'b1;
        end

        if (load) out_sent <= (state == S_FIFO_R) && !out_empty;

        if (load) tx_sr <= tx_next;
        else if (sck_fall && bitcnt != 3'd0) tx_sr <= {tx_sr[6:0], 1'b0};

        if (byte_valid) begin
          case (state)
            S_CMD: begin
              cmdf <= (rx_byte[2] && rx_byte != 8'h36) || (rx_byte[5] && !rx_byte[4] && rx_byte[1]) || (rx_byte[6] && rx_byte[0]);
              case (rx_byte)
                8'h01: state <= S_CTRL;
                8'h02, 8'h04: state <= S_START1;
                8'h03, 8'h05: begin
                  state    <= S_STATUS;
                  stat_idx <= 4'd0;
                end
                8'h10, 8'h14: state <= S_PW_ADDR;
                8'h11, 8'h15: state <= S_PR_ADDR;
                8'h12, 8'h16: state <= S_DW_ADDR;
                8'h13, 8'h17: state <= S_DR_ADDR;
                8'h18, 8'h1C: state <= S_DRD_ADDR;   // v3: DATA_RD
                8'h20, 8'h22: state <= S_FIFO_W;
                8'h21, 8'h23: state <= S_FIFO_R;
                8'h30: state <= S_CAP_MASK;
                8'h31: arm_r <= 1'b1;
                8'h32: state <= S_CR_ADDR;
                8'h33: stop_r <= 1'b1;
                8'h34: state <= S_PEL_HI;
                8'h35: state <= S_CONT;   // v2 C2: CONT_R
                8'h36: state <= S_CRD_ADDR;   // v3: CAP_RD
                8'h40: state <= S_EW_ADDR;
                8'h41: state <= S_ETX;
                8'h42: state <= S_ECFG;
                8'h43: state <= S_ERXC;
                8'h44: state <= S_ERXS_HI;
                8'h45: state <= S_EMAC;
                8'h50, 8'h51: state <= S_DBG_A;
                8'h48: state <= S_MBIST;
                8'h49: begin
                  state    <= S_MBIST_R;
                  stat_idx <= 4'd0;
                end
                8'h46: state <= S_SU_OWN;
                8'h47: state <= S_LW_ADDR;
                default: ;
              endcase
            end
            S_CTRL: begin
              // No hart starts while an SRAM is under test.
              run      <= mb_busy ? 4'd0 : {rx_byte[4:3], rx_byte[1:0]};
              soft_rst <= rx_byte[2];
            end
            S_START1: begin
              if (hstart3) start3 <= {2'b0, rx_byte};
              else start1 <= {2'b0, rx_byte};
              state  <= S_START1B;
            end
            S_START1B: begin
              if (hstart3) start3 <= {start3[1:0], rx_byte};
              else start1 <= {start1[1:0], rx_byte};
            end
            S_STATUS: stat_idx <= stat_idx + 4'd1;
            S_PW_ADDR: begin
              prog_addr <= {2'b0, rx_byte};
              state     <= S_PW_HI;
            end
            S_PW_HI: begin
              hi_byte <= rx_byte;
              state   <= S_PW_LO;
            end
            S_PW_LO: begin
              prog_addr <= prog_addr + 10'd1;
              state     <= S_PW_HI;
            end
            S_PR_ADDR: begin
              prog_addr <= {2'b0, rx_byte};
              state     <= S_PR_HI;
            end
            S_PR_HI: state <= S_PR_LO;
            S_DW_ADDR: begin
              prog_addr <= {2'b0, rx_byte};
              state     <= S_DW;
            end
            S_DR_ADDR: begin
              prog_addr <= {2'b0, rx_byte};
              state     <= S_DR;
            end
            S_DRD_ADDR: begin
              prog_addr <= {2'b0, rx_byte};
              state     <= S_DRD_DUMMY;
            end
            S_DRD_DUMMY: state <= S_DR;
            S_DW, S_DR: prog_addr <= prog_addr + 10'd1;
            S_PR_LO: begin
              prog_addr <= prog_addr + 10'd1;
              state     <= S_PR_HI;
            end
            S_CAP_MASK: begin
              cap_mask <= rx_byte;
              stat_idx <= 4'd0;
              state    <= S_CAP_PRE;
            end
            S_CAP_PRE: begin
              case (stat_idx)
                4'd0: begin
                  cap_prescale <= rx_byte[3:0];
                  cap_deep     <= rx_byte[4];
                  cap_pre      <= rx_byte[7:5];
                  cap_tmask    <= 8'd0;
                  cap_tedge    <= 5'd0;
                end
                4'd1: cap_tmask <= rx_byte;
                4'd2: cap_tval  <= rx_byte;
                4'd3: cap_tedge <= rx_byte[4:0];
                default: ;
              endcase
              if (!stat_idx[2]) stat_idx <= stat_idx + 4'd1;
            end
            S_CR_ADDR, S_CRD_ADDR: begin
              if (rx_byte[7] && !cap_rdeep) begin
                // First of two address bytes: deep memory, bit 0 = entry bit 8.
                cmdf      <= 1'b1;
                cap_addr  <= {rx_byte[0], 8'd0};
              end else begin
                cap_addr <= cap_rdeep ? {cap_addr[8], rx_byte} : {3'd0, rx_byte[5:0]};
                cap_lo   <= 1'b0;
                state    <= (state == S_CRD_ADDR) ? S_CRD_DUMMY : S_CR_DATA;
              end
            end
            S_CRD_DUMMY: state <= S_CR_DATA;
            S_CR_DATA: begin
              cap_lo <= !cap_lo;
              if (cap_lo) cap_addr <= cap_rdeep ? cap_addr + 9'd1 : {3'd0, cap_addr[5:0] + 6'd1};
            end
            S_EW_ADDR: begin
              prog_addr <= {2'b0, rx_byte};
              state     <= S_EW_HI;
            end
            S_EW_HI: begin
              hi_byte <= rx_byte;
              state   <= S_EW_LO;
            end
            S_EW_LO: begin
              prog_addr <= prog_addr + 10'd1;
              state     <= S_EW_HI;
            end
            S_ETX: begin
              // A length above the 128-byte buffer is ignored: nothing is sent.
              if (rx_byte <= 8'd128) begin
                if (!tx_busy) tx_len <= rx_byte;
                eth_start_r <= 1'b1;
              end
            end
            S_ECFG: ;   // reserved: the byte is taken and ignored
            S_PEL_HI: state <= S_PEL_LO;
            S_PEL_LO: state <= S_PEL_HI;
            S_ERXC: begin
              rx_arm_r    <= rx_byte[0];
              rx_cancel_r <= !rx_byte[0];
            end
            S_ERXS_HI: state <= S_ERXS_LO;
            S_ERXS_LO: state <= S_ERXS_HI;
            S_EMAC: ;   // reserved: the MAC bytes are taken and ignored
            S_DBG_A: begin
              stat_idx <= rx_byte[3:0];
              state    <= dbg_rd ? S_DBG_R : S_DBG_W;
            end
            S_DBG_W, S_DBG_R: stat_idx <= stat_idx + 4'd1;
            S_MBIST: begin
              stat_idx <= 4'd0;
              state    <= S_MBIST_R;
            end
            S_MBIST_R: stat_idx <= stat_idx + 4'd1;
            S_SU_OWN: su_owner <= rx_byte[1:0];
            S_LW_ADDR: begin
              lw_sel <= rx_byte[3:0];
              state  <= S_LW;
            end
            S_LW: begin
              lw_d  <= rx_byte;
              lw_we <= 1'b1;
            end
            default: ;
          endcase
        end
      end
    end
  end

  wire _unused = &{cs_s[2], 1'b0};

endmodule
