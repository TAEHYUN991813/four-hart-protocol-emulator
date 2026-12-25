// 칩 없이 상대 장치(a)와 노드 모형(b)을 같은 여덟 선에 물리는 시험대. 서로 다른 값을 동시에 구동하면 x
`default_nettype none
`timescale 1ns / 1ps
module tb_wires ();
  reg [7:0] a_oe = 0, a_out = 0, b_oe = 0, b_out = 0;
  wire [7:0] clash = a_oe & b_oe & (a_out ^ b_out);
  wire [7:0] plain = (a_out & a_oe) | (b_out & b_oe & ~a_oe) | ~(a_oe | b_oe);
  wire [7:0] bus = plain ^ (clash & 8'hxx);
  wire p0 = bus[0];
  wire p1 = bus[1];
  wire p2 = bus[2];
  wire p3 = bus[3];
  wire p4 = bus[4];
  wire p5 = bus[5];
  wire p6 = bus[6];
  wire p7 = bus[7];
endmodule
