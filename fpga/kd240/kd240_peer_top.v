// KD240에 시험 상대 회로를 올려 Pmod J2로 칩과 연결하고 VIO/ILA로 관측하는 시험 최상위
`timescale 1ns / 1ps
`default_nettype none

// Pmod J2 pin 1 3 5 7 2 4 6 8 carries chip pins P0 to P7. pl_clk0 (100 MHz under Linux) is divided by 4 to 25 MHz.
module kd240_peer_top (
    inout wire [7:0] pe_pin_io
);

  wire pl_clk0, pl_resetn0, clk_div;

  ps_clk_wrapper u_ps (.pl_clk0(pl_clk0), .pl_resetn0(pl_resetn0));

  BUFGCE_DIV #(.BUFGCE_DIVIDE(4)) u_div (.I(pl_clk0), .O(clk_div), .CE(1'b1), .CLR(1'b0));

  wire       vio_run;
  reg  [2:0] rst_sr;
  always @(posedge clk_div or negedge pl_resetn0) begin
    if (!pl_resetn0) rst_sr <= 3'd0;
    else rst_sr <= {rst_sr[1:0], vio_run};
  end
  wire rst_n = rst_sr[2];

  wire [7:0]  pin_in, pin_out, pin_oe;
  wire [15:0] uart_count, spi_count, i2c_count;
  wire [3:0]  i2c_state;

  genvar i;
  generate
    for (i = 0; i < 8; i = i + 1) begin : g_pin
      IOBUF u_iobuf (.I(pin_out[i]), .O(pin_in[i]), .T(!pin_oe[i]), .IO(pe_pin_io[i]));
    end
  endgenerate

  pe_peer #(.UART_DIV(`PEER_UART_DIV)) u_peer (
      .clk       (clk_div),
      .rst_n     (rst_n),
      .pins_i    (pin_in),
      .pins_o    (pin_out),
      .pins_oe   (pin_oe),
      .uart_count(uart_count),
      .spi_count (spi_count),
      .i2c_count (i2c_count),
      .i2c_state (i2c_state)
  );

  vio_kd240 u_vio (
      .clk       (clk_div),
      .probe_in0 (uart_count),
      .probe_in1 (spi_count),
      .probe_in2 (i2c_count),
      .probe_out0(vio_run)
  );

  ila_kd240 u_ila (
      .clk   (clk_div),
      .probe0(pin_in),
      .probe1(pin_out),
      .probe2(pin_oe),
      .probe3(i2c_state)
  );

endmodule

`default_nettype wire
