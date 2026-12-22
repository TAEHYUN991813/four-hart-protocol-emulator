// 기호층(pe_sym)을 단독으로 시험하는 wrapper: x_ 설정 버스, 수신 비트 입력, 송신 비트 요청을 시험이 직접 몬다
`default_nettype none
`timescale 1ns / 1ps

// pe_sym alone, as test/test_pe_sym.py drives it: the test writes the x_ registers, feeds
// received bits (sb_v, sb, s_sync) and takes transmitted bits (st_req), one clock at a time.
module tb_pe_sym ();

`ifndef NODUMP
  initial begin
    $dumpfile("tb_pe_sym.fst");
    $dumpvars(0, tb_pe_sym);
    #1;
  end
`endif

  reg        clk;
  reg        rst_n;
  reg        clear = 1'b0;
  reg        x_we = 1'b0;
  reg  [5:0] x_addr = 6'd0;
  reg  [7:0] x_wd = 8'd0;
  wire [7:0] x_rd;
  reg        sb_v = 1'b0, sb = 1'b0, s_sync = 1'b0, st_req = 1'b0;
  wire       sy_v, sy_err, sy_drop, st_bit_v, st_bit, st_fill;
  wire [9:0] sy_d;

  pe_sym dut (
      .clk(clk), .rst_n(rst_n), .clear(clear),
      .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd), .x_rd(x_rd),
      .sb_v(sb_v), .sb(sb), .s_sync(s_sync),
      .sy_v(sy_v), .sy_d(sy_d), .sy_err(sy_err), .sy_drop(sy_drop),
      .st_req(st_req), .st_bit_v(st_bit_v), .st_bit(st_bit), .st_fill(st_fill));

endmodule
