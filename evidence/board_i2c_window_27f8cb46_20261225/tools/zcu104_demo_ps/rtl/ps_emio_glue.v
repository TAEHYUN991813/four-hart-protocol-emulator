// PS 하드 SPI0, I2C0, CAN0 의 EMIO 신호를 preset 7, 8, 9 에서만 칩 핀에 잇는 PL 안 연결(열린 드레인과 CAN 버스는 wired AND 로 흉내)
`timescale 1ns / 1ps
`default_nettype none

// Pins are those of the repository firmware, unchanged:
//   preset 7 (SPI0, spi_device_pel_auto2.pe as K3b): P0 MOSI, P1 MISO, P2 SCK, P3 CS
//   preset 8 (I2C0, eeprom24.pe):                    P6 SCL, P7 SDA
//   preset 9 (CAN0, can.pe / can_gen.pe):             P0 TXD, P1 RXD (dominant 0)
// A PS EMIO output with its _t (tristate) at 1 is released and reads as the pad pull-up (SCK: pull-
// down, see below), so every other PS line adds t | o to the wired AND of the modelled pad (pad_model of the top: the
// chip where uio_oe, the AXI host where PADS drives, pulled up).
// Outside presets 7 to 9 every PS input sees an idle line (1; SCK input 0) and uio_in is not
// taken from here (ps_sel 0), so presets 0 to 6 are as before.
module ps_emio_glue (
    input  wire [3:0] preset,
    input  wire [7:0] pad_model,

    input  wire       spi_sclk_o,
    input  wire       spi_sclk_t,
    input  wire       spi_mo_o,
    input  wire       spi_mo_t,
    input  wire       spi_ss_o_n,
    input  wire       spi_ss_n_t,
    output wire       spi_m_i,
    output wire       spi_sclk_i,
    output wire       spi_ss_i_n,
    output wire       spi_s_i,

    input  wire       i2c_scl_o,
    input  wire       i2c_scl_t,
    input  wire       i2c_sda_o,
    input  wire       i2c_sda_t,
    output wire       i2c_scl_i,
    output wire       i2c_sda_i,

    input  wire       can_phy_tx,
    output wire       can_phy_rx,

    output wire       ps_sel,
    output wire [7:0] uio_in_ps
);

  wire pre_spi = (preset == 4'd7);
  wire pre_i2c = (preset == 4'd8);
  wire pre_can = (preset == 4'd9);
  assign ps_sel = pre_spi | pre_i2c | pre_can;

  // ---- SPI0 master -> chip SPI device
  wire spi_mosi = (spi_mo_t | spi_mo_o) & pad_model[0];
  // SCK released (controller disabled between messages) reads 0, the mode 0 idle level (a pull-down on
  // this line): a released-high SCK would add a rise and a fall around every Linux message, extra edges
  // the chip's launcher would take for SCK falls (connection simulation of 12-25, first run)
  wire spi_sck  = ~spi_sclk_t & spi_sclk_o & pad_model[2];
  wire spi_cs_n = (spi_ss_n_t | spi_ss_o_n) & pad_model[3];
  assign spi_m_i    = pre_spi ? pad_model[1] : 1'b1;   // MISO: the chip's P1 (pulled up while released)
  assign spi_sclk_i = 1'b0;                            // used in slave mode only
  assign spi_ss_i_n = 1'b1;                            // SS input high: no mode fault in master mode
  assign spi_s_i    = 1'b1;

  // ---- I2C0 controller, open drain
  wire i2c_scl = (i2c_scl_t | i2c_scl_o) & pad_model[6];
  wire i2c_sda = (i2c_sda_t | i2c_sda_o) & pad_model[7];
  assign i2c_scl_i = pre_i2c ? i2c_scl : 1'b1;
  assign i2c_sda_i = pre_i2c ? i2c_sda : 1'b1;

  // ---- CAN0: a bus of two nodes, no transceiver, no delay
  wire can_bus = pad_model[0] & can_phy_tx;            // pad_model[0]: chip TXD where driven, else 1
  assign can_phy_rx = pre_can ? can_bus : 1'b1;

  assign uio_in_ps = pre_spi ? {pad_model[7:4], spi_cs_n, spi_sck, pad_model[1], spi_mosi} :
                     pre_i2c ? {i2c_sda, i2c_scl, pad_model[5:0]} :
                     pre_can ? {pad_model[7:2], can_bus, pad_model[0]} :
                               pad_model;

endmodule

`default_nettype wire
