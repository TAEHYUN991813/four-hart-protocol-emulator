// pe_demo_axi 의 AXI 레지스터로 칩 STATUS 를 읽어 SPI 엔진과 칩 연결을 확인하는 테스트벤치
`timescale 1ns / 1ps
module tb_demo_axi;
  reg clk = 0, rstn = 0;
  always #10 clk = !clk;
  reg [5:0] awaddr = 0, araddr = 0; reg awvalid = 0, wvalid = 0, bready = 1, arvalid = 0, rready = 1;
  reg [31:0] wdata = 0; wire awready, wready, bvalid, arready, rvalid; wire [1:0] bresp, rresp; wire [31:0] rdata;
  wire run, route_can, detach, sck, cs_n, mosi; wire [3:0] gpi; wire [7:0] uo, uio_out, uio_oe;
  reg [2:0] crst; always @(posedge clk) crst <= {crst[1:0], run};
  pe_demo_axi u_axi (.clk_i(clk), .rstn_i(rstn), .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
    .s_axi_wdata(wdata), .s_axi_wstrb(4'hF), .s_axi_wvalid(wvalid), .s_axi_wready(wready), .s_axi_bresp(bresp),
    .s_axi_bvalid(bvalid), .s_axi_bready(bready), .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
    .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
    .run_o(run), .route_can_o(route_can), .usb_detach_o(detach), .gpi_o(gpi), .sck_o(sck), .cs_n_o(cs_n), .mosi_o(mosi),
    .miso_i(uo[0]), .uo_i(uo), .uio_in_i(8'hFF), .uio_oe_i(uio_oe), .uio_out_i(uio_out));
  tt_um_taehyun9999_protocol_emulator u_chip (.ui_in({1'b1, gpi, mosi, cs_n, sck}), .uo_out(uo), .uio_in(8'hFF),
    .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(crst[2]));
  task wr(input [5:0] a, input [31:0] d); begin
    @(posedge clk); awaddr <= a; wdata <= d; awvalid <= 1; wvalid <= 1;
    @(posedge clk); while (!awready) @(posedge clk); awvalid <= 0; wvalid <= 0;
    while (!bvalid) @(posedge clk); end endtask
  task rd(input [5:0] a, output [31:0] d); begin
    @(posedge clk); araddr <= a; arvalid <= 1;
    @(posedge clk); while (!arready) @(posedge clk); arvalid <= 0;
    while (!rvalid) @(posedge clk); d = rdata; @(posedge clk); end endtask
  reg [31:0] v; integer k;
  initial begin
    repeat (5) @(posedge clk); rstn = 1;
    wr(0, 32'h100); repeat (60) @(posedge clk); wr(0, 32'h101); repeat (60) @(posedge clk);
    wr(0, 32'h001);                               // CS low
    for (k = 0; k < 12; k = k + 1) begin
      wr(4, k == 0 ? 32'h03 : 32'h00);
      v = 32'h100; while (v[8]) rd(4, v);
      $write("%02x ", v[7:0]);
    end
    wr(0, 32'h101); $display("");
    rd(12, v); $display("ID %08x", v); rd(8, v); $display("STAT %08x", v); wr(0,32'h001); rd(8, v); $display("STAT csl %08x", v);
    $finish;
  end
endmodule
