// USB D- 핀(J6)과 정상 핀(M8)의 구동 세기·기울기 설정 비트 위치를 찾는 최소 회로
module top(input [1:0] i, input [1:0] t, output [1:0] o, inout [1:0] io);
  IOBUF u0 (.I(i[0]), .T(t[0]), .O(o[0]), .IO(io[0]));
  IOBUF u1 (.I(i[1]), .T(t[1]), .O(o[1]), .IO(io[1]));
endmodule
