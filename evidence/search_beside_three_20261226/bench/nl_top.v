// 칩 최상위를 감싸 핀 버스(tb.v 와 같은 식)와 하트의 PC 를 C++ 시험대에 내는 껍데기
`default_nettype none
module nl_top (
  input  wire       clk,
  input  wire       rst_n,
  input  wire [7:0] ui_in,
  input  wire [7:0] ext_oe,
  input  wire [7:0] ext_out,
  output wire [7:0] uo_out,
  output wire [7:0] bus,
  output wire [9:0] pc0,
  output wire [9:0] pc1,
  output wire       slot,
  output wire       locked,
  output wire       pel_err,
  output wire       tg_late0
);
  wire [7:0] uio_out, uio_oe;
  // the line of test/tb.v: the chip drives enabled pins, the test drives ext_*, a released line reads 1
  assign bus = (uio_out & uio_oe) | (ext_out & ext_oe & ~uio_oe) | (~uio_oe & ~ext_oe);
  tt_um_taehyun9999_protocol_emulator user_project (
    .ui_in(ui_in), .uo_out(uo_out), .uio_in(bus), .uio_out(uio_out), .uio_oe(uio_oe),
    .ena(1'b1), .clk(clk), .rst_n(rst_n)
  );
  assign pc0      = user_project.u_core.u_hart0.pc;
  assign pc1      = user_project.u_core.u_hart1.pc;
  assign slot     = user_project.u_core.slot;
  assign locked   = user_project.u_pel.locked;
  assign pel_err  = user_project.u_pel.err;
  assign tg_late0 = user_project.u_core.g_tg.u_tg0.late;
endmodule
`default_nettype wire
