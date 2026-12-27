// 설명서만 보고 쓴 명령어 집합 모델: 한 hart 의 한 틱을 조합 논리로 적은 것
//
// isa_step: what one hart does in one tick, written from the manual alone.
//
// References: A = architecture.md, I = isa3.md, T = tickgen.md, D = dly.md, P = petime.md, O = overview.md,
// B = pblock.md (only its passages on pbread, pbwrite, .nb and the owner), each with its line number. "CHOICE n"
// marks a place where the manual is silent, unclear or contradicts itself; notes.md lists them all under the same
// number.
//
// One tick is two clocks (A75):
//   clock A  the hart's own clock. The instruction runs; what it writes is there after the edge that ends it (O252).
//   clock B  the next clock, which belongs to the other hart of the core. Only four things of this hart move in it:
//            the byte of a load arrives (A285), a ".h" pin write lands (I41), the tick generator counts (A420) and a
//            launch may fire (A319).
// The s_ inputs are the state at the start of clock A, the n_ outputs the state at the end of clock B (= the start
// of the hart's next own clock). Every n_ output except n_r after a load, n_out, n_oe and n_tg_* has its value
// already at the end of clock A; a_out and a_oe give the pin registers between the two clocks.
// The w_ inputs are what the hart sees of the world, in clock A unless the comment says clock B.
// The q_ outputs are what the instruction asks of the world in clock A. The world does the rest.
//
// Not in the model: soft reset (A149; no instruction runs in that cycle), the debug unit, the pads and their timing
// rule (A71), and everything behind a q_ output. The comment of each state input gives its value after a soft reset.

