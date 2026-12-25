// 프레임 판정 장치(pe_frule)의 성질(규칙이 꺼지면 동작 없음, f_hit 은 rf_end 에서만 바뀜, f_drop 은 프레임 끝까지 유지, 설정 읽기, 선로 규칙 n 경계)을 증명하는 래퍼
`default_nettype none

// Every input is free; the only assumption is that the first clock is in reset. The wrapper
// keeps its own copy of the settings that the properties need, written from x_we/x_addr/x_wd
// with the rules of docs/pblock.md (Frame rules), and checks the unit against it.
//
// 1. Read back: x_rd at a line or lane address is the copy (CFG, LPAT, LRUN).
// 2. Rules off: with every line len 0 and LRUN 0 in this clock, f_rearm = f_ln_ev = 0; when
//    that has also held since the last reset, clear, rf_start or rf_end, f_drop = 0; and f_hit
//    is 0 when it has held since the last reset or clear (up to the clock before).
// 3. f_hit changes only in the clock after rf_end or clear; a bit set after rf_end belongs
//    to a line that was on with report in that clock.
// 4. f_drop, once high, stays high until the clock after rf_end, rf_start or clear.
// 5. f_ln_ev only in an ln_v clock with the lane rule on and report set; f_rearm only in an
//    rf_end clock or an ln_v clock.
// 6. (LANE_PROPS, BMC only) the lane event is the n-th counting sample in a row: with report
//    on, f_ln_ev = ln_v and the sample counts and exactly n - 1 counting samples in a row
//    came before it since the count restarted (a write of LPAT/LRUN, clear, reset).
module pe_frule_props (
    input wire        clk,
    input wire        rst_n,
    input wire        clear,
    input wire        x_we,
    input wire [5:0]  x_addr,
    input wire [7:0]  x_wd,
    input wire        rb_v,
    input wire [7:0]  rb_d,
    input wire [10:0] rb_idx,
    input wire        rf_start,
    input wire        rf_end,
    input wire        ln_v,
    input wire [1:0]  ln
);

  wire [7:0] x_rd;
  wire       f_drop, f_rearm, f_ln_ev;
  wire [3:0] f_hit;

  pe_frule dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .x_we(x_we), .x_addr(x_addr), .x_wd(x_wd),
      .x_rd(x_rd), .rb_v(rb_v), .rb_d(rb_d), .rb_idx(rb_idx), .rf_start(rf_start),
      .rf_end(rf_end), .ln_v(ln_v), .ln(ln), .f_drop(f_drop), .f_hit(f_hit),
      .f_rearm(f_rearm), .f_ln_ev(f_ln_ev));

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // Copy of the settings the properties read.
  reg [7:0] c0, c1, c2, c3, lrun;
  reg [6:0] lpat;
  wire [7:0] cfg_at = (x_addr[3:2] == 2'd0) ? c0 : (x_addr[3:2] == 2'd1) ? c1 :
                      (x_addr[3:2] == 2'd2) ? c2 : c3;
  wire [3:0] en  = {c3[2:0] != 3'd0, c2[2:0] != 3'd0, c1[2:0] != 3'd0, c0[2:0] != 3'd0};
  wire [3:0] rep = {c3[6], c2[6], c1[6], c0[6]};
  wire       all_off = (en == 4'd0) && (lrun == 8'd0);
  wire       lw = x_we && (x_addr == 6'h20 || x_addr == 6'h21);
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      c0 <= 8'd0; c1 <= 8'd0; c2 <= 8'd0; c3 <= 8'd0; lrun <= 8'd0; lpat <= 7'd0;
    end else if (clear) begin
      c0[2:0] <= 3'd0; c1[2:0] <= 3'd0; c2[2:0] <= 3'd0; c3[2:0] <= 3'd0; lrun <= 8'd0;
    end else if (x_we) begin
      if (x_addr == 6'h12) c0 <= x_wd;
      if (x_addr == 6'h16) c1 <= x_wd;
      if (x_addr == 6'h1A) c2 <= x_wd;
      if (x_addr == 6'h1E) c3 <= x_wd;
      if (x_addr == 6'h20) lpat <= x_wd[6:0];
      if (x_addr == 6'h21) lrun <= x_wd;
    end
  end

  // Rules off since the last reset/clear (q_hit) or frame boundary too (q_drop).
  reg q_hit, q_drop;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      q_hit  <= 1'b1;
      q_drop <= 1'b1;
    end else if (clear) begin
      q_hit  <= 1'b1;
      q_drop <= 1'b1;
    end else begin
      q_hit  <= q_hit && all_off;
      q_drop <= all_off && (q_drop || rf_end || rf_start);
    end
  end

  // Last clock's values.
  reg        p_ok = 1'b0;   // a clock after reset has passed
  reg        p_end, p_start, p_clear, p_drop;
  reg [3:0]  p_hit, p_en, p_rep;
  always @(posedge clk) begin
    p_ok    <= rst_n;
    p_end   <= rf_end;
    p_start <= rf_start;
    p_clear <= clear;
    p_drop  <= f_drop;
    p_hit   <= f_hit;
    p_en    <= en;
    p_rep   <= rep;
  end

  always @(*) begin
    if (rst_n && !init) begin
      // 1
      if (x_addr[5:4] == 2'd1 && x_addr[1:0] == 2'd2) assert (x_rd == cfg_at);
      if (x_addr == 6'h20) assert (x_rd == {1'b0, lpat});
      if (x_addr == 6'h21) assert (x_rd == lrun);
      // 2
      if (all_off) assert (!f_rearm && !f_ln_ev);
      if (q_drop && all_off) assert (!f_drop);
      if (q_hit) assert (f_hit == 4'd0);
      // 3, 4 (the clock before was not in reset)
      if (p_ok) begin
        if (!p_end && !p_clear) assert (f_hit == p_hit);
        if (p_end && !p_clear) assert ((f_hit & ~(p_en & p_rep)) == 4'd0);
        if (p_drop && !p_end && !p_start && !p_clear) assert (f_drop);
      end
      // 5
      if (f_ln_ev) assert (ln_v && lrun != 8'd0 && lpat[6]);
      if (f_rearm) assert (rf_end || ln_v);
    end
  end

`ifdef LANE_PROPS
  // 6: counting samples in a row since the count restarted, saturated at 511.
  wire       cnt_s = ln_v && (((ln ^ lpat[3:2]) & lpat[1:0]) == 2'd0);
  reg  [8:0] sc;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) sc <= 9'd0;
    else if (clear || lw || (ln_v && !cnt_s)) sc <= 9'd0;
    else if (cnt_s && sc != 9'h1FF) sc <= sc + 9'd1;
  end
  always @(*) begin
    if (rst_n && !init && !clear && lpat[6] && lrun != 8'd0)
      assert (f_ln_ev == (cnt_s && sc == {1'b0, lrun} - 9'd1));
    cover (rst_n && f_ln_ev && lrun == 8'd4);
  end
`endif

endmodule
