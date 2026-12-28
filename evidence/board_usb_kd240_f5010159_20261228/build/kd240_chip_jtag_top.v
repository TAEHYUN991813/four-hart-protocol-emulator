// 여분 KD240 칩 래퍼 usbsel 판(rxsel 사본, sub2 12-26): 칩 P0/P1 을 J2-1/J2-2 로 양방향으로 내어 USB D+/D- 시험을 하는 판. 아래는 rxsel 의 설명:
// 여분 KD240 ETH-K 칩 래퍼 rxsel 판: 칩 uio_in[6](RX) 공급원을 VIO 로 J2-7(U2 출력)/J2-8(63c 직접) 중에서 고르는 벤치 수신기 선택판
// KR260 에 대회 칩(b8d62230)을 올리고 JTAG-to-AXI 가 host SPI 레지스터를 조종하며 칩 P4/P5 를 PMOD1 pin2/pin3 으로만 내는 JTAG 전용 최상위(PS 없음)
`timescale 1ns / 1ps
`default_nettype none

// Pins (board file pmodN_pinM, k = 8 * (N - 1) + (M - 1), see ../../common/kr260_pmod_pins.xdc):
//   pmod[1] PMOD1 pin2 E10 (IO_L7P_HDGC_45)  <- chip P4 (uio_out[4]), 10BASE-T TD+ candidate
//   pmod[2] PMOD1 pin3 D10 (IO_L7N_HDGC_45)  <- chip P5 (uio_out[5]), 10BASE-T TD- candidate
//   Each is driven only while PADS bit 24 (pe_demo_axi.v, KR260 copy) AND the chip's uio_oe bit
//   are both 1. PADS resets to 0 and follows aresetn (MMCM locked), so the pins are inputs
//   (Hi-Z) during configuration, after any reset and whenever the host has not set bit 24.
//   The other 30 PMOD pins are inputs only (IOBUF with T tied to 1).
// Clocks:
//   clk     HPA_CLK0P C3 (25 MHz in the board file) -> MMCME4_BASE x48 / 24 -> BUFG 50 MHz:
//           chip, pe_demo_axi, jtag_axi, ILA (the ZCU104 demo's 50 MHz chip clock)
//   clk25   the same 25 MHz IBUF -> BUFG, runs the 25 MHz counter only
//   clk_cfg STARTUPE3 CFGMCLK (50 MHz typ, +-15 %, DS925 v1.30 Table 130) -> BUFG: VIO and the
//           debug hub, so MMCM locked = 0 and a stopped 25 MHz counter are still readable when
//           the carrier clock is missing (the jtag_axi and the ILA then do not respond)
// Register map (AXI4-Lite, address bits [5:2]; any base works, e.g. 0xA0000000 as on ZCU104):
//   0x00 CTRL, 0x04 SPI, 0x08 STAT, 0x0C ID 0x50E0DE01, 0x10 TICK, 0x14 DBG, 0x18 PADS (+ bit 24)
// The chip's pads: there are no other external pads, so every uio_in bit reads the Tiny Tapeout
// pad model of the ZCU104 demo: the wired AND of the chip (uio_out where uio_oe) and the host
// (PADS[7:0] where PADS[15:8]), pulled up. ui_in[7] (S0 on ZCU104, pulled up) reads 1.
// CTRL route_can / usb_detach and PADS [23:16] (preset, loop, SPI) reach no pin on KR260.
module kd240_chip_jtag_top (
    inout  wire [7:0]  pmod   // KD240 J2 pin 1 3 5 7 2 4 6 8, same index order as KR260 pmod[7:0]
);

  // ---- 25 MHz carrier clock -> 50 MHz
  wire clk25, pl_clk0, clk, locked;
  // KD240: no PL carrier clock in the board file. cnt_25 counts pl_clk0 (100 MHz) instead,
  // so cnt_50 / cnt_25 = 0.5 when the chip clock is right.
  BUFG u_bufg_25 (.I(pl_clk0), .O(clk25));

  // psclk variant: no MMCM (VCCAUX load). PS pl_clk0 (100 MHz, IOPLL/10 set by Linux) /2 = 50 MHz
  ps_min u_ps (
      .pl_clk0   (pl_clk0),
      .pl_resetn0()
  );
  BUFGCE_DIV #(.BUFGCE_DIVIDE(2)) u_bufg (.I(pl_clk0), .CE(1'b1), .CLR(1'b0), .O(clk));
  // stands in for MMCM LOCKED: 1 after 16 clk edges
  reg [15:0] lock_sr = 16'h0000;
  always @(posedge clk) lock_sr <= {lock_sr[14:0], 1'b1};
  assign locked = lock_sr[15];

  // ---- internal oscillator for the VIO and the debug hub
  wire cfgmclk, eos, clk_cfg;
  STARTUPE3 #(
      .PROG_USR     ("FALSE"),
      .SIM_CCLK_FREQ(0.0)
  ) u_startup (
      .CFGCLK   (),
      .CFGMCLK  (cfgmclk),
      .DI       (),
      .EOS      (eos),
      .PREQ     (),
      .DO       (4'h0),
      .DTS      (4'hF),
      .FCSBO    (1'b1),
      .FCSBTS   (1'b1),
      .GSR      (1'b0),
      .GTS      (1'b0),
      .KEYCLEARB(1'b1),
      .PACK     (1'b0),
      .USRCCLKO (1'b0),
      .USRCCLKTS(1'b1),
      .USRDONEO (1'b1),
      .USRDONETS(1'b1)
  );
  BUFG u_bufg_cfg (.I(cfgmclk), .O(clk_cfg));

  // ---- resets (as zcu104_demo_top.v)
  reg [2:0] arst_sr;
  always @(posedge clk or negedge locked) begin
    if (!locked) arst_sr <= 3'd0;
    else arst_sr <= {arst_sr[1:0], 1'b1};
  end
  wire aresetn = arst_sr[2];

  wire       run, route_can, usb_detach, sck, cs_n, mosi;
  wire [3:0] gpi;
  wire [7:0] uo_out, uio_in, uio_out, uio_oe;
  wire [24:0] pads;

  reg [2:0] crst_sr;
  always @(posedge clk or negedge aresetn) begin
    if (!aresetn) crst_sr <= 3'd0;
    else crst_sr <= {crst_sr[1:0], run};
  end
  wire chip_rst_n = crst_sr[2];

  // ---- pads
  wire       td_en  = pads[24];
  wire       oe_tdp = td_en && uio_oe[4];   // PMOD1 pin2 E10
  wire       oe_tdn = td_en && uio_oe[5];   // PMOD1 pin3 D10
  wire [31:0] pin_in;
  assign pin_in[31:8] = 24'd0;   // KD240 has only J2
  // usbsel: USB D+ = chip P0 on J2-1 (pmod[0]), D- = chip P1 on J2-2 (pmod[4]); driven only while PADS bit 24 AND the chip's uio_oe bit are 1
  wire       oe_dp  = td_en && uio_oe[0];
  wire       oe_dm  = td_en && uio_oe[1];
  wire [7:0]  pad_oe = {3'd0, oe_dm, 1'b0, oe_tdn, oe_tdp, oe_dp};   // PMOD1 pin1..8 output enables

  IOBUF u_iobuf_tdp (.I(uio_out[4]), .O(pin_in[1]), .T(!oe_tdp), .IO(pmod[1]));
  IOBUF u_iobuf_tdn (.I(uio_out[5]), .O(pin_in[2]), .T(!oe_tdn), .IO(pmod[2]));
  IOBUF u_iobuf_dp  (.I(uio_out[0]), .O(pin_in[0]), .T(!oe_dp),  .IO(pmod[0]));
  IOBUF u_iobuf_dm  (.I(uio_out[1]), .O(pin_in[4]), .T(!oe_dm),  .IO(pmod[4]));
  genvar k;
  generate
    for (k = 0; k < 8; k = k + 1) begin : g_in
      if (k != 0 && k != 1 && k != 2 && k != 4) begin : g_hiz
        IOBUF u_iobuf (.I(1'b0), .O(pin_in[k]), .T(1'b1), .IO(pmod[k]));
      end
    end
  endgenerate

  wire [7:0] pad_model = (~uio_oe | uio_out) & (~pads[15:8] | pads[7:0]);
  // _rxpb (director 11-30): P6 (uio_in[6]) is the 10BASE-T RD from J2-7 (IO4, C11), input only (IOBUF T = 1), no IOB FF:
  // the Protocol Block's line receive (fb_rx, LCFG 0xFE) takes it at its rxp 6. The other uio_in bits read the pad model.
  // rxsel (director 12-04 15:4x): bench receiver select from the VIO, chip RTL unchanged.
  // 0 = J2-7 (U2 SN65LVDS2 output, as before), 1 = J2-8 (63c, RX+ line read by the FPGA LVCMOS33 input)
  wire rx_sel;
  assign uio_in = {pad_model[7], rx_sel ? pin_in[7] : pin_in[3], pad_model[5:2], pin_in[4], pin_in[0]};   // usbsel: P0, P1 read the J2-1, J2-2 lines

  // ---- host: JTAG-to-AXI master -> pe_demo_axi (AXI4-Lite, single beats)
  wire [31:0] awaddr, wdata, araddr, rdata;
  wire [3:0]  wstrb;
  wire [2:0]  awprot, arprot;
  wire [1:0]  bresp, rresp;
  wire        awvalid, awready, wvalid, wready, bvalid, bready, arvalid, arready, rvalid, rready;

  jtag_axi_kr260 u_jtag_axi (
      .aclk         (clk),
      .aresetn      (aresetn),
      .m_axi_awaddr (awaddr),
      .m_axi_awprot (awprot),
      .m_axi_awvalid(awvalid),
      .m_axi_awready(awready),
      .m_axi_wdata  (wdata),
      .m_axi_wstrb  (wstrb),
      .m_axi_wvalid (wvalid),
      .m_axi_wready (wready),
      .m_axi_bresp  (bresp),
      .m_axi_bvalid (bvalid),
      .m_axi_bready (bready),
      .m_axi_araddr (araddr),
      .m_axi_arprot (arprot),
      .m_axi_arvalid(arvalid),
      .m_axi_arready(arready),
      .m_axi_rdata  (rdata),
      .m_axi_rresp  (rresp),
      .m_axi_rvalid (rvalid),
      .m_axi_rready (rready)
  );

  pe_demo_axi u_host (
      .clk_i        (clk),
      .rstn_i       (aresetn),
      .s_axi_awaddr (awaddr[5:0]),
      .s_axi_awvalid(awvalid),
      .s_axi_awready(awready),
      .s_axi_wdata  (wdata),
      .s_axi_wstrb  (wstrb),
      .s_axi_wvalid (wvalid),
      .s_axi_wready (wready),
      .s_axi_bresp  (bresp),
      .s_axi_bvalid (bvalid),
      .s_axi_bready (bready),
      .s_axi_araddr (araddr[5:0]),
      .s_axi_arvalid(arvalid),
      .s_axi_arready(arready),
      .s_axi_rdata  (rdata),
      .s_axi_rresp  (rresp),
      .s_axi_rvalid (rvalid),
      .s_axi_rready (rready),
      .run_o        (run),
      .route_can_o  (route_can),
      .usb_detach_o (usb_detach),
      .gpi_o        (gpi),
      .pads_o       (pads),
      .sck_o        (sck),
      .cs_n_o       (cs_n),
      .mosi_o       (mosi),
      .miso_i       (uo_out[0]),
      .uo_i         (uo_out),
      .uio_in_i     (uio_in),
      .uio_oe_i     (uio_oe),
      .uio_out_i    (uio_out)
  );

  tt_um_taehyun9999_protocol_emulator u_chip (
      .ui_in  ({1'b1, gpi, mosi, cs_n, sck}),   // _rxpb: ui_in[7] constant 1 (as the pulled-up S0 of the ZCU104 demo); J2-7 goes to P6 above
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (1'b1),
      .clk    (clk),
      .rst_n  (chip_rst_n)
  );

  // ---- ILA, same shape as the ZCU104 ETH-A bit (4 x 8 bits, 16384 samples, 50 MHz)
  ila_demo u_ila (
      .clk   (clk),
      .probe0(pin_in[7:0]),    // PMOD1 pin1..8 read back (pin2/pin3 = TD+/TD-)
      .probe1(pad_oe),
      .probe2(uio_out),
      .probe3({run, route_can, usb_detach, sck, cs_n, mosi, oe_tdp, oe_tdn})
  );

  // ---- clock and pin status on the CFGMCLK VIO
  wire [31:0] cnt_25, cnt_50;
  kr260_gray_count u_cnt_25 (.clk_src(clk25), .clk_dst(clk_cfg), .count_dst(cnt_25));
  kr260_gray_count u_cnt_50 (.clk_src(clk),   .clk_dst(clk_cfg), .count_dst(cnt_50));

  reg [31:0] cnt_cfg = 32'd0;
  always @(posedge clk_cfg) cnt_cfg <= cnt_cfg + 32'd1;

  (* ASYNC_REG = "TRUE" *) reg [1:0] locked_sr = 2'b00, eos_sr = 2'b00;
  (* ASYNC_REG = "TRUE" *) reg [31:0] pin_m = 32'd0, pin_q = 32'd0;
  always @(posedge clk_cfg) begin
    locked_sr <= {locked_sr[0], locked};
    eos_sr    <= {eos_sr[0], eos};
    pin_m     <= pin_in;
    pin_q     <= pin_m;
  end

  vio_chip u_vio (
      .clk      (clk_cfg),
      .probe_in0(locked_sr[1]),   // MMCM locked
      .probe_in1(cnt_25),         // HPA_CLK0P 25 MHz counter
      .probe_in2(cnt_50),         // MMCM 50 MHz counter
      .probe_in3(cnt_cfg),        // CFGMCLK counter
      .probe_in4(pin_q),          // 32 PMOD pins read back
      .probe_in5(eos_sr[1]),      // STARTUPE3 EOS
      .probe_out0(rx_sel)         // RX source select, resets to 0 (J2-7)
  );

endmodule

`default_nettype wire
