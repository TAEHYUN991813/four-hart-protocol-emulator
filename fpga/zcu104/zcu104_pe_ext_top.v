// ZCU104에 대회 칩을 올리고 host 핀을 J55로 내어 외부 host(NUCLEO-G474RE)가 직접 구동하게 하는 최상위
`timescale 1ns / 1ps
`default_nettype none

// The host is outside the FPGA. J55 (PMOD0) carries the chip's host pins:
//   J55-1 SCK   = ui_in[0]     J55-2 RST_N
//   J55-3 CS_N  = ui_in[1]     J55-4 data ready = uo_out[1]
//   J55-5 MOSI  = ui_in[2]     J55-6 gpi0 = ui_in[3]
//   J55-7 MISO  = uo_out[0]    J55-8 gpo0 = uo_out[2]
// J87 pin 1 3 5 7 2 4 6 8 carries chip pins P0 to P7, as in zcu104_pe_top. The 300 MHz
// board clock becomes the 50 MHz chip clock; the host supplies no clock.
//
// SCK, CS_N, MOSI and gpi0 go to the chip as they arrive: the chip has its own
// synchronizers for them (src/pe_hostif.v sck_s, cs_s, mosi_s; src/project.v gpi_m,
// gpi_s), exactly as on the ASIC. gpi[4:1] (ui_in[7:4]) are not on a connector and are
// tied low.
//
// RST_N is asynchronous to the chip clock and travels on a jumper wire next to SCK. It is
// synchronized, and the chip reset changes only after four equal samples (80 ns), so a
// short glitch on the wire does not reset the chip. The pin has a pull-up (xdc): with the
// host unplugged the chip runs. VIO output 0 set to 1 holds the chip in reset.
module zcu104_pe_ext_top (
    input  wire       clk_300_p_i,
    input  wire       clk_300_n_i,
    input  wire       host_sck_i,
    input  wire       host_cs_n_i,
    input  wire       host_mosi_i,
    output wire       host_miso_o,
    input  wire       host_rst_n_i,
    output wire       host_ready_o,
    input  wire       host_gpi0_i,
    output wire       host_gpo0_o,
    inout  wire [7:0] pe_pin_io
);

  wire clk_300, clk_fb, clk_chip_raw, clk_chip, locked;

  IBUFDS u_ibuf (.I(clk_300_p_i), .IB(clk_300_n_i), .O(clk_300));

  MMCME4_BASE #(
      .CLKIN1_PERIOD   (3.333),
      .CLKFBOUT_MULT_F (4.0),
      .CLKOUT0_DIVIDE_F(24.0)
  ) u_mmcm (
      .CLKIN1  (clk_300),
      .CLKFBIN (clk_fb),
      .CLKFBOUT(clk_fb),
      .CLKOUT0 (clk_chip_raw),
      .LOCKED  (locked),
      .PWRDWN  (1'b0),
      .RST     (1'b0)
  );

  BUFG u_bufg (.I(clk_chip_raw), .O(clk_chip));

  // Reset: two-flop synchronizer, then four equal samples before the chip reset moves.
  wire       vio_hold;
  reg  [1:0] rst_meta;
  reg  [3:0] rst_hist;
  reg        rst_n;
  always @(posedge clk_chip or negedge locked) begin
    if (!locked) begin
      rst_meta <= 2'd0;
      rst_hist <= 4'd0;
      rst_n    <= 1'b0;
    end else begin
      rst_meta <= {rst_meta[0], host_rst_n_i};
      rst_hist <= {rst_hist[2:0], rst_meta[1] && !vio_hold};
      if (rst_hist == 4'b0000) rst_n <= 1'b0;
      else if (rst_hist == 4'b1111) rst_n <= 1'b1;
    end
  end

  wire [7:0] uo_out, pin_in, pin_out, pin_oe;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pin
      IOBUF u_iobuf (.I(pin_out[i]), .O(pin_in[i]), .T(!pin_oe[i]), .IO(pe_pin_io[i]));
    end
  endgenerate

  tt_um_taehyun9999_protocol_emulator u_chip (
      .ui_in  ({4'd0, host_gpi0_i, host_mosi_i, host_cs_n_i, host_sck_i}),
      .uo_out (uo_out),
      .uio_in (pin_in),
      .uio_out(pin_out),
      .uio_oe (pin_oe),
      .ena    (1'b1),
      .clk    (clk_chip),
      .rst_n  (rst_n)
  );

  assign host_miso_o  = uo_out[0];
  assign host_ready_o = uo_out[1];
  assign host_gpo0_o  = uo_out[2];

  // Observation only: the host pins as the chip clock samples them, and the number of
  // host transactions (CS_N falls) since reset, so that the VIO shows whether the host's
  // wires reach the FPGA.
  reg [5:0]  host_m, host_s;
  reg        cs_d;
  reg [15:0] xfer_count;
  always @(posedge clk_chip) begin
    host_m <= {host_rst_n_i, host_gpi0_i, host_mosi_i, host_cs_n_i, host_sck_i, uo_out[0]};
    host_s <= host_m;
    cs_d   <= host_s[2];
    if (!rst_n) xfer_count <= 16'd0;
    else if (cs_d && !host_s[2]) xfer_count <= xfer_count + 16'd1;
  end

  vio_zcu104_ext u_vio (
      .clk       (clk_chip),
      .probe_in0 (uo_out),
      .probe_in1 ({rst_n, host_s[5:1]}),
      .probe_in2 (pin_in),
      .probe_in3 (xfer_count),
      .probe_out0(vio_hold)
  );

  ila_zcu104_ext u_ila (
      .clk   (clk_chip),
      .probe0(pin_in),
      .probe1(pin_out),
      .probe2(pin_oe),
      .probe3({rst_n, host_s}),
      .probe4(uo_out)
  );

endmodule
