// 칩 두 개(A, B)를 한 CAN 버스(TXD 120 ns 트랜시버 지연, wired-AND, cocotb 모델 TXD 포함)에 물린 시험대
`default_nettype none
`timescale 1ns / 1ps

/* Two instances of the chip on one CAN bus, for test_can_j7.py (run with TB_TOP=tb2).
   Each chip has its own reset, enable and host SPI pins (ui_in_a, ui_in_b), so cocotb
   loads and controls each one alone; both run from one clock. Per chip the transceiver
   is the one of the one-chip CAN tests (test_can_gen.py CanBench): P0 = TXD reaches the
   bus 120 ns later (transport delay), the bus reaches P1 = RXD at once, dominant = 0.
   The bus is the wired AND of the two delayed TXDs and txd_m, the TXD of a cocotb model
   node (1 = recessive). A pin a chip does not drive floats high (pull-up), as in tb.v.
*/
module tb2 ();

  // -DNODUMP leaves out the tb2.fst dump of every net.
`ifndef NODUMP
  initial begin
    $dumpfile("tb2.fst");
    $dumpvars(0, tb2);
    #1;
  end
`endif

  reg clk;                      // one clock for both chips

  reg        rst_n_a, ena_a;
  reg  [7:0] ui_in_a;
  wire [7:0] uo_out_a, uio_out_a, uio_oe_a;

  reg        rst_n_b, ena_b;
  reg  [7:0] ui_in_b;
  wire [7:0] uo_out_b, uio_out_b, uio_oe_b;

  reg txd_m = 1'b1;             // model node TXD, driven by cocotb

  // Transceivers: TXD to the bus after 120 ns, every edge kept (transport delay).
  wire txd_a, txd_b;
  reg  txd_a_d = 1'b1, txd_b_d = 1'b1;
  always @(txd_a) txd_a_d <= #120 txd_a;
  always @(txd_b) txd_b_d <= #120 txd_b;
  wire can_bus = txd_a_d & txd_b_d & txd_m;

  // Pads: P1 = RXD from the bus, every other pin pulled up when the chip releases it.
  wire [7:0] ext   = {6'b111111, can_bus, 1'b1};
  wire [7:0] pad_a = (uio_out_a & uio_oe_a) | (ext & ~uio_oe_a);
  wire [7:0] pad_b = (uio_out_b & uio_oe_b) | (ext & ~uio_oe_b);
  assign txd_a = pad_a[0];
  assign txd_b = pad_b[0];

  tt_um_taehyun9999_protocol_emulator chip_a (
      .ui_in  (ui_in_a),
      .uo_out (uo_out_a),
      .uio_in (pad_a),
      .uio_out(uio_out_a),
      .uio_oe (uio_oe_a),
      .ena    (ena_a),
      .clk    (clk),
      .rst_n  (rst_n_a)
  );

  tt_um_taehyun9999_protocol_emulator chip_b (
      .ui_in  (ui_in_b),
      .uo_out (uo_out_b),
      .uio_in (pad_b),
      .uio_out(uio_out_b),
      .uio_oe (uio_oe_b),
      .ena    (ena_b),
      .clk    (clk),
      .rst_n  (rst_n_b)
  );

endmodule
