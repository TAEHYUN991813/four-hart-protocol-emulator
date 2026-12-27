// inv6g(sub2 12-27): 두 쪽이 한 핀을 몰면 보드 핀 모형처럼 AND 를 내는 판
// ADD14c 보드 재생기 모형 벤치(tb_replay.v 사본): 표 시각은 재생기 클럭(0 행 = 0), 칩 리셋은 0 행 뒤 3 클럭(crst_sr 3 단)에 풀림
`default_nettype none
`timescale 1ns / 1ps
module tb_replay_board;
  reg clk = 1'b0;
  reg rst_n = 1'b0;
  reg [7:0] ui_in = 8'h02, ext_oe_m = 8'h00, ext_out_m = 8'h00;
  wire [7:0] uo_out, uio_out, uio_oe;
  // same bus as test/tb.v: the chip where uio_oe, else the bench where ext_oe_m, else pull-up
  wire [7:0] bus = (uio_out | ~uio_oe) & (ext_out_m | ~ext_oe_m);
  tt_um_taehyun9999_protocol_emulator user_project (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(bus), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(1'b1), .clk(clk), .rst_n(rst_n));
  always #10 clk = ~clk;
  reg [55:0] mem [0:2097151];          // {floor clock 32, ui_in 8, drive 8, enable 8}
  reg [8*512-1:0] tf, of;
  integer nrows, endclk, i, cyc, fo;
  real t0;
  always @(uo_out or uio_out or uio_oe)
    if (rst_n) $fdisplay(fo, "%0.3f %b %b %b", $realtime - t0, uo_out, uio_out, uio_oe);
  initial begin
    if (!$value$plusargs("table=%s", tf) || !$value$plusargs("rows=%d", nrows) ||
        !$value$plusargs("end=%d", endclk) || !$value$plusargs("out=%s", of)) $finish;
    $readmemh(tf, mem, 0, nrows - 1);
    fo = $fopen(of, "w");
    ui_in = mem[0][23:16]; ext_out_m = mem[0][15:8]; ext_oe_m = mem[0][7:0];
    repeat (5) @(posedge clk);
    // player clock 0 = this edge (row 0 takes effect, rst_release_o); chip_rst_n rises 3 edges later (crst_sr)
    cyc = 0; i = 0;
    forever begin
      if (cyc == 3) begin
        rst_n <= 1'b1;                 // chip clock 0
        t0 = $realtime;
        #0.001 $fdisplay(fo, "%0.3f %b %b %b", $realtime - t0, uo_out, uio_out, uio_oe);
      end
      while (i < nrows && mem[i][55:24] == cyc) begin
        ui_in <= mem[i][23:16]; ext_out_m <= mem[i][15:8]; ext_oe_m <= mem[i][7:0];
        i = i + 1;
      end
      @(posedge clk);
      cyc = cyc + 1;
      if (cyc > endclk + 3) begin $fclose(fo); $finish; end
    end
  end
endmodule