module isa_step (
    input  wire [15:0] instr,          // the instruction word (A153)

    // ---- state of the hart before the tick ------------------------------------------------------------------------
    input  wire [63:0] s_r,            // r0 to r7, r0 in bits 7:0 (A153); a soft reset keeps them (A149)
    input  wire        s_z,            // flag Z (A144); soft reset 0
    input  wire        s_c,            // flag C (A144); soft reset 0
    input  wire [9:0]  s_pc,           // PC, bit 9 is the segment (A369); soft reset 0, or START1, START3
    input  wire [9:0]  s_ret,          // return address, one level (A110, A369); soft reset 0
    input  wire        s_halted,       // the hart has run a halt (A148); soft reset 0
    input  wire        s_late,         // sticky late flag of twait (A97); soft reset 0
    input  wire [15:0] s_count,        // timer: units left of the period (A99, A123); soft reset 0
    input  wire [15:0] s_period,       // timer: the period that a twait loads again (A97, A123); soft reset 0
    input  wire        s_freeze,       // timer: stopped by a .frz match (A121, A123); soft reset 0
    input  wire [2:0]  s_prescale,     // timer: n of tpre, the unit is 2^n ticks (A99); soft reset 0
    input  wire [6:0]  s_unit,         // timer: ticks of the present unit that are over, 0 to 2^n - 1 (A99)
    input  wire [15:0] s_crc,          // CRC register (A298); soft reset 0
    input  wire [15:0] s_poly,         // CRC polynomial register (A298); soft reset 0
    input  wire [7:0]  s_out,          // output bits of this hart for P0 to P7 (A71); soft reset 0
    input  wire [7:0]  s_oe,           // enable bits of this hart for P0 to P7 (A71); soft reset 0
    input  wire [7:4]  s_ev,           // event flags 7 to 4, shared by the two harts of a core (I31, I37); soft reset 0
    input  wire [15:0] s_tg_n,         // tick generator: N, 0 = stopped (T25); soft reset 0
    input  wire [11:0] s_tg_k,         // tick generator: k (T25); soft reset 0
    input  wire [11:0] s_tg_m,         // tick generator: M (T25); soft reset 0
    input  wire [16:0] s_tg_left,      // tick generator: clocks left of this period, this one included; 1 = last (T50)
    input  wire [11:0] s_tg_acc,       // tick generator: the accumulator (T37)
    input  wire        s_tg_pend,      // tick generator: a tick is pending (T51); soft reset 0
    input  wire        s_tg_late,      // tick generator: its own sticky late flag (T52, T77); soft reset 0

    // ---- what the hart sees of the world --------------------------------------------------------------------------
    input  wire        w_run,          // the hart's run bit in clock A (A95)
    input  wire        w_run_b,        // the hart's run bit in clock B; only the tick generator looks at it (A420, T353)
    input  wire [7:0]  w_pins,         // P0 to P7 after the synchronizer (A71)
    input  wire [4:0]  w_gpi,          // general inputs gpi0 to gpi4 (O210)
    input  wire        w_in_empty,     // host input FIFO of the core is empty (A146)
    input  wire [7:0]  w_in_data,      // its oldest byte
    input  wire        w_out_full,     // host output FIFO of the core is full (A146)
    input  wire        w_peer_empty,   // peer FIFO towards this core is empty (A383, O444)
    input  wire [7:0]  w_peer_data,    // its oldest byte
    input  wire        w_peer_full,    // peer FIFO towards the other core is full (A383, O444)
    input  wire        w_mem_refused,  // the port of the shared SRAM is given to somebody else at the end of clock A (A287)
    input  wire [7:0]  w_mem_rdata,    // clock B: the byte at q_mem_addr (A285)
    input  wire        w_fb_locked,    // a store to the frame buffer is dropped now (A269, A272, A373); 0 on core 1 (A386)
    input  wire        w_pel_busy,     // a launch is pending, or core 0 arms in this clock and this is core 1 (A319, A385)
    input  wire [22:0] w_per,          // period estimate of the launcher, 15.8 fixed point (A317, A337)
    input  wire        w_fire_a,       // a launch that this hart armed fires in clock A (A319)
    input  wire [2:0]  w_fire_a_pin,   // its pin
    input  wire        w_fire_a_val,   // its value
    input  wire        w_fire_a_oe,    // 1: it was armed with pelsel.oe and changes the enable bit (A323)
    input  wire        w_fire_b,       // a launch that this hart armed fires in clock B
    input  wire [2:0]  w_fire_b_pin,   // its pin
    input  wire        w_fire_b_val,   // its value
    input  wire        w_fire_b_oe,    // 1: it changes the enable bit
    input  wire [63:0] w_dly,          // the eight delay line registers, register 0 in bits 7:0 (D54)
    input  wire [7:0]  w_cal,          // calibration value {in range, 0, taps per clock} (A113, D72)
    input  wire        w_pb_owner,     // this hart owns the Protocol Block of its core (A405, A428, B215, B768)
    input  wire        w_pb_ready,     // the pbread or pbwrite of this clock completes: the block does not say "stall" (B48)
    input  wire [7:0]  w_pb_rdata,     // the byte that it gives to a pbread
    input  wire        w_tx_busy,      // a frame is being sent (A428); 0 on core 1 (A386)
    input  wire        w_rx_busy,      // the receiver is armed or receiving, it has not stopped (A428); 0 on core 1
    input  wire        w_rx_good,      // a frame with a good FCS is in the buffer (A428); 0 on core 1
    input  wire [10:0] w_rx_len,       // received length (A128, A243); 0 on core 1

    // ---- what the word is -----------------------------------------------------------------------------------------
    output wire        defined,        // 1: the manual says what this word does; 0: nothing is claimed
    output reg  [6:0]  form,           // number of the instruction form, as in notes.md; 0 when not defined
    output wire        exec,           // the hart runs this word in this tick: run bit set and not halted (A95, A148)
    output wire        ends,           // the instruction ends in this tick; 0: the hart stays at it (or does not run)

    // ---- state of the hart after the tick (the names are those of the s_ inputs) ----------------------------------
    output wire [63:0] n_r,
    output wire        n_z,
    output wire        n_c,
    output wire [9:0]  n_pc,
    output wire [9:0]  n_ret,
    output wire        n_halted,
    output wire        n_late,
    output wire [15:0] n_count,
    output wire [15:0] n_period,
    output wire        n_freeze,
    output wire [2:0]  n_prescale,
    output wire [6:0]  n_unit,
    output wire [15:0] n_crc,
    output wire [15:0] n_poly,
    output wire [7:0]  n_out,          // at the end of clock B
    output wire [7:0]  n_oe,           // at the end of clock B
    output wire [7:0]  a_out,          // output bits between the clocks: the end of clock A
    output wire [7:0]  a_oe,           // enable bits between the clocks: the end of clock A
    output wire [7:4]  n_ev,           // as this hart leaves them at the end of clock A; the other hart may write in B
    output wire [15:0] n_tg_n,
    output wire [11:0] n_tg_k,
    output wire [11:0] n_tg_m,
    output wire [16:0] n_tg_left,
    output wire [11:0] n_tg_acc,
    output wire        n_tg_pend,
    output wire        n_tg_late,
    output wire        late_status,    // the late flag as the host reads it: n_late or n_tg_late (A420, T77)

    // ---- what the instruction asks of the world -------------------------------------------------------------------
    output wire        q_in_pop,       // take the oldest byte of the host input FIFO (rxb)
    output wire        q_out_push,     // put q_fifo_data into the host output FIFO (txb)
    output wire        q_peer_pop,     // take the oldest byte of the peer FIFO towards this core (rxp)
    output wire        q_peer_push,    // put q_fifo_data into the peer FIFO towards the other core (txp)
    output wire [7:0]  q_fifo_data,    // the byte of txb or txp
    output wire        q_mem,          // a load or store asks for the shared SRAM (also when w_mem_refused = 1)
    output wire        q_mem_we,       // 1: it is a store
    output wire [9:0]  q_mem_addr,     // byte address in the 1 KB shared SRAM (A282, A373)
    output wire [7:0]  q_mem_wdata,    // the byte of a store
    output wire        q_mem_drop,     // the store is under the frame buffer rule and w_fb_locked = 1: nothing is written
    output wire        q_steal,        // the hart was refused at its edge: sets the sticky steal flag (A287)
    output wire        q_arm,          // arm the launcher (plaunch, plaunchr)
    output wire [2:0]  q_arm_pin,      // pin of the launch
    output wire        q_arm_val,      // value of the launch
    output wire [7:0]  q_arm_off,      // offset in clocks, two's complement (A125)
    output wire        q_pelsel,       // write the reference of the launcher (pelsel)
    output wire [2:0]  q_pelsel_pin,   // reference pin
    output wire        q_pelsel_pol,   // 1 = rising edge, 0 = falling edge
    output wire        q_pelsel_oe,    // 1 = launches armed afterwards change the enable bit (A126, A323)
    output wire        q_cap_on,       // capon: arm the capture (A307)
    output wire        q_cap_off,      // capoff: stop the capture (A406)
    output wire        q_gpo,          // write the general outputs (gpo)
    output wire [5:0]  q_gpo_data,     // gpo0 to gpo5 (O213)
    output wire        q_dly,          // write a delay line register (dlyw)
    output wire [2:0]  q_dly_sel,      // its number (D70)
    output wire [7:0]  q_dly_data,     // the byte
    output wire        q_rx_arm,       // rxarm: arm the receiver (A428)
    output wire        q_tx_frame,     // txframe: send a frame from the frame buffer (A428)
    output wire [7:0]  q_tx_len,       // its length in bytes
    output wire        q_pb_rd,        // pbread of the owner asks in this clock (B206)
    output wire        q_pb_wr,        // pbwrite of the owner asks in this clock (B207)
    output wire        q_pb_nb,        // the .nb form: the hart does not wait
    output wire [4:0]  q_pb_sel,       // register number {S, cccc} (B206)
    output wire [7:0]  q_pb_wdata      // the byte of a pbwrite
);

    // ==== 1. Numbers of the instruction forms; notes.md has one line for each ======================================
    localparam [6:0]
        F_NONE     = 7'd0,
        F_NOP      = 7'd1,    F_HALT     = 7'd2,    F_TWAIT    = 7'd3,    F_TWAIT_T  = 7'd4,
        F_TGETH    = 7'd5,    F_TGETL    = 7'd6,    F_CAPON    = 7'd7,    F_CAPOFF   = 7'd8,
        F_PELSEL   = 7'd9,    F_RXARM    = 7'd10,   F_TXFRAME  = 7'd11,   F_RXWAIT   = 7'd12,
        F_RXBYTES  = 7'd13,   F_TPRE     = 7'd14,   F_EVS      = 7'd15,   F_EVC      = 7'd16,
        F_LDI      = 7'd17,   F_ADDI     = 7'd18,   F_CMPI     = 7'd19,
        F_MOV      = 7'd20,   F_ADD      = 7'd21,   F_SUB      = 7'd22,   F_AND      = 7'd23,
        F_OR       = 7'd24,   F_XOR      = 7'd25,   F_SHL      = 7'd26,   F_SHR      = 7'd27,
        F_CMP      = 7'd28,   F_TEST     = 7'd29,
        F_MOV_P    = 7'd30,   F_ADC      = 7'd31,   F_SBC      = 7'd32,   F_AND_P    = 7'd33,
        F_OR_P     = 7'd34,   F_XOR_P    = 7'd35,   F_RLC      = 7'd36,   F_RRC      = 7'd37,
        F_CPC      = 7'd38,   F_PAR      = 7'd39,
        F_JMP      = 7'd40,   F_JZ       = 7'd41,   F_JNZ      = 7'd42,   F_JC       = 7'd43,
        F_JNC      = 7'd44,   F_CALL     = 7'd45,   F_RET      = 7'd46,   F_JTAB     = 7'd47,
        F_DJNZ     = 7'd48,
        F_LOW      = 7'd49,   F_HIGH     = 7'd50,   F_REL      = 7'd51,   F_SHOUT    = 7'd52,
        F_SHIN     = 7'd53,   F_RDP      = 7'd54,   F_WRP      = 7'd55,   F_WOE      = 7'd56,
        F_GPO      = 7'd57,   F_GPI      = 7'd58,
        F_LOW_H    = 7'd59,   F_HIGH_H   = 7'd60,   F_REL_H    = 7'd61,   F_SHOUT_H  = 7'd62,
        F_WRP_H    = 7'd63,   F_WOE_H    = 7'd64,
        F_WAITP    = 7'd65,   F_WAITP2   = 7'd66,   F_WAITM    = 7'd67,   F_WAITE    = 7'd68,
        F_TSET     = 7'd69,   F_TSETR    = 7'd70,
        F_RXB      = 7'd71,   F_TXB      = 7'd72,   F_RXP      = 7'd73,   F_TXP      = 7'd74,
        F_PLAUNCH  = 7'd75,   F_PLAUNCHR = 7'd76,
        F_LD_A     = 7'd77,   F_ST_A     = 7'd78,   F_LD_R     = 7'd79,   F_ST_R     = 7'd80,
        F_CRC      = 7'd81,   F_CRC_LSB  = 7'd82,   F_CRCSET   = 7'd83,   F_CRCPOLY  = 7'd84,
        F_CRCGH    = 7'd85,   F_CRCGL    = 7'd86,
        F_LJMP     = 7'd87,   F_LCALL    = 7'd88,   F_LDX      = 7'd89,   F_STX      = 7'd90,
        F_DLYW     = 7'd91,   F_DLYR     = 7'd92,   F_DLYR_CAL = 7'd93,   F_PELPER   = 7'd94,
        F_TFN      = 7'd95,   F_TFK      = 7'd96,   F_TFM      = 7'd97,   F_TWAIT_F  = 7'd98,
        F_TWAIT_FN = 7'd99,   F_PBREAD   = 7'd100,  F_PBWRITE  = 7'd101,
        F_NOTHING  = 7'd102;  // a word of which the manual says that it does nothing

    // ==== 2. The word: one line for each row of the manual ==========================================================
    // A bit that a row prints as 0 or 1 must have that value. If it has the other one, the word is not in the manual
    // and form stays F_NONE, unless a sentence of A192 says that the bit is ignored or that the word does nothing.
    // The rows are disjoint but for the two twait.f words, which stand before the rest of their group.
    always @* begin
        casez (instr)
        // opcode 0: system
        16'b0000_0000_0000_0000: form = F_NOP;       // A157
        16'b0000_0000_0000_0001: form = F_HALT;      // A157
        16'b0000_0000_0000_0010: form = F_TWAIT;     // A157
        16'b0000_1???_0000_0010: form = F_TWAIT_T;   // I11
        16'b0000_???0_0000_0011: form = F_TGETH;     // A158
        16'b0000_???0_0000_0100: form = F_TGETL;     // A158
        16'b0000_0000_0000_0101: form = F_CAPON;     // A157
        16'b0000_0000_0000_0110: form = F_CAPOFF;    // A157
        16'b0000_000?_????_0111: form = F_PELSEL;    // A159
        16'b0000_0000_0000_1000: form = F_RXARM;     // A157
        16'b0000_???0_0000_1001: form = F_TXFRAME;   // A158
        16'b0000_0000_0000_1010: form = F_RXWAIT;    // A157
        16'b0000_???0_0000_1011: form = F_RXBYTES;   // A158
        16'b0000_0000_0???_1100: form = F_TPRE;      // A185
        // CHOICE 1: A192 says that system codes 13 to 15 do nothing, I14 makes 13 and 14 evs and evc: I14 is taken.
        16'b0000_01??_0000_1101: form = F_EVS;       // I14, n = 4 to 7
        16'b0000_01??_0000_1110: form = F_EVC;       // I14, n = 4 to 7
        // CHOICE 2: "the other unlisted sub-codes do nothing" (A192): a sub-code is a field that the table calls f. So
        // system code 15 and f = 6 and 7 of opcode 0xE do nothing, whatever the other bits of the word are.
        16'b0000_????_????_1111: form = F_NOTHING;   // A192
        // opcodes 1 to 3: immediate
        16'b0001_???0_????_????: form = F_LDI;       // A160
        16'b0010_???0_????_????: form = F_ADDI;      // A161
        16'b0011_???0_????_????: form = F_CMPI;      // A162
        // opcode 4: ALU; bit 5 is ignored (A192), bit 4 = with C or parity, bit 3 = flags only
        // CHOICE 3: "bit 3 = flags only" (A165) is taken for the listed pairs only (cmp, test, cpc, par); the other
        // flags-only words are not claimed.
        16'b0100_????_???0_0000: form = F_MOV;       // A163
        16'b0100_????_???0_0001: form = F_ADD;       // A163
        16'b0100_????_???0_0010: form = F_SUB;       // A163
        16'b0100_????_???0_0011: form = F_AND;       // A163
        16'b0100_????_???0_0100: form = F_OR;        // A163
        16'b0100_????_???0_0101: form = F_XOR;       // A163
        16'b0100_???0_00?0_0110: form = F_SHL;       // A164
        16'b0100_???0_00?0_0111: form = F_SHR;       // A164
        16'b0100_????_???0_1010: form = F_CMP;       // A165
        16'b0100_????_???0_1011: form = F_TEST;      // A165
        16'b0100_????_???1_0000: form = F_MOV_P;     // A206
        16'b0100_????_???1_0001: form = F_ADC;       // A186
        16'b0100_????_???1_0010: form = F_SBC;       // A186
        16'b0100_????_???1_0011: form = F_AND_P;     // A145 ("their bit-4 forms"); no row of its own
        16'b0100_????_???1_0100: form = F_OR_P;      // A206
        16'b0100_????_???1_0101: form = F_XOR_P;     // A206
        16'b0100_???0_00?1_0110: form = F_RLC;       // A188
        16'b0100_???0_00?1_0111: form = F_RRC;       // A188
        16'b0100_????_???1_1010: form = F_CPC;       // A187
        16'b0100_????_???1_1011: form = F_PAR;       // A189
        // opcodes 5 and 6: branches
        16'b0101_000?_????_????: form = F_JMP;       // A166
        16'b0101_001?_????_????: form = F_JZ;        // A166
        16'b0101_010?_????_????: form = F_JNZ;       // A166
        16'b0101_011?_????_????: form = F_JC;        // A166
        16'b0101_100?_????_????: form = F_JNC;       // A166
        16'b0101_101?_????_????: form = F_CALL;      // A166
        16'b0101_1100_0000_0000: form = F_RET;       // A167
        16'b0101_111?_??00_0000: form = F_JTAB;      // A190
        16'b0110_????_????_????: form = F_DJNZ;      // A168
        // opcode 7: pins; bit 9 (one pin) or bit 0 (the others) = .h
        16'b0111_000?_??00_0000: form = F_LOW;       // A169
        16'b0111_000?_??00_0001: form = F_HIGH;      // A169
        16'b0111_000?_??00_0011: form = F_REL;       // A169
        16'b0111_001?_??00_0000: form = F_LOW_H;     // I9
        16'b0111_001?_??00_0001: form = F_HIGH_H;    // I9
        16'b0111_001?_??00_0011: form = F_REL_H;     // I9
        16'b0111_????_??00_1??0: form = F_SHOUT;     // A170
        16'b0111_????_??00_1??1: form = F_SHOUT_H;   // I10
        16'b0111_????_??01_0?00: form = F_SHIN;      // A171
        16'b0111_???0_0001_1000: form = F_RDP;       // A172, f = 3
        16'b0111_???0_0010_0000: form = F_WRP;       // A172, f = 4
        16'b0111_???0_0010_0001: form = F_WRP_H;     // I10
        16'b0111_???0_0010_1000: form = F_WOE;       // A172, f = 5
        16'b0111_???0_0010_1001: form = F_WOE_H;     // I10
        16'b0111_???0_0011_0000: form = F_GPO;       // A172, f = 6
        16'b0111_???0_0011_1000: form = F_GPI;       // A172, f = 7
        default: form = decode_8_to_f(instr);        // opcodes 8 to 0xF: next page
        endcase
    end

    function [6:0] decode_8_to_f(input [15:0] w);
        casez (w)
        // opcode 8: waits. CHOICE 4: A192 says that waitp ignores bits 11 to 9, 4 and 3 and waitp2 ignores bit 3, but
        // I12 and I13 use bit 3 for waitm and waite. So bit 3 = 1 selects the rows of isa3.md and only their exact
        // layouts are claimed; with bit 3 = 0 waitp still ignores bits 11 to 9 and 4.
        16'b1000_????_??0?_0???: decode_8_to_f = F_WAITP;     // A173, A192
        16'b1000_????_??1?_0???: decode_8_to_f = F_WAITP2;    // A174
        16'b1000_????_??00_1???: decode_8_to_f = F_WAITM;     // I12
        16'b1000_???0_0010_1??0: decode_8_to_f = F_WAITE;     // I13
        // opcodes 9 and 0xA: period
        16'b1001_????_????_????: decode_8_to_f = F_TSET;      // A175
        16'b1010_????_??00_0000: decode_8_to_f = F_TSETR;     // A176
        // opcode 0xB: FIFOs; bit 2 = the peer FIFO (A383), bit 1 = .nb
        16'b1011_???0_0000_00?0: decode_8_to_f = F_RXB;       // A177
        16'b1011_???0_0000_00?1: decode_8_to_f = F_TXB;       // A177
        16'b1011_???0_0000_01?0: decode_8_to_f = F_RXP;       // A383
        16'b1011_???0_0000_01?1: decode_8_to_f = F_TXP;       // A383
        // opcode 0xC: launcher
        16'b1100_????_0???_????: decode_8_to_f = F_PLAUNCH;   // A178
        16'b1100_????_1000_0???: decode_8_to_f = F_PLAUNCHR;  // A179
        // opcode 0xD: load and store
        16'b1101_???0_0???_????: decode_8_to_f = F_LD_A;      // A180
        16'b1101_???1_0???_????: decode_8_to_f = F_ST_A;      // A180
        16'b1101_???0_1000_0???: decode_8_to_f = F_LD_R;      // A181
        16'b1101_???1_1000_0???: decode_8_to_f = F_ST_R;      // A181
        // opcode 0xE: CRC
        16'b1110_???0_0000_0???: decode_8_to_f = F_CRC;       // A182
        16'b1110_???0_0000_1???: decode_8_to_f = F_CRC_LSB;   // A182
        16'b1110_????_??01_0000: decode_8_to_f = F_CRCSET;    // A183, f = 2
        16'b1110_????_??01_1000: decode_8_to_f = F_CRCPOLY;   // A183, f = 3
        16'b1110_???0_0010_0000: decode_8_to_f = F_CRCGH;     // A184, f = 4
        16'b1110_???0_0010_1000: decode_8_to_f = F_CRCGL;     // A184, f = 5
        16'b1110_????_??11_????: decode_8_to_f = F_NOTHING;   // A192, f = 6 and 7 (CHOICE 2)
        // opcode 0xF
        16'b1111_10??_????_????: decode_8_to_f = F_LJMP;      // A372, T165
        16'b1111_11??_????_????: decode_8_to_f = F_LCALL;     // A372, T166
        16'b1111_0???_0??0_0???: decode_8_to_f = F_LDX;       // A373, T167
        16'b1111_0???_1??0_0???: decode_8_to_f = F_STX;       // A373, T168
        16'b1111_0???_0000_1???: decode_8_to_f = F_DLYR;      // D71, T169
        16'b1111_0???_0100_1001: decode_8_to_f = F_PELPER;    // A337, sss = 1
        16'b1111_0???_0100_101?: decode_8_to_f = F_PELPER;    // A337, sss = 2, 3
        16'b1111_0???_0100_1???: decode_8_to_f = F_DLYR_CAL;  // D72; sss = 0 and 4 to 7 (A337)
        16'b1111_0???_1000_1???: decode_8_to_f = F_DLYW;      // D70, T170
        16'b1111_0???_0010_1???: decode_8_to_f = F_TFN;       // T58
        16'b1111_0???_0110_1???: decode_8_to_f = F_TFK;       // T59
        16'b1111_0???_1010_1???: decode_8_to_f = F_TFM;       // T60
        16'b1111_0000_1110_1000: decode_8_to_f = F_TWAIT_F;   // T61
        16'b1111_0000_1110_1001: decode_8_to_f = F_TWAIT_FN;  // T62
        16'b1111_0???_1110_1???: decode_8_to_f = F_NOTHING;   // T66, T177, A420
        16'b1111_0???_1100_1???: decode_8_to_f = F_NOTHING;   // T178, A420
        // CHOICE 5: A192 says that the other words of opcode 0xF do nothing; T171 and T172 give 1,024 of them to pbread
        // and pbwrite, and B206 to B216 say what they do: T171 and T172 are taken.
        16'b1111_0???_0??1_????: decode_8_to_f = F_PBREAD;    // T171
        16'b1111_0???_1??1_????: decode_8_to_f = F_PBWRITE;   // T172
        default:                 decode_8_to_f = F_NONE;
        endcase
    endfunction

    assign defined = (form != F_NONE);
    assign exec    = w_run & ~s_halted;              // A95, A148

    // ==== 3. Operands ===============================================================================================
    // In opcode 0xF the first register stands in bits 10:8 (A373, T64), elsewhere in bits 11:9; the second stands in
    // bits 8:6 (A153, A211), an address or offset register in bits 2:0.
    wire [2:0] i_hi  = (instr[15:12] == 4'hF) ? instr[10:8] : instr[11:9];
    wire [2:0] i_mid = instr[8:6];
    wire [2:0] i_lo  = instr[2:0];
    wire [7:0] v_hi  = pick(s_r, i_hi);
    wire [7:0] v_mid = pick(s_r, i_mid);
    wire [7:0] v_lo  = pick(s_r, i_lo);
    wire [2:0] pin   = instr[8:6];                   // the pin of the pin instructions, waitp, waitp2, pelsel

    function [7:0] pick(input [63:0] regs, input [2:0] i);
        case (i)
        3'd0: pick = regs[7:0];
        3'd1: pick = regs[15:8];
        3'd2: pick = regs[23:16];
        3'd3: pick = regs[31:24];
        3'd4: pick = regs[39:32];
        3'd5: pick = regs[47:40];
        3'd6: pick = regs[55:48];
        default: pick = regs[63:56];
        endcase
    endfunction

    // ==== 4. ALU and immediate instructions =========================================================================
    // alu_c is bit 8 of a 9-bit sum or difference: the carry out, or the borrow (A145).
    reg  [7:0] alu_v;                                // the 8-bit result, which also gives Z (A145)
    reg        alu_c;
    reg        alu_on;                               // the word is one of these instructions: Z and C take the result
    reg        alu_wr;                               // and rd takes it too
    always @* begin
        alu_v  = 8'h00;
        alu_c  = s_c;                                // and, or, xor, mov, test keep C (A145)
        alu_on = 1'b1;
        alu_wr = 1'b1;
        case (form)
        F_ADDI:  {alu_c, alu_v} = {1'b0, v_hi} + {1'b0, instr[7:0]};
        F_CMPI:  begin {alu_c, alu_v} = {1'b0, v_hi} - {1'b0, instr[7:0]}; alu_wr = 1'b0; end
        F_MOV:   alu_v = v_mid;
        F_ADD:   {alu_c, alu_v} = {1'b0, v_hi} + {1'b0, v_mid};
        F_SUB:   {alu_c, alu_v} = {1'b0, v_hi} - {1'b0, v_mid};
        F_AND:   alu_v = v_hi & v_mid;
        F_OR:    alu_v = v_hi | v_mid;
        F_XOR:   alu_v = v_hi ^ v_mid;
        // CHOICE 6: shl and shr shift a 0 in; the manual names only the bit shifted out (A145).
        F_SHL:   {alu_c, alu_v} = {v_hi, 1'b0};
        F_SHR:   {alu_v, alu_c} = {1'b0, v_hi};
        F_CMP:   begin {alu_c, alu_v} = {1'b0, v_hi} - {1'b0, v_mid}; alu_wr = 1'b0; end
        F_TEST:  begin alu_v = v_hi & v_mid; alu_wr = 1'b0; end
        F_ADC:   {alu_c, alu_v} = {1'b0, v_hi} + {1'b0, v_mid} + {8'd0, s_c};
        F_SBC:   {alu_c, alu_v} = {1'b0, v_hi} - {1'b0, v_mid} - {8'd0, s_c};
        F_CPC:   begin {alu_c, alu_v} = {1'b0, v_hi} - {1'b0, v_mid} - {8'd0, s_c}; alu_wr = 1'b0; end
        F_MOV_P: begin alu_v = v_mid;        alu_c = ^v_mid;          end
        F_AND_P: begin alu_v = v_hi & v_mid; alu_c = ^(v_hi & v_mid); end
        F_OR_P:  begin alu_v = v_hi | v_mid; alu_c = ^(v_hi | v_mid); end
        F_XOR_P: begin alu_v = v_hi ^ v_mid; alu_c = ^(v_hi ^ v_mid); end
        F_PAR:   begin alu_v = v_hi & v_mid; alu_c = ^(v_hi & v_mid); alu_wr = 1'b0; end
        F_RLC:   {alu_c, alu_v} = {v_hi, s_c};       // A203
        F_RRC:   {alu_v, alu_c} = {s_c, v_hi};       // A204
        default: begin alu_on = 1'b0; alu_wr = 1'b0; end
        endcase
    end

    // ==== 5. The period timer ========================================================================================
    // The count drops on the last tick of a unit of 2^n ticks and stays at 0; a period ends (a twait returns, a .to
    // wait gives up) only on such a tick (A99, P26). A period ends in the tick in which the count drops to 0: with
    // tset P the first twait ends in the P-th tick after the tset (A97, P28). A count of 0 is a period that is over.
    // CHOICE 7: with the period over a .to wait gives up at the next unit edge (A99, A121), not "at once" (I18); with
    // tpre 0 the two are the same tick.
    // CHOICE 8: the freeze stops the timer and nothing else. So a wait for the end of the period still ends while the
    // timer is frozen, if the count stands at 1 or 0 (P91) and the unit on its last tick; a twait that ends then loads
    // the count and the timer stays frozen (only tset and tsetr unfreeze it, A123).
    // CHOICE 34: "stops the timer" (A121) also stops the ticks inside a prescaled unit. The manual does not say whether
    // they go on.
    wire [6:0] unit_end   = ~(7'h7F << s_prescale);  // the position of the last tick of a unit: 2^n - 1
    wire       unit_last  = (s_unit == unit_end);
    wire       period_end = unit_last & (s_count <= 16'd1);

    // ==== 6. Waits ===================================================================================================
    // Each looks at the world once per tick (O277). A match wins over the end of the period (A121).
    wire       hit_a  = (w_pins[pin]         == instr[0]);        // waitp: the pin at its level; waitp2: pa at la (A122)
    wire       hit_b  = (w_pins[instr[11:9]] == instr[4]);        // waitp2: pb at lb
    wire       hit_m  = ((w_pins & v_hi) == (v_mid & v_hi));      // waitm: ra is the mask, rb the pattern (I12)
    wire [7:0] events = {s_ev, period_end, ~w_out_full, ~w_in_empty, 1'b0};           // waite: bits of ra (I31 to I35)
    reg        match;
    reg        is_wait;                              // waitp, waitp2, waitm, waite
    always @* begin
        is_wait = 1'b1;
        case (form)
        F_WAITP:  match = hit_a;
        F_WAITP2: match = hit_a | hit_b;
        F_WAITM:  match = hit_m ^ instr[0];          // bit 0 = .ne: until they differ
        F_WAITE:  match = |(events & v_hi);
        default:  begin match = 1'b0; is_wait = 1'b0; end
        endcase
    end
    wire timeout  = is_wait & instr[1] & period_end & ~match;     // bit 1 = .to: give up when the period ends
    wire freezing = is_wait & instr[2] & match;                   // bit 2 = .frz: stop the timer on a match only (A121)
    wire tg_ready = s_tg_pend | (s_tg_n == 16'd0);                // a tick is pending or the generator is stopped (T51)

    // stay = 1: the hart stays at the instruction and does it again in its next tick.
    reg stay;
    always @* begin
        case (form)
        F_TWAIT, F_TWAIT_T:                      stay = ~period_end;                             // A97, I11
        F_WAITP, F_WAITP2, F_WAITM, F_WAITE:     stay = ~(match | timeout);                      // A121, A122, I12, I13
        F_TWAIT_F:                               stay = ~tg_ready;                               // T61
        F_RXB:                                   stay = w_in_empty   & ~instr[1];                // A124, bit 1 = .nb
        F_TXB:                                   stay = w_out_full   & ~instr[1];
        F_RXP:                                   stay = w_peer_empty & ~instr[1];                // A383, O444
        F_TXP:                                   stay = w_peer_full  & ~instr[1];
        F_PLAUNCH, F_PLAUNCHR:                   stay = w_pel_busy;                              // A125, A319, A385
        F_LD_A, F_ST_A, F_LD_R, F_ST_R:          stay = w_mem_refused;                           // A287
        F_LDX, F_STX:                            stay = w_mem_refused;                           // A373
        // CHOICE 9: the hart that does not own the Protocol Block never waits in rxarm or txframe; the manual says it of
        // rxwait (A428), pbread and pbwrite (B216), of these two only that they do nothing (A405, A428).
        F_RXARM, F_TXFRAME:                      stay = w_pb_owner & w_tx_busy;                  // A428
        F_RXWAIT:                                stay = w_pb_owner & w_rx_busy;                  // A428
        F_PBREAD, F_PBWRITE:                     stay = w_pb_owner & ~w_pb_ready & ~instr[6];    // B48, B51, B213, B216
        default:                                 stay = 1'b0;    // one tick, like every instruction that does not wait (O314)
        endcase
    end
    assign ends = exec & ~stay;

    // The timer after the tick. It counts in every tick in which the hart runs: also in a stalled one, in that of a halt
    // and in that of a .frz match (A148).
    reg [15:0] t_count, t_period;
    reg        t_freeze;
    reg [2:0]  t_prescale;
    reg [6:0]  t_unit;
    always @* begin
        t_period   = s_period;
        t_freeze   = s_freeze | freezing;
        t_prescale = s_prescale;
        t_count    = s_count;
        t_unit     = s_unit;
        if (~s_freeze) begin
            if (unit_last) begin
                t_unit  = 7'd0;
                t_count = (s_count == 16'd0) ? 16'd0 : s_count - 16'd1;
            end else
                t_unit  = s_unit + 7'd1;
        end
        case (form)
        F_TSET, F_TSETR: begin                       // A99, A123: period, count, unit restarts, unfreeze
            t_period = (form == F_TSET) ? {4'd0, instr[11:0]} : {v_hi, v_mid};
            t_count  = t_period;
            t_unit   = 7'd0;
            t_freeze = 1'b0;
        end
        // CHOICE 11: the tick of a tpre still counts for the unit that it ends: the count drops if that was a last tick.
        F_TPRE: begin                                // A99, A208: the unit restarts
            t_prescale = instr[6:4];
            t_unit     = 7'd0;
        end
        F_TWAIT, F_TWAIT_T:                          // A97: the next period starts here, also after a late one
            if (period_end) t_count = s_period;
        default: ;                                   // a .to wait that gives up does not load the count (A121, I18)
        endcase
    end
    assign n_count    = exec ? t_count    : s_count;
    assign n_period   = exec ? t_period   : s_period;
    assign n_freeze   = exec ? t_freeze   : s_freeze;
    assign n_prescale = exec ? t_prescale : s_prescale;
    assign n_unit     = exec ? t_unit     : s_unit;
    // The late flag: a twait that ends with the count already at 0 (A97, P24). Nothing else sets it.
    assign n_late     = s_late | (ends & (form == F_TWAIT | form == F_TWAIT_T) & (s_count == 16'd0));

    // ==== 7. PC, return address, halted ==============================================================================
    // Everything but ljmp, lcall and ret stays in the segment of the PC: 511 is followed by 0, 1023 by 512 (A371).
    wire [9:0] pc_seq  = {s_pc[9], s_pc[8:0] + 9'd1};
    wire [9:0] pc_near = {s_pc[9], instr[8:0]};
    reg  [9:0] pc_end;                               // the PC when the instruction ends
    always @* begin
        case (form)
        F_JMP, F_CALL:   pc_end = pc_near;                                                       // A110
        F_JZ:            pc_end = s_z  ? pc_near : pc_seq;
        F_JNZ:           pc_end = ~s_z ? pc_near : pc_seq;
        F_JC:            pc_end = s_c  ? pc_near : pc_seq;
        F_JNC:           pc_end = ~s_c ? pc_near : pc_seq;
        // CHOICE 12: djnz branches when rd - 1 is not 0; A116 says "decrement and branch" only, the listing at O397 shows
        // "8 times" for a register of 8. So 0 becomes 255 and branches.
        F_DJNZ:          pc_end = (v_hi != 8'd1) ? pc_near : pc_seq;
        F_RET:           pc_end = s_ret;                                                         // A372: all 10 bits
        F_JTAB:          pc_end = {s_pc[9], s_pc[8:0] + 9'd1 + {1'b0, v_mid}};                   // A207
        F_LJMP, F_LCALL: pc_end = instr[9:0];                                                    // A372
        // CHOICE 13: after a halt the PC stands on the next word, as after every instruction of one tick.
        default:         pc_end = pc_seq;                                                        // A371
        endcase
    end
    assign n_pc     = ends ? pc_end : s_pc;
    // CHOICE 14: the return address is the next word by the rule of A371, also for lcall (511 gives 0), and ret keeps it.
    assign n_ret    = (ends & (form == F_CALL | form == F_LCALL)) ? pc_seq : s_ret;
    assign n_halted = s_halted | (ends & (form == F_HALT));

    // ==== 8. Register write ==========================================================================================
    reg        rd_we;
    reg  [7:0] rd_v;
    wire       pin_level = w_pins[pin];
    always @* begin
        rd_we = 1'b1;
        case (form)
        F_LDI:               rd_v = instr[7:0];                                                  // A160
        F_DJNZ:              rd_v = v_hi - 8'd1;                                                 // A116
        // CHOICE 15: tgeth and tgetl give the count (what is left of the period), as it stands before this tick counts.
        F_TGETH:             rd_v = s_count[15:8];                                               // A106
        F_TGETL:             rd_v = s_count[7:0];
        F_SHOUT, F_SHOUT_H:  rd_v = instr[2] ? {v_hi[0], v_hi[7:1]} : {v_hi[6:0], v_hi[7]};      // A118: rotate
        // CHOICE 16: shin shifts left and takes the pin into bit 0, shin.lsb right and into bit 7, so that eight of them
        // put the first bit of an MSB first (LSB first) byte at bit 7 (bit 0).
        F_SHIN:              rd_v = instr[2] ? {pin_level, v_hi[7:1]} : {v_hi[6:0], pin_level};  // A119
        F_RDP:               rd_v = w_pins;                                                      // A71, A120
        // CHOICE 17: gpi0 to gpi4 come in bits 0 to 4 and bits 5 to 7 read 0.
        F_GPI:               rd_v = {3'b000, w_gpi};                                             // O210
        // CHOICE 18: rxb.nb and rxp.nb leave rd as it was when there is no byte.
        F_RXB:               begin rd_we = ~w_in_empty;   rd_v = w_in_data;   end                // A124
        F_RXP:               begin rd_we = ~w_peer_empty; rd_v = w_peer_data; end                // A383
        // CHOICE 19: the byte of a load and a held .h write land in clock B also if the run bit is cleared between the
        // two clocks (A149 says it of a load and a soft reset only).
        F_LD_A, F_LD_R, F_LDX: rd_v = w_mem_rdata;                                               // A285: lands in clock B
        F_CRCGH:             rd_v = s_crc[15:8];                                                 // A131
        F_CRCGL:             rd_v = s_crc[7:0];
        F_RXBYTES:           rd_v = ~w_pb_owner ? 8'h00 : (|w_rx_len[10:8]) ? 8'hFF : w_rx_len[7:0];  // A128, A428, B896
        F_DLYR:              rd_v = pick(w_dly, i_lo);                                           // D71
        F_DLYR_CAL:          rd_v = w_cal;                                                       // D72
        F_PELPER:            rd_v = (i_lo == 3'd1) ? w_per[7:0] :                                // A337: frac
                                    (i_lo == 3'd2) ? w_per[15:8] : {1'b0, w_per[22:16]};         // int, hi
        // A pbread.nb that would stall does nothing (B213); the hart that is not the owner gets 0 (A405, B215).
        F_PBREAD:            begin rd_we = ~w_pb_owner | w_pb_ready; rd_v = w_pb_owner ? w_pb_rdata : 8'h00; end  // B206
        default:             begin rd_we = alu_wr; rd_v = alu_v; end
        endcase
    end

    genvar g;
    generate for (g = 0; g < 8; g = g + 1) begin : regs
        assign n_r[8*g +: 8] = (ends & rd_we & (i_hi == g)) ? rd_v : s_r[8*g +: 8];
    end endgenerate

    // ==== 9. Flags ===================================================================================================
    // CHOICE 22: an instruction of which the manual says nothing about a flag keeps that flag.
    reg f_z, f_c;
    always @* begin
        f_z = alu_on ? (alu_v == 8'h00) : s_z;                                                   // A145
        f_c = alu_on ? alu_c            : s_c;                                                   // A145
        case (form)
        F_SHIN:                    f_z = ~pin_level;                                             // A146
        F_RXB:                     f_z = w_in_empty;     // it ends: 0 a byte moved, 1 the .nb form found none (A146)
        F_TXB:                     f_z = w_out_full;
        F_RXP:                     f_z = w_peer_empty;                                           // A383
        F_TXP:                     f_z = w_peer_full;
        F_WAITP, F_WAITM, F_WAITE: if (instr[1]) f_z = ~match;                                   // A121, I16
        F_WAITP2: begin
            if (instr[1]) f_z = ~match;                                                          // A122, A209
            f_c = hit_b;                                                                         // 0 also on a timeout
        end
        F_RXWAIT:                  f_z = ~(w_pb_owner & w_rx_good);                              // A428; core 1: 1 (B896)
        // CHOICE 23: with the generator stopped twait.f.nb gives Z = 0 (T353: Z = not ready), though no tick is pending.
        F_TWAIT_FN:                f_z = ~tg_ready;                                              // T62, T353
        // Z = 0 when the access completes, also in the plain forms; .nb gives Z = 1 when it would stall (B212) and for
        // the hart that is not the owner (B216). CHOICE 24: the plain forms of that other hart "do nothing": they keep Z.
        F_PBREAD, F_PBWRITE:       if (w_pb_owner | instr[6]) f_z = ~(w_pb_owner & w_pb_ready);
        default: ;
        endcase
    end
    assign n_z = ends ? f_z : s_z;
    assign n_c = ends ? f_c : s_c;

    // ==== 10. CRC ====================================================================================================
    // CHOICE 25: the manual gives the alignment and the polynomials (A300, A301) but not the step itself. It is the usual
    // one: for each bit fed, the bit that leaves the register, xor the new bit, decides whether the polynomial goes in.
    function [15:0] crc_msb(input [15:0] c, input [15:0] p, input [7:0] v, input [2:0] last);
        integer k;
        begin
            crc_msb = c;
            for (k = 7; k >= 0; k = k - 1)           // rd[n-1] first, n - 1 = last (A129, A182)
                if (k <= {29'd0, last})
                    crc_msb = {crc_msb[14:0], 1'b0} ^ ((crc_msb[15] ^ v[k]) ? p : 16'h0000);
        end
    endfunction
    function [15:0] crc_lsb(input [15:0] c, input [15:0] p, input [7:0] v, input [2:0] last);
        integer k;
        begin
            crc_lsb = c;
            for (k = 0; k <= 7; k = k + 1)           // rd[0] first
                if (k <= {29'd0, last})
                    crc_lsb = {1'b0, crc_lsb[15:1]} ^ ((crc_lsb[0] ^ v[k]) ? p : 16'h0000);
        end
    endfunction
    reg [15:0] crc_v;
    always @* begin
        case (form)
        F_CRC:     crc_v = crc_msb(s_crc, s_poly, v_hi, instr[2:0]);
        F_CRC_LSB: crc_v = crc_lsb(s_crc, s_poly, v_hi, instr[2:0]);
        F_CRCSET:  crc_v = {v_hi, v_mid};                            // A130
        default:   crc_v = s_crc;
        endcase
    end
    assign n_crc  = ends ? crc_v : s_crc;
    assign n_poly = (ends & (form == F_CRCPOLY)) ? {v_hi, v_mid} : s_poly;                       // A130

    // ==== 11. Pin registers ==========================================================================================
    // i_out, i_oe: what the instruction makes of the hart's output and enable bits as they are at the start of clock A.
    wire [7:0] one_pin = 8'h01 << pin;
    wire       bit_out = instr[2] ? v_hi[0] : v_hi[7];                    // shout: LSB or MSB first (A118, A170)
    reg  [7:0] i_out, i_oe;
    always @* begin
        i_out = s_out;
        i_oe  = s_oe;
        case (form)
        F_LOW, F_LOW_H:     begin i_out = s_out & ~one_pin; i_oe = s_oe |  one_pin; end          // A117: drive low
        F_HIGH, F_HIGH_H:   begin i_out = s_out |  one_pin; i_oe = s_oe |  one_pin; end          // drive high
        F_REL, F_REL_H:     begin i_out = s_out & ~one_pin; i_oe = s_oe & ~one_pin; end          // A147: output bit too
        // CHOICE 26: shout drives the pin with the bit (O214: push-pull or open drain "per instruction"), so it also sets the
        // enable bit, like low and high; with .od a 0
        // is a low and a 1 a rel (A147: rel is the open-drain form of high).
        F_SHOUT, F_SHOUT_H: begin
            i_out = (bit_out & ~instr[1]) ? (s_out |  one_pin) : (s_out & ~one_pin);
            i_oe  = (bit_out &  instr[1]) ? (s_oe  & ~one_pin) : (s_oe  |  one_pin);
        end
        F_WRP, F_WRP_H:     i_out = v_hi;                                                        // O292: all output bits
        F_WOE, F_WOE_H:     i_oe  = v_hi;                                                        // O292: all enable bits
        F_TWAIT_T:          if (period_end) i_out = s_out ^ (8'h01 << instr[10:8]);              // I11: output bit only
        default: ;
        endcase
    end
    // The .h forms write one clock later (I41). A mask says which output bits land: the pin of the one-pin forms (I43),
    // the bits that the instruction changes in the port forms (I44). All eight enable bits land (I46).
    reg        late_write;                                                // a .h form
    reg  [7:0] h_mask;
    always @* begin
        late_write = 1'b1;
        case (form)
        F_LOW_H, F_HIGH_H, F_REL_H, F_SHOUT_H: h_mask = one_pin;
        F_WRP_H, F_WOE_H:                      h_mask = i_out ^ s_out;
        default: begin h_mask = 8'h00; late_write = 1'b0; end
        endcase
    end
    // A launch that fires writes one bit of the output or of the enable register (A319, A323).
    // Clock A: the plain write of the instruction, and over it the launch: it wins for its bit (A319).
    // CHOICE 27: the launch also wins over the toggle of twait.t, which A319 does not name.
    wire       w_plain    = ends & ~late_write;
    wire       w_late     = ends &  late_write;
    wire [7:0] fire_a_bit = 8'h01 << w_fire_a_pin;
    wire [7:0] fire_b_bit = 8'h01 << w_fire_b_pin;
    wire [7:0] set_a_out  = (w_fire_a & ~w_fire_a_oe) ? fire_a_bit : 8'h00;
    wire [7:0] set_a_oe   = (w_fire_a &  w_fire_a_oe) ? fire_a_bit : 8'h00;
    wire [7:0] set_b_out  = (w_fire_b & ~w_fire_b_oe) ? fire_b_bit : 8'h00;
    wire [7:0] set_b_oe   = (w_fire_b &  w_fire_b_oe) ? fire_b_bit : 8'h00;
    assign a_out = ((w_plain ? i_out : s_out) & ~set_a_out) | (w_fire_a_val ? set_a_out : 8'h00);
    assign a_oe  = ((w_plain ? i_oe  : s_oe)  & ~set_a_oe)  | (w_fire_a_val ? set_a_oe  : 8'h00);
    // Clock B: a launch of this clock, and over it the held .h write: the later write wins (I43, A319).
    // CHOICE 28: this also holds for an enable launch in clock B: all eight enable bits land as they were when the
    // instruction ran (I46), so that launch is lost. The manual describes only the one that fires in clock A.
    wire [7:0] b_out = (a_out & ~set_b_out) | (w_fire_b_val ? set_b_out : 8'h00);
    wire [7:0] b_oe  = (a_oe  & ~set_b_oe)  | (w_fire_b_val ? set_b_oe  : 8'h00);
    assign n_out = w_late ? ((b_out & ~h_mask) | (i_out & h_mask)) : b_out;
    assign n_oe  = w_late ? i_oe : b_oe;

    // ==== 12. Tick generator =========================================================================================
    // Period i lasts N + floor(i k / M) - floor((i - 1) k / M) clocks (T12 to T14). It counts in every clock in which the
    // run bit is set and the hart is not halted (A420): in clock A and in clock B, so not in clock B of a halt.
    wire        tg_take  = ends & (form == F_TWAIT_F | (form == F_TWAIT_FN & tg_ready));         // T49, T353
    wire        tg_wr_n  = ends & (form == F_TFN);
    wire [15:0] tg_data  = {v_hi, v_lo};                                                         // T58, T64
    // One clock: {tick, left, acc} after it, from N, k, M, left and acc before it.
    function [29:0] tg_clock(input run, input [15:0] n, input [11:0] kk, input [11:0] m, input [16:0] left, input [11:0] acc);
        reg        tick, frac, carry;
        reg [12:0] sum;
        begin
            tick  = run & (n != 16'd0) & (left == 17'd1);                 // high in the last clock of a period (T50)
            frac  = (kk != 12'd0) & (kk < m);                             // T24: with k = 0 or k >= M every period is N
            sum   = {1'b0, acc} + {1'b0, kk};
            carry = frac & (sum >= {1'b0, m});                            // T37: acc + k, or acc + k - M and a carry
            tg_clock[29]    = tick;
            tg_clock[28:12] = ~(run & (n != 16'd0)) ? left :
                              tick ? {1'b0, n} + {16'd0, carry}           // the carry makes the next period one longer
                                   : left - 17'd1;
            // CHOICE 29: while the fraction is off the accumulator keeps its value.
            sum             = carry ? sum - {1'b0, m} : sum;
            tg_clock[11:0]  = (tick & frac) ? sum[11:0] : acc;
        end
    endfunction
    // Clock A. A tfn, tfk or tfm writes at the end of this clock.
    // CHOICE 30: a period that ends in the same clock still uses the old k and M (T70: they take effect at the next end).
    // CHOICE 31: tfn with N = 0 clears a pending tick like every start (T267); a tick that meets a pending one in the very
    // clock of a tfn still sets the late flag.
    wire [29:0] tg_a      = tg_clock(exec, s_tg_n, s_tg_k, s_tg_m, s_tg_left, s_tg_acc);
    wire        tick_a    = tg_a[29];
    wire [16:0] left_a    = tg_wr_n ? {1'b0, tg_data} : tg_a[28:12];                             // T58: first tick after N clocks
    wire [11:0] acc_a     = tg_wr_n ? s_tg_k          : tg_a[11:0];                              // T70: starts at k
    wire        pend_a    = ~tg_wr_n & (tick_a | (s_tg_pend & ~tg_take));                        // T267 to T269
    wire        tg_late_a = s_tg_late | (tick_a & s_tg_pend & ~tg_take);                         // T52, T269
    assign n_tg_n = tg_wr_n                    ? tg_data       : s_tg_n;
    assign n_tg_k = (ends & (form == F_TFK))   ? tg_data[11:0] : s_tg_k;                         // T59
    assign n_tg_m = (ends & (form == F_TFM))   ? tg_data[11:0] : s_tg_m;                         // T60
    // Clock B
    wire [29:0] tg_b      = tg_clock(w_run_b & ~n_halted, n_tg_n, n_tg_k, n_tg_m, left_a, acc_a);
    assign n_tg_left = tg_b[28:12];
    assign n_tg_acc  = tg_b[11:0];
    assign n_tg_pend = tg_b[29] | pend_a;
    assign n_tg_late = tg_late_a | (tg_b[29] & pend_a);
    assign late_status = n_late | n_tg_late;                                                     // A420, T77

    // ==== 13. Event flags of the core ================================================================================
    wire [7:4] ev_one = 4'b0001 << instr[9:8];                           // n = 4 to 7: bit n - 4 of the four flags (I14)
    assign n_ev = (ends & (form == F_EVS)) ? (s_ev | ev_one) :
                  (ends & (form == F_EVC)) ? (s_ev & ~ev_one) : s_ev;

    // ==== 14. FIFOs ==================================================================================================
    assign q_in_pop    = ends & (form == F_RXB) & ~w_in_empty;                                   // A124, A146
    assign q_out_push  = ends & (form == F_TXB) & ~w_out_full;
    assign q_peer_pop  = ends & (form == F_RXP) & ~w_peer_empty;                                 // A383
    assign q_peer_push = ends & (form == F_TXP) & ~w_peer_full;
    assign q_fifo_data = v_hi;

    // ==== 15. Load and store =========================================================================================
    // ld and st see 256 addresses (A268 to A270): the data memory is at byte 0x000 of the shared SRAM, the frame buffer
    // at byte 0x200 (A282). ldx and stx give the byte address {p, ra} themselves (A373).
    wire       is_ldst  = (form == F_LD_A) | (form == F_ST_A) | (form == F_LD_R) | (form == F_ST_R);
    wire       is_ldstx = (form == F_LDX) | (form == F_STX);
    wire       is_store = (form == F_ST_A) | (form == F_ST_R) | (form == F_STX);
    wire [7:0] addr     = ((form == F_LD_A) | (form == F_ST_A)) ? {1'b0, instr[6:0]} : v_lo;     // A180, A181
    wire       in_frame = (addr >= 8'h20) & (addr <= 8'h9F);                                     // A269
    wire [7:0] frame_at = addr - 8'h20;                                                          // 0 to 127
    assign q_mem       = exec & (is_ldst | is_ldstx);
    assign q_mem_we    = q_mem & is_store;
    assign q_mem_addr  = is_ldstx ? {instr[6:5], v_lo} :
                         in_frame ? {3'b100, frame_at[6:0]} : {3'b000, addr[6:0]};               // A270: byte index addr[6:0]
    assign q_mem_wdata = v_hi;
    // The frame buffer rule covers st to 0x20 to 0x9F (A269, A272) and stx to all of pages 2 and 3 (A373).
    // CHOICE 32: a store that the rule drops still asks for the port and can be refused like any other.
    assign q_mem_drop  = q_mem_we & w_fb_locked & q_mem_addr[9];
    assign q_steal     = q_mem & w_mem_refused;                                                  // A287

    // ==== 16. Launcher ===============================================================================================
    assign q_arm        = ends & (form == F_PLAUNCH | form == F_PLAUNCHR);                       // only when none is pending
    assign q_arm_pin    = instr[11:9];                                                           // A178
    assign q_arm_val    = instr[8];
    assign q_arm_off    = (form == F_PLAUNCH) ? {instr[6], instr[6:0]} : v_lo;                   // A125: signed
    assign q_pelsel     = ends & (form == F_PELSEL);
    assign q_pelsel_pin = pin;                                                                   // A159
    assign q_pelsel_pol = instr[5];
    assign q_pelsel_oe  = instr[4];

    // ==== 17. Capture, general outputs, delay lines, frame line, Protocol Block ======================================
    assign q_cap_on    = ends & (form == F_CAPON);
    assign q_cap_off   = ends & (form == F_CAPOFF);
    assign q_gpo       = ends & (form == F_GPO);
    // CHOICE 33: gpo0 to gpo5 are bits 0 to 5 of the register; bits 6 and 7 go nowhere.
    assign q_gpo_data  = v_hi[5:0];                                                              // O213
    assign q_dly       = ends & (form == F_DLYW);
    assign q_dly_sel   = i_lo;                                                                   // D70
    assign q_dly_data  = v_hi;
    assign q_rx_arm    = ends & (form == F_RXARM)   & w_pb_owner;                                // A428
    assign q_tx_frame  = ends & (form == F_TXFRAME) & w_pb_owner;
    assign q_tx_len    = v_hi;
    assign q_pb_rd     = exec & (form == F_PBREAD)  & w_pb_owner;                                // B206, B215
    assign q_pb_wr     = exec & (form == F_PBWRITE) & w_pb_owner;                                // B207, B215
    assign q_pb_nb     = instr[6];
    assign q_pb_sel    = {instr[5], instr[3:0]};
    assign q_pb_wdata  = v_hi;

endmodule
