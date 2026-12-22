// host 가 hart 네 개를 breakpoint 로 세우고, 한 명령씩 실행시키고, 명령을 주입하는 디버그 장치
`default_nettype none

// Debug unit (branch int6, docs/debug.md). The host reaches it through DBG_W and DBG_R
// (pe_hostif), sixteen byte registers:
//   0, 1   breakpoint of hart 0: {enable, 0 x5, pc[9:8]}, pc[7:0]
//   2..7   the same for harts 1, 2, 3
//   8      w: bit h = run one instruction of hart h (a step); r: steps not yet taken
//   9      w: hart (bits 1:0) of the instruction to inject
//   10     w: its high byte
//   11     w: its low byte; this write arms the injection. r: bit 0 = not yet taken
//   12     r: bit h = hart h stopped at its breakpoint since the last clear;
//          w: a 1 clears the bit
//   13     r: {z3, c3, z2, c2, z1, c1, z0, c0}
//   14     r: 0xDB
// Breakpoint: a hart whose PC is its breakpoint address does not execute while its run
// bit is set; the instruction at that address has not run. A step runs it, and the hart
// then goes on if its run bit is still set. The comparison is registered (bpm): a PC
// only changes in its hart's own clock, so the flip-flop is right at the hart's next
// clock; around a soft reset it is taken from the PCs the reset sets.
// Step: one tick of the hart, its own clock and the clock after, as if its run bit were set
// for those two clocks (a stalled instruction takes its tick and stays), with or without a
// breakpoint there. While the SRAM self test runs (hold) a step waits.
// Injection: the word replaces the fetched instruction of the hart's next clock and runs
// whatever the run bit, the breakpoint and halt say; the PC stays unless the word is jmp
// or ljmp (pe_core). While the SRAM self test runs it waits (project.v). One injection at
// a time: registers 9, 10 and 11 are written as one group, and a write of 9 or 10 drops an
// injection that still waits, so a second group replaces the first and the waiting word
// never runs with the next group's hart or high byte.
// With every register at its reset value the cores see their run bits unchanged.
module pe_dbg (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        soft_rst,
    input  wire        we,          // DBG_W: one register write
    input  wire [3:0]  waddr,
    input  wire [7:0]  wdata,
    input  wire [3:0]  raddr,
    output reg  [7:0]  rdata,
    input  wire [3:0]  run,         // CTRL run bits of harts 0..3
    input  wire [3:0]  halted,
    input  wire [1:0]  slot,        // the hart whose clock this is, per core (0: even hart)
    input  wire [39:0] pc,          // PCs of harts 0..3, hart h in [10h+9:10h]
    input  wire [9:0]  start1,      // PC of hart 1 after a soft reset (hart 0: 0)
    input  wire [9:0]  start3,      // PC of hart 3 (hart 2: 0)
    input  wire [7:0]  flags,       // {z3, c3, z2, c2, z1, c1, z0, c0}
    output wire [3:0]  go,          // run bits as the cores take them
    output wire [1:0]  inj_req,     // an injection waits for core 0, core 1
    output wire        inj_hart,    // its hart inside the core
    output wire [15:0] inj_word,
    input  wire [1:0]  inj_ack,     // the core takes it in this clock
    input  wire        hold         // SRAM self test: steps wait, nothing runs
);

  reg [3:0]  bp_en;
  reg [39:0] bp_pc;
  reg [3:0]  bpm, step, hit;
  reg [3:0]  step2;   // second clock of a step's tick
  reg        inj_v;
  reg [1:0]  inj_h;
  reg [15:0] inj_w;

  // The clock of hart h: its core's slot is its parity.
  wire [3:0] mine = {slot[1], !slot[1], slot[0], !slot[0]};
  // The harts whose waiting step (if any) is spent at this edge.
  wire [3:0] spent = mine & {4{!soft_rst && !hold}};

  // A step is one tick of the hart: its own clock and the clock after, whatever clock the
  // host's write came in, so a tick generator that runs with the hart advances two clocks.
  assign go       = (run & ~bpm) | (step & mine & {4{!hold}}) | step2;
  assign inj_req  = {inj_v && inj_h[1], inj_v && !inj_h[1]};
  assign inj_hart = inj_h[0];
  assign inj_word = inj_w;

  wire [39:0] pc_rst = {start3, 10'd0, start1, 10'd0};

  integer h;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      bp_en <= 4'd0;
      bp_pc <= 40'd0;
      bpm   <= 4'd0;
      step  <= 4'd0;
      step2 <= 4'd0;
      hit   <= 4'd0;
      inj_v <= 1'b0;
      inj_h <= 2'd0;
      inj_w <= 16'd0;
    end else begin
      for (h = 0; h < 4; h = h + 1) begin
        bpm[h] <= bp_en[h] && ((soft_rst ? pc_rst[10*h+:10] : pc[10*h+:10]) == bp_pc[10*h+:10]);
        // A step is spent in the hart's clock; a hart held at its breakpoint is recorded.
        step2[h] <= step[h] && mine[h] && !hold && !soft_rst;
        if (mine[h] && !soft_rst && !hold) begin
          if (run[h] && bpm[h] && !step[h] && !halted[h]) hit[h] <= 1'b1;
        end
      end
      if (inj_ack != 2'd0) inj_v <= 1'b0;
      if (we) begin
        case (waddr)
          4'd0, 4'd2, 4'd4, 4'd6: begin
            bp_en[waddr[2:1]]             <= wdata[7];
            bp_pc[10*waddr[2:1]+8+:2]     <= wdata[1:0];
          end
          4'd1, 4'd3, 4'd5, 4'd7: bp_pc[10*waddr[2:1]+:8] <= wdata;
          4'd9: begin
            inj_h <= wdata[1:0];
            inj_v <= 1'b0;
          end
          4'd10: begin
            inj_w[15:8] <= wdata;
            inj_v       <= 1'b0;
          end
          4'd11: begin
            inj_w[7:0] <= wdata;
            inj_v      <= 1'b1;
          end
          4'd12: hit <= hit & ~wdata[3:0];
          default: ;
        endcase
      end
      // One assignment of the whole vector: the steps spent at this edge go, the harts of a
      // step write (register 8) get one. A write in the clock another hart spends its step
      // does not bring that step back.
      step <= (step & ~spent) | ((we && waddr == 4'd8) ? wdata[3:0] : 4'd0);
      // A soft reset drops what was asked for; the breakpoints stay.
      if (soft_rst) begin
        step  <= 4'd0;
        step2 <= 4'd0;
        inj_v <= 1'b0;
      end
    end
  end

  always @* begin
    case (raddr)
      4'd0, 4'd2, 4'd4, 4'd6: rdata = {bp_en[raddr[2:1]], 5'd0, bp_pc[10*raddr[2:1]+8+:2]};
      4'd1, 4'd3, 4'd5, 4'd7: rdata = bp_pc[10*raddr[2:1]+:8];
      4'd8:    rdata = {4'd0, step};
      4'd9:    rdata = {6'd0, inj_h};
      4'd10:   rdata = inj_w[15:8];
      4'd11:   rdata = {7'd0, inj_v};
      4'd12:   rdata = {4'd0, hit};
      4'd13:   rdata = flags;
      4'd14:   rdata = 8'hDB;
      default: rdata = 8'd0;
    endcase
  end

endmodule
