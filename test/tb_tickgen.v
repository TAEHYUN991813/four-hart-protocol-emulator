// 분수 tick 생성기(pe_tickgen) 하나와 twait.f 로 기다리는 hart 하나를 흉내 내어 tick 과 hart edge 시각을 기록하는 단독 시험 wrapper
`default_nettype none
`timescale 1ns/10ps

// cyc counts clock edges; "edge c" is the edge that ends the clock in which cyc == c.
// The barrel gives a hart every second clock: with hart_on the hart is always waiting in
// twait.f and ends it (take) at an edge with cyc[0] == hpar when ready is set, as pe_core
// would, and toggles hpin there. tlog/hlog hold the edges of the ticks and of the takes since
// the last start (a write of N); wlog is the edge of that start.
module tb_tickgen;
  reg         clk = 1'b0;
  reg         rst_n = 1'b0;
  reg         clear = 1'b0;
  reg         run = 1'b1;
  reg         wr = 1'b0;
  reg  [1:0]  wsel = 2'd0;
  reg  [15:0] wdata = 16'd0;
  reg         take_ext = 1'b0;
  reg         hart_on = 1'b0;
  reg         hpar = 1'b0;

  wire        tick, ready, late;
  reg  [31:0] cyc = 32'd0;
  wire        hart_take = hart_on && (cyc[0] == hpar) && ready;
  wire        take = take_ext || hart_take;
  reg         hpin = 1'b0;

  pe_tickgen dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .run(run), .wr(wr), .wsel(wsel), .wdata(wdata),
      .take(take), .tick(tick), .ready(ready), .late(late));

  reg  [31:0] tlog [0:4095];
  reg  [31:0] hlog [0:4095];
  reg  [12:0] tn = 13'd0, hn = 13'd0;
  reg  [31:0] wlog = 32'd0;
  always @(posedge clk) begin
    cyc <= cyc + 32'd1;
    if (wr && wsel == 2'd0) begin
      wlog <= cyc;
      tn <= 13'd0;
      hn <= 13'd0;
    end else begin
      if (tick && tn != 13'd4096) begin
        tlog[tn] <= cyc;
        tn <= tn + 13'd1;
      end
      if (hart_take && hn != 13'd4096) begin
        hlog[hn] <= cyc;
        hn <= hn + 13'd1;
      end
    end
    if (hart_take) hpin <= ~hpin;
  end

`ifndef NODUMP
  initial begin
    if ($test$plusargs("dump")) begin
      $dumpfile("tb_tickgen.fst");
      $dumpvars(0, tb_tickgen);
    end
  end
`endif
endmodule
