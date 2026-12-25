// 외부 host 최상위(zcu104_pe_ext_top)의 J55, J87 포트를 cocotb 핀 계층(test/host_cocotb.py)이 쓰는 이름으로 내어 주는 테스트벤치
`timescale 1ns / 1ps
`default_nettype none

// The signal names are those of test/tb.v, so host_cocotb.CocotbPins drives this bench as
// it drives the chip alone; only the wires that exist on the connectors are connected.
//   ui_in[0] SCK J55-1, ui_in[1] CS_N J55-3, ui_in[2] MOSI J55-5, ui_in[3] gpi0 J55-6;
//   ui_in[7:4] go nowhere; rst_n J55-2;
//   uo_out[0] MISO J55-7, uo_out[1] data ready J55-4, uo_out[2] gpo0 J55-8; uo_out[7:3] read 0;
//   uio_in = the J87 lines with the pull-ups the xdc sets; ext_oe/ext_out = the host's drive.
// clk is the chip clock inside the top (for the test to count clocks), clk_300 the board
// clock the test drives. -DCTRL_GPO0_OPEN leaves the gpo0 wire out (control).
module tb_ext ();
  reg        clk_300;
  reg        rst_n;
  reg  [7:0] ui_in;
  reg  [7:0] ext_oe;
  reg  [7:0] ext_out;
  wire [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] j87;
  wire       miso, ready, gpo0;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_j87
      pullup (j87[i]);
      assign j87[i] = ext_oe[i] ? ext_out[i] : 1'bz;
    end
  endgenerate
  assign uio_in = j87;

`ifdef CTRL_GPO0_OPEN
  assign uo_out = {6'd0, ready, miso};
`else
  assign uo_out = {5'd0, gpo0, ready, miso};
`endif

  zcu104_pe_ext_top u_top (
      .clk_300_p_i (clk_300),
      .clk_300_n_i (!clk_300),
      .host_sck_i  (ui_in[0]),
      .host_cs_n_i (ui_in[1]),
      .host_mosi_i (ui_in[2]),
      .host_miso_o (miso),
      .host_rst_n_i(rst_n),
      .host_ready_o(ready),
      .host_gpi0_i (ui_in[3]),
      .host_gpo0_o (gpo0),
      .pe_pin_io   (j87)
  );

  wire clk = u_top.clk_chip;

endmodule
