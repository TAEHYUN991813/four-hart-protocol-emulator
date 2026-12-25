// FPGA 시험 구성(시퀀서, 칩, 상대 회로)을 보드 없이 연결해 합격 횟수를 확인하는 테스트벤치
`timescale 1ns / 1ps
`default_nettype none
module tb_fpga;
  reg clk_chip = 0, clk200 = 0, rst_n = 0;
  always #10 clk_chip = !clk_chip;  // 50 MHz chip clock
  always #2.5 clk200 = !clk200;

  wire sck, cs_n, mosi;
  wire [7:0] uo, chip_o, chip_oe, peer_o, peer_oe;
  wire [31:0] pass, fail;
  wire [7:0] section, last_rx, fs, fg, fw;
  wire [15:0] uc, sc, ic;
  wire [3:0] ist;

  // +MODE=0 self test with the peer, 1 = I2C target, 2 = SPI device (peer disconnected,
  // the testbench acts as the SPI host in mode 2).
  reg [1:0] mode = 0;
  reg [7:0] tb_o = 8'hFF, tb_oe = 8'h00;
  wire peer_on = (mode == 0);

  // Open-drain-safe bus: enabled drivers win, released lines float high.
  wire [7:0] bus = (chip_o | ~chip_oe) & (peer_o | ~(peer_oe & {8{peer_on}})) & (tb_o | ~tb_oe);

  pe_fpga_host u_host (.clk(clk_chip), .rst_n(rst_n), .mode(mode), .sck(sck), .cs_n(cs_n), .mosi(mosi), .miso(uo[0]),
      .pass_count(pass), .fail_count(fail), .section(section), .last_rx(last_rx),
      .fail_section(fs), .fail_got(fg), .fail_want(fw));

  tt_um_taehyun9999_protocol_emulator u_chip (.ui_in({5'd0, mosi, cs_n, sck}), .uo_out(uo),
      .uio_in(bus), .uio_out(chip_o), .uio_oe(chip_oe), .ena(1'b1), .clk(clk_chip), .rst_n(rst_n));

  pe_peer u_peer (.clk(clk200), .rst_n(rst_n), .pins_i(bus), .pins_o(peer_o), .pins_oe(peer_oe),
      .uart_count(uc), .spi_count(sc), .i2c_count(ic), .i2c_state(ist));

  // SPI host on P2=SCK, P3=MOSI, P4=MISO, P5=CS_N, 1 MHz.
  reg [7:0] spi_rx;
  task spi_byte(input [7:0] tx);
    integer k;
    begin
      for (k = 7; k >= 0; k = k - 1) begin
        tb_o[3] = tx[k];
        #500 spi_rx = {spi_rx[6:0], bus[4]};
        tb_o[2] = 1;
        #500 tb_o[2] = 0;
      end
    end
  endtask

  reg [7:0] r0, r1;
  initial begin
    if (!$value$plusargs("MODE=%d", mode)) mode = 0;
    #200 rst_n = 1;
    if (mode != 0) begin
      wait (pass == 1 || fail != 0);
      #200000;
      if (mode == 2) begin
        tb_oe = 8'b0010_1100;
        tb_o = 8'b1111_0011;  // CS high, SCK low
        #2000 tb_o[5] = 0;
        #500 spi_byte(8'h80);
        spi_byte(8'h00); r0 = spi_rx;
        spi_byte(8'h00); r1 = spi_rx;
        #500 tb_o[5] = 1;
        #5000;
      end else begin
        r0 = 8'hA5; r1 = 8'h5A;
      end
      $display("RESULT mode=%0d pass=%0d fail=%0d section=%h run=%b pc0=%0d reg0=%h reg1=%h %s",
               mode, pass, fail, section, u_chip.run, u_chip.pc0, r0, r1,
               (pass == 1 && fail == 0 && u_chip.run == 2'b01 && r0 == 8'hA5 && r1 == 8'h5A)
               ? "DEVICE_OK" : "DEVICE_BAD");
      $finish;
    end
    wait (pass == 2 || fail != 0);
    $display("RESULT pass=%0d fail=%0d section=%0d got=%h want=%h t=%0t uart=%0d spi=%0d i2c=%0d",
             pass, fail, fs, fg, fw, $time, uc, sc, ic);
    $finish;
  end
  initial #400000000 begin
    $display("TIMEOUT pass=%0d fail=%0d section=%0d rx=%h", pass, fail, section, last_rx);
    $finish;
  end
endmodule
