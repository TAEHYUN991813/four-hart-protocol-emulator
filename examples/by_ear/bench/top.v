// 칩 최상위를 감싸 여덟 핀의 선(칩, 바깥 장치, 풀업)을 C++ 시험대에 내는 껍데기
// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module top (
  input  wire       clk,
  input  wire       rst_n,
  input  wire [7:0] ui_in,
  input  wire [7:0] ext_oe,
  input  wire [7:0] ext_out,
  output wire [7:0] uo_out,
  output wire [7:0] bus,
  output wire [7:0] chip_oe
);
  wire [7:0] uio_out, uio_oe;
  // the wires of test/tb.v: the chip drives the pins it enables, the device drives ext_*, a wire that nobody drives reads 1
  assign bus     = (uio_out & uio_oe) | (ext_out & ext_oe & ~uio_oe) | (~uio_oe & ~ext_oe);
  assign chip_oe = uio_oe;
  tt_um_taehyun9999_protocol_emulator user_project (
    .ui_in(ui_in), .uo_out(uo_out), .uio_in(bus), .uio_out(uio_out), .uio_oe(uio_oe),
    .ena(1'b1), .clk(clk), .rst_n(rst_n)
  );
endmodule
`default_nettype wire
