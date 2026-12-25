// [map1c_f446_b1pb_s1m9u_spwloop, 2026-11-28: preset 7 SPWLOOP, 시험 장비 SpaceWire Light 60 MHz 를 칩 경계 밖에 둠] ZCU104에 대회 칩을 올리고 PS(AXI)가 host SPI를 조종하며 칩 핀을 J55(PMOD0)의 Ethernet, USB, CAN 자리로 내는 시연 최상위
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
    inout  wire [7:0] j55_io,
    // scratch (BENCH 14-2 (가), 2026-11-25): 10BASE-T TD+/TD- on J87-6/8; J55-1/3 unused
    inout  wire       j87_6,       // map1c_f446_b1pb_s1m9u (11-27): J87-6 M8 is USB D+ (pad 5, preset 1); TD+ dropped
    inout  wire       j87_8,       // map1c_f446_b1pb_s1m9 (11-27): J87-8 M9 is S1 (pad 3, input only); TD- dropped
    // scratch (BENCH 14-0, user decision 11-25 'KD240 SPI out, CAN fixed'): CAN on J87-5/7, 10BASE-T RD on J87-2
    output wire       j87_cantx,   // J87-5 K8: CAN TXD, P0 while route_can, else recessive 1
    input  wire       j87_canrx,   // J87-7 L8: CAN RXD -> P1 while route_can
    inout  wire       j87_rd,      // map1c: J87-2 L10 is S0 (pad 2, chip P0) on board 1; ui_in[7] reads it too
    // wrapper (BENCH 3, 14-0b): J87-1 J9 (KD240 UART sout / SWD SWCLK) and J87-3 K9 (UART sin / SWDIO)
    input  wire       j87_1,
    inout  wire       j87_3,
    // wrapper v2 (BENCH 14-0b, 11-25 night): J55-2 G6 is broken (reads 1 with a pull-down), so
    // pad 4 (S3) moves to J87-4 M10; G6 stays an input with no pull and no load
    inout  wire       j87_4
);

  wire clk_300, clk_fb, clk_raw, clk, locked, pclk_raw, pclk;

  IBUFDS u_ibuf (.I(clk_300_p_i), .IB(clk_300_n_i), .O(clk_300));

  MMCME4_BASE #(
      .CLKIN1_PERIOD   (3.333),
      .CLKFBOUT_MULT_F (4.0),
      .CLKOUT0_DIVIDE_F(24.0),
      .CLKOUT1_DIVIDE  (20)          // spwloop: 60 MHz for the SpaceWire Light peer (1200 MHz VCO / 20)
  ) u_mmcm (
      .CLKIN1  (clk_300),
      .CLKFBIN (clk_fb),
      .CLKFBOUT(clk_fb),
      .CLKOUT0 (clk_raw),
      .CLKOUT1 (pclk_raw),
      .LOCKED  (locked),
      .PWRDWN  (1'b0),
      .RST     (1'b0)
  );

  BUFG u_bufg (.I(clk_raw), .O(clk));
  BUFG u_bufg_p (.I(pclk_raw), .O(pclk));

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
  // Pin layer presets (PADS[23:20], BENCH 3 and 14-0b; a number per pin layout, not per
  // protocol). 0: the demo layer as before (P0/P1 on J55-5/7, PADS 16/17/18, route_can to
  // CAN on J87-5/7; usb_detach does nothing here: J55-5/7 are the G474 rows S0/S1).
  // 1: P0/P1 on J55-4/6 (USB D+/D-), usb_detach drives both low (SE0). 2: P0 -> J55-5,
  // P2 -> J55-7, P3 -> J55-8, P1 <- J55-2. 3: P0 <- J87-1, P1 -> J87-3 (driven where the chip
  // drives it). 4: P0 <- J87-1, P1 <-> J87-3 (enable from the chip). J55-1/3 never driven.
  // 6 (map1c_f446): P0 -> S3, P1 <-> S0, P2 -> S2, P3 <- S1 (JTAG / SWD host to the F446).
  wire [23:0] pads;
  wire [3:0] preset = pads[23:20];
  wire       pre0 = (preset == 4'd0);
  always @(*) begin
    pad_out = 8'h00;
    pad_oe  = 8'h00;
    case (preset)
      4'd0: begin
        if (pads_loop) begin
          // P0 and P1 are modelled inside: J55-2/4/5/7 released
        end else if (!route_can) begin
          pad_out[2] = uio_out[0];
          pad_oe[2]  = uio_oe[0];
          pad_out[3] = uio_out[1];
          pad_oe[3]  = uio_oe[1];
          if (!pads_spis && pads_spi) begin
            pad_out[7] = uio_out[2];
            pad_oe[7]  = uio_oe[2];
            pad_out[4] = uio_out[3];
            pad_oe[4]  = uio_oe[3];
          end
        end
      end
      4'd1: begin
        pad_out[5] = usb_detach ? 1'b0 : uio_out[0];
        pad_oe[5]  = usb_detach ? 1'b1 : uio_oe[0];
        pad_out[6] = usb_detach ? 1'b0 : uio_out[1];
        pad_oe[6]  = usb_detach ? 1'b1 : uio_oe[1];
      end
      4'd2: begin
        pad_out[2] = uio_out[0];  pad_oe[2] = uio_oe[0];
        pad_out[3] = uio_out[2];  pad_oe[3] = uio_oe[2];
        pad_out[7] = uio_out[3];  pad_oe[7] = uio_oe[3];
      end
      4'd6: begin
        // map1c_f446 (director 11-26 16:00): NUCLEO-F446RE as JTAG / SWD target of the chip host
        // (jtag.pe TCK 0, TMS 1, TDI 2, TDO 3; swd_host(_gen).pe CLK 0, IO 1).
        // P0 -> S3 (J87-4, TCK / SWCLK), P1 <-> S0 (J87-2, TMS / SWDIO), P2 -> S2 (J55-8, TDI),
        // P3 <- S1 (J55-7, TDO, IOB input flip-flop, input only)
        pad_out[4] = uio_out[0];  pad_oe[4] = uio_oe[0];
        pad_out[2] = uio_out[1];  pad_oe[2] = uio_oe[1];
        pad_out[7] = uio_out[2];  pad_oe[7] = uio_oe[2];
      end
      default: ;
    endcase
  end

  wire j87_3_drive = (preset == 4'd3 || preset == 4'd4) && uio_oe[1];
  wire j87_3_in;
  IOBUF u_iobuf_j87_3 (.I(uio_out[1]), .O(j87_3_in), .T(!j87_3_drive), .IO(j87_3));

  // map1c_f446_b1pb_s1m9u: uo_out[6] (10BASE-T TD+) is not on a pin either; J87-6 is pad 5 (USB D+) below
  // map1c_f446_b1pb_s1m9: uo_out[7] (10BASE-T TD-) is not on a pin; J87-8 is the S1 input below
  wire   can_tx  = uio_oe[0] ? uio_out[0] : 1'b1;   // recessive 1 while P0 is not driven
  assign j87_cantx = (pre0 && route_can) ? can_tx : 1'b1;   // J87-5, K8: recessive outside CAN

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pad
      if (i == 4) begin : g_s3
        IOBUF u_iobuf (.I(pad_out[i]), .O(pad_in[i]), .T(!pad_oe[i]), .IO(j87_4));
      end else if (i == 2) begin : g_s0
        // map1c (board 1, health1 2026-11-26: J55-5 dead): S0 is J87-2; J55-5 is never driven
        IOBUF u_iobuf (.I(pad_out[i]), .O(pad_in[i]), .T(!pad_oe[i]), .IO(j87_rd));
        IOBUF u_iobuf_j55_5 (.I(1'b0), .O(), .T(1'b1), .IO(j55_io[i]));
      end else if (i == 3) begin : g_s1
        // map1c: J55-7 (S1) is an input only in every preset (its output is dead on board 1)
        // map1c_h7iob (director 11-26 12:55): the pad is taken by an input flip-flop in the IOB (ILOGIC), and
        // pad_in[3] (chip uio_in[1], ILA) is that flip-flop's Q, one clock later
        // map1c_f446_b1pb_s1m9 (director 11-27): J55-7 read 1 at 32 mV with the d03e8749 bit (s1_read_20261127_0306),
        // so S1 moves to J87-8 (M9, no damage record); J55-7 stays an undriven input like J55-5
        wire s1_raw;
        (* IOB = "TRUE" *) reg s1_iff;
        IOBUF u_iobuf (.I(1'b0), .O(s1_raw), .T(1'b1), .IO(j87_8));
        IOBUF u_iobuf_j55_7 (.I(1'b0), .O(), .T(1'b1), .IO(j55_io[i]));
        always @(posedge clk) s1_iff <= s1_raw;
        assign pad_in[i] = s1_iff;
      end else if (i == 5) begin : g_dp
        // map1c_f446_b1pb_s1m9u (director 11-27): J55-4 (H6) input damaged (reads 0 always), so pad 5 (preset 1 USB D+)
        // moves to J87-6 (M8); J55-4 stays an undriven input like J55-5/7. pad_oe[5] is 1 only in preset 1
        IOBUF u_iobuf (.I(pad_out[i]), .O(pad_in[i]), .T(!pad_oe[i]), .IO(j87_6));
        IOBUF u_iobuf_j55_4 (.I(1'b0), .O(), .T(1'b1), .IO(j55_io[i]));
      end else if (i < 2) begin : g_dead
        // map1c: J55-1/3 dead, never driven
        IOBUF u_iobuf (.I(1'b0), .O(pad_in[i]), .T(1'b1), .IO(j55_io[i]));
      end else begin : g_j55
        IOBUF u_iobuf (.I(pad_out[i]), .O(pad_in[i]), .T(!pad_oe[i]), .IO(j55_io[i]));
      end
    end
  endgenerate
  // J55-2 G6: input buffer kept (DONT_TOUCH) so the pin stays an input with no pull rather
  // than an unused pin with the default pull-down
  wire j55_2_in;
  (* DONT_TOUCH = "TRUE" *) IBUF u_ibuf_j55_2 (.I(j55_io[4]), .O(j55_2_in));

  // A pad that is not wired to J55 is modelled as a Tiny Tapeout pad with a pull-up: it
  // reads the wired AND of the chip (uio_out where uio_oe) and the host's drive from the
  // PADS register. In loop mode P0 and P1 are modelled the same way.
  wire        pads_loop = pads[16];
  wire        pads_spi  = pads[17];
  wire        pads_spis = pre0 && pads[18] && !route_can && !pads_loop;
  wire [7:0]  pad_model = (~uio_oe | uio_out) & (~pads[15:8] | pads[7:0]);
  wire [1:0]  p01_ext   = (preset == 4'd1) ? {pad_in[6], pad_in[5]} :
                          (preset == 4'd2) ? {pad_in[4], pad_in[2]} :
                          (preset == 4'd6) ? {pad_in[2], pad_in[4]} :
                          (preset == 4'd3 || preset == 4'd4) ? {j87_3_in, j87_1} :
                          route_can ? {j87_canrx, can_tx} : {pad_in[3], pad_in[2]};
  // PADS bit 18: P2 and P3 read J55 pads 7 and 4 (the SPI master's SCK and CS) instead of
  // the model
  wire [1:0]  p23       = (preset == 4'd2) ? {pad_in[7], pad_in[3]} :
                          (preset == 4'd6) ? {pad_in[3], pad_in[7]} :
                          pads_spis ? {pad_in[4], pad_in[7]} : pad_model[3:2];
  // preset 5 (G5-a board examples edge_rx/edge_learn, rxp = txp = 6 with rel_idle, uio_oe 0):
  // P6 reads pad 2 = S0 (map1c: J87-2; the G474 PA7 SPI MOSI waveform); no J55 pad is driven in preset 5
  // (the case above has no preset 5 entry, so its default leaves every pad_oe 0)
  wire pre5 = (preset == 4'd5);
  // preset 7 (SPWLOOP, director 11-28): chip P4/P5 (D/S out, spw_pb.pe) -> peer din/sin; peer
  // dout/sout -> chip P6/P7 (D/S in). No pad is driven in preset 7 (the case above has no entry).
  // An undriven P4/P5 reads 1 (the pull-up of the pad model).
  wire pre7 = (preset == 4'd7);
  wire peer_dout, peer_sout;
  assign uio_in = {pre7 ? peer_sout : pad_model[7],
                   pre7 ? peer_dout : pre5 ? (pad_model[6] & pad_in[2]) : pad_model[6], pad_model[5:4], p23,
                   (pre0 && pads_loop) ? pad_model[1:0] : p01_ext};
  wire peer_din = uio_oe[4] ? uio_out[4] : 1'b1;
  wire peer_sin = uio_oe[5] ? uio_out[5] : 1'b1;
  wire [4:0]  pctrl;
  wire        parm1, parm2, ptx_wr, ptx_full, prx_rd, prx_empty;
  wire [8:0]  ptx_din, prx_dout;
  wire [2:0]  pstat;
  wire [31:0] perrs;
  wire [7:0]  pinj, peer_dbg;
  spw_peer_bridge u_peer (
      .aclk(clk), .arstn(aresetn), .pclk(pclk), .en(pre7), .ctrl(pctrl), .arm_e1(parm1), .arm_e1b(parm2),
      .tx_wr(ptx_wr), .tx_din(ptx_din), .tx_full(ptx_full), .rx_rd(prx_rd), .rx_dout(prx_dout), .rx_empty(prx_empty),
      .stat(pstat), .errs(perrs), .inj_cnt(pinj),
      .din(peer_din), .sin(peer_sin), .dout(peer_dout), .sout(peer_sout), .dbg(peer_dbg));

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
      .uio_out_i  (uio_out),
      .pctrl_o    (pctrl),
      .parm1_o    (parm1),
      .parm2_o    (parm2),
      .ptx_wr_o   (ptx_wr),
      .ptx_din_o  (ptx_din),
      .ptx_full_i (ptx_full),
      .prx_rd_o   (prx_rd),
      .prx_dout_i (prx_dout),
      .prx_empty_i(prx_empty),
      .pstat_i    (pstat),
      .perrs_i    (perrs),
      .pinj_i     (pinj)
  );

  tt_um_taehyun9999_protocol_emulator u_chip (
      .ui_in  ({pad_in[2], gpi, mosi, cs_n, sck}),   // map1c: J87-2 is S0
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clk),
      .rst_n  (chip_rst_n)
  );

  // spw_peer_probe: {din, sin, dout, sout, running, connecting, started, D inject}
  wire [7:0] spw_peer_probe = {peer_din, peer_sin, peer_dout, peer_sout, peer_dbg[5:3], peer_dbg[7]};
  ila_demo u_ila (
      .clk   (clk),
      .probe0(pad_in),
      .probe1(pad_oe),
      .probe2(uio_out),
      .probe3({run, route_can, usb_detach, sck, cs_n, mosi, uo_out[0], uo_out[1]}),
      // spw_peer_*: the peer's line and state, sampled on the chip clock (the peer runs on pclk)
      .probe4(spw_peer_probe)
  );

endmodule

`default_nettype wire
