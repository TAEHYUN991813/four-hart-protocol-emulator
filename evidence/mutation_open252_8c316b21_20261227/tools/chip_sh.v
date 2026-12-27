// 변이를 모두 넣은 칩 사본 하나를 번호 하나로 고르는 겉 모듈 (그림자 칩의 최상위)
module chip_sh (
    input  wire [8:0] mut_sel,
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  tt_um_taehyun9999_protocol_emulator u (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(ena), .clk(clk), .rst_n(rst_n)
  );
endmodule
