// 시험용 비트의 최상위 두 개를 Verilator 로 돌리기 위한 Xilinx 부품·ILA·PS 의 대역 모음(PS 대역은 C++ 쪽이 시키는 AXI 접근을 한 번에 하나씩 냄)
`timescale 1ns / 1ps
`default_nettype none
module IBUFDS (input wire I, input wire IB, output wire O); assign O = I; endmodule
module IBUF (input wire I, output wire O); assign O = I; endmodule
module OBUF (input wire I, output wire O); assign O = I; endmodule
module BUFG (input wire I, output wire O); assign O = I; endmodule
module BUFGCE (input wire I, input wire CE, output wire O); assign O = I & CE; endmodule
module IOBUF (input wire I, output wire O, input wire T, inout wire IO);
  assign IO = T ? 1'bz : I;
  assign O  = IO;
endmodule
// the test bench gives 50 MHz on the board clock pins, so the clock goes straight through
module MMCME4_BASE #(parameter CLKIN1_PERIOD = 0, parameter CLKFBOUT_MULT_F = 0, parameter CLKOUT0_DIVIDE_F = 0) (
    input wire CLKIN1, input wire CLKFBIN, output wire CLKFBOUT, output wire CLKOUT0, output wire LOCKED, input wire PWRDWN, input wire RST);
  assign CLKFBOUT = 1'b0;
  assign CLKOUT0  = CLKIN1;
  assign LOCKED   = 1'b1;
endmodule
module ila_demo (input wire clk, input wire [7:0] probe0, input wire [7:0] probe1, input wire [7:0] probe2, input wire [7:0] probe3, input wire [3:0] probe4);
endmodule

module zcu104_demo_ps_wrapper (
    input wire aclk, input wire aresetn, output wire run_o, output wire route_can_o, output wire usb_detach_o, output wire [23:0] pads_o,
    output wire [3:0] gpi_o, output wire sck_o, output wire cs_n_o, output wire mosi_o, input wire miso_i,
    input wire [7:0] uo_i, input wire [7:0] uio_in_i, input wire [7:0] uio_oe_i, input wire [7:0] uio_out_i);
  import "DPI-C" function void host_poll(output int unsigned op, output int unsigned addr, output int unsigned data);   // op 0 nothing, 1 write, 2 read
  import "DPI-C" function void host_done(input int unsigned data);
  int unsigned op, a, d;
  reg [1:0]  st = 0;
  reg [5:0]  awaddr = 0, araddr = 0;
  reg [31:0] wdata = 0;
  reg        awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  wire       awready, wready, bvalid, arready, rvalid;
  wire [31:0] rdata;
  always @(posedge aclk)
    if (aresetn)
      case (st)
        2'd0: begin
          host_poll(op, a, d);
          if (op == 1) begin awaddr <= a[5:0]; wdata <= d; awvalid <= 1; wvalid <= 1; bready <= 1; st <= 1; end
          else if (op == 2) begin araddr <= a[5:0]; arvalid <= 1; rready <= 1; st <= 2; end
        end
        2'd1: begin
          if (awready) begin awvalid <= 0; wvalid <= 0; end
          if (bvalid) begin bready <= 0; st <= 0; host_done(0); end
        end
        default: begin
          if (arready) arvalid <= 0;
          if (rvalid) begin rready <= 0; st <= 0; host_done(rdata); end
        end
      endcase
  pe_demo_axi u_host (
      .clk_i(aclk), .rstn_i(aresetn),
      .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready), .s_axi_wdata(wdata), .s_axi_wstrb(4'hF), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
      .s_axi_bresp(), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
      .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready), .s_axi_rdata(rdata), .s_axi_rresp(), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
      .run_o(run_o), .route_can_o(route_can_o), .usb_detach_o(usb_detach_o), .gpi_o(gpi_o), .pads_o(pads_o),
      .sck_o(sck_o), .cs_n_o(cs_n_o), .mosi_o(mosi_o), .miso_i(miso_i), .uo_i(uo_i), .uio_in_i(uio_in_i), .uio_oe_i(uio_oe_i), .uio_out_i(uio_out_i));
endmodule
`default_nettype wire
