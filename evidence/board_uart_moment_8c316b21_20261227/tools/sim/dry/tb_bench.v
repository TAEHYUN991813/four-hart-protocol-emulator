// 벤치 비트의 최상위(zcu104_demo_top)를 그대로 넣고 선 S0(J87-2)과 S1(J87-8)만 밖으로 낸 시험대 껍데기(상대 G474 는 um_dry.cpp)
`timescale 1ns / 1ps
`default_nettype none
module tb_bench (input wire clk, input wire s1, output wire s0, output wire s1_drive, output wire other_drive);
  tri1 w_s0;
  wire w_s1;
  assign w_s1 = s1;                                        // the microcontroller drives this wire
  assign s0   = w_s0;
  tri1 [7:0] j55;
  tri1 j87_1, j87_3, j87_4, j87_6, j87_7;
  zcu104_demo_top dut (
      .clk_300_p_i(clk), .clk_300_n_i(~clk), .j55_io(j55), .j87_6(j87_6), .j87_8(w_s1), .j87_cantx(), .j87_canrx(j87_7), .j87_rd(w_s0),
      .j87_1(j87_1), .j87_3(j87_3), .j87_4(j87_4));
  assign s1_drive    = dut.pads_spis && dut.pad_oe[3];     // must never be 1 here
  assign other_drive = |{dut.pad_oe[7:4], dut.j87_3_drive};
endmodule
`default_nettype wire
