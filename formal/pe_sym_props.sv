// 기호층(pe_sym)의 성질(꺼지면 출력 0, 큐가 넘치지 않음, 채움은 빈 큐에서만 시작, 재동기화가 parity 이력을 지움, 오류 뒤 멈춤)을 증명하는 래퍼
`default_nettype none

// Every input is free; the only assumption is that the first clock is in reset.
//
// 1. Off: a transmitter that was off in the clock before shows no bit (st_bit_v, st_bit,
//    st_fill 0); a receiver that was off in the clock before gives nothing (sy_v, sy_d, sy_err,
//    sy_drop 0). With every function off all outputs but x_rd are 0.
// 2. Queue: never more than two entries; a bit is shown only while a frame is on the line, and
//    a frame never has more than 11 bits (parity + 10); no bit is left in the shift register
//    after the frame.
// 3. Fill: a fill unit starts (FA loaded) only with the queue empty, and a queued symbol is
//    never passed over: when the queue is not empty and no FB is due, a load takes the queue.
//    (A queue write while a fill symbol is on the line is allowed, so "st_fill implies an empty
//    queue" is not a property of the design: the entry waits for the end of the fill unit.)
// 4. Resynchronization: in the clock after s_sync (or rx_on low, or clear) the receiver has no
//    partial symbol, no held symbol, no parity history (the previous symbol counts as zeros)
//    and is not stopped; so a drop, fill or error before s_sync cannot reach the parity check
//    after it.
// 5. Error: sy_err stops the receiver in the same clock; while it is stopped no sy_v, sy_err or
//    sy_drop; sy_v and sy_err never in one clock; sy_d is 0 without sy_v.
// 6. Class units (TXPRI v2), against shadow classes kept here from the write strobes:
//    U1 atomic: while the second symbol of a unit is due no other load happens, and when the
//       line is free it is loaded; after the first symbol of a two-symbol H unit the second
//       is the one due;
//    U2 complete: an H unit is loaded only when ready (an assembling first symbol never is);
//    U3 rank: at a unit boundary with a ready unit something is loaded, and it is the class of
//       the best rank (as computed here from CLS); fill only with all three empty;
//    U4 kept: H, M and the queue hold exactly what the shadows took, in order;
//    U5 taken: a TUH write is taken exactly when the shadow class has room (and tx_on, a valid
//       class, M one symbol, no first symbol while H assembles);
//    U6 off: in the clock after tx_on low or clear every class, the queue and a due second
//       symbol are empty and no bit is shown;
//    U7 progress: with H and M empty a boundary with a queued symbol loads the queue. The queue
//       starves only while H or M always has a ready unit at a boundary: a load assumption on
//       the writer (SpaceWire: one FCT per eight N-Chars, rare time-codes), not a HW limit.
//    Covers: H loaded with an M unit waiting; the second symbol of an H pair due with the next
//    H pair ready; H loaded with the queue full.
module pe_sym_props (
    input wire       clk,
    input wire       rst_n,
    input wire       clear,
    input wire       x_we,
    input wire [5:0] x_addr,
    input wire [7:0] x_wd,
    input wire       sb_v,
    input wire       sb,
    input wire       s_sync,
    input wire       st_req
);

  wire [7:0]  x_rd;
  wire        sy_v, sy_err, sy_drop, st_bit_v, st_bit, st_fill;
  wire [9:0]  sy_d;
  wire [1:0]  tqn;
  wire [3:0]  tcnt, ri;
  wire [10:0] tsr;
  wire        fph, ld_fa, ld_q, rtail, rhv, rph, rstop;
  wire [7:0]  ctrl;
  wire [9:0]  hu0, hu1, mu, nx, tq0, tq1;
  wire        h_v, h_two, h_asm, m_v, nx_v, nx_fill, ld_h, ld_m, ld_nx, ld_any, push_ok, h_wok, m_wok;
  wire [7:0]  tul, tql;
  wire [5:0]  cls;

  pe_sym dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd),
      .x_rd(x_rd), .sb_v(sb_v), .sb(sb), .s_sync(s_sync), .sy_v(sy_v), .sy_d(sy_d),
      .sy_err(sy_err), .sy_drop(sy_drop), .st_req(st_req), .st_bit_v(st_bit_v), .st_bit(st_bit),
      .st_fill(st_fill),
      .dbg_tqn(tqn), .dbg_tcnt(tcnt), .dbg_tsr(tsr), .dbg_fph(fph), .dbg_ld_fa(ld_fa),
      .dbg_ld_q(ld_q), .dbg_rtail(rtail), .dbg_rhv(rhv), .dbg_ri(ri), .dbg_rph(rph),
      .dbg_rstop(rstop), .dbg_ctrl(ctrl),
      .dbg_hu0(hu0), .dbg_hu1(hu1), .dbg_h_v(h_v), .dbg_h_two(h_two), .dbg_h_asm(h_asm), .dbg_mu(mu),
      .dbg_m_v(m_v), .dbg_nx(nx), .dbg_nx_v(nx_v), .dbg_nx_fill(nx_fill), .dbg_tq0(tq0), .dbg_tq1(tq1),
      .dbg_tul(tul), .dbg_tql(tql), .dbg_cls(cls), .dbg_ld_h(ld_h), .dbg_ld_m(ld_m), .dbg_ld_nx(ld_nx),
      .dbg_ld_any(ld_any), .dbg_push_ok(push_ok), .dbg_h_wok(h_wok), .dbg_m_wok(m_wok));

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // the values the design used at the last edge
  reg f_v = 1'b0, f_tx_on = 1'b0, f_rx_on = 1'b0, f_sync = 1'b0, f_clear = 1'b0, f_stop = 1'b0;
  always @(posedge clk) begin
    f_v     <= rst_n;
    f_tx_on <= ctrl[0];
    f_rx_on <= ctrl[1];
    f_sync  <= s_sync;
    f_clear <= clear;
    f_stop  <= rstop;
  end

  // shadow classes (U4, U5)
  wire       upush = x_we && x_addr == 6'h13;
  wire       u_h = x_wd[7:6] == 2'd1, u_m = x_wd[7:6] == 2'd2, u_more = x_wd[5];
  wire [9:0] u_val = {x_wd[1:0], tul};
  reg  [9:0] sh0 = 10'd0, sh1 = 10'd0, sm = 10'd0, sq0 = 10'd0, sq1 = 10'd0, f_hu1 = 10'd0;
  reg        sh_v = 1'b0, sh_two = 1'b0, sh_asm = 1'b0, sm_v = 1'b0, f_ldh2 = 1'b0, f_off = 1'b0;
  reg  [1:0] sqn = 2'd0;
  wire       e_h = upush && ctrl[0] && u_h && (!sh_v || ld_h) && !(u_more && sh_asm);
  wire       e_m = upush && ctrl[0] && u_m && !u_more && (!sm_v || ld_m);
  always @(posedge clk) begin
    f_ldh2 <= ld_h && h_two; f_hu1 <= hu1; f_off <= !rst_n || clear || !ctrl[0];
    if (!rst_n || clear || !ctrl[0]) begin
      sh_v <= 1'b0; sh_two <= 1'b0; sh_asm <= 1'b0; sm_v <= 1'b0; sqn <= 2'd0;
      sh0 <= 10'd0; sh1 <= 10'd0; sm <= 10'd0; sq0 <= 10'd0; sq1 <= 10'd0;
    end else begin
      if (ld_h && !e_h) sh_v <= 1'b0;
      if (e_h) begin
        if (u_more) begin sh0 <= u_val; sh_asm <= 1'b1; sh_v <= 1'b0; end
        else if (sh_asm) begin sh1 <= u_val; sh_two <= 1'b1; sh_asm <= 1'b0; sh_v <= 1'b1; end
        else begin sh0 <= u_val; sh_two <= 1'b0; sh_v <= 1'b1; end
      end
      if (ld_m && !e_m) sm_v <= 1'b0;
      if (e_m) begin sm <= u_val; sm_v <= 1'b1; end
      if (ld_q) begin
        sq0 <= (push_ok && sqn == 2'd1) ? {x_wd[1:0], tql} : sq1;
        sq1 <= (push_ok && sqn == 2'd2) ? {x_wd[1:0], tql} : 10'd0;
        sqn <= push_ok ? sqn : sqn - 2'd1;
      end else if (push_ok) begin
        if (sqn == 2'd0) sq0 <= {x_wd[1:0], tql}; else sq1 <= {x_wd[1:0], tql};
        sqn <= sqn + 2'd1;
      end
    end
  end
  // U3: the best rank among the ready classes, ties H, M, N
  wire [3:0] k_h = {cls[1:0], 2'd0}, k_m = {cls[3:2], 2'd1}, k_n = {cls[5:4], 2'd2};
  wire       a_n = tqn != 2'd0;
  wire       b_h = h_v && (!m_v || k_h < k_m) && (!a_n || k_h < k_n);
  wire       b_m = m_v && (!h_v || k_m < k_h) && (!a_n || k_m < k_n);
  wire       b_n = a_n && (!h_v || k_n < k_h) && (!m_v || k_n < k_m);

  always @(*) begin
    if (rst_n && f_v) begin
      // 6. class units
      if (nx_v && ld_any) assert (ld_nx && !ld_h && !ld_m && !ld_q && !ld_fa);
      if (ctrl[0] && nx_v && (tcnt == 4'd0 || (st_req && tcnt == 4'd1))) assert (ld_nx);
      if (f_ldh2 && !f_off && ctrl[0] && !clear) assert (nx_v && !nx_fill && nx == f_hu1);
      assert (!(h_v && h_asm));
      if (ld_h) assert (h_v);
      if (ctrl[0] && !nx_v && (tcnt == 4'd0 || (st_req && tcnt == 4'd1)) && (h_v || m_v || tqn != 2'd0))
        assert (ld_any);
      if (ld_any && !nx_v) assert (ld_h == b_h && ld_m == b_m && ld_q == b_n);
      if (ld_fa) assert (!h_v && !m_v && tqn == 2'd0);
      assert (h_v == sh_v && h_asm == sh_asm && m_v == sm_v && tqn == sqn);
      if (sh_v || sh_asm) assert (hu0 == sh0);
      if (sh_v && sh_two) assert (hu1 == sh1 && h_two);
      if (sh_v && !sh_two) assert (!h_two);
      if (sm_v) assert (mu == sm);
      if (sqn != 2'd0) assert (tq0 == sq0);
      if (sqn == 2'd2) assert (tq1 == sq1);
      if (!clear) assert (h_wok == e_h && m_wok == e_m);
      if (f_clear || !f_tx_on) assert (!h_v && !h_asm && !m_v && tqn == 2'd0 && !nx_v && !st_bit_v);
      if (ld_any && !nx_v && !h_v && !m_v && tqn != 2'd0) assert (ld_q);
      cover (ld_h && m_v);
      cover (ld_nx && !nx_fill && h_v && h_two);
      cover (ld_h && tqn == 2'd2);
      // 1. off
      if (!f_tx_on) assert (!st_bit_v && !st_bit && !st_fill);
      if (!f_rx_on) assert (!sy_v && sy_d == 10'd0 && !sy_err && !sy_drop);
      // 2. queue and frame
      assert (tqn <= 2'd2);
      assert (tcnt <= 4'd11);
      assert (st_bit_v == (tcnt != 4'd0));
      if (tcnt == 4'd0) assert (tsr == 11'd0);
      assert ((tsr >> tcnt) == 11'd0);
      if (st_fill) assert (st_bit_v);
      // 3. fill
      if (ld_fa) assert (tqn == 2'd0);
      if (ld_fa || ld_q) assert (!fph);
      // 4. resynchronization
      if (f_sync || f_clear || !f_rx_on)
        assert (!rtail && !rhv && ri == 4'd0 && !rph && !rstop && !sy_v && !sy_err && !sy_drop);
      assert (ri <= 4'd9);
      // 5. error
      if (sy_err) assert (rstop && !sy_v && !sy_drop);
      if (f_stop) assert (!sy_v && !sy_err && !sy_drop);
      if (!sy_v) assert (sy_d == 10'd0);
    end
  end

endmodule
