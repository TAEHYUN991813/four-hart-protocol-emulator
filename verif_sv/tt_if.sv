// 칩 핀(clk, reset, ui, uo, uio)과 외부 pull-up 버스를 시험 class 에 넘기는 interface
`timescale 1ns / 1ps

interface tt_if (input logic clk);
  logic       rst_n;
  logic       ena;
  logic [7:0] ui_in;
  logic [7:0] uo_out;
  logic [7:0] uio_out;
  logic [7:0] uio_oe;
  logic [7:0] ext_oe;   // test side drives these uio lines
  logic [7:0] ext_out;

  // Protocol bus: the chip drives enabled pins, the test drives ext_*, and released
  // lines float high through the external pull-ups (same as test/tb.v).
  wire [7:0] bus = (uio_out & uio_oe) | (ext_out & ext_oe & ~uio_oe) | (~uio_oe & ~ext_oe);
endinterface
