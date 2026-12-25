// 주기 펄스 하위 모듈(pe_pulse)의 성질(tx_act 동안 p_drv 0, clear 다음 clock 상태, hold 길이 상한과 정확한 길이, 펄스 시작 시각, 레지스터 읽기)을 증명하는 래퍼
`default_nettype none

// Every input is free; the only assumption is that the first clock is in reset. The wrapper
// keeps its own copy of the settings (from the x_ writes) and a timer written from the rule
// in docs/pblock.md, and claims:
//
// 1. A frame being sent wins: tx_act -> p_drv = 0. And p_drv -> p_hold.
// 2. Clear: in the clock after a clear, p_drv = p_hold = 0, the timer is 0 and every
//    register reads 0.
// 3. Registers: x_rd is the copy of register x_addr (unused bits and addresses 0); p_val is
//    VAL.
// 4. Hold length: a run of p_hold that a frame end started lasts exactly N clocks, one that
//    a pulse started exactly W clocks unless a frame cuts it (then it ends in the clock
//    after tx_act); no run is ever longer than the length set when it started.
// 5. Pulse time: the timer equals the rule's count (0 in the clock after reset, clear, a
//    selected restart event or a pulse start; up to P - 1 and stays while due; 20-bit wrap
//    while off), and a pulse starts (p_hold rises without a frame end) exactly in the clock
//    after a clock in which it was due and free.
// 6. A pulse starts only from a clock with idle_ok, without tx_act and tx_end, and without
//    hold.
module pe_pulse_props (
    input wire       clk,
    input wire       rst_n,
    input wire       clear,
    input wire       x_we,
    input wire [5:0] x_addr,
    input wire [7:0] x_wd,
    input wire       tx_act,
    input wire       tx_end,
    input wire       rx_frame,
    input wire       idle_ok
);

  wire [7:0]  x_rd;
  wire        p_drv, p_hold;
  wire [1:0]  p_val;
  wire [19:0] cnt;
  wire [15:0] hc;
  wire        pls, rx_q;
  wire [48:0] cfg;

  pe_pulse dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd),
      .x_rd(x_rd), .tx_act(tx_act), .tx_end(tx_end), .rx_frame(rx_frame), .idle_ok(idle_ok),
      .p_drv(p_drv), .p_val(p_val), .p_hold(p_hold),
      .dbg_cnt(cnt), .dbg_hc(hc), .dbg_pls(pls),
      .dbg_cfg(cfg), .dbg_rxq(rx_q));

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // Copy of the settings.
  reg [19:0] m_per;
  reg [7:0]  m_wid;
  reg [15:0] m_gap;
  reg [4:0]  m_ctl;
  // Rule timer, hold run (length lim, clocks spent since), pulse run flag, receive edge.
  reg [19:0] sc;
  reg [15:0] lim, since;
  reg        isp, rxq;
  // One clock of history.
  reg        past, clear_q, hold_q, tx_end_q, free_q;

  wire       on      = (m_per != 20'd0) && (m_wid != 8'd0);
  wire       due     = on && (sc == m_per - 20'd1);
  wire       restart = (m_ctl[2] && tx_end) || (m_ctl[3] && rx_frame && !rxq) || (m_ctl[4] && x_we);
  wire       free    = (lim == 16'd0) && !tx_act && idle_ok && !tx_end;
  wire       start   = due && free;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      m_per <= 20'd0; m_wid <= 8'd0; m_gap <= 16'd0; m_ctl <= 5'd0;
      sc <= 20'd0; lim <= 16'd0; since <= 16'd0; isp <= 1'b0; rxq <= 1'b0;
      past <= 1'b0; clear_q <= 1'b0; hold_q <= 1'b0; tx_end_q <= 1'b0; free_q <= 1'b0;
    end else begin
      past <= 1'b1; clear_q <= clear; hold_q <= p_hold; tx_end_q <= tx_end;
      free_q <= due && free && !clear;
      rxq <= rx_frame;
      if (clear) begin
        m_per <= 20'd0; m_wid <= 8'd0; m_gap <= 16'd0; m_ctl <= 5'd0;
        sc <= 20'd0; lim <= 16'd0; since <= 16'd0; isp <= 1'b0;
      end else begin
        if (x_we) begin
          if (x_addr == 6'd0) m_per[7:0]   <= x_wd;
          if (x_addr == 6'd1) m_per[15:8]  <= x_wd;
          if (x_addr == 6'd2) m_per[19:16] <= x_wd[3:0];
          if (x_addr == 6'd3) m_wid        <= x_wd;
          if (x_addr == 6'd4) m_gap[7:0]   <= x_wd;
          if (x_addr == 6'd5) m_gap[15:8]  <= x_wd;
          if (x_addr == 6'd6) m_ctl        <= x_wd[4:0];
        end
        sc <= (restart || start) ? 20'd0 : due ? sc : sc + 20'd1;
        if (tx_end) begin
          lim <= m_gap; since <= 16'd0; isp <= 1'b0;
        end else if (start) begin
          lim <= {8'd0, m_wid}; since <= 16'd0; isp <= 1'b1;
        end else if (tx_act && isp && lim != 16'd0) begin
          lim <= 16'd0; since <= 16'd0; isp <= 1'b0;
        end else if (lim != 16'd0) begin
          if (since + 16'd1 == lim) begin lim <= 16'd0; since <= 16'd0; isp <= 1'b0; end
          else since <= since + 16'd1;
        end
      end
    end
  end

  reg [7:0] m_rd;
  always @(*) begin
    case (x_addr)
      6'd0: m_rd = m_per[7:0];
      6'd1: m_rd = m_per[15:8];
      6'd2: m_rd = {4'd0, m_per[19:16]};
      6'd3: m_rd = m_wid;
      6'd4: m_rd = m_gap[7:0];
      6'd5: m_rd = m_gap[15:8];
      6'd6: m_rd = {3'd0, m_ctl};
      default: m_rd = 8'd0;
    endcase
  end

  always @(*) begin
    if (rst_n && !init) begin
      // 1.
      if (tx_act) assert (!p_drv);
      if (p_drv) assert (p_hold);
      // 3. (and the settings inside are the copy: needed by the induction)
      assert (x_rd == m_rd);
      assert (cfg == {m_ctl, m_gap, m_wid, m_per});
      assert (rx_q == rxq);
      assert (p_val == m_ctl[1:0]);
      // 4. (the hold counter is the rest of the run; the run never passes its length)
      assert (p_hold == (lim != 16'd0));
      if (p_hold) assert (since < lim);
      assert (hc == lim - since);
      assert (pls == (isp && p_hold));
      assert (p_drv == (isp && p_hold && !tx_act));
      // 5.
      assert (cnt == sc);
      if (past && !clear_q && p_hold && !hold_q && !tx_end_q) assert (free_q);
      if (past && free_q) assert (p_hold && !hold_q && pls);
      // 6. (with 5: free_q is due && no hold && !tx_act && idle_ok && !tx_end)
      // 2.
      if (past && clear_q) begin
        assert (!p_drv && !p_hold && cnt == 20'd0 && x_rd == 8'd0);
        assert (m_per == 20'd0 && m_wid == 8'd0 && m_gap == 16'd0 && m_ctl == 5'd0);
      end
    end
  end

endmodule
