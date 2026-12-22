// 시뮬레이션에서 프로토콜 핀과 일반 출력의 모든 변화를 clock 번호와 함께 파일로 남기는 기록기
`default_nettype none
`timescale 1ns / 1ps

// Bit-timing audit logger (docs/verification.md). Compiled as a second root module next
// to tb when the Makefile is given EDGE_LOG=<file>; it reads the tb nets by hierarchical
// name and changes nothing.
//
// The chip changes its pins at rising clock edges, so the logger samples at every
// falling edge and writes one line whenever a watched value differs from the last line:
//
//   <clock> <rst_n> <run> <soft_rst> <uo_out[7:2]> <uio_oe> <uio_out> <ext_oe> <ext_out>
//
// <clock> is the number of rising edges seen so far, so a pin written by the chip at the
// k-th rising edge is logged with clock k: the difference of two clock numbers is the
// exact distance of two chip edges in clocks. Test-driven lines (ext_*) are logged to
// the clock. run and soft_rst are internal nets of the host block, logged as 0 at gate
// level. All fields after <clock> are hexadecimal.
module edge_log ();
  integer fd = 0;
  reg [8*512-1:0] path;
  reg [63:0] clock_n = 0;
  reg [45:0] last;
  reg [45:0] now;
  wire [1:0] run;
  wire soft_rst;

`ifdef GL_TEST
  assign run = 2'b00;
  assign soft_rst = 1'b0;
`else
  assign run = tb.user_project.u_host.run;
  assign soft_rst = tb.user_project.u_host.soft_rst;
`endif

  initial begin
    last = {46{1'bx}};
    if ($value$plusargs("edgelog=%s", path)) fd = $fopen(path, "w");
  end

  always @(posedge tb.clk) clock_n <= clock_n + 1;

  always @(negedge tb.clk)
    if (fd != 0) begin
      now = {tb.rst_n, run, soft_rst, tb.uo_out[7:2], tb.uio_oe, tb.uio_out, tb.ext_oe, tb.ext_out};
      if (now !== last) begin
        $fwrite(fd, "%0d %h %h %h %h %h %h %h %h\n", clock_n, tb.rst_n, run, soft_rst,
                tb.uo_out[7:2], tb.uio_oe, tb.uio_out, tb.ext_oe, tb.ext_out);
        last = now;
      end
    end
endmodule
