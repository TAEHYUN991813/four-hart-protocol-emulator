// host clock edge 를 학습해 다음 edge 기준 시각에 핀을 바꾸는 예측 발사기(phase accumulator 판)
`default_nettype none
module pe_pel (
  input  wire              clk,
  input  wire              rst_n,
  input  wire              soft_rst,
  input  wire [7:0]        pins_sync,   // pins after the two flip-flop synchronizer
  input  wire [2:0]        ref_pin,     // host clock pin
  input  wire              ref_pol,     // 1: rising edge is the reference
  input  wire              arm,         // one clock pulse: queue one launch
  input  wire [1:0]        arm_hart,    // the hart that arms it (0 to 3 since branch int5)
  input  wire [2:0]        arm_pin,
  input  wire              arm_val,
  input  wire              arm_oe,      // v2 C1: the launch writes the output enable bit, not the output bit
  input  wire signed [7:0] arm_off,     // launch offset from the predicted edge, clocks
  output reg               fire,        // one clock pulse: change fire_pin to fire_val now
  output reg  [1:0]        fire_hart,   // in the output register of this hart
  output reg  [2:0]        fire_pin,
  output reg               fire_val,
  output reg               fire_oe,     // v2 C1: fire_val goes to the output enable bit of fire_pin
  output wire              busy,        // a reservation is pending
  output reg               locked,
  output reg               err,         // sticky, cleared by soft_rst
  output wire [15:0]       period_q     // per[15:0], 8.8 fixed point
`ifdef FORMAL
  // Observation ports for the formal properties only (not present in synthesis).
  , output wire            dbg_pend,
  output wire              dbg_arm_acc,
  output wire              dbg_seen,
  output wire              dbg_per_v,
  output wire [4:0]        dbg_age,
  output wire [15:0]       dbg_tsl,
  output wire [15:0]       dbg_tsl_now,
  output wire [14:0]       dbg_per_int,
  output wire [14:0]       dbg_ph_int,
  output wire signed [16:0] dbg_rem,
  output wire              dbg_edge,
  output wire signed [14:0] dbg_dph
