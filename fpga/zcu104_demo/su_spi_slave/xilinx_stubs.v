// zcu104_demo_top 을 Icarus 로 돌리기 위해 Xilinx 기본 소자와 block design wrapper, ILA 를 동작만 흉내 낸 시험용 대용 모듈
`timescale 1ns / 1ps
module IBUFDS (input wire I, input wire IB, output wire O);
  assign O = I;
endmodule

// the bench drives the 50 MHz chip clock on clk_300_p_i; LOCKED rises after 100 ns
module MMCME4_BASE #(parameter real CLKIN1_PERIOD = 0.0, parameter real CLKFBOUT_MULT_F = 0.0,
                     parameter real CLKOUT0_DIVIDE_F = 0.0) (
    input wire CLKIN1, input wire CLKFBIN, output wire CLKFBOUT, output wire CLKOUT0,
    output reg LOCKED, input wire PWRDWN, input wire RST);
  assign CLKOUT0 = CLKIN1;
  assign CLKFBOUT = CLKFBIN;
  initial begin LOCKED = 1'b0; #100 LOCKED = 1'b1; end
endmodule

module BUFG (input wire I, output wire O);
  assign O = I;
endmodule

module IOBUF (input wire I, output wire O, input wire T, inout wire IO);
  assign IO = T ? 1'bz : I;
  assign O  = IO;
endmodule

module ila_demo (input wire clk, input wire [7:0] probe0, input wire [7:0] probe1,
                 input wire [7:0] probe2, input wire [7:0] probe3);
endmodule

// the block design: pe_demo_axi with its AXI-Lite port driven by the tasks wr and rd
module zcu104_demo_ps_wrapper (
    input wire aclk, input wire aresetn,
    output wire run_o, output wire route_can_o, output wire usb_detach_o, output wire [18:0] pads_o,
    output wire [3:0] gpi_o, output wire sck_o, output wire cs_n_o, output wire mosi_o,
    input wire miso_i, input wire [7:0] uo_i, input wire [7:0] uio_in_i, input wire [7:0] uio_oe_i,
    input wire [7:0] uio_out_i);
  reg [5:0] awaddr = 0, araddr = 0;
  reg awvalid = 0, wvalid = 0, arvalid = 0;
  reg [31:0] wdata = 0;
  wire awready, wready, bvalid, arready, rvalid;
  wire [1:0] bresp, rresp;
  wire [31:0] rdata;
  pe_demo_axi u_axi (.clk_i(aclk), .rstn_i(aresetn), .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid),
    .s_axi_awready(awready), .s_axi_wdata(wdata), .s_axi_wstrb(4'hF), .s_axi_wvalid(wvalid),
    .s_axi_wready(wready), .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(1'b1),
    .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready), .s_axi_rdata(rdata),
    .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(1'b1),
    .run_o(run_o), .route_can_o(route_can_o), .usb_detach_o(usb_detach_o), .pads_o(pads_o),
    .gpi_o(gpi_o), .sck_o(sck_o), .cs_n_o(cs_n_o), .mosi_o(mosi_o), .miso_i(miso_i), .uo_i(uo_i),
    .uio_in_i(uio_in_i), .uio_oe_i(uio_oe_i), .uio_out_i(uio_out_i));
  task wr(input [5:0] a, input [31:0] d); begin
    @(posedge aclk); awaddr <= a; wdata <= d; awvalid <= 1; wvalid <= 1;
    @(posedge aclk); while (!awready) @(posedge aclk); awvalid <= 0; wvalid <= 0;
    while (!bvalid) @(posedge aclk); end endtask
  task rd(input [5:0] a, output [31:0] d); begin
    @(posedge aclk); araddr <= a; arvalid <= 1;
    @(posedge aclk); while (!arready) @(posedge aclk); arvalid <= 0;
    while (!rvalid) @(posedge aclk); d = rdata; @(posedge aclk); end endtask
endmodule
