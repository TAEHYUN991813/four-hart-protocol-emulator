// ZCU104에 대회 칩을 올리고 PS(AXI)가 host SPI를 조종하며 칩 핀을 J55(PMOD0)의 Ethernet, USB, CAN 자리로 내는 시연 최상위
`timescale 1ns / 1ps
`default_nettype none

// J55 (PMOD0) index k = PMOD0_k:
//   k0 J55-1 G8  TD+            <- uo_out[6]
//   k1 J55-3 H8  TD-            <- uo_out[7]
//   k2 J55-5 G7  USB D+         <-> P0 (uio[0]) when route_can = 0
//   k3 J55-7 H7  USB D-         <-> P1 (uio[1]) when route_can = 0
//   k4 J55-2 G6  CAN TXD        <- P0 when route_can = 1 (recessive 1 while P0 is not driven);
//                               <- P3 with PADS bit 17, -> P3 with PADS bit 18
//   k5 J55-4 H6  CAN RXD        -> P1 when route_can = 1
//   k6 J55-6 J6  Ethernet RXD   -> ui_in[7]
//   k7 J55-8 J7  <- P2 with PADS bit 17, -> P2 with PADS bit 18 (SCK of the SPI demonstrations)
// The chip and the AXI side share one 50 MHz clock made from the 300 MHz board clock.
module zcu104_demo_top (
    input  wire       clk_300_p_i,
    input  wire       clk_300_n_i,
    inout  wire [7:0] j55_io
);

  wire clk_300, clk_fb, clk_raw, clk, locked;

  IBUFDS u_ibuf (.I(clk_300_p_i), .IB(clk_300_n_i), .O(clk_300));

  MMCME4_BASE #(
      .CLKIN1_PERIOD   (3.333),
      .CLKFBOUT_MULT_F (4.0),
      .CLKOUT0_DIVIDE_F(24.0)
  ) u_mmcm (
      .CLKIN1  (clk_300),
      .CLKFBIN (clk_fb),
      .CLKFBOUT(clk_fb),
      .CLKOUT0 (clk_raw),
      .LOCKED  (locked),
      .PWRDWN  (1'b0),
      .RST     (1'b0)
  );

  BUFG u_bufg (.I(clk_raw), .O(clk));

  reg [2:0] arst_sr;
  always @(posedge clk or negedge locked) begin
    if (!locked) arst_sr <= 3'd0;
    else arst_sr <= {arst_sr[1:0], 1'b1};
  end
  wire aresetn = arst_sr[2];

  wire       run, route_can, usb_detach, sck, cs_n, mosi;
  wire [3:0] gpi;
  wire [7:0] uo_out, uio_in, uio_out, uio_oe;

  reg [2:0] crst_sr;
  always @(posedge clk or negedge aresetn) begin
    if (!aresetn) crst_sr <= 3'd0;
    else crst_sr <= {crst_sr[1:0], run};
  end
  wire chip_rst_n = crst_sr[2];

  // ---- J55 pads
  wire [7:0] pad_in;
  reg  [7:0] pad_out, pad_oe;
  always @(*) begin
    pad_out = 8'h00;
    pad_oe  = 8'h00;
    pad_out[0] = uo_out[6];
    pad_oe[0]  = 1'b1;
    pad_out[1] = uo_out[7];
    pad_oe[1]  = 1'b1;
    if (pads_loop) begin
      // P0 and P1 are modelled inside: J55-2/4/5/7 released
    end else if (usb_detach && !route_can) begin
      pad_oe[2] = 1'b1;           // pad_out stays 0: SE0 against the D- pull-up
      pad_oe[3] = 1'b1;
    end else if (!route_can) begin
      pad_out[2] = uio_out[0];
      pad_oe[2]  = uio_oe[0];
      pad_out[3] = uio_out[1];
      pad_oe[3]  = uio_oe[1];
      if (pads_spis) begin
        // SPI device demonstration (PADS bit 18): pads 7 (SCK) and 4 (CS) are inputs to
        // chip P2 and P3 (below); the chip does not drive them
      end else if (pads_spi) begin
        // SPI demonstration (PADS bit 17): P2 (SCK) on J55 pad 7, P3 (CS) on pad 4, both
        // driven only where the chip drives them; pad 4 is the CAN TX line otherwise
        pad_out[7] = uio_out[2];
        pad_oe[7]  = uio_oe[2];
        pad_out[4] = uio_out[3];
        pad_oe[4]  = uio_oe[3];
      end
    end else begin
      pad_out[4] = uio_oe[0] ? uio_out[0] : 1'b1;
      pad_oe[4]  = 1'b1;
    end
  end

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pad
      IOBUF u_iobuf (.I(pad_out[i]), .O(pad_in[i]), .T(!pad_oe[i]), .IO(j55_io[i]));
    end
  endgenerate

  // A pad that is not wired to J55 is modelled as a Tiny Tapeout pad with a pull-up: it
  // reads the wired AND of the chip (uio_out where uio_oe) and the host's drive from the
  // PADS register. In loop mode P0 and P1 are modelled the same way.
  wire [18:0] pads;
  wire        pads_loop = pads[16];
  wire        pads_spi  = pads[17];
  wire        pads_spis = pads[18] && !route_can && !pads_loop && !usb_detach;
  wire [7:0]  pad_model = (~uio_oe | uio_out) & (~pads[15:8] | pads[7:0]);
  wire [1:0]  p01_ext   = route_can ? {pad_in[5], pad_in[4]} : {pad_in[3], pad_in[2]};
  // PADS bit 18: P2 and P3 read J55 pads 7 and 4 (the SPI master's SCK and CS) instead of
  // the model
  wire [1:0]  p23       = pads_spis ? {pad_in[4], pad_in[7]} : pad_model[3:2];
  assign uio_in = {pad_model[7:4], p23, pads_loop ? pad_model[1:0] : p01_ext};

  zcu104_demo_ps_wrapper u_bd (
      .aclk       (clk),
      .aresetn    (aresetn),
      .run_o      (run),
      .route_can_o(route_can),
      .usb_detach_o(usb_detach),
      .pads_o     (pads),
      .gpi_o      (gpi),
      .sck_o      (sck),
      .cs_n_o     (cs_n),
      .mosi_o     (mosi),
      .miso_i     (uo_out[0]),
      .uo_i       (uo_out),
      .uio_in_i   (uio_in),
      .uio_oe_i   (uio_oe),
      .uio_out_i  (uio_out)
  );

  tt_um_taehyun9999_protocol_emulator u_chip (
      .ui_in  ({pad_in[6], gpi, mosi, cs_n, sck}),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clk),
      .rst_n  (chip_rst_n)
  );

  ila_demo u_ila (
      .clk   (clk),
      .probe0(pad_in),
      .probe1(pad_oe),
      .probe2(uio_out),
      .probe3({run, route_can, usb_detach, sck, cs_n, mosi, uo_out[0], uo_out[1]})
  );

endmodule

`default_nettype wire
