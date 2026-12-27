module top (input wire [0:0] clk, input wire [0:0] rst_n, input wire [0:0] clear, input wire [0:0] x_we, input wire [5:0] x_addr, input wire [7:0] x_wd, input wire [0:0] tx_act, input wire [0:0] tx_end, input wire [0:0] rx_frame, input wire [0:0] idle_ok);
  wire [7:0] a_x_rd;
  wire [0:0] a_p_drv;
  wire [1:0] a_p_val;
  wire [0:0] a_p_hold;
  wire [19:0] a_per;
  wire [7:0] a_wid;
  wire [15:0] a_gap;
  wire [4:0] a_ctl;
  wire [19:0] a_cnt;
  wire [15:0] a_hc;
  wire [0:0] a_pls;
  wire [0:0] a_rx_q;
  pe_pulse_a a (.clk(clk), .rst_n(rst_n), .clear(clear), .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd), .tx_act(tx_act), .tx_end(tx_end), .rx_frame(rx_frame), .idle_ok(idle_ok), .x_rd(a_x_rd), .p_drv(a_p_drv), .p_val(a_p_val), .p_hold(a_p_hold), .per(a_per), .wid(a_wid), .gap(a_gap), .ctl(a_ctl), .cnt(a_cnt), .hc(a_hc), .pls(a_pls), .rx_q(a_rx_q));
  wire [7:0] b_x_rd;
  wire [0:0] b_p_drv;
  wire [1:0] b_p_val;
  wire [0:0] b_p_hold;
  wire [19:0] b_per;
  wire [7:0] b_wid;
  wire [15:0] b_gap;
  wire [4:0] b_ctl;
  wire [19:0] b_cnt;
  wire [15:0] b_hc;
  wire [0:0] b_pls;
  wire [0:0] b_rx_q;
  pe_pulse_b b (.clk(clk), .rst_n(rst_n), .clear(clear), .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd), .tx_act(tx_act), .tx_end(tx_end), .rx_frame(rx_frame), .idle_ok(idle_ok), .x_rd(b_x_rd), .p_drv(b_p_drv), .p_val(b_p_val), .p_hold(b_p_hold), .per(b_per), .wid(b_wid), .gap(b_gap), .ctl(b_ctl), .cnt(b_cnt), .hc(b_hc), .pls(b_pls), .rx_q(b_rx_q));
  reg run = 1'b0;
  always @(posedge clk) run <= 1'b1;
  always @(*) if (!run) assume (!rst_n);
  always @(posedge clk) if (run) begin
    assert (a_x_rd == b_x_rd);
    assert (a_p_drv == b_p_drv);
    assert (a_p_val == b_p_val);
    assert (a_p_hold == b_p_hold);
  end
endmodule
