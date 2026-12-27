// I2C1 핀이 있는 비트의 최상위(zcu104_demo_top)를 그대로 넣고, 두 선의 풀업과 바깥에서 당기는 힘을 더한 시험대 껍데기(부품 모형은 parts_i2c.cpp)
`timescale 1ns / 1ps
`default_nettype none
module tb_i2c (
    input  wire clk, input wire scl_hold, input wire sda_hold,     // hold: the C++ side keeps the line low (a part pulls it, or it still rises)
    output wire scl, output wire sda,                              // levels on the board wires
    output wire scl_t, output wire scl_i, output wire sda_t, output wire sda_i,   // what the pin buffers of the FPGA do
    output wire [3:0] pmod_drive);                                 // 1: a PMOD output buffer is on (S0, S1, J87-3, J55-6)
  tri1 w_scl, w_sda;
  assign w_scl = scl_hold ? 1'b0 : 1'bz;
  assign w_sda = sda_hold ? 1'b0 : 1'bz;
  assign scl = w_scl;
  assign sda = w_sda;
  tri1 [7:0] j55;
  tri1 j87_1, j87_2, j87_3, j87_4, j87_6, j87_7, j87_8;
  zcu104_demo_top dut (
      .clk_300_p_i(clk), .clk_300_n_i(~clk), .j55_io(j55), .j87_6(j87_6), .j87_8(j87_8), .j87_cantx(), .j87_canrx(j87_7), .j87_rd(j87_2),
      .j87_1(j87_1), .j87_3(j87_3), .j87_4(j87_4), .i2c1_scl(w_scl), .i2c1_sda(w_sda));
  assign scl_t = dut.u_iobuf_i2c1_scl.T;
  assign scl_i = dut.u_iobuf_i2c1_scl.I;
  assign sda_t = dut.u_iobuf_i2c1_sda.T;
  assign sda_i = dut.u_iobuf_i2c1_sda.I;
  assign pmod_drive = {dut.pad_oe[6], dut.j87_3_drive, dut.pad_oe[3], dut.pad_oe[2]};
endmodule
`default_nettype wire
