// 두 하드웨어 스레드를 한 사이클씩 번갈아 실행하는 프로토콜 전용 코어
`default_nettype none

// Barrel core: hart 0 and hart 1 own alternating clock cycles, so each hart runs
// one instruction every two clocks unless it stalls. A stall never disturbs the
// other hart, which makes timing of each hart independent and exact.
// Program memory: 1024 words in two segments of 512 (PC[9]). The sequential step and the
// near branches (9-bit targets) stay in the segment of the PC, so every binary of the
// 512-word core means the same; ljmp and lcall (opcode 0xF) reach any word.
// Fetch runs ahead: the program memory is a synchronous SRAM, so the address of a
// hart's next instruction is given while that hart executes (its next PC), the word
// comes out in the other hart's cycle and is registered for the hart's next turn.
// Each hart drives the protocol pins through its own output and enable registers; a
// pin is the wired AND of both (see drive_low below), so the two harts can share one
// open-drain line the way two chips on a bus do.
module pe_core #(
    parameter TG = 1  // 0: no tick generators (area experiment, branch int6_lite)
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        soft_rst,
    input  wire        soft_rst_next,  // soft_rst will be high in the next cycle
    input  wire [1:0]  run,
    input  wire [9:0]  start1,
    output wire [9:0]  fetch_addr,
    input  wire [15:0] fetch_ins,
    input  wire [7:0]  pins_in,
    input  wire [4:0]  gpi,
    output wire [7:0]  pin_out,    // rising-edge part of the pads (pe_pad)
    output wire [7:0]  pin_oe,
    output wire [7:0]  pin_x,      // falling-edge part: a pad's value is pin_out ^ pin_x
    output reg  [5:0]  gpo,
    input  wire        in_empty,
    input  wire [7:0]  in_data,
    output wire        in_pop,
    input  wire        out_full,
    output wire [7:0]  out_data,
    output wire        out_push,
    // Peer FIFOs to and from the other core (branch int5): rxp and txp are rxb and txb
    // with ins[2] set, on these instead of the host FIFOs.
    input  wire        pin_empty,
    input  wire [7:0]  pin_data,
    output wire        pin_pop,
    input  wire        pout_full,
    output wire        pout_push,
    // Pins: the drives of the other core's two harts (low, high, enable) join the wired
    // AND of the pads, and this core's drives go out for the other core (branch int5:
    // core 0 owns the pad registers, core 1's are not used).
    input  wire [7:0]  peer_low,
    input  wire [7:0]  peer_high,
    input  wire [7:0]  peer_oe,
    output wire [7:0]  own_low,
    output wire [7:0]  own_high,
    output wire [7:0]  own_oe,
    // The Protocol Block's half-clock flips (pe_pad): its enables, the pins it flips at the
    // next falling edge, and the pins the other core pulls low (core 1: tied to 0).
    input  wire [7:0]  pb_oe,
    input  wire [7:0]  pb_flip,
    input  wire [7:0]  other_low,
    // General outputs and launcher reference are shared by all harts: core 1 writes them
    // through core 0, whose own write wins in the same clock (peer_*), and offers its own
    // writes (gpo_we, gpo_wd, sel_we).
    input  wire        peer_gpo_we,
    input  wire [5:0]  peer_gpo,
    input  wire        peer_sel_we,
    input  wire [2:0]  peer_sel_pin,
    input  wire        peer_sel_pol,
    input  wire        peer_sel_oe,   // v2 C1
    output wire        gpo_we,
    output wire [5:0]  gpo_wd,
    output wire        sel_we,
    output wire [2:0]  sel_pin,
    output wire        sel_pol,
    output wire        sel_oe,        // v2 C1
    // Load/store address space in the top level, shared by both harts: data memory at
    // 0x00 to 0x1F and 0xA0 to 0xFF, frame buffer bytes at 0x20 to 0x9F, all in the core's
    // shared SRAM (pe_shm). A ld/st executing in this cycle (dm_req) is done by the SRAM at
    // the end of the cycle; a load's byte comes back in the next cycle (dm_rdata) and is
    // written into the register file then, in the other hart's cycle. dm_skip: no SRAM
    // access, for an I/O register (a load takes dm_io_rdata in this cycle) or a frame
    // buffer store that is dropped. dm_gnt = 0: the SRAM serves the host or a line unit at
    // this edge, and the instruction waits one tick like any stall (a steal).
    output wire        dm_req,
    output wire        dm_we,
    output wire [7:0]  dm_addr,
    output wire [7:0]  dm_wdata,
    output wire        dm_x,      // ldx/stx: byte {dm_page, dm_addr} of the shared SRAM
    output wire [1:0]  dm_page,
    input  wire        dm_skip,
    input  wire        dm_io,
    input  wire [7:0]  dm_io_rdata,
    input  wire        dm_gnt,
    input  wire [7:0]  dm_rdata,
    // Line frames for the firmware (the shift unit SU in line mode): rxarm arms the receiver,
    // txframe starts the transmitter, rxwait waits until the receiver has stopped, rxbytes reads the
    // received length.
    input  wire        tx_busy,
    input  wire        rx_own,
    input  wire        rx_done,
    input  wire        rx_crc_ok,
    input  wire [10:0] rx_len,
    output wire        rx_arm,
    output wire        tx_start,
    output wire [7:0]  tx_len,
    output wire        cap_arm,
    output wire        cap_stop,
    output wire [1:0]  halted,
    output wire [1:0]  late,
    output wire [9:0]  pc0,
    output wire [9:0]  pc1,
    // Predictive launcher (pe_pel): a fire changes one output bit of the hart that armed
    // it (pel_fire_hart) in this clock, plaunch arms it (stalls while busy), pelsel picks
    // its reference edge.
    input  wire        pel_fire,
    input  wire        pel_fire_hart,
    input  wire [2:0]  pel_fire_pin,
    input  wire        pel_fire_val,
    input  wire        pel_fire_oe,   // v2 C1: the fire writes the output enable bit
    input  wire        pel_busy,
    output wire        pel_arm,
    output wire        pel_arm_hart,
    output wire [2:0]  pel_arm_pin,
    output wire        pel_arm_val,
    output wire [7:0]  pel_arm_off,
    output reg  [2:0]  pel_ref_pin,
    output reg         pel_ref_pol,
    output reg         pel_ref_oe,    // v2 C1: pelsel.oe, launches armed now write the enable bit
    // Delay line registers (pe_dly, branch int5 part D1), shared by all harts: dlyw writes
    // register dly_sel with rd (on dm_wdata), dlyr reads it or, with dly_rcal, the
    // calibration value (dly_sel 1 to 3: a byte of the launcher's period, v4 pelper).
    output wire        dly_we,
    output wire [2:0]  dly_sel,
    output wire        dly_rcal,
    input  wire [7:0]  dly_rdata,
    // Shift unit (pe_pblock, branch int7, docs/pblock.md): su_own[h] = 1 when hart h of this core owns
    // the SU (core 0: the host's SU_OWN; core 1 has no SU: 2'b00). pbread/pbwrite of the owner drive
    // the register port (su_wr, su_rd, su_sel; the data is dm_wdata = rd); su_stall holds
    // the PC like txb.
    input  wire [1:0]  su_own,
    output wire        su_wr,
    output wire        su_rd,
    output wire [4:0]  su_sel,
    input  wire [7:0]  su_rdata,
    input  wire        su_stall,
    // Debug unit (pe_dbg, branch int6). run already has the breakpoints and steps in it.
    // An injected word replaces the fetched instruction of hart inj_hart's next clock and
    // runs whatever run and halt say; the PC stays unless the word is jmp or ljmp.
    input  wire        inj_req,
    input  wire        inj_hart,
    input  wire [15:0] inj_word,
    output wire        inj_ack,
    output wire        slot_o,
    output wire [3:0]  flags      // {z1, c1, z0, c0}
`ifdef FORMAL
    // Observation ports for the hart isolation proof only (not present in synthesis).
    , output wire         dbg_slot,
    output wire [15:0]  dbg_ins,
    output wire [7:0]   dbg_h0_out,
    output wire [7:0]   dbg_h0_oe,
    output wire [9:0]   dbg_h0_lr,
    output wire [15:0]  dbg_h0_tmr,
    output wire [15:0]  dbg_h0_per,
    output wire [15:0]  dbg_h0_crc,
    output wire [15:0]  dbg_h0_poly,
    output wire [2:0]   dbg_h0_psc,
    output wire [6:0]   dbg_h0_pre,
    output wire         dbg_h0_frz,
    output wire         dbg_h0_z,
    output wire         dbg_h0_c,
    output wire [127:0] dbg_rf,
    output wire [4:0]   dbg_ldw    // {pending, bank and register} of the late load write
  , output wire [71:0]  dbg_h0_tg  // tick generator of hart 0: {n, cnt, k, m, acc, last, xc, pend, late}
  , output wire [3:0]   dbg_evf    // event flags 7 to 4 of the core (int6)
  , output wire [32:0]  dbg_h0_hp  // a .h write of hart 0 waiting: {valid, out, oe, out mask, oe mask} (int6)
  , output wire         dbg_injx   // ins is an injected word (int6)
