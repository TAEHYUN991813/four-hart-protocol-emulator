// 재생표(반 clock 단위로 고른 것)를 칩 RTL 에 넣고 출력 24 비트의 변화를 반 clock 마다 적는 벤치
`default_nettype none
`timescale 1ns / 1ps
module tb_half;
  reg clk = 1'b0, rst_n = 1'b0;
  reg [7:0] ui_in = 8'h02, ext_out = 8'h00, ext_oe = 8'h00;
  wire [7:0] uo_out, uio_out, uio_oe;
  wire [7:0] bus = (uio_out & uio_oe) | (ext_out & ext_oe & ~uio_oe) | (~uio_oe & ~ext_oe);
  tt_um_taehyun9999_protocol_emulator dut (.ui_in(ui_in), .uo_out(uo_out), .uio_in(bus), .uio_out(uio_out),
      .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  reg [8*400-1:0] tf, of;
  integer fi, fo, n, h, k, r, changes;
  reg [31:0] t; reg [7:0] a, b, c; reg more;
  reg [23:0] last;
  initial begin
    if (!$value$plusargs("table=%s", tf) || !$value$plusargs("end=%d", n) || !$value$plusargs("out=%s", of)) $finish;
    fi = $fopen(tf, "r"); fo = $fopen(of, "w");
    r = $fscanf(fi, "%h %h %h %h", t, a, b, c); more = (r == 4);
    ui_in = a; ext_out = b; ext_oe = c;
    for (k = 0; k < 10; k = k + 1) begin clk = ~k[0]; #10; end
    changes = 0;
    for (h = 0; h <= n; h = h + 1) begin
      clk = ~h[0];
      if (h == 6) rst_n <= 1'b1;
      while (more && t == h) begin
        ui_in <= a; ext_out <= b; ext_oe <= c;
        r = $fscanf(fi, "%h %h %h %h", t, a, b, c); more = (r == 4);
      end
      #5;
      if (h == 0 || {uo_out, uio_out, uio_oe} !== last) begin
        last = {uo_out, uio_out, uio_oe}; changes = changes + 1;
        $fwrite(fo, "%0d %b\n", h, last);
      end
      #5;
    end
    $fclose(fo); $finish;
  end
endmodule
