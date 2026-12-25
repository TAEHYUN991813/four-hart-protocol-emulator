// FPGA 래퍼의 PADS bit 18 이 J55 pad 7, 4 를 칩 P2, P3 입력으로만 잇고 칩이 그 pad 를 구동하지 않는지, bit 17 과 CAN 경로는 그대로인지 보는 시험대
`timescale 1ns / 1ps
module tb_pads_spi_slave;
  reg clk = 0;
  always #10 clk = !clk;
  reg [7:0] drv_v = 0, drv_e = 0;          // what the bench drives on J55
  wire [7:0] j55;
  genvar g;
  generate for (g = 0; g < 8; g = g + 1) begin : g_j
    assign j55[g] = drv_e[g] ? drv_v[g] : 1'bz;
  end endgenerate
  zcu104_demo_top u_top (.clk_300_p_i(clk), .clk_300_n_i(!clk), .j55_io(j55));

  integer errors = 0;
  task check(input cond, input [8*72-1:0] what); begin
    if (!cond) begin errors = errors + 1; $display("FAIL %0s", what); end
    else $display("ok   %0s", what);
  end endtask

  reg [31:0] v;
  integer k;
  initial begin
    #300;
    // the chip drives every uio pin, levels 1010_0101 (forced on the wrapper's nets)
    force u_top.uio_oe  = 8'hFF;
    force u_top.uio_out = 8'hA5;
    u_top.u_bd.wr(6'h18, 32'h40000);
    u_top.u_bd.rd(6'h18, v);
    check(v == 32'h40000, "PADS reads back bit 18");
    #50;
    check(u_top.pad_oe[7] == 1'b0 && u_top.pad_oe[4] == 1'b0, "bit 18: pads 7 and 4 not driven by the FPGA");
    check(j55[7] === 1'bz && j55[4] === 1'bz, "bit 18: J55-8 and J55-2 float with the bench released");
    for (k = 0; k < 4; k = k + 1) begin
      drv_e = 8'h90; drv_v = {k[0], 2'b00, k[1], 4'b0000};   // pad 7 = k[0], pad 4 = k[1]
      #20;
      check(u_top.uio_in[2] == k[0] && u_top.uio_in[3] == k[1], "bit 18: P2 = pad 7, P3 = pad 4");
    end
    // P0 and P1 stay on pads 2 and 3: the chip drives them, the bench reads; then inputs
    drv_e = 8'h00; #20;
    check(j55[2] === 1'b1 && j55[3] === 1'b0, "bit 18: P0 and P1 driven on pads 2 and 3 where the chip drives");
    release u_top.uio_oe; release u_top.uio_out;
    force u_top.uio_oe = 8'h00;
    drv_e = 8'h0C; drv_v = 8'h04; #20;
    check(u_top.uio_in[1:0] == 2'b01, "bit 18: P0 = pad 2, P1 = pad 3 as inputs");
    // control: bit 17 (SPI master) drives pads 7 and 4 from the chip, P2 and P3 read the model
    release u_top.uio_oe;
    force u_top.uio_oe = 8'hFF; force u_top.uio_out = 8'hA5;
    drv_e = 8'h00;
    u_top.u_bd.wr(6'h18, 32'h20000); #50;
    check(u_top.pad_oe[7] == 1'b1 && u_top.pad_oe[4] == 1'b1 && j55[7] === 1'b1 && j55[4] === 1'b0,
          "bit 17 (control): pads 7 and 4 driven from P2 and P3");
    drv_e = 8'h90; drv_v = 8'h00; #20;
    check(u_top.uio_in[3:2] == 2'b01, "bit 17 (control): P2 and P3 read the model, not the pads");
    drv_e = 8'h00;
    // bit 18 with CAN routing: no SPI device path
    u_top.u_bd.wr(6'h18, 32'h40000);
    u_top.u_bd.wr(6'h00, 32'h102);          // route_can, cs_n high
    drv_e = 8'h80; drv_v = 8'h00; #50;
    check(u_top.uio_in[2] == 1'b1, "bit 18 with route_can: P2 reads the model (pad 7 low ignored)");
    check(u_top.pad_oe[4] == 1'b1, "bit 18 with route_can: pad 4 is the CAN TX line");
    $display("TB_PADS %0s (%0d errors)", errors ? "FAIL" : "PASS", errors);
    $finish;
  end
endmodule
