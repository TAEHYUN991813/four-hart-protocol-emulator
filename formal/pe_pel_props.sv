// pe_pel 의 발사 규칙 다섯 가지(묵은 발사 금지, arm 당 1 회, unlock 시 발사 금지, 예약 시각과 off 의 정확한 적용, 카운터 wrap 안전)와 넘침 없는 추정기 갱신을 k-induction 으로 증명하는 래퍼
`default_nettype none

module pe_pel_props (
    input wire              clk,
    input wire              rst_n,
    input wire              soft_rst,
    input wire [7:0]        pins_sync,
    input wire [2:0]        ref_pin,
    input wire              ref_pol,
    input wire              arm,
    input wire [1:0]        arm_hart,
    input wire [2:0]        arm_pin,
    input wire              arm_val,
    input wire              arm_oe,
    input wire signed [7:0] arm_off
);

  wire              fire, fire_val, fire_oe, busy, locked, err;
  wire [1:0]        fire_hart;
  wire [2:0]        fire_pin;
  wire [22:0]       period_q;
  wire              pend, arm_acc, seen, per_v;
  wire [4:0]        age;
  wire [15:0]       tsl, tsl_now;
  wire [14:0]       per_int, ph_int;
  wire signed [16:0] rem;
  wire              edge_hit;
  wire signed [14:0] dph;

  pe_pel dut (
      .clk(clk), .rst_n(rst_n), .soft_rst(soft_rst), .pins_sync(pins_sync),
      .ref_pin(ref_pin), .ref_pol(ref_pol), .arm(arm), .arm_hart(arm_hart), .arm_pin(arm_pin),
      .arm_val(arm_val), .arm_oe(arm_oe), .arm_off(arm_off), .fire(fire), .fire_hart(fire_hart), .fire_pin(fire_pin),
      .fire_val(fire_val), .fire_oe(fire_oe), .busy(busy),
      .locked(locked), .err(err), .period_q(period_q),
      .dbg_pend(pend), .dbg_arm_acc(arm_acc), .dbg_seen(seen), .dbg_per_v(per_v), .dbg_age(age),
      .dbg_tsl(tsl), .dbg_tsl_now(tsl_now), .dbg_per_int(per_int), .dbg_ph_int(ph_int), .dbg_rem(rem),
      .dbg_edge(edge_hit), .dbg_dph(dph)
  );

  // Start in reset.
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // Previous-cycle copies and the reservation model: texp is the reserved launch time
  // (predicted edge plus offset, clocks after the anchoring edge), tcnt counts clocks after
  // that edge and, unlike tsl, is not restarted by later edges.
  reg               pend_q, arm_q, locked_q, arm_acc_q, soft_q;
  reg [15:0]        tsl_q;
  reg [14:0]        per_int_q;
  reg signed [16:0] texp;
  reg [16:0]        tcnt;
  reg [2:0]         pin_r;
  reg               val_r;
  reg               oe_r;     // v2 C1: the launch mode of the reservation
  reg  [1:0]        hart_r;

  // Estimator update on wide integers (header of src/pe_pel.v): e_w = 256 * interval - per
  // at a reference edge, the update a consistent interval (-8 .. +7 clocks off the integer
  // period) must give, and what property 6 compares in the next clock.
  wire [22:0]        per_now = {per_int, period_q[7:0]};
  wire signed [31:0] e_w     = $signed({8'd0, tsl, 8'd0}) - $signed({9'd0, per_now});
  wire signed [31:0] d_w     = $signed({16'd0, tsl}) - $signed({17'd0, per_int});
  wire               in_win  = (d_w >= -32'sd8) && (d_w <= 32'sd7);
  wire signed [31:0] upd_w   = (age < 5'd8) ? ((e_w + 32'sd8) >>> 2) : ((e_w + 32'sd8) >>> 4);
  wire signed [31:0] x_w     = $signed({{17{dph[14]}}, dph}) - e_w;
  wire signed [31:0] dph_w   = x_w - (x_w >>> 3);
  reg                upd_q, dir_q, short_q;
  reg [22:0]         per_q, per_exp;
  reg signed [31:0]  dph_exp;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      upd_q <= 1'b0; dir_q <= 1'b0; short_q <= 1'b0; per_q <= 23'd0; per_exp <= 23'd0; dph_exp <= 32'sd0;
    end else begin
      upd_q   <= edge_hit && per_v && in_win;
      dir_q   <= edge_hit && per_v && !tsl[15];
      short_q <= e_w < 32'sd0;
      per_q   <= per_now;
      per_exp <= per_now + upd_w[22:0];
      dph_exp <= dph_w;
    end
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pend_q <= 1'b0; arm_q <= 1'b0; locked_q <= 1'b0; arm_acc_q <= 1'b0; soft_q <= 1'b0;
      tsl_q <= 16'd0; per_int_q <= 15'd0; texp <= 17'sd0; tcnt <= 17'd0; pin_r <= 3'd0; val_r <= 1'b0; oe_r <= 1'b0;
      hart_r <= 2'd0;
    end else begin
      pend_q    <= pend;
      arm_q     <= arm;
      locked_q  <= locked;
      arm_acc_q <= arm_acc;
      soft_q    <= soft_rst;
      tsl_q     <= tsl;
      per_int_q <= per_int;
      if (arm_acc) begin
        texp  <= $signed({2'b0, ph_int}) + {{9{arm_off[7]}}, arm_off};
        tcnt  <= {1'b0, tsl_now} + 17'd1;
        pin_r <= arm_pin;
        val_r <= arm_val;
        oe_r  <= arm_oe;
        hart_r <= arm_hart;
      end else begin
        tcnt  <= tcnt + 17'd1;
      end
    end
  end

  always @(*) begin
    if (rst_n && !init) begin
      // 1. One launch per accepted arm: a fire consumes a reservation that an arm opened.
      if (fire) assert (pend_q && !pend);
      if (pend && !pend_q) assert (arm_q);

      // 2. No launch without lock: the reservation lives only while locked.
      if (fire) assert (locked_q);
      assert (!pend || locked);

      // 3. No stale launch: the launch cycle is at most two periods after the last edge
      //    (tsl_q == 1 is the cycle right after an edge; it covers a degenerate period
      //    estimate of 0 that a lone edge before a long pause can leave behind).
      if (fire) assert (tsl_q == 16'd1 || tsl_q <= {per_int_q, 1'b0});

      // 4. The launch is exactly at the reserved time (predicted edge + off, LAT applied) with
      //    the reserved pin and value, in the output register of the hart that armed it.
      if (fire) assert ($signed({1'b0, tcnt}) == texp - 17'sd2);
      if (fire) assert (fire_pin == pin_r && fire_val == val_r && fire_hart == hart_r && fire_oe == oe_r);
      if (pend) assert (fire_pin == pin_r && fire_val == val_r && fire_hart == hart_r && fire_oe == oe_r);
      if (pend && !soft_q) assert ($signed({1'b0, tcnt}) + rem == texp + 17'sd1);
      // texp comes from a 15-bit prediction plus the 8-bit offset, so tcnt cannot wrap while
      // a reservation is pending (needed to close the induction).
      if (pend) assert (texp >= -17'sd128 && texp <= 17'sd32894);

      // 5. Counter wrap safety: tsl holds at 0x8000 and never returns to 0 once an edge was
      //    seen; rem counts down to the hit, never through it.
      assert (tsl <= 16'h8000);
      if (seen) assert (tsl != 16'd0);
      if (pend && !arm_acc_q) assert (rem >= 17'sd4);

      // 6. Estimator update without a wrap. At a reference edge with a period estimate (and
      //    tsl below its hold value 0x8000), per never moves away from the measured interval,
      //    whatever the interval; by at most 1/256 when the interval is shorter, the + 8
      //    rounding at gain 1/4. A consistent interval gives exactly the update of the header
      //    on wide integers, per + (e + 8) >> 2 or >> 4 and dph = x - (x >> 3), x = dph - e.
      //    |dph| <= 7 * 2303, 2303 being the largest |e| of a consistent interval, closes the
      //    induction.
      if (dir_q && !short_q) assert (per_now >= per_q);
      if (dir_q && short_q) assert ({1'b0, per_now} <= {1'b0, per_q} + 24'd1);
      if (upd_q) assert (per_now == per_exp && $signed({{17{dph[14]}}, dph}) == dph_exp);
      assert (dph >= -15'sd16121 && dph <= 15'sd16121);

      // Strengthening invariants for the induction.
      if (locked) assert (per_v && age == 5'd31);
      if (per_v) assert (seen);
    end
  end

endmodule
