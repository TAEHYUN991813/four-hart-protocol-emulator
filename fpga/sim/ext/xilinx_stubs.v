// 외부 host 최상위(zcu104_pe_ext_top)를 Icarus 로 돌리기 위해 Xilinx primitive 와 VIO/ILA 를 논리만 같은 모델로 대체한 파일
`timescale 1ns / 1ps
`default_nettype none

// Functional stand-ins, for the logic of the top only. They have no delay, no jitter, no
// I/O standard, no pull and no drive strength; the MMCM model is an integer divider that
// reports lock after 16 input clocks. Nothing here says anything about the placed design.

module IBUFDS (
    input  wire I,
    input  wire IB,
    output wire O
);
  assign O = I;
endmodule

module BUFG (
    input  wire I,
    output wire O
);
  assign O = I;
endmodule

module IOBUF (
    input  wire I,
    output wire O,
    input  wire T,
    inout  wire IO
);
  assign IO = T ? 1'bz : I;
  assign O  = IO;
endmodule

// CLKOUT0 = CLKIN1 * CLKFBOUT_MULT_F / CLKOUT0_DIVIDE_F; the ratio must be an even integer.
module MMCME4_BASE #(
    parameter real CLKIN1_PERIOD    = 0.0,
    parameter real CLKFBOUT_MULT_F  = 1.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  wire CLKIN1,
    input  wire CLKFBIN,
    output wire CLKFBOUT,
    output reg  CLKOUT0,
    output reg  LOCKED,
    input  wire PWRDWN,
    input  wire RST
);
  localparam integer HALF = (CLKOUT0_DIVIDE_F / CLKFBOUT_MULT_F) / 2;
  integer n, seen;
  assign CLKFBOUT = CLKIN1;
  initial begin
    CLKOUT0 = 1'b0;
    LOCKED  = 1'b0;
    n       = 0;
    seen    = 0;
    if (HALF * 2 * CLKFBOUT_MULT_F != CLKOUT0_DIVIDE_F) begin
      $display("MMCME4_BASE model: divide ratio is not an even integer");
      $finish;
    end
  end
  always @(posedge CLKIN1) begin
    if (n == HALF - 1) begin
      n       <= 0;
      CLKOUT0 <= !CLKOUT0;
    end else n <= n + 1;
    if (seen < 16) seen <= seen + 1;
    else LOCKED <= 1'b1;
  end
endmodule

// VIO: the test sets `hold` through the hierarchy; the inputs are only observed.
module vio_zcu104_ext (
    input  wire        clk,
    input  wire [7:0]  probe_in0,
    input  wire [5:0]  probe_in1,
    input  wire [7:0]  probe_in2,
    input  wire [15:0] probe_in3,
    output wire        probe_out0
);
  reg hold = 1'b0;
  assign probe_out0 = hold;
endmodule

module ila_zcu104_ext (
    input  wire       clk,
    input  wire [7:0] probe0,
    input  wire [7:0] probe1,
    input  wire [7:0] probe2,
    input  wire [6:0] probe3,
    input  wire [7:0] probe4
);
endmodule
