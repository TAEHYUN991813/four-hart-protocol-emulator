// 주기 펄스 하위 모듈(pe_pulse) 하나를 x_ 버스와 프레임 신호로 몰고 펄스와 hold 의 시작, 끝 clock 을 기록하는 단독 시험 wrapper
`default_nettype none
`timescale 1ns/10ps

// cyc counts rising edges; "clock c" is the clock that ends at the edge where cyc becomes
// c + 1, so the outputs seen at that edge belong to clock c. The test drives the inputs
// after a falling edge. dlog_s/dlog_e hold the first clock of each p_drv run and the first
// clock after it; hlog_s/hlog_e the same for p_hold. bad counts clocks with tx_act and
// p_drv together, and p_drv without p_hold. All logs restart with rst_log, bad with rst_log during reset.
module tb_pe_pulse;
  reg        clk = 1'b0;
  reg        rst_n = 1'b0;
  reg        clear = 1'b0;
  reg        x_we = 1'b0;
  reg  [5:0] x_addr = 6'd0;
  reg  [7:0] x_wd = 8'd0;
  reg        tx_act = 1'b0;
  reg        tx_end = 1'b0;
  reg        rx_frame = 1'b0;
  reg        idle_ok = 1'b1;
  reg        rst_log = 1'b0;

  wire [7:0] x_rd;
  wire       p_drv, p_hold;
  wire [1:0] p_val;

  pe_pulse dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd),
      .x_rd(x_rd), .tx_act(tx_act), .tx_end(tx_end), .rx_frame(rx_frame), .idle_ok(idle_ok),
      .p_drv(p_drv), .p_val(p_val), .p_hold(p_hold));

  reg  [31:0] cyc = 32'd0;
  reg  [31:0] dlog_s [0:255];
  reg  [31:0] dlog_e [0:255];
  reg  [31:0] hlog_s [0:255];
  reg  [31:0] hlog_e [0:255];
  reg  [1:0]  vlog   [0:255];
  reg  [8:0]  dn_s = 9'd0, dn_e = 9'd0, hn_s = 9'd0, hn_e = 9'd0;
  reg         d_q = 1'b0, h_q = 1'b0;
  reg  [31:0] bad = 32'd0;
  always @(posedge clk) begin
    cyc <= cyc + 32'd1;
    d_q <= p_drv;
    h_q <= p_hold;
    if (rst_log && !rst_n) bad <= 32'd0;
    else if ((tx_act && p_drv) || (p_drv && !p_hold)) bad <= bad + 32'd1;
    if (rst_log) begin
      dn_s <= 9'd0; dn_e <= 9'd0; hn_s <= 9'd0; hn_e <= 9'd0;
    end else begin
      if (p_drv && !d_q && dn_s != 9'd256) begin
        dlog_s[dn_s] <= cyc; vlog[dn_s] <= p_val; dn_s <= dn_s + 9'd1;
      end
      if (!p_drv && d_q && dn_e != 9'd256) begin dlog_e[dn_e] <= cyc; dn_e <= dn_e + 9'd1; end
      if (p_hold && !h_q && hn_s != 9'd256) begin hlog_s[hn_s] <= cyc; hn_s <= hn_s + 9'd1; end
      if (!p_hold && h_q && hn_e != 9'd256) begin hlog_e[hn_e] <= cyc; hn_e <= hn_e + 9'd1; end
    end
  end

`ifndef NODUMP
  initial begin
    if ($test$plusargs("dump")) begin
      $dumpfile("tb_pe_pulse.fst");
      $dumpvars(0, tb_pe_pulse);
    end
  end
`endif
endmodule
