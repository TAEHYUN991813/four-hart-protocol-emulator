// tfn 때 분수가 꺼져 있으면 누산기가 k 가 아니라 0 에서 시작함을 보이는 시뮬레이션(회로는 그대로)
`timescale 1ns / 1ns
module tb_tfn_start;
  reg clk = 1'b0, rst_n = 1'b0;
  always #10 clk = ~clk;                       // 50 MHz
  reg  [15:0] rom [0:1023];
  reg  [15:0] fetch_ins;
  wire [9:0]  fetch_addr;
  always @(posedge clk) fetch_ins <= rom[fetch_addr];
  pe_core u_core (
      .clk(clk),
      .rst_n(rst_n),
      .soft_rst('0),
      .soft_rst_next('0),
      .run(2'b01),
      .start1('0),
      .fetch_ins(fetch_ins),
      .pins_in('0),
      .gpi('0),
      .in_empty(1'b1),
      .in_data('0),
      .out_full('0),
      .pin_empty(1'b1),
      .pin_data('0),
      .pout_full('0),
      .peer_low('0),
      .peer_high('0),
      .peer_oe('0),
      .pb_oe('0),
      .pb_flip('0),
      .other_low('0),
      .peer_gpo_we('0),
      .peer_gpo('0),
      .peer_sel_we('0),
      .peer_sel_pin('0),
      .peer_sel_pol('0),
      .peer_sel_oe('0),
      .dm_skip('0),
      .dm_io('0),
      .dm_io_rdata('0),
      .dm_gnt(1'b1),
      .dm_rdata('0),
      .tx_busy('0),
      .rx_own('0),
      .rx_done('0),
      .rx_crc_ok('0),
      .rx_len('0),
      .pel_fire('0),
      .pel_fire_hart('0),
      .pel_fire_pin('0),
      .pel_fire_val('0),
      .pel_fire_oe('0),
      .pel_busy('0),
      .dly_rdata('0),
      .su_own('0),
      .su_rdata('0),
      .su_stall('0),
      .inj_req('0),
      .inj_hart('0),
      .inj_word('0),
      .fetch_addr(fetch_addr)
  );
  reg [1023:0] hexfile;
  integer      i, t, t0, n, k, m, if_at_k, wrong, clocks;
  initial begin
    for (i = 0; i < 1024; i = i + 1) rom[i] = 16'h0000;
    if (!$value$plusargs("hex=%s", hexfile)) $finish;
    $readmemh(hexfile, rom);
    repeat (3) @(negedge clk);
    rst_n = 1'b1;
  end
  // clocks after the edge at which tfn wrote N; tick i ends at i N + floor(i k / M) if the accumulator started at k
  initial begin
    t = 0;  t0 = -1;  i = 0;  wrong = 0;
    n = 20;  k = 5;  m = 8;
  end
  always @(posedge clk) begin
    t = t + 1;
    if (u_core.g_tg.u_tg0.start && t0 < 0) t0 = t;
    if (u_core.g_tg.u_tg0.tick) begin
      i = i + 1;
      if_at_k = i * n + (i * k) / m;
      if (t - t0 != if_at_k) wrong = wrong + 1;
      $display("tick %0d ends %0d clocks after the start, %0d if the accumulator had started at k%s", i, t - t0, if_at_k,
               (t - t0 != if_at_k) ? "   <-- one clock early" : "");
      if (i == 10) begin
        $display("DONE: %0d of 10 ticks come earlier than with a start at k", wrong);
        $finish;
      end
    end
  end
  initial #20000 begin $display("TIMEOUT"); $finish; end
endmodule
