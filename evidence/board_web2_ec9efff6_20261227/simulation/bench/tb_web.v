// UART 핀이 있는 비트의 최상위(zcu104_uart_top)를 그대로 넣은 시험대 껍데기(직렬 변환기, 가상 터미널, 레지스터 소켓은 websim.cpp)
`timescale 1ns / 1ps
`default_nettype none
module tb_web (input wire clk, input wire rx, output wire tx, output wire [9:0] pc0, output wire [9:0] pc1);
  zcu104_uart_top dut (.clk_300_p_i(clk), .clk_300_n_i(~clk), .uart2_tx(tx), .uart2_rx(rx));
  assign pc0 = dut.u_chip.u_core.pc0_q;      // the program counters of the two harts of core 0, for the trace only
  assign pc1 = dut.u_chip.u_core.pc1_q;
endmodule
`default_nettype wire
