// 프레임 판정 장치(pe_frule)를 단독으로 시험하는 wrapper: x_ 설정 버스, 바이트 흐름, 선로 표본을 시험이 직접 몬다
`default_nettype none
`timescale 1ns / 1ps

// pe_frule alone, as test/test_pe_frule.py drives it: the test plays the shift unit (bytes
// with their positions, frame start and end, lane samples) and the page 2 window (x_*).
module tb_pe_frule ();

`ifndef NODUMP
  initial begin
    $dumpfile("tb_pe_frule.fst");
    $dumpvars(0, tb_pe_frule);
    #1;
  end
`endif

  reg         clk = 1'b0;
  reg         rst_n = 1'b0;
  reg         clear = 1'b0;
  reg         x_we = 1'b0;
  reg  [5:0]  x_addr = 6'd0;
  reg  [7:0]  x_wd = 8'd0;
  wire [7:0]  x_rd;
  reg         rb_v = 1'b0;
  reg  [7:0]  rb_d = 8'd0;
  reg  [10:0] rb_idx = 11'd0;
  reg         rf_start = 1'b0;
  reg         rf_end = 1'b0;
  reg         ln_v = 1'b0;
  reg  [1:0]  ln = 2'd0;
  wire        f_drop, f_rearm, f_ln_ev;
  wire [3:0]  f_hit;

  pe_frule dut (
      .clk     (clk),
      .rst_n   (rst_n),
      .clear   (clear),
      .x_we    (x_we),
      .x_addr  (x_addr),
      .x_wd    (x_wd),
      .x_rd    (x_rd),
      .rb_v    (rb_v),
      .rb_d    (rb_d),
      .rb_idx  (rb_idx),
      .rf_start(rf_start),
      .rf_end  (rf_end),
      .ln_v    (ln_v),
      .ln      (ln),
      .f_drop  (f_drop),
      .f_hit   (f_hit),
      .f_rearm (f_rearm),
      .f_ln_ev (f_ln_ev)
  );

endmodule
