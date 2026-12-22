// SRAM 매크로 하나를 BIST 포트로 March C- 또는 March SS 시험하고 첫 실패와 걸린 clock 을 host 에 내는 자가 시험기
`default_nettype none

// Memory built-in self test of the chip's SRAM macros (RM_IHPSG13_1P_*x16_c2_bm_bist).
//
// The test runs through the macros' own BIST port: A_BIST_EN switches the macro's address,
// data, mask, enables and clock to the A_BIST_* pins inside the macro, so the functional
// path (core, host, line units) gets no multiplexer. The datasheet rule for that switch is
// "one cycle before and after A_BIST_EN changes no read, write, or write-through operation
// is allowed; set A_MEN and A_BIST_MEN to 0": func_hold[i] asks the chip to hold the
// functional A_MEN of macro i low from one clock before bist_en[i] rises to one clock after
// it falls, and the controller keeps bist_run (so A_BIST_MEN) low in those clocks. Tie A_BIST_CLK to the
// clock of A_CLK (the liberty has its A_DOUT arcs from A_CLK only) and A_BIST_BM high.
//
// The BIST pins of each macro are driven by its collar (pe_mbist_col), placed by the macro:
// the collar of the macro under test steps the same sequencer as this controller in the same
// clocks (bist_run, bist_alg, bist_allbg and its bist_en are all it needs), and compares the
// macro's A_DOUT there. This controller gets back only the syndrome of the read compared in
// this clock (syn, the OR of the collars' chains, 0 when no read is compared). The macros
// are spread over the die, and a shared address and data bus to all five, with the five read
// words back, crowded the one horizontal routing layer (Metal3).
//
// One run tests one macro, chosen by cfg[2:0], with March C- (10 operations per word) or
// March SS (22 per word), with the solid background 0x0000 or with five backgrounds
// (0x0000, 0x5555, 0x3333, 0x0F0F, 0x00FF: every pair of bits of a word differs in one of
// them, for coupling faults inside a word). The contents are destroyed.
//
//   March C-: up(w0) up(r0,w1) up(r1,w0) down(r0,w1) down(r1,w0) up(r0)
//   March SS: up(w0) up(r0,r0,w0,r0,w1) up(r1,r1,w1,r1,w0) down(r0,r0,w0,r0,w1)
//             down(r1,r1,w1,r1,w0) up(r0)
//
// Timing: one operation per clock. A read issued in clock c is compared in clock c + 1
// (A_DOUT of the selected macro against the expected word, in its collar). A run takes
// 4 + ops x words x backgrounds clocks: hold, enter, the operations, leave, exit.
//
// Results (rd_idx -> rd_byte, for a host read command):
//   0  {busy, done, fail, alg, allbg, mac[2:0]}
//   1  failing reads [15:8] (saturates at 0xFFFF)
//   2  failing reads [7:0]
//   3  {element[2:0], op[2:0], address[9:8]} of the first failing read
//   4  address[7:0] of the first failing read
//   5  syndrome[15:8] (read XOR expected) of the first failing read
//   6  syndrome[7:0]
//   7  {background[2:0], 0, lowest failing bit[3:0]} of the first failing read
//   8  {0 x6, clocks[17:16]}  clocks of the run, from start to done
//   9  clocks[15:8]
//   10 clocks[7:0]
//   11 0x4D
module pe_mbist #(
    parameter            NMAC = 5,            // macros on the BIST bus, numbered 0 to NMAC - 1
    parameter [NMAC-1:0] BIG  = 5'b01001      // 1: 1024 words, 0: 512 words
) (
    input  wire               clk,
    input  wire               rst_n,
    input  wire               start,          // one clock: start the run of cfg (ignored while busy)
    input  wire [7:0]         cfg,            // {0 x3, alg (1 March SS), allbg, mac[2:0]}
    input  wire [3:0]         rd_idx,
    output reg  [7:0]         rd_byte,
    output wire               busy,
    output reg                done,           // the last run has ended (cleared by start)
    output reg  [NMAC-1:0]    bist_en,        // A_BIST_EN of each macro
    output reg  [NMAC-1:0]    func_hold,      // hold the functional A_MEN of each macro low
    output wire               bist_run,       // to every collar: one operation in this clock
    output wire               bist_alg,       // to every collar: 1 March SS
    output wire               bist_allbg,     // to every collar: five backgrounds
    input  wire [15:0]        syn             // syndrome of the read compared in this clock (collars)
`ifdef FORMAL
  , output wire [2:0]         dbg_st,
    output wire [2:0]         dbg_mac,
    output wire               dbg_alg,
    output wire               dbg_allbg,
    output wire               dbg_big,
    output wire [2:0]         dbg_bg,
    output wire [2:0]         dbg_el,
    output wire [2:0]         dbg_op,
    output wire [9:0]         dbg_addr,
    output wire               dbg_fail,
    output wire [15:0]        dbg_fcnt,
    output wire [9:0]         dbg_faddr,
    output wire [15:0]        dbg_fsyn
