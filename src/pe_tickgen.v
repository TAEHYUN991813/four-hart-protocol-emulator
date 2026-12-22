// hart 하나의 분수 tick 생성기(N + k/M clock, Bresenham): 펌웨어가 임의 baud 와 표본율을 평균 오차 0 으로 내게 하는 장치
`default_nettype none

// Fractional tick generator of one hart, the digital stand-in for the fractional divider
// of an FPGA clock manager: one clock, a tick (clock enable) at a rate of fclk / (N + k/M).
//
// Period i (i = 1, 2, ... after a start) lasts N + floor(i k / M) - floor((i - 1) k / M)
// clocks. So every period is N or N + 1 clocks, any w consecutive periods hold floor(w k / M)
// or one more long periods, any M consecutive periods take exactly M N + k clocks, and tick
// i ends at edge i N + floor(i k / M) after the starting edge: never more than one clock
// before the ideal i (N + k / M), never after it, and the error does not accumulate. The
// fraction is on when 0 < k < M. It is the unit timer of the shift unit (src/pe_pblock.v, branch
// su) with a 16-bit N: the carry is a one-clock extension at the end of a period, so no
// adder follows the compare. Unlike there, acc + k - M is formed from acc + k (no M - k
// register): the period end has a whole clock for it.
//
// Hart side (instructions tfn, tfk, tfm, twait.f, twait.f.nb in docs/tickgen.md):
//   wr, wsel, wdata  wsel 0 (tfn): N = wdata and start (N = 0 stops); 1 (tfk): k = wdata[11:0];
//                    2 (tfm): M = wdata[11:0]. wdata = {ra, rb}. k and M take effect from the
//                    next period; write them before N (a change while running can leave
//                    acc >= M, which gives carries until acc is below M again).
//   ready            a tick is pending, or the generator is stopped: twait.f ends now
//   take             twait.f ends in this clock: one pending tick is used
//   late             sticky: a tick came while one was pending, so one was lost (the grid of
//                    ticks does not move; cleared by clear)
// The generator counts only while run is set (the hart runs), like the hart timer, so a
// stopped hart changes nothing here.
module pe_tickgen (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,        // soft reset: stopped, N = k = M = 0, flags cleared
    input  wire        run,
    input  wire        wr,
    input  wire [1:0]  wsel,
    input  wire [15:0] wdata,
    input  wire        take,
    output wire        tick,         // high in the last clock of each period
    output wire        ready,
    output reg         late
`ifdef FORMAL
  , output wire [15:0] dbg_n,
    output wire [15:0] dbg_cnt,
    output wire [11:0] dbg_k,
    output wire [11:0] dbg_m,
    output wire [11:0] dbg_acc,
    output wire        dbg_fon,
    output wire        dbg_last,
    output wire        dbg_xc,
    output wire        dbg_pend
`endif
);

  reg  [15:0] n;         // clocks per period without the carry; 0 = stopped
  reg  [15:0] cnt;       // clocks left in the period, 1 = last
  reg         last;      // cnt == 1, kept as a flip-flop
  reg         xc;        // this period takes one more clock at cnt == 1 (the fraction's carry)
  reg  [11:0] k, m, acc;
  reg         pend;      // a tick not yet used by twait.f

  wire        on    = (n != 16'd0);
  wire        start = wr && (wsel == 2'd0);
  wire        fon   = (k != 12'd0) && (k < m);  // fraction on
  wire [13:0] f_add = {2'b0, acc} + {2'b0, k};
  wire [13:0] f_sub = f_add - {2'b0, m};         // acc + k - M
  wire        f_c   = fon && !f_sub[13];

  assign tick  = on && run && last && !xc;
  assign ready = pend || !on;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      n <= 16'd0; cnt <= 16'd0; last <= 1'b0; xc <= 1'b0; k <= 12'd0; m <= 12'd0;
      acc <= 12'd0; pend <= 1'b0; late <= 1'b0;
    end else if (clear) begin
      n <= 16'd0; cnt <= 16'd0; last <= 1'b0; xc <= 1'b0; k <= 12'd0; m <= 12'd0;
      acc <= 12'd0; pend <= 1'b0; late <= 1'b0;
    end else begin
      if (wr && wsel == 2'd1) k <= wdata[11:0];
      if (wr && wsel == 2'd2) m <= wdata[11:0];
      if (start) begin
        // Period 1 has no carry (k < M) and the accumulator already holds 1 k.
        n    <= wdata;
        cnt  <= wdata;
        last <= (wdata == 16'd1);
        xc   <= 1'b0;
        acc  <= fon ? k : 12'd0;
        pend <= 1'b0;
      end else begin
        if (run && on) begin
          if (last && !xc) begin
            // the next period is N clocks, plus one at its end when the fraction carries
            cnt  <= n;
            last <= (n == 16'd1);
            xc   <= f_c;
            if (fon) acc <= f_c ? f_sub[11:0] : f_add[11:0];
          end else if (last) begin
            xc <= 1'b0;
          end else begin
            cnt  <= cnt - 16'd1;
            last <= (cnt == 16'd2);
          end
        end
        if (take) begin
          pend <= tick;
        end else if (tick) begin
          pend <= 1'b1;
          if (pend) late <= 1'b1;
        end
      end
    end
  end

`ifdef FORMAL
  assign dbg_n = n; assign dbg_cnt = cnt; assign dbg_k = k; assign dbg_m = m; assign dbg_acc = acc;
  assign dbg_fon = fon; assign dbg_last = last; assign dbg_xc = xc;
  assign dbg_pend = pend;
`endif

endmodule
