// ZCU104에 대회 칩과 호스트 시퀀서를 올려 J87 핀으로 내보내고 VIO/ILA로 관측하는 시험 최상위
`timescale 1ns / 1ps
`default_nettype none

// J87 pin 1 3 5 7 2 4 6 8 carries chip pins P0 to P7. The 300 MHz board clock becomes
// the 50 MHz chip clock. VIO output 0 releases the chip and the sequencer from reset.
// VIO output 1 drives the chip GPI ui_in[7:3] (firmware sweep value N). VIO output 2
// picks the sequencer script: 0 self test, 1 I2C target, 2 SPI device (sampled at reset).
module zcu104_pe_top (
    input  wire       clk_300_p_i,
    input  wire       clk_300_n_i,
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

  wire       vio_run;
  wire [4:0] vio_gpi;
  wire [1:0] vio_mode;
  reg  [2:0] rst_sr;
  always @(posedge clk_chip or negedge locked) begin
    if (!locked) rst_sr <= 3'd0;
    else rst_sr <= {rst_sr[1:0], vio_run};
  end
  wire rst_n = rst_sr[2];

  wire        sck, cs_n, mosi;
  wire [7:0]  uo_out, pin_in, pin_out, pin_oe;
  wire [31:0] pass_count, fail_count;
  wire [7:0]  section, last_rx, fail_section, fail_got, fail_want;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pin
      IOBUF u_iobuf (.I(pin_out[i]), .O(pin_in[i]), .T(!pin_oe[i]), .IO(pe_pin_io[i]));
    end
  endgenerate

  pe_fpga_host u_host (
      .clk         (clk_chip),
      .rst_n       (rst_n),
      .mode        (vio_mode),
      .sck         (sck),
      .cs_n        (cs_n),
      .mosi        (mosi),
      .miso        (uo_out[0]),
      .pass_count  (pass_count),
      .fail_count  (fail_count),
      .section     (section),
      .last_rx     (last_rx),
      .fail_section(fail_section),
      .fail_got    (fail_got),
      .fail_want   (fail_want)
  );

  tt_um_taehyun9999_protocol_emulator u_chip (
      .ui_in  ({vio_gpi, mosi, cs_n, sck}),
      .uo_out (uo_out),
      .uio_in (pin_in),
      .uio_out(pin_out),
      .uio_oe (pin_oe),
      .ena    (1'b1),
      .clk    (clk_chip),
      .rst_n  (rst_n)
  );

  vio_zcu104 u_vio (
      .clk       (clk_chip),
      .probe_in0 (pass_count),
      .probe_in1 (fail_count),
      .probe_in2 (section),
      .probe_in3 (last_rx),
      .probe_in4 ({fail_section, fail_got, fail_want}),
      .probe_out0(vio_run),
      .probe_out1(vio_gpi),
      .probe_out2(vio_mode)
  );

  ila_zcu104 u_ila (
      .clk   (clk_chip),
      .probe0(pin_in),
      .probe1(pin_out),
      .probe2(pin_oe),
      .probe3({sck, cs_n, mosi, uo_out[0]}),
      .probe4(section),
      .probe5(last_rx),
      .probe6(pass_count[15:0]),
      .probe7(fail_count[15:0]),
      .probe8(uo_out[7:1])
  );

endmodule
