// KD240 PL에 Xilinx AXI IIC / AXI Quad SPI host를 Pmod J2로 내보내고 핀을 300 MHz ILA로 샘플링하는 최상위
`timescale 1ns / 1ps
`default_nettype none

// Pmod J2 pin 1 3 5 7 2 4 6 8 carries chip pins P0 to P7.
//   P0, P1 : input only
//   P2 SCK, P3 MOSI, P5 CS_N : push-pull outputs (driven idle when the controller tristates them)
//   P4 MISO : input
//   P6 SCL, P7 SDA : open drain (drive 0 only, released = PULLUP)
// SCK = 9.375 MHz ext_spi_clk / 16 = 585.9 kHz. The ILA runs at 300 MHz from an MMCM on pl_clk0 and stores pads, controller drive bits and a timestamp.
module kd240_host_top (
    inout wire [7:0] pe_pin_io
);

  wire pl_clk0, pl_resetn0;
  wire iic_scl_i, iic_scl_o, iic_scl_t, iic_sda_i, iic_sda_o, iic_sda_t;
  wire spi_io0_o, spi_io0_t, spi_io1_o, spi_io1_t, spi_sck_o, spi_sck_t, spi_ss_t;
  wire [0:0] spi_ss_o;
  wire [7:0] pin_in, pin_out, pin_t;
  wire clk_fb, clk_smp_mmcm, clk_smp, clk_spi_mmcm, clk_spi;

  kd240_host_bd u_bd (
      .IIC_scl_i (iic_scl_i),
      .IIC_scl_o (iic_scl_o),
      .IIC_scl_t (iic_scl_t),
      .IIC_sda_i (iic_sda_i),
      .IIC_sda_o (iic_sda_o),
      .IIC_sda_t (iic_sda_t),
      .SPI_io0_i (1'b0),
      .SPI_io0_o (spi_io0_o),
      .SPI_io0_t (spi_io0_t),
      .SPI_io1_i (pin_in[4]),
      .SPI_io1_o (spi_io1_o),
      .SPI_io1_t (spi_io1_t),
      .SPI_sck_i (1'b0),
      .SPI_sck_o (spi_sck_o),
      .SPI_sck_t (spi_sck_t),
      .SPI_ss_i  (1'b1),
      .SPI_ss_o  (spi_ss_o),
      .SPI_ss_t  (spi_ss_t),
      .ext_spi_clk(clk_spi),
      .pl_clk0   (pl_clk0),
      .pl_resetn0(pl_resetn0)
  );

  //-- pad drivers : pin_out is the value, pin_t = 1 releases the pad
  assign pin_out = {1'b0, 1'b0,                              // P7 SDA, P6 SCL : drive 0 only
                    spi_ss_t ? 1'b1 : spi_ss_o[0],           // P5 CS_N idle high
                    1'b0,                                    // P4 MISO : input
                    spi_io0_t ? 1'b0 : spi_io0_o,            // P3 MOSI idle low
                    spi_sck_t ? 1'b0 : spi_sck_o,            // P2 SCK idle low (mode 0)
                    1'b0, 1'b0};                             // P1, P0 : input
  assign pin_t   = {iic_sda_t, iic_scl_t, 1'b0, 1'b1, 1'b0, 1'b0, 1'b1, 1'b1};
  assign iic_scl_i = pin_in[6];
  assign iic_sda_i = pin_in[7];

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pin
      IOBUF u_iobuf (.I(pin_out[i]), .O(pin_in[i]), .T(pin_t[i]), .IO(pe_pin_io[i]));
    end
  endgenerate

  //-- VCO = 100 MHz x 12 = 1200 MHz : CLKOUT0 / 4 = 300 MHz sample clock, CLKOUT1 / 128 = 9.375 MHz ext_spi_clk
  MMCME4_BASE #(
      .CLKIN1_PERIOD   (10.0),
      .CLKFBOUT_MULT_F (12.0),
      .DIVCLK_DIVIDE   (1),
      .CLKOUT0_DIVIDE_F(4.0),
      .CLKOUT1_DIVIDE  (128)
  ) u_mmcm (
      .CLKIN1  (pl_clk0),
      .CLKFBIN (clk_fb),
      .CLKFBOUT(clk_fb),
      .CLKOUT0 (clk_smp_mmcm),
      .CLKOUT1 (clk_spi_mmcm),
      .RST     (!pl_resetn0),
      .PWRDWN  (1'b0),
      .LOCKED  ()
  );
  BUFG u_bufg_smp (.I(clk_smp_mmcm), .O(clk_smp));
  BUFG u_bufg_spi (.I(clk_spi_mmcm), .O(clk_spi));

  //-- one sampling stage (asynchronous to the pads and to the 100 MHz drive bits), then the ILA
  reg [7:0]  smp_pad_q, smp_drv_q;
  reg [31:0] smp_time_q = 32'd0;
  always @(posedge clk_smp) begin
    smp_pad_q  <= pin_in;
    smp_drv_q  <= {iic_sda_t, iic_scl_t, spi_ss_t, spi_ss_o[0], spi_io0_t, spi_io0_o, spi_sck_t, spi_sck_o};
    smp_time_q <= smp_time_q + 32'd1;
  end

  ila_host u_ila (
      .clk   (clk_smp),
      .probe0(smp_pad_q),
      .probe1(smp_drv_q),
      .probe2(smp_time_q)
  );

endmodule

`default_nettype wire