`endif
);

  localparam S_IDLE = 3'd0, S_HOLD = 3'd1, S_ENTER = 3'd2, S_RUN = 3'd3, S_LEAVE = 3'd4,
             S_EXIT = 3'd5;

  reg  [2:0]  st;
  reg  [2:0]  mac;
  reg         alg, allbg, big;
  // sequencer: background, element, address, operation of the access in this clock
  reg  [2:0]  bg, el, op;
  reg  [9:0]  addr;
  // compare stage: the read issued in the previous clock
  reg         c_rd;
  // results
  reg         fail;
  reg  [15:0] fcnt, f_syn;
  reg  [9:0]  f_addr;
  reg  [2:0]  f_el, f_op, f_bg;
  reg  [17:0] cyc;

  // Element 0 is up(w0), element 5 up(r0). Elements 1 to 4 read y first (y = 0 for 1 and
  // 3, 1 for 2 and 4) and end with w ~y; March SS reads y twice, writes y, reads y again.
  // The data written and expected (y or ~y on the background) are made in the collars.
  wire       mid    = (el != 3'd0) && (el != 3'd5);
  wire       w_now  = (el == 3'd0) || (mid && (alg ? (op == 3'd2 || op == 3'd4) : (op == 3'd1)));
  wire       lastop = !mid || (alg ? (op == 3'd4) : (op == 3'd1));
  wire       down   = (el == 3'd3) || (el == 3'd4);
  wire       ndown  = (el == 3'd2) || (el == 3'd3);   // the next element runs down
  wire [9:0] amax   = big ? 10'd1023 : 10'd511;
  wire       lasta  = down ? (addr == 10'd0) : (addr == amax);
  wire       laste  = (el == 3'd5);
  wire       lastbg = !allbg || (bg == 3'd4);
  wire       run    = (st == S_RUN);

  assign busy       = (st != S_IDLE);
  assign bist_run   = run;
  assign bist_alg   = alg;
  assign bist_allbg = allbg;

  wire        bad   = c_rd && (syn != 16'd0);

  // Background, element and operation of the read compared in this clock (c_rd), from the
  // sequencer: a read is never the last operation of elements 1 to 4, so it left the
  // element as it was and the operation one less; a read of element 5 is its only operation
  // (op 0), and its last one wraps to element 0, with the next background while the run
  // goes on (S_RUN) or the same one when it ends (S_LEAVE).
  wire        c_wrap = (el == 3'd0);
  wire [2:0]  c_el   = c_wrap ? 3'd5 : el;
  wire [2:0]  c_op   = (op == 3'd0) ? 3'd0 : op - 3'd1;
  wire [2:0]  c_bg   = (c_wrap && st == S_RUN) ? bg - 3'd1 : bg;
  // element 5 runs up, one read per word: the read was at the word before, or at the top
  // word when it wrapped
  wire [9:0]  c_addr = c_wrap ? amax : (el == 3'd5) ? addr - 10'd1 : addr;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      st <= S_IDLE; mac <= 3'd0; alg <= 1'b0; allbg <= 1'b0; big <= 1'b0; done <= 1'b0;
      bist_en <= {NMAC{1'b0}}; func_hold <= {NMAC{1'b0}};
      bg <= 3'd0; el <= 3'd0; op <= 3'd0; addr <= 10'd0;
      c_rd <= 1'b0;
      fail <= 1'b0; fcnt <= 16'd0; f_syn <= 16'd0; f_addr <= 10'd0;
      f_el <= 3'd0; f_op <= 3'd0; f_bg <= 3'd0; cyc <= 18'd0;
    end else begin
      // compare stage
      c_rd   <= run && !w_now;
      if (bad) begin
        if (!fail) begin
          fail <= 1'b1; f_syn <= syn; f_addr <= c_addr; f_el <= c_el; f_op <= c_op; f_bg <= c_bg;
        end
        if (fcnt != 16'hFFFF) fcnt <= fcnt + 16'd1;
      end
      if (busy) cyc <= cyc + 18'd1;

      case (st)
        S_IDLE: if (start && cfg[2:0] < NMAC) begin
          st <= S_HOLD;
          mac <= cfg[2:0]; allbg <= cfg[3]; alg <= cfg[4]; big <= BIG[cfg[2:0]];
          func_hold[cfg[2:0]] <= 1'b1;
          done <= 1'b0; fail <= 1'b0; fcnt <= 16'd0; f_syn <= 16'd0; f_addr <= 10'd0;
          f_el <= 3'd0; f_op <= 3'd0; f_bg <= 3'd0; cyc <= 18'd0;
          bg <= 3'd0; el <= 3'd0; op <= 3'd0; addr <= 10'd0;
        end
        // the clock before A_BIST_EN rises: no operation on either port
        S_HOLD: begin
          bist_en[mac] <= 1'b1;
          st <= S_ENTER;
        end
        // the clock after it rose: still no operation
        S_ENTER: st <= S_RUN;
        S_RUN: begin
          if (!lastop) begin
            op <= op + 3'd1;
          end else begin
            op <= 3'd0;
            if (!lasta) begin
              addr <= down ? addr - 10'd1 : addr + 10'd1;
            end else if (!laste) begin
              el <= el + 3'd1;
              addr <= ndown ? amax : 10'd0;
            end else begin
              el <= 3'd0;
              addr <= 10'd0;
              if (!lastbg) bg <= bg + 3'd1;
              else st <= S_LEAVE;
            end
          end
        end
        // the clock before A_BIST_EN falls (the last read is compared here)
        S_LEAVE: begin
          bist_en[mac] <= 1'b0;
          st <= S_EXIT;
        end
        // the clock after it fell: the functional port is still held
        S_EXIT: begin
          func_hold[mac] <= 1'b0;
          done <= 1'b1;
          st <= S_IDLE;
        end
        default: st <= S_IDLE;
      endcase
    end
  end

  // lowest failing bit of the first failing read
  reg [3:0] f_bit;
  integer i;
  always @(*) begin
    f_bit = 4'd0;
    for (i = 15; i >= 0; i = i - 1)
      if (f_syn[i]) f_bit = i[3:0];
  end

  always @(*) begin
    case (rd_idx)
      4'd0:    rd_byte = {busy, done, fail, alg, allbg, mac};
      4'd1:    rd_byte = fcnt[15:8];
      4'd2:    rd_byte = fcnt[7:0];
      4'd3:    rd_byte = {f_el, f_op, f_addr[9:8]};
      4'd4:    rd_byte = f_addr[7:0];
      4'd5:    rd_byte = f_syn[15:8];
      4'd6:    rd_byte = f_syn[7:0];
      4'd7:    rd_byte = {f_bg, 1'b0, f_bit};
      4'd8:    rd_byte = {6'd0, cyc[17:16]};
      4'd9:    rd_byte = cyc[15:8];
      4'd10:   rd_byte = cyc[7:0];
      4'd11:   rd_byte = 8'h4D;
      default: rd_byte = 8'h00;
    endcase
  end

`ifdef FORMAL
  assign dbg_st = st; assign dbg_mac = mac; assign dbg_alg = alg; assign dbg_allbg = allbg;
  assign dbg_big = big; assign dbg_bg = bg; assign dbg_el = el; assign dbg_op = op;
  assign dbg_addr = addr; assign dbg_fail = fail; assign dbg_fcnt = fcnt;
  assign dbg_faddr = f_addr; assign dbg_fsyn = f_syn;
`endif

endmodule
