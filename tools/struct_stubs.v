// 구조 검사(struct_check.py)가 보드 wrapper 를 펼칠 때 쓰는 Xilinx primitive 와 생성 IP 의 포트 전용 stub(승인된 예외)
// Ports only, as the board wrappers use them: Vivado gives these cells (UNISIM primitives) and
// generates the VIO and ILA cores from fpga/zcu104/build.tcl and build_ext.tcl (widths copied from
// there). They are blackboxes to the structural check, which looks at the design around them.
(* blackbox *) module IBUFDS (input wire I, input wire IB, output wire O); endmodule
(* blackbox *) module BUFG (input wire I, output wire O); endmodule
(* blackbox *) module IOBUF (input wire I, input wire T, output wire O, inout wire IO); endmodule
(* blackbox *) module MMCME4_BASE #(
    parameter real CLKIN1_PERIOD = 0.0,
    parameter real CLKFBOUT_MULT_F = 5.0,
    parameter real CLKOUT0_DIVIDE_F = 1.0
) (
    input  wire CLKIN1, input wire CLKFBIN, input wire PWRDWN, input wire RST,
    output wire CLKFBOUT, output wire CLKOUT0, output wire LOCKED
); endmodule
(* blackbox *) module vio_zcu104 (
    input  wire clk,
    input  wire [31:0] probe_in0, input wire [31:0] probe_in1, input wire [7:0] probe_in2,
    input  wire [7:0] probe_in3, input wire [23:0] probe_in4,
    output wire [0:0] probe_out0, output wire [4:0] probe_out1, output wire [1:0] probe_out2
); endmodule
(* blackbox *) module ila_zcu104 (
    input wire clk,
    input wire [7:0] probe0, input wire [7:0] probe1, input wire [7:0] probe2, input wire [3:0] probe3,
    input wire [7:0] probe4, input wire [7:0] probe5, input wire [15:0] probe6, input wire [15:0] probe7,
    input wire [6:0] probe8
); endmodule
(* blackbox *) module vio_zcu104_ext (
    input  wire clk,
    input  wire [7:0] probe_in0, input wire [5:0] probe_in1, input wire [7:0] probe_in2,
    input  wire [15:0] probe_in3,
    output wire [0:0] probe_out0
); endmodule
(* blackbox *) module ila_zcu104_ext (
    input wire clk,
    input wire [7:0] probe0, input wire [7:0] probe1, input wire [7:0] probe2, input wire [6:0] probe3,
    input wire [7:0] probe4
); endmodule