`endif
);
  // Time base: tsl counts clocks since the cycle in which the reference edge was seen
  // (tsl == 1 in the cycle after edge_hit).  Everything is relative to that edge, so a
  // counter wrap can never revive a stale launch: lock is dropped at tsl >= 2 * period and
  // a launch needs lock.  tsl holds at 0x8000, so a host pause of any length still reads as
  // a long interval (gap) at the next edge, never as a short one.  Supported period:
  // 8 .. 32767 clocks.
  //
  // Estimator: per (15.8) is a first-order loop on the measured interval, gain 1/4 for the
  // first 8 updates and 1/16 afterwards, no dead band.  Lock is declared at the 32nd
  // consistent update, when the per residual no longer moves the phase.  ph = per + dph is
  // the phase accumulator, the predicted tsl of the next edge; dph (6.8 signed) is a leaky
  // integrator of the interval error (leak 1/8) so that ph tracks the mean of the
  // clock-quantised edges with an effective phase gain of 3/16 (3/8 while fast).
  //
  // Launch: the pin changes at edge_hit cycle + floor(ph) + off - LAT + 2 clocks, the +2 being
  // the fire register and the pin_out register of pe_core.  LAT = 3 cancels those two plus the
  // one clock between edge_hit and tsl == 1; floor() already carries the 0.5 clk sampling bias.
  // The reservation is held as rem, clocks left until the launch plus LAT, loaded once at arm
  // time, so the compare is a constant test on a register and a later edge needs no rebase.
  localparam signed [16:0] REM_HIT = 17'sd4;    // 1 + LAT

  reg                prev_pin;
  reg         [15:0] tsl;       // clocks since the last reference edge
  reg                seen;      // one edge recorded, tsl is valid
  reg                per_v;     // per holds a measured interval
  reg         [22:0] per;       // period estimate, 15.8 fixed point
  reg  signed [14:0] dph;       // phase offset of the prediction from per, 6.8 signed
  reg         [4:0]  age;       // consistent updates since the period init, saturates at 31
  reg                gap_q;     // the previous interval was a gap
  reg                stale_q;   // two periods passed without an edge (registered compare)
  reg                pend;      // reservation accepted
  reg  signed [16:0] rem;       // clocks left until the launch cycle, plus LAT

  wire cur      = pins_sync[ref_pin];
  wire edge_hit = (cur != prev_pin) && (cur == ref_pol);

  // ---- edge arithmetic, used only in the edge_hit cycle ----
  // d = interval - integer period; consistent when -8 <= d <= 7. err_per = interval - per in
  // 1/256 clock is then -2303 .. 1792 (13 bits). dph_nxt is 7/8 of dph - err_per, so |dph|
  // stays at most 7 * 2303 = 16121 (6.8) and |dph_x| at most 18424 (16 bits): nothing wraps
  // (formal/pe_pel_props.sv, property 6).
  wire        [15:0] d          = tsl - {1'b0, per[22:8]};
  wire               consistent = (d[15:3] == 13'd0) || (d[15:3] == 13'h1FFF);
  wire signed [12:0] err_per    = $signed({d[3], d[3:0], 8'd0}) - $signed({5'd0, per[7:0]});
  wire signed [12:0] err_r      = err_per + 13'sd8;                        // round for the /16 case
  wire               fast       = (age < 5'd8);                             // first 8 updates: gain 1/4
  wire signed [12:0] upd        = fast ? (err_r >>> 2) : (err_r >>> 4);
  wire        [22:0] per_nxt    = per + {{10{upd[12]}}, upd};
  // dph_nxt = 7/8 (dph - err_per): the prediction per + dph moves 1/8 of the way to the
  // observed edge, plus the period update itself
  wire signed [15:0] dph_x      = {dph[14], dph} - {{3{err_per[12]}}, err_per};
  /* verilator lint_off UNUSED */
  wire signed [15:0] dph_nxt    = dph_x - (dph_x >>> 3);               // bit 15 copies bit 14
  /* verilator lint_on UNUSED */
  wire               lock_ok    = (age == 5'd31);                           // 32nd update locks

  wire e_init   = seen && !per_v;                                // second edge: first interval
  wire e_norm   = per_v && consistent;                           // tracked update
  wire e_gap    = per_v && !consistent && !d[15] && !gap_q;      // long interval: keep per, re-anchor
  wire e_reinit = per_v && !consistent && (d[15] || gap_q);      // short interval or second gap

  // ---- launch arithmetic ----
  // floor(ph) = floor(per + dph): integer parts plus the carry of the fraction parts
  /* verilator lint_off UNUSED */
  wire        [8:0]  ph_fc  = {1'b0, per[7:0]} + {1'b0, dph[7:0]};
  /* verilator lint_on UNUSED */
  wire        [14:0] ph_int = per[22:8] + {{8{dph[14]}}, dph[14:8]} + {14'd0, ph_fc[8]};
  wire signed [16:0] t_new  = $signed({2'b0, ph_int}) + {{9{arm_off[7]}}, arm_off};
  // an arm in the edge_hit cycle anchors on this edge (tsl is still the old count)
  wire        [15:0] tsl_now = edge_hit ? 16'd0 : tsl;
  wire signed [16:0] diff  = t_new - $signed({1'b0, tsl_now});    // clocks from now to the launch
  wire cancel  = stale_q || (edge_hit && e_reinit);              // lock is being dropped now
  wire arm_acc = arm && !pend && locked && !cancel;
  wire hit  = pend && !cancel && (rem == REM_HIT);
  wire past = pend && !cancel && (rem[16] || (rem[15:2] == 14'd0));  // rem < REM_HIT: already passed
  wire err_set = (arm && !arm_acc) || past || (cancel && pend);

  assign busy     = pend;
  assign period_q = per[15:0];

  // control state: cleared by rst_n and soft_rst
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      seen <= 1'b0; per_v <= 1'b0; age <= 5'd0; gap_q <= 1'b0; stale_q <= 1'b0;
      locked <= 1'b0; pend <= 1'b0; fire <= 1'b0; err <= 1'b0;
    end else if (soft_rst) begin
      seen <= 1'b0; per_v <= 1'b0; age <= 5'd0; gap_q <= 1'b0; stale_q <= 1'b0;
      locked <= 1'b0; pend <= 1'b0; fire <= 1'b0; err <= 1'b0;
    end else begin
      fire    <= hit;
      err     <= err | err_set;
      stale_q <= per_v && locked && !edge_hit && (tsl[15:1] >= per[22:8]);

      // stale guard: no edge for two periods
      if (stale_q) locked <= 1'b0;

      // reference edge
      if (edge_hit) begin
        seen  <= 1'b1;
        gap_q <= per_v && !consistent && !d[15];
        if (e_init) begin
          per_v <= 1'b1; age <= 5'd0;
        end else if (e_norm) begin
          if (!lock_ok) age <= age + 5'd1;
          locked <= lock_ok;
        end else if (e_gap) begin
          locked <= lock_ok;
        end else if (e_reinit) begin
          age <= 5'd0; locked <= 1'b0;
        end
      end

      // reservation
      if (cancel || hit || past) pend <= 1'b0;
      else if (arm_acc) pend <= 1'b1;
    end
  end

  // data path: valid only while the control state says so, no soft_rst needed
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      prev_pin <= 1'b0; tsl <= 16'd0; per <= 23'd0; dph <= 15'sd0; rem <= 17'sd0;
      fire_hart <= 2'd0; fire_pin <= 3'd0; fire_val <= 1'b0; fire_oe <= 1'b0;
    end else begin
      prev_pin <= cur;
      tsl      <= edge_hit ? 16'd1 : (tsl[15] ? tsl : tsl + 16'd1);
      rem      <= arm_acc ? diff : (rem - 17'sd1);
      if (arm_acc) begin
        fire_hart <= arm_hart; fire_pin <= arm_pin; fire_val <= arm_val; fire_oe <= arm_oe;
      end
      if (edge_hit) begin
        if (e_init || e_reinit) begin
          per <= {tsl[14:0], 8'd0}; dph <= 15'sd0;
        end else if (e_norm) begin
          per <= per_nxt; dph <= dph_nxt[14:0];        // |dph_nxt| <= 16121 fits
        end else if (e_gap) begin
          dph <= 15'sd0;
        end
      end
    end
  end

`ifdef FORMAL
  assign dbg_pend    = pend;
  assign dbg_arm_acc = arm_acc;
  assign dbg_seen    = seen;
  assign dbg_per_v   = per_v;
  assign dbg_age     = age;
  assign dbg_tsl     = tsl;
  assign dbg_tsl_now = tsl_now;
  assign dbg_per_int = per[22:8];
  assign dbg_ph_int  = ph_int;
  assign dbg_rem     = rem;
  assign dbg_edge    = edge_hit;
  assign dbg_dph     = dph;
`endif
endmodule
`default_nettype wire
