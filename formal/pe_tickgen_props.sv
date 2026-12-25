// 분수 tick 생성기(pe_tickgen)의 성질(주기 N 또는 N+1, 멈춤과 정지 동안 tick 없음, 시작 전 tick 없음, pend/late 규칙, 누산기 < M, 작은 값의 M 주기 = M N + k)을 증명하는 래퍼
`default_nettype none

// Every input is free, with two assumptions: the first clock is in reset, and take comes only
// when ready (the core ends twait.f only then).
//
// 1. Period: a tick ends a period of N or N + 1 counted clocks (clocks with run set), and of
//    exactly N when the fraction was off at the period's start.
// 2. No tick while stopped (N = 0) or frozen (run = 0); none after reset or clear until a
//    start (a write of N).
// 3. pend and late: ready = pend or stopped; a start clears pend; otherwise pend is the
//    tick of the clock before or the pend of the clock before not taken (a take in the clock
//    of a tick uses the older one, the new one stays); a tick while pend is set and no take
//    sets late; late stays until clear; pend never rises without a tick.
// 4. Accumulator: after a start with the fraction on, while k and M are not written, acc < M
//    (so every carry decision is that of the exact Bresenham sequence).
// 5. (BRES_PROPS, BMC only, N <= 3, M <= 5, alone, with the assumptions below) after a start
//    with k and M unchanged, the M-th tick ends exactly M N + k counted clocks after the start.
module pe_tickgen_props (
    input wire        clk,
    input wire        rst_n,
    input wire        clear,
    input wire        run,
    input wire        wr,
    input wire [1:0]  wsel,
    input wire [15:0] wdata,
    input wire        take
);

  wire        tick, ready, late;
  wire [15:0] n, cnt;
  wire [11:0] k, m, acc;
  wire        fon, last, xc, pend;

  pe_tickgen dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .run(run), .wr(wr), .wsel(wsel), .wdata(wdata),
      .take(take), .tick(tick), .ready(ready), .late(late),
      .dbg_n(n), .dbg_cnt(cnt), .dbg_k(k), .dbg_m(m), .dbg_acc(acc), .dbg_fon(fon),
      .dbg_last(last), .dbg_xc(xc), .dbg_pend(pend));

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  wire start = wr && (wsel == 2'd0);
  wire on    = (n != 16'd0);
  always @(*) assume (!take || ready);
`ifdef BRES_PROPS
  // Property 5 alone, on small values, the hart running, no write after the start (the
  // property is about a start with k and M unchanged): this keeps the BMC fast.
  always @(*) if (start) assume (wdata != 16'd0 && wdata <= 16'd3);
  always @(*) if (wr && wsel != 2'd0) assume (wdata <= 16'd5);
  always @(*) assume (run && !clear && !take && !(wr && started));
`endif

  // Shadow state: counted clocks of the current period, whether its carry clock has passed,
  // whether the fraction was on at its start, starts seen, k/M writes since the start.
  reg  [16:0] since;
  reg         used, cfon, started, kmw, fon_s, tick_q, pend_q, take_q, late_q, start_q, clear_q;
  reg  [15:0] ncnt;     // ticks since the start
  reg  [19:0] clks;     // counted clocks since the start
  reg  [19:0] sumn;     // N times the ticks since the start (no multiplier for the solver)
  reg  [11:0] k_s, m_s;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      since <= 17'd0; used <= 1'b0; cfon <= 1'b0; started <= 1'b0; kmw <= 1'b0;
      fon_s <= 1'b0; tick_q <= 1'b0; pend_q <= 1'b0; take_q <= 1'b0; late_q <= 1'b0;
      start_q <= 1'b0; clear_q <= 1'b0; ncnt <= 16'd0; clks <= 20'd0; sumn <= 20'd0; k_s <= 12'd0;
      m_s <= 12'd0;
    end else begin
      tick_q <= tick; pend_q <= pend; take_q <= take; late_q <= late;
      start_q <= start && !clear; clear_q <= clear;
      if (clear) begin
        since <= 17'd0; used <= 1'b0; cfon <= 1'b0; started <= 1'b0; kmw <= 1'b0; fon_s <= 1'b0;
        ncnt <= 16'd0; clks <= 20'd0; sumn <= 20'd0;
      end else if (start) begin
        since <= 17'd0; used <= 1'b0; cfon <= 1'b0; started <= 1'b1; kmw <= 1'b0; fon_s <= fon;
        ncnt <= 16'd0; clks <= 20'd0; sumn <= 20'd0; k_s <= k; m_s <= m;
      end else begin
        if (wr) kmw <= 1'b1;
        if (run && on) begin
          clks <= clks + 20'd1;
          if (tick) begin
            since <= 17'd0; used <= 1'b0; cfon <= fon; ncnt <= ncnt + 16'd1;
            sumn <= sumn + {4'd0, n};
          end else begin
            since <= since + 17'd1;
            if (last && xc) used <= 1'b1;
          end
        end
      end
    end
  end

  always @(*) begin
`ifndef BRES_PROPS
    if (rst_n && !init) begin
      // 1. period
      if (tick) assert (since + 17'd1 == {1'b0, n} || since + 17'd1 == {1'b0, n} + 17'd1);
      if (tick && !cfon) assert (since + 17'd1 == {1'b0, n});
      // 2. no tick while stopped, frozen, or before a start
      if (tick) assert (on && run && started);
      if (!started) assert (!on && !pend);
      // 3. pend and late
      assert (ready == (pend || !on));
      if (start_q) assert (!pend);
      if (!start_q && !clear_q) assert (pend == (tick_q || (pend_q && !take_q)));
      if (!start_q && !clear_q && tick_q && pend_q && !take_q) assert (late);
      if (!clear_q && late_q) assert (late);
      if (!clear_q && !start_q && pend && !pend_q) assert (tick_q);
      // 4. accumulator
      if (started && fon_s && !kmw) assert (acc < m && fon);
      // invariants of the counter
      if (on) assert (cnt != 16'd0 && cnt <= n && last == (cnt == 16'd1));
      if (on) assert ({1'b0, since} == {2'b0, n} - {2'b0, cnt} + {17'd0, used});
      if (used) assert (last && !xc && cfon);
      if (!on) assert (!xc && !used);
      if (xc) assert (cfon && !used);
      if (started && !kmw) assert (k == k_s && m == m_s);
    end
`else
    // 5. M periods after the start take M N + k counted clocks
    if (rst_n && !init && started && tick && fon_s && ncnt + 16'd1 == {4'd0, m_s})
      assert (clks + 20'd1 == sumn + {4'd0, n} + {8'd0, k_s});
`endif
  end

endmodule
