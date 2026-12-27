// 시험이 도는 동안 칩의 입력과 출력을 반 clock 마다 보고 바뀐 순간만 적는 기록기: 세 번째 시연 쪽(protocols.html)의 원본 기록
`default_nettype none
`timescale 1ns / 1ps

// Sits inside test/tb.v and changes nothing in the test (record.sh). One line for every half clock in which a value
// differs from the line before:
//
//   <half clock> <rst_n> <ui_in> <ext_oe> <ext_out> <uo_out> <uio_out> <uio_oe>      (hexadecimal)
//
// Half clock k begins with the k-th edge of clk. The line has the outputs that edge k made, read 1 ns before the next
// edge, and the inputs that edge k + 1 finds, read at that edge.
module rec;
  integer fd = 0;
  reg [8*512-1:0] path;
  reg [63:0] k = 0;
  reg [24:0] in;
  reg [23:0] out;
  reg [48:0] last = 0;
  initial if ($value$plusargs("rec=%s", path)) fd = $fopen(path, "w");
  always @(tb.clk) begin
    in = {tb.rst_n, tb.ui_in, tb.ext_oe, tb.ext_out};
    if (k != 0 && {in, out} != last) begin
      $fwrite(fd, "%0d %b %h %h %h %h %h %h\n", k, in[24], in[23:16], in[15:8], in[7:0], out[23:16], out[15:8], out[7:0]);
      last = {in, out};
    end
    k = k + 1;
    #9 out = {tb.uo_out, tb.uio_out, tb.uio_oe};
  end
endmodule
bind tb rec rec_i ();