`endif
);

  localparam OP_SYS = 4'h0, OP_LDI = 4'h1, OP_ADDI = 4'h2, OP_CMPI = 4'h3, OP_ALU = 4'h4,
             OP_BR = 4'h5, OP_DJNZ = 4'h6, OP_PIN = 4'h7, OP_WAITP = 4'h8, OP_TSET = 4'h9,
             OP_TSETR = 4'hA, OP_HOST = 4'hB, OP_PLAUNCH = 4'hC, OP_MEM = 4'hD, OP_CRC = 4'hE,
             OP_X = 4'hF;

  localparam SYS_HALT = 4'd1, SYS_TWAIT = 4'd2, SYS_TGETH = 4'd3, SYS_TGETL = 4'd4,
             SYS_CAPON = 4'd5, SYS_CAPOFF = 4'd6, SYS_PELSEL = 4'd7, SYS_ERXON = 4'd8,
             SYS_ETX = 4'd9, SYS_ERXW = 4'd10, SYS_ERXL = 4'd11, SYS_TPRE = 4'd12,
             SYS_EVS = 4'd13, SYS_EVC = 4'd14;

  localparam BR_JMP = 3'd0, BR_JZ = 3'd1, BR_JNZ = 3'd2, BR_JC = 3'd3, BR_JNC = 3'd4,
             BR_CALL = 3'd5, BR_RET = 3'd6, BR_JTAB = 3'd7;

  localparam CRC_MSB = 3'd0, CRC_LSB = 3'd1, CRC_SET = 3'd2, CRC_POLY = 3'd3, CRC_GETH = 3'd4,
             CRC_GETL = 3'd5;

  localparam PIN_SET = 3'd0, PIN_SHOUT = 3'd1, PIN_SHIN = 3'd2, PIN_RDP = 3'd3, PIN_WRP = 3'd4,
             PIN_WOE = 3'd5, PIN_GPO = 3'd6, PIN_GPI = 3'd7;

  reg slot;
  reg [15:0] ins;  // instruction of the hart that owns this cycle
  reg        inj_x;  // ins is an injected word

  // Instruction fields.
  wire [3:0] op     = ins[15:12];
  // ldx/stx (opcode 0xF, ins[11] = 0) keep rd in ins[10:8].
  wire [2:0] rd     = (op == OP_X) ? ins[10:8] : ins[11:9];
  // plaunch keeps the pin and value in ins[11:8], ld/st the store bit in ins[8] and
  // ldx/stx the page in ins[6:5], so their offset or address register sits in ins[2:0].
  wire [2:0] rs     = (op == OP_PLAUNCH || op == OP_MEM || op == OP_X) ? ins[2:0] : ins[8:6];
  wire [2:0] pin    = ins[8:6];
  wire [2:0] sub    = ins[5:3];
  wire       lsb    = ins[2];
  wire       od     = ins[1];
  wire       val    = ins[0];
  wire [3:0] sysop  = ins[3:0];
  wire [2:0] cond   = ins[11:9];
  wire [8:0] target = ins[8:0];
  wire [7:0] imm8   = ins[7:0];
  wire       alu_nw = ins[3];
  wire [2:0] alu_f  = ins[2:0];
  // ALU ins[4] (spare in the first encoding): add/sub take C in (adc, sbc), shl/shr rotate
  // through C (rlc, rrc), mov/and/or/xor set C to the parity of the result (par).
  wire       alu_x  = ins[4];

  // Hart state in barrel order: register set A holds the state of the hart that owns this
  // cycle, set B that of the other hart. Every clock the sets trade places (B moves to A, A,
  // updated when the hart executes, moves to B), so the executing hart reads A without a slot
  // select. hart 0 is A when slot = 0, B when slot = 1.
  wire [9:0]  pcA, pcB, lrA, lrB;
  wire [15:0] tmrA, tmrB, perA, perB, crcA, crcB, polyA, polyB;
  wire        frzA, frzB, zA, zB, cA, cB, hltA, hltB, lateA, lateB;
  wire [2:0]  pscA, pscB;
  wire [6:0]  preA, preB;
  wire [9:0]  pc0_q   = slot ? pcB : pcA;
  wire [9:0]  pc1_q   = slot ? pcA : pcB;
  wire        z0_q    = slot ? zB : zA;
  wire        z1_q    = slot ? zA : zB;
  wire        c0_q    = slot ? cB : cA;
  wire        c1_q    = slot ? cA : cB;
  wire        hlt0_q  = slot ? hltB : hltA;
  wire        hlt1_q  = slot ? hltA : hltB;
  wire        late0_q = slot ? lateB : lateA;
  wire        late1_q = slot ? lateA : lateB;

  wire [9:0]  pc_q  = pcA;
  wire [9:0]  lr_q  = lrA;
  // The next word in the segment: 511 is followed by 0 of the same segment, as before.
  wire [9:0]  pc_inc = {pc_q[9], pc_q[8:0] + 9'd1};
  wire [9:0]  pc_tgt = {pc_q[9], target};
  wire [15:0] tmr_q = tmrA;
  wire [15:0] per_q = perA;
  wire [15:0] crc_q = crcA;
  wire [15:0] poly_q = polyA;
  wire        frz_q = frzA;
  wire        z_q   = zA;
  wire        c_q   = cA;
  wire        hlt_q = hltA;
  wire        late_q = lateA;
  wire [2:0]  psc_q = pscA;
  wire [6:0]  pre_q = preA;

  // Pin output and enable registers, one pair per hart, in barrel order like the hart
  // state: A is the pair of the hart that owns this cycle, B that of the other hart.
  reg  [7:0]  outA, oeA, outB, oeB;
  wire [7:0]  out_q = outA;
  wire [7:0]  oe_q  = oeA;

  // No instruction runs in the soft reset cycle: ins still holds the stale fetch.
  wire exec = (((slot ? run[1] : run[0]) && !hlt_q) || inj_x) && !soft_rst;

  // Register file: eight bytes per hart. Port B is the late write of a load: the hart's
  // next instruction is two cycles away, so writing the byte one cycle after the load (in
  // the other hart's cycle, into the loading hart's own bank) is not visible to it.
  wire [7:0] rd_val, rs_val;
  reg        rf_we;
  reg  [7:0] rf_wdata;
  reg        ldw_pend;
  reg  [3:0] ldw_addr;

  pe_rf u_rf (
      .clk    (clk),
      .rst_n  (rst_n),
      .we_a   (rf_we && exec),
      .waddr_a({slot, rd}),
      .wdata_a(rf_wdata),
      .we_b   (ldw_pend),
      .waddr_b(ldw_addr),
      .wdata_b(dm_rdata),
      .raddr0 ({slot, rd}),
      .rdata0 (rd_val),
      .raddr1 ({slot, rs}),
      .rdata1 (rs_val)
`ifdef FORMAL
      , .dbg_flat(dbg_rf)
