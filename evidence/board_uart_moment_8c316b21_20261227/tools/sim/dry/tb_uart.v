// UART 핀이 있는 비트의 최상위(zcu104_uart_top)를 그대로 넣은 시험대 껍데기(FT4232H 채널 D 모형은 parts_uart.cpp)
`timescale 1ns / 1ps
`default_nettype none
module tb_uart (input wire clk, input wire rx, output wire tx, output wire [3:0] queued);
  zcu104_uart_top dut (.clk_300_p_i(clk), .clk_300_n_i(~clk), .uart2_tx(tx), .uart2_rx(rx));
  assign queued = {1'b0, dut.u_chip.u_p01.count} + {1'b0, dut.u_chip.u_p10.count};
endmodule
`default_nettype wire