`endif
  );

  // Shared adder for ADD, SUB, ADDI, CMPI, DJNZ, ADC and SBC. C after a subtraction is
  // the borrow, so sbc subtracts C: rd + ~rs + !C.
  wire       is_sub = (op == OP_CMPI) || (op == OP_DJNZ) || (op == OP_ALU && alu_f == 3'd2);
  wire       use_c  = (op == OP_ALU) && alu_x && c_q;
  wire [7:0] alu_b  = (op == OP_ALU) ? rs_val : (op == OP_DJNZ) ? 8'd1 : imm8;
  wire [8:0] sum    = {1'b0, rd_val} + {1'b0, is_sub ? ~alu_b : alu_b} + {8'd0, is_sub ^ use_c};
  wire       carry  = is_sub ? !sum[8] : sum[8];

  wire       h_empty  = ins[2] ? pin_empty : in_empty;
  wire [7:0] h_data   = ins[2] ? pin_data : in_data;
  wire       h_full   = ins[2] ? pout_full : out_full;

  wire       pin_val  = pins_in[pin];
  wire [7:0] pin_mask = 8'd1 << pin;
  // waitp2: the second pin (in the rd field) is at its level (ins[4]).
  wire       pin2_hit = ins[5] && (pins_in[rd] == ins[4]);
  wire       shout_b  = lsb ? rd_val[0] : rd_val[7];

  // ISA additions of branch int6 (docs/isa3.md), all on bits the assembler left 0:
  // - waitm ra, rb (waitp with ins[3] = 1, ins[5] = 0): until (pins & ra) == (rb & ra);
  //   with ins[0] = 1 (waitm.ne) until they differ.
  // - waite ra (ins[3] = 1, ins[5] = 1): until one of the events in ra is there. Events 7
  //   to 4 are flags the two harts of the core set and clear (evs, evc); 3 is the end of
  //   this hart's timer period, 2 room in the host output FIFO, 1 a byte in the host input
  //   FIFO.
  // - .h on a pin write (low, high, rel: ins[9]; shout, wrp, woe: ins[0]): the write lands
  //   one clock later, in the other hart's clock, so a hart can place an edge on every
  //   clock of the 20 ns grid.
  // - twait.t pin (twait with ins[11] = 1): the output bit ins[10:8] of this hart toggles
  //   in the tick the period ends.
  reg  [3:0] evf;      // event flags 7 to 4
  wire       tmr_end;
  wire [7:0] ev_now   = {evf, tmr_end, !out_full, !in_empty, 1'b0};
  wire       is_waitm = !ins[5] && ins[3];
  wire       is_waite = ins[5] && ins[3];
  wire       m_hit    = is_waite ? |(ev_now & rd_val) :
                        is_waitm ? (((pins_in & rd_val) == (rs_val & rd_val)) != val) : 1'b0;
  wire       half_w   = (op == OP_PIN) && ((sub == PIN_SET) ? ins[9] :
                        (sub == PIN_SHOUT || sub == PIN_WRP || sub == PIN_WOE) ? ins[0] : 1'b0);

  // CRC: one instruction feeds n = ins[2:0] + 1 bits of rd, MSB first (rd[n-1] down to
  // rd[0]) or LSB first (rd[0] up to rd[n-1]). For MSB first a w-bit CRC and its
  // polynomial are left aligned in the 16-bit registers; for LSB first the reflected
  // polynomial and the CRC sit in the low w bits.
  // One shift chain serves both orders: LSB first is MSB first with the bit order of the
  // register, the polynomial and the result reflected (crc_rf, crc.lsb), fed rd[0] first:
  // the stage of bit i (active for i <= n - 1) then takes rd[n - 1 - i].
  wire        crc_rf  = ins[3];
  wire [7:0]  crc_rdr = {rd_val[0], rd_val[1], rd_val[2], rd_val[3], rd_val[4], rd_val[5],
                         rd_val[6], rd_val[7]};
  wire [7:0]  crc_dat = crc_rf ? (crc_rdr >> (3'd7 - ins[2:0])) : rd_val;
  reg  [15:0] crc_in, crc_p, crc_sh, crc_out;
  integer   i;
  always @* begin
    for (i = 0; i < 16; i = i + 1) begin
      crc_in[i] = crc_rf ? crc_q[15 - i] : crc_q[i];
      crc_p[i]  = crc_rf ? poly_q[15 - i] : poly_q[i];
    end
    crc_sh = crc_in;
    for (i = 7; i >= 0; i = i - 1)
      if (i <= ins[2:0])
        crc_sh = {crc_sh[14:0], 1'b0} ^ ((crc_sh[15] ^ crc_dat[i]) ? crc_p : 16'd0);
    for (i = 0; i < 16; i = i + 1)
      crc_out[i] = crc_rf ? crc_sh[15 - i] : crc_sh[i];
  end

  // A period of P ticks ends when the count reaches 1, because the reload tick counts too.
  wire tmr_zero = (tmr_q[15:1] == 15'd0);

  // Prescaler: the timer counts units of 2^psc ticks. pre counts the ticks of a unit from
  // 0 (tset, tsetr and tpre restart it); ptick is the last tick of the unit, the only tick
  // in which the count drops and a period can end. With psc = 0 every tick is a ptick.
  wire [6:0] pmask    = ~(7'h7F << psc_q);
  wire       ptick    = ((pre_q & pmask) == pmask);
  assign     tmr_end  = tmr_zero && ptick;

  wire       inj_jmp = (op == OP_BR && cond == BR_JMP) || (op == OP_X && ins[11] && !ins[10]);

  reg [9:0]  pc_d, lr_d;
  reg [15:0] tmr_d, per_d, crc_d, poly_d;
  reg [2:0]  psc_d;
  reg [6:0]  pre_d;
  reg        frz_d, z_d, c_d, hlt_d, late_d;
  reg [7:0]  out_d, oe_d;
  reg [5:0]  gpo_d;
  reg        in_pop_c, out_push_c, cap_arm_c, cap_stop_c, pel_arm_c, pel_sel_c, dm_we_c;
  reg        rx_arm_c, eth_start_c, is_mem, is_ld, dly_we_c, evs_c, evc_c;
  // Fractional tick generators (src/pe_tickgen.v, docs/tickgen.md, int6), one per hart:
  // tf_wr_c writes N, k or M (ins[7:6]) of the executing hart's generator, tf_take_c uses
  // its pending tick. tg_ready is the executing hart's generator ready.
  reg        tf_wr_c, tf_take_c;
  wire [1:0] tg_ready_h, tg_late_h, tg_tick_h;
  wire       tg_ready = slot ? tg_ready_h[1] : tg_ready_h[0];
  // pbread/pbwrite (int7): opcode 0xF with ins[11] = 0 and ins[4] = 1; su_mine: the executing hart
  // owns the core's shift unit.
  wire       su_op    = (op == OP_X) && !ins[11] && ins[4];
  wire       su_mine  = slot ? su_own[1] : su_own[0];

  always @* begin
    pc_d       = pc_inc;
    lr_d       = lr_q;
    per_d      = per_q;
    crc_d      = crc_q;
    poly_d     = poly_q;
    frz_d      = frz_q;
    z_d        = z_q;
    c_d        = c_q;
    hlt_d      = hlt_q;
    late_d     = late_q;
    tmr_d      = (tmr_q != 16'd0 && !frz_q && ptick) ? tmr_q - 16'd1 : tmr_q;
    psc_d      = psc_q;
    pre_d      = (pre_q + 7'd1) & pmask;
    out_d      = out_q;
    oe_d       = oe_q;
    gpo_d      = gpo;
    rf_we      = 1'b0;
    rf_wdata   = sum[7:0];
    in_pop_c   = 1'b0;
    out_push_c = 1'b0;
    cap_arm_c  = 1'b0;
    cap_stop_c = 1'b0;
    pel_arm_c  = 1'b0;
    pel_sel_c  = 1'b0;
    dm_we_c    = 1'b0;
    rx_arm_c   = 1'b0;
    eth_start_c = 1'b0;
    is_mem     = 1'b0;
    is_ld      = 1'b0;
    dly_we_c   = 1'b0;
    evs_c      = 1'b0;
    evc_c      = 1'b0;
    tf_wr_c    = 1'b0;
    tf_take_c  = 1'b0;

    case (op)
      OP_SYS: begin
        case (sysop)
          SYS_HALT: begin
            hlt_d = 1'b1;
            pc_d  = pc_q;
          end
          SYS_TWAIT: begin
            if (tmr_end) begin
              tmr_d = per_q;
              if (ins[11]) out_d = out_q ^ (8'd1 << ins[10:8]);   // twait.t
              // The count already reached 0: the period ended before this twait came.
              if (tmr_q == 16'd0) late_d = 1'b1;
            end else begin
              pc_d = pc_q;
            end
          end
          SYS_TGETH: begin
            rf_we    = 1'b1;
            rf_wdata = tmr_q[15:8];
          end
          SYS_TGETL: begin
            rf_we    = 1'b1;
            rf_wdata = tmr_q[7:0];
          end
          SYS_CAPON:  cap_arm_c = 1'b1;
          SYS_CAPOFF: cap_stop_c = 1'b1;
          SYS_PELSEL: pel_sel_c = 1'b1;
          // The receiver and the transmitter share the buffer: arming waits for a frame
          // being sent, and so does a new send. The frame instructions follow the ownership
          // rule of pbread/pbwrite (G11, PE_SU_ABSORB_PLAN 31 step 3): for a hart that does not own the
          // shift unit they do nothing (no send, no arm, no wait; rxwait sets Z, rxbytes writes 0).
          SYS_ERXON: begin
            if (!su_mine) ;
            else if (tx_busy) pc_d = pc_q;
            else rx_arm_c = 1'b1;
          end
          SYS_ETX: begin
            if (!su_mine) ;
            else if (tx_busy) pc_d = pc_q;
            else eth_start_c = 1'b1;
          end
          SYS_ERXW: begin
            // Wait while the receiver owns the buffer; Z=0 means a good frame is in it.
            if (!su_mine) z_d = 1'b1;
            else if (rx_own) pc_d = pc_q;
            else z_d = !(rx_done && rx_crc_ok);
          end
          SYS_ERXL: begin
            rf_we    = 1'b1;
            rf_wdata = !su_mine ? 8'd0 : (rx_len > 11'd255) ? 8'hFF : rx_len[7:0];
          end
          SYS_TPRE: begin
            psc_d = ins[6:4];
            pre_d = 7'd0;
          end
          SYS_EVS: evs_c = 1'b1;
          SYS_EVC: evc_c = 1'b1;
          default: ;
        endcase
      end

      OP_LDI: begin
        rf_we    = 1'b1;
        rf_wdata = imm8;
      end

      OP_ADDI: begin
        rf_we = 1'b1;
        z_d   = (sum[7:0] == 8'd0);
        c_d   = carry;
      end

      OP_CMPI: begin
        z_d = (sum[7:0] == 8'd0);
        c_d = carry;
      end

      OP_ALU: begin
        case (alu_f)
          3'd0: rf_wdata = rs_val;
          3'd1, 3'd2: begin
            rf_wdata = sum[7:0];
            c_d      = carry;
          end
          3'd3: rf_wdata = rd_val & rs_val;
          3'd4: rf_wdata = rd_val | rs_val;
          3'd5: rf_wdata = rd_val ^ rs_val;
          3'd6: begin
            rf_wdata = {rd_val[6:0], alu_x && c_q};
            c_d      = rd_val[7];
          end
          default: begin
            rf_wdata = {alu_x && c_q, rd_val[7:1]};
            c_d      = rd_val[0];
          end
        endcase
        // Logic functions (mov, and, or, xor) with ins[4]: C = parity of the result.
        if (alu_x && (alu_f == 3'd0 || alu_f == 3'd3 || alu_f[2:1] == 2'b10)) c_d = ^rf_wdata;
        rf_we = !alu_nw;
        z_d   = (rf_wdata == 8'd0);
      end

      OP_BR: begin
        case (cond)
          BR_JMP: pc_d = pc_tgt;
          BR_JZ:  if (z_q) pc_d = pc_tgt;
          BR_JNZ: if (!z_q) pc_d = pc_tgt;
          BR_JC:  if (c_q) pc_d = pc_tgt;
          BR_JNC: if (!c_q) pc_d = pc_tgt;
          BR_CALL: begin
            lr_d = pc_inc;
            pc_d = pc_tgt;
          end
          // The return address has all 10 bits, so ret also returns from an lcall.
          BR_RET: pc_d = lr_q;
          // Table jump: the word after jtab plus rs (0 to 255), modulo 512 in the segment.
          BR_JTAB: pc_d = {pc_q[9], pc_q[8:0] + {1'b0, rs_val} + 9'd1};
        endcase
      end

      OP_DJNZ: begin
        rf_we = 1'b1;
        if (sum[7:0] != 8'd0) pc_d = pc_tgt;
      end

      OP_PIN: begin
        case (sub)
          PIN_SET: begin
            if (od) begin
              out_d = out_q & ~pin_mask;
              oe_d  = val ? (oe_q & ~pin_mask) : (oe_q | pin_mask);
            end else begin
              out_d = val ? (out_q | pin_mask) : (out_q & ~pin_mask);
              oe_d  = oe_q | pin_mask;
            end
          end
          PIN_SHOUT: begin
            rf_we    = 1'b1;
            rf_wdata = lsb ? {rd_val[0], rd_val[7:1]} : {rd_val[6:0], rd_val[7]};
            if (od) begin
              out_d = out_q & ~pin_mask;
              oe_d  = shout_b ? (oe_q & ~pin_mask) : (oe_q | pin_mask);
            end else begin
              out_d = shout_b ? (out_q | pin_mask) : (out_q & ~pin_mask);
              oe_d  = oe_q | pin_mask;
            end
          end
          PIN_SHIN: begin
            rf_we    = 1'b1;
            rf_wdata = lsb ? {pin_val, rd_val[7:1]} : {rd_val[6:0], pin_val};
            z_d      = !pin_val;
          end
          PIN_RDP: begin
            rf_we    = 1'b1;
            rf_wdata = pins_in;
          end
          PIN_WRP: out_d = rd_val;
          PIN_WOE: oe_d = rd_val;
          PIN_GPO: gpo_d = rd_val[5:0];
          default: begin
            rf_we    = 1'b1;
            rf_wdata = {3'd0, gpi};
          end
        endcase
      end

      OP_WAITP: begin
        // ins[0]=level, ins[1]=enable timeout, ins[2]=freeze the timer on match.
        // ins[5]=1 (waitp2): a second pin ins[11:9] at level ins[4] also ends the wait,
        // and C tells which pin did: 1 when the second pin is at its level.
        // ins[3]=1: waitm (ins[5]=0) or waite (ins[5]=1) instead, with the same timeout and
        // freeze bits; C is left alone.
        if (ins[3] ? m_hit : (pin_val == val || pin2_hit)) begin
          if (ins[2]) frz_d = 1'b1;
          if (ins[1]) z_d = 1'b0;
          if (ins[5] && !ins[3]) c_d = pin2_hit;
        end else if (ins[1] && tmr_end) begin
          z_d = 1'b1;
          if (ins[5] && !ins[3]) c_d = 1'b0;
        end else begin
          pc_d = pc_q;
        end
      end

      OP_TSET: begin
        tmr_d = {4'd0, ins[11:0]};
        per_d = {4'd0, ins[11:0]};
        frz_d = 1'b0;
        pre_d = 7'd0;
      end

      OP_TSETR: begin
        tmr_d = {rd_val, rs_val};
        per_d = {rd_val, rs_val};
        frz_d = 1'b0;
        pre_d = 7'd0;
      end

      OP_HOST: begin
        // ins[0]=0 receive from host, 1 send to host. ins[1]=do not block. ins[2]=1: the
        // peer FIFOs of the other core instead (rxp, txp).
        if (!ins[0]) begin
          if (!h_empty) begin
            rf_we    = 1'b1;
            rf_wdata = h_data;
            in_pop_c = 1'b1;
            z_d      = 1'b0;
          end else if (ins[1]) begin
            z_d = 1'b1;
          end else begin
            pc_d = pc_q;
          end
        end else begin
          if (!h_full) begin
            out_push_c = 1'b1;
            z_d        = 1'b0;
          end else if (ins[1]) begin
            z_d = 1'b1;
          end else begin
            pc_d = pc_q;
          end
        end
      end

      OP_PLAUNCH: begin
        // ins[11:9]=pin, ins[8]=value, ins[7]=0: ins[6:0] signed offset, 1: offset in r[ins[2:0]].
        // One reservation at a time: wait for the pending launch like twait waits for the timer.
        if (pel_busy) pc_d = pc_q;
        else pel_arm_c = 1'b1;
      end

      OP_MEM: begin
        // ins[8]=0 load rd, 1 store rd. ins[7]=0: address ins[6:0], 1: address in r[ins[2:0]].
        // A load from the SRAM writes rd in the next cycle (port B); an I/O load now.
        is_mem = 1'b1;
        if (ins[8]) begin
          dm_we_c = 1'b1;
        end else begin
          is_ld    = 1'b1;
          rf_we    = dm_io;
          rf_wdata = dm_io_rdata;
        end
      end

      OP_X: begin
        if (ins[11]) begin
          // ljmp / lcall: ins[9:0], any segment; lcall keeps the next word in lr.
          if (ins[10]) lr_d = pc_inc;
          pc_d = ins[9:0];
        end else if (ins[4:3] == 2'b00) begin
          // ldx / stx rd, page:[ra]: byte {ins[6:5], r[ra]} of the shared SRAM, like ld/st.
          is_mem = 1'b1;
          if (ins[7]) begin
            dm_we_c = 1'b1;
          end else begin
            is_ld = 1'b1;
          end
        end else if (ins[4:3] == 2'b01 && !ins[5]) begin
          // dlyw sel, rs / dlyr rd, sel / dlyr.cal rd: delay line register ins[2:0]
          // (pelper rd, frac|int|hi is dlyr.cal with ins[2:0] = 1 to 3, v4). Only
          // their own encodings (ins[7:5] = 100 and 0q0): 1111 0xxx 1100 1xxx does nothing
          // (int6; before, the whole ins[4:3] = 01 group was decoded by ins[7] alone).
          if (ins[7:6] == 2'b10) begin
            dly_we_c = 1'b1;
          end else if (!ins[7]) begin
            rf_we    = 1'b1;
            rf_wdata = dly_rdata;
          end
        end else if (ins[4:3] == 2'b01) begin
          // Tick generator of this hart (int6): tfn, tfk, tfm ra, rb (ins[7:6] = 00, 01, 10)
          // write N, k, M = {r[ins[10:8]], r[ins[2:0]]}; twait.f (0xF0E8) waits until a tick
          // is pending and uses it, twait.f.nb (0xF0E9) uses one if pending, Z = 1 if none.
          // Flags are kept but for twait.f.nb's Z; the other words of the group do nothing.
          if (ins[7:6] != 2'b11) begin
            tf_wr_c = 1'b1;
          end else if (ins[10:8] == 3'd0 && ins[2:1] == 2'd0) begin
            tf_take_c = tg_ready;
            if (ins[0]) z_d = !tg_ready;
            else if (!tg_ready) pc_d = pc_q;
          end
        end else begin
          // pbread rd, sel / pbwrite sel, rs (int7, docs/pblock.md): ins[4] = 1, register {ins[5],
          // ins[3:0]} of the shift unit, ins[7] = write (the data is rd = ins[10:8]), ins[6]
          // = .nb. The owner's access completes with Z = 0 (C kept) or stalls like txb: the
          // blocking form repeats in the next tick, .nb gives up with Z = 1. For a hart that
          // does not own the SU both forms do nothing: pbread writes 0, .nb sets Z, no stall.
          if (!su_mine) begin
            if (!ins[7]) begin
              rf_we    = 1'b1;
              rf_wdata = 8'd0;
            end
            if (ins[6]) z_d = 1'b1;
          end else if (su_stall) begin
            if (ins[6]) z_d = 1'b1;
            else pc_d = pc_q;
          end else begin
            z_d = 1'b0;
            if (!ins[7]) begin
              rf_we    = 1'b1;
              rf_wdata = su_rdata;
            end
          end
        end
      end

      OP_CRC: begin
        case (sub)
          CRC_MSB, CRC_LSB: crc_d = crc_out;
          CRC_SET:  crc_d = {rd_val, rs_val};
          CRC_POLY: poly_d = {rd_val, rs_val};
          CRC_GETH: begin
            rf_we    = 1'b1;
            rf_wdata = crc_q[15:8];
          end
          CRC_GETL: begin
            rf_we    = 1'b1;
            rf_wdata = crc_q[7:0];
          end
          default: ;
        endcase
      end

      default: ;
    endcase
    // The SRAM refused the access at this edge (a steal): the instruction waits one tick
    // like any stall, so only the timer moves.
    // An injected word leaves the PC alone unless it is jmp or ljmp.
    if ((is_mem && !dm_skip && !dm_gnt) || (inj_x && !inj_jmp)) pc_d = pc_q;
  end

  // Set A takes set B (the other hart owns the next cycle); set B takes set A, with the
  // instruction's results when it executes. A soft reset gives hart 0 (A, slot 0 next) and
  // hart 1 (B) their reset state.
  pe_hart_regs u_hartA (
      .clk     (clk),
      .rst_n   (rst_n),
      .clear   (soft_rst),
      .clear_pc(10'd0),
      .we      (1'b1),
      .pc_d    (pcB),
      .lr_d    (lrB),
      .tmr_d   (tmrB),
      .per_d   (perB),
      .frozen_d(frzB),
      .z_d     (zB),
      .c_d     (cB),
      .halted_d(hltB),
      .late_d  (lateB),
      .crc_d   (crcB),
      .poly_d  (polyB),
      .psc_d   (pscB),
      .pre_d   (preB),
      .pc      (pcA),
      .lr      (lrA),
      .tmr     (tmrA),
      .per     (perA),
      .frozen  (frzA),
      .z       (zA),
      .c       (cA),
      .halted  (hltA),
      .late    (lateA),
      .crc     (crcA),
      .poly    (polyA),
      .psc     (pscA),
      .pre     (preA)
  );

  pe_hart_regs u_hartB (
      .clk     (clk),
      .rst_n   (rst_n),
      .clear   (soft_rst),
      .clear_pc(start1),
      .we      (1'b1),
      .pc_d    (exec ? pc_d : pcA),
      .lr_d    (exec ? lr_d : lrA),
      .tmr_d   (exec ? tmr_d : tmrA),
      .per_d   (exec ? per_d : perA),
      .frozen_d(exec ? frz_d : frzA),
      .z_d     (exec ? z_d : zA),
      .c_d     (exec ? c_d : cA),
      .halted_d(exec ? hlt_d : hltA),
      .late_d  (exec ? late_d : lateA),
      .crc_d   (exec ? crc_d : crcA),
      .poly_d  (exec ? poly_d : polyA),
      .psc_d   (exec ? psc_d : pscA),
      .pre_d   (exec ? pre_d : preA),
      .pc      (pcB),
      .lr      (lrB),
      .tmr     (tmrB),
      .per     (perB),
      .frozen  (frzB),
      .z       (zB),
      .c       (cB),
      .halted  (hltB),
      .late    (lateB),
      .crc     (crcB),
      .poly    (polyB),
      .psc     (pscB),
      .pre     (preB)
  );

  // Per-hart views of the barrel-order registers under the names of the former per-hart
  // registers (u_hart0.pc, out0_q and so on), for test probes; unused, so synthesis drops them.
  generate if (1) begin : u_hart0
    wire [9:0]  pc     = slot ? pcB : pcA;
    wire [9:0]  lr     = slot ? lrB : lrA;
    wire [15:0] tmr    = slot ? tmrB : tmrA;
    wire [15:0] per    = slot ? perB : perA;
    wire        frozen = slot ? frzB : frzA;
    wire        z      = slot ? zB : zA;
    wire        c      = slot ? cB : cA;
    wire        halted = slot ? hltB : hltA;
    wire        late   = slot ? lateB : lateA;
    wire [15:0] crc    = slot ? crcB : crcA;
    wire [15:0] poly   = slot ? polyB : polyA;
    wire [2:0]  psc    = slot ? pscB : pscA;
    wire [6:0]  pre    = slot ? preB : preA;
  end endgenerate
  generate if (1) begin : u_hart1
    wire [9:0]  pc     = slot ? pcA : pcB;
    wire [9:0]  lr     = slot ? lrA : lrB;
    wire [15:0] tmr    = slot ? tmrA : tmrB;
    wire [15:0] per    = slot ? perA : perB;
    wire        frozen = slot ? frzA : frzB;
    wire        z      = slot ? zA : zB;
    wire        c      = slot ? cA : cB;
    wire        halted = slot ? hltA : hltB;
    wire        late   = slot ? lateA : lateB;
    wire [15:0] crc    = slot ? crcA : crcB;
    wire [15:0] poly   = slot ? polyA : polyB;
    wire [2:0]  psc    = slot ? pscA : pscB;
    wire [6:0]  pre    = slot ? preA : preB;
  end endgenerate
  wire [7:0]  out0_q = slot ? outB : outA;
  wire [7:0]  oe0_q  = slot ? oeB : oeA;
  wire [7:0]  out1_q = slot ? outA : outB;
  wire [7:0]  oe1_q  = slot ? oeA : oeB;

  // One tick generator per hart. It counts while the hart may run (its run bit as the debug
  // unit passes it, go, and not halted), in every clock of that: a debug step covers both
  // clocks of the hart's tick, a start or stop by CTRL and the clear of a breakpoint count
  // from the clock they land in, which can be the other hart's (docs/debug.md). A soft
  // reset stops and clears it.
  generate if (TG) begin : g_tg
  pe_tickgen u_tg0 (
      .clk  (clk),
      .rst_n(rst_n),
      .clear(soft_rst),
      .run  (run[0] && !hlt0_q),
      .wr   (exec && !slot && tf_wr_c),
      .wsel (ins[7:6]),
      .wdata({rd_val, rs_val}),
      .take (exec && !slot && tf_take_c),
      .tick (tg_tick_h[0]),
      .ready(tg_ready_h[0]),
      .late (tg_late_h[0])
`ifdef FORMAL
    , .dbg_n(dbg_h0_tg[71:56]), .dbg_cnt(dbg_h0_tg[55:40]), .dbg_k(dbg_h0_tg[39:28]),
      .dbg_m(dbg_h0_tg[27:16]), .dbg_acc(dbg_h0_tg[15:4]), .dbg_fon(), .dbg_last(dbg_h0_tg[3]),
      .dbg_xc(dbg_h0_tg[2]), .dbg_pend(dbg_h0_tg[1])
`endif
  );

  pe_tickgen u_tg1 (
      .clk  (clk),
      .rst_n(rst_n),
      .clear(soft_rst),
      .run  (run[1] && !hlt1_q),
      .wr   (exec && slot && tf_wr_c),
      .wsel (ins[7:6]),
      .wdata({rd_val, rs_val}),
      .take (exec && slot && tf_take_c),
      .tick (tg_tick_h[1]),
      .ready(tg_ready_h[1]),
      .late (tg_late_h[1])
  );
  end else begin : g_no_tg
    assign tg_tick_h = 2'b00;
    assign tg_ready_h = 2'b00;
    assign tg_late_h = 2'b00;
`ifdef FORMAL
    assign dbg_h0_tg = 0;
`endif
  end endgenerate

  // The word read now is executed two cycles later by the same hart: its next PC if
  // it runs in this cycle, otherwise its PC as it stands. Around a soft reset the host
  // announces it one cycle ahead, so word 0 (hart 0, first after the reset) is asked
  // for in that cycle and word start1 (hart 1, second) in the soft reset cycle: both
  // harts start at the same clocks as with an asynchronous memory.
  assign fetch_addr = soft_rst_next ? 10'd0 : soft_rst ? start1 : exec ? pc_d : pc_q;

  // The next clock is hart inj_hart's: its instruction is the injected word.
  wire inj_ld = inj_req && (slot != inj_hart) && !soft_rst;
  assign inj_ack = inj_ld;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ins   <= 16'd0;
      inj_x <= 1'b0;
    end else begin
      ins   <= inj_ld ? inj_word : fetch_ins;
      inj_x <= inj_ld;
    end

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ldw_pend <= 1'b0;
      ldw_addr <= 4'd0;
    end else begin
      ldw_pend <= exec && is_ld && !dm_skip && dm_gnt;
      ldw_addr <= {slot, rd};
    end

  // Next values of the pin registers: the executing hart writes its own pair, then a
  // launch writes one output bit of the hart that armed it, the same register as its
  // low/high (the later write wins). The enable is left to the program.
  // A .h write waits one clock in hp*: it then lands in the hart's own pair, in the other
  // hart's clock (that hart writes its own pair, so the two never meet).
  // One staging set serves both harts: a .h write lands in the next clock, before the
  // writing hart can stage another, and that clock is the other hart's (hp_v), so the
  // write belongs to hart !slot when it lands.
  reg       hp_v;
  reg [7:0] hp_out, hp_oe;
  // The bits a .h write lands. A one-pin form (low, high, rel, shout) lands its pin, so it
  // wins over a launch (PEL) on that pin in the clock between (the later write wins). A port
  // form (wrp, woe) lands only the bits it changes. Either way a launch on another output
  // bit of the hart in the clock between keeps its bit. No other write reaches the hart's
  // enable bits in that clock, so the enable lands whole (no enable mask).
  reg [7:0] hp_mo;
  wire      h_pin  = (sub == PIN_SET) || (sub == PIN_SHOUT);
  wire [7:0] h_mo  = h_pin ? pin_mask : (out_d ^ out_q);
  // A waiting .h write is the other hart's (pair B), the executing hart writes pair A.
  reg [7:0] outA_n, oeA_n, outB_n, oeB_n;
  always @* begin
    outA_n = outA;
    oeA_n  = oeA;
    outB_n = outB;
    oeB_n  = oeB;
    if (hp_v) begin
      outB_n = (outB & ~hp_mo) | (hp_out & hp_mo);
      oeB_n  = hp_oe;
    end
    if (exec && !half_w) begin
      outA_n = out_d;
      oeA_n  = oe_d;
    end
    if (pel_fire && !pel_fire_oe) begin
      if (pel_fire_hart == slot) outA_n[pel_fire_pin] = pel_fire_val;
      else outB_n[pel_fire_pin] = pel_fire_val;
    end
    // v2 C1: an open-drain launch moves the enable bit instead (1 pulls, 0 releases)
    if (pel_fire && pel_fire_oe) begin
      if (pel_fire_hart == slot) oeA_n[pel_fire_pin] = pel_fire_val;
      else oeB_n[pel_fire_pin] = pel_fire_val;
    end
  end

  // Pin drive: a hart that enables a pin pulls it to its output bit, a hart that does
  // not enable it leaves it alone. The pin is enabled when either hart enables it and
  // is low when either hart drives it low, like an open-drain bus with a pull-up:
  // whichever hart drives low wins, and a pin both release is an input (output bit 0).
  // pin_out and pin_oe are registered from the next values, so the pads change in the
  // same clock as the hart's registers (but for the staged moves below, which the line
  // does not show) and come straight from flip-flops, as with the
  // single register pair before: a combinational AND of the hart registers could show
  // a short pulse when a hart's output and enable bits change in the same clock.
  assign own_low  = (oeA_n & ~outA_n) | (oeB_n & ~outB_n);
  assign own_high = (oeA_n & outA_n) | (oeB_n & outB_n);
  assign own_oe   = oeA_n | oeB_n;
  wire [7:0] drive_low  = own_low | peer_low;
  wire [7:0] drive_high = own_high | peer_high;
  // What the hart registers ask of the pads (all released, output 0, in a soft reset).
  wire [7:0] want_out   = soft_rst ? 8'd0 : (drive_high & ~drive_low);
  wire [7:0] want_oe    = soft_rst ? 8'd0 : (own_oe | peer_oe);
  // No pad changes its output and its enable bit at the same edge in the two moves where
  // the step in between would be low: release to push-pull high (output 0 to 1, enable 0
  // to 1) and back. The output moves first on the way up (the pin stays released for one
  // more clock), the enable first on the way down (the output follows one clock later
  // while the pin is released). A pulled-up line is high in both orders, so whichever of
  // the two pad inputs arrives first, in a netlist simulation or on silicon, the line
  // shows no pulse (docs/dual_role.md, Pad timing).
  // The pad flip-flops and this rule are in pe_pad, with the falling-edge part for the
  // Protocol Block's half-clock edges (PE_SU_ABSORB_PLAN 21.6).
  pe_pad u_pad (
      .clk       (clk),
      .rst_n     (rst_n),
      .want_out  (want_out),
      .want_oe   (want_oe),
      .pb_oe     (soft_rst ? 8'd0 : pb_oe),
      .pb_flip   (pb_flip),
      .others_low(own_low | other_low),
      .pin_out   (pin_out),
      .pin_oe    (pin_oe),
      .pin_x     (pin_x)
  );

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      hp_v    <= 1'b0;
      hp_out  <= 8'd0;
      hp_oe   <= 8'd0;
      hp_mo   <= 8'd0;
      evf     <= 4'd0;
    end else if (soft_rst) begin
      hp_v    <= 1'b0;
      evf     <= 4'd0;
    end else begin
      hp_v    <= exec && half_w;
      if (exec && half_w) begin
        hp_out  <= out_d;
        hp_oe   <= oe_d;
        hp_mo   <= h_mo;
      end
      // evs n, evc n with n = 4 to 7 (one hart runs per clock, so one write at a time).
      if (exec && evs_c && ins[10]) evf[ins[9:8]] <= 1'b1;
      if (exec && evc_c && ins[10]) evf[ins[9:8]] <= 1'b0;
    end
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      slot        <= 1'b0;
      outA        <= 8'd0;
      oeA         <= 8'd0;
      outB        <= 8'd0;
      oeB         <= 8'd0;
      gpo         <= 6'd0;
      pel_ref_pin <= 3'd0;
      pel_ref_pol <= 1'b0;
      pel_ref_oe  <= 1'b0;
    end else if (soft_rst) begin
      slot        <= 1'b0;
      outA        <= 8'd0;
      oeA         <= 8'd0;
      outB        <= 8'd0;
      oeB         <= 8'd0;
      gpo         <= 6'd0;
      pel_ref_pin <= 3'd0;
      pel_ref_pol <= 1'b0;
      pel_ref_oe  <= 1'b0;
    end else begin
      // The pairs trade places with the slot.
      slot    <= !slot;
      outA    <= outB_n;
      oeA     <= oeB_n;
      outB    <= outA_n;
      oeB     <= oeA_n;
      if (exec) begin
        gpo <= gpo_d;
        if (pel_sel_c) begin
          pel_ref_pin <= ins[8:6];
          pel_ref_pol <= ins[5];
          pel_ref_oe  <= ins[4];
        end
      end
      // The other core's writes, unless this core writes the same register now.
      if (peer_gpo_we && !gpo_we) gpo <= peer_gpo;
      if (peer_sel_we && !sel_we) begin
        pel_ref_pin <= peer_sel_pin;
        pel_ref_pol <= peer_sel_pol;
        pel_ref_oe  <= peer_sel_oe;
      end
    end
  end

  assign out_data = rd_val;
  assign in_pop   = in_pop_c && exec && !ins[2];
  assign out_push = out_push_c && exec && !ins[2];
  assign pin_pop  = in_pop_c && exec && ins[2];
  assign pout_push = out_push_c && exec && ins[2];
  assign gpo_we   = exec && (op == OP_PIN) && (sub == PIN_GPO);
  assign gpo_wd   = rd_val[5:0];
  assign sel_we   = exec && pel_sel_c;
  assign sel_pin  = ins[8:6];
  assign sel_pol  = ins[5];
  assign sel_oe   = ins[4];
  assign dm_req   = is_mem && exec;
  assign dm_we    = dm_we_c && exec;
  assign dm_addr  = (op == OP_X || ins[7]) ? rs_val : {1'b0, ins[6:0]};
  assign dm_x     = (op == OP_X);
  assign dm_page  = ins[6:5];
  assign dly_we   = dly_we_c && exec;
  assign dly_sel  = ins[2:0];
  assign dly_rcal = ins[6];
  // The shift unit sees only the owner's executing pbread/pbwrite (pe_pblock ignores a stalled access).
  assign su_wr    = exec && su_op && su_mine && ins[7];
  assign su_rd    = exec && su_op && su_mine && !ins[7];
  assign su_sel   = {ins[5], ins[3:0]};
  assign rx_arm   = rx_arm_c && exec;
  assign tx_start = eth_start_c && exec;
  assign tx_len  = rd_val;
  assign dm_wdata = rd_val;
  assign cap_arm  = cap_arm_c && exec;
  assign cap_stop = cap_stop_c && exec;
  assign pel_arm  = pel_arm_c && exec;
  assign pel_arm_hart = slot;
  assign pel_arm_pin = ins[11:9];
  assign pel_arm_val = ins[8];
  assign pel_arm_off = ins[7] ? rs_val : {ins[6], ins[6:0]};
  assign halted   = {hlt1_q, hlt0_q};
  // A tick lost by the hart's generator (twait.f too late) joins the hart's late flag.
  assign late     = {late1_q | tg_late_h[1], late0_q | tg_late_h[0]};
  assign pc0      = pc0_q;
  assign pc1      = pc1_q;
  assign slot_o   = slot;
  assign flags    = {z1_q, c1_q, z0_q, c0_q};

`ifdef FORMAL
  assign dbg_slot   = slot;
  assign dbg_ins    = ins;
  assign dbg_h0_out = slot ? outB : outA;
  assign dbg_h0_oe  = slot ? oeB : oeA;
  assign dbg_h0_lr  = slot ? lrB : lrA;
  assign dbg_h0_tmr = slot ? tmrB : tmrA;
  assign dbg_h0_per = slot ? perB : perA;
  assign dbg_h0_crc = slot ? crcB : crcA;
  assign dbg_h0_poly = slot ? polyB : polyA;
  assign dbg_h0_psc = slot ? pscB : pscA;
  assign dbg_h0_pre = slot ? preB : preA;
  assign dbg_h0_frz = slot ? frzB : frzA;
  assign dbg_h0_z   = z0_q;
  assign dbg_h0_c   = c0_q;
  assign dbg_ldw    = {ldw_pend, ldw_addr};
  assign dbg_h0_tg[0] = tg_late_h[0];
  assign dbg_evf    = evf;
  assign dbg_h0_hp  = {hp_v && slot, hp_out, hp_oe, hp_mo, 8'hFF};
  assign dbg_injx   = inj_x;
`endif

endmodule
