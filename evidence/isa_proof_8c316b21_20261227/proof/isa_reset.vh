// soft reset 한 클록 뒤 hart 의 상태가 설명서(architecture.md, Flags and state)의 값인지, 그 클록에 요청이 없는지 보이는 부분
//
// Two clocks: soft_rst is 1 in the first one, everything else is free, the state too (no fact of isa_inv.vh is used).
// architecture.md, Flags and state: which registers a soft reset clears, that r0 to r7 stay but for the late byte of a load, and
// that no instruction runs in the soft reset cycle. The reset values are those in the port list of the model.
// With HARD_RESET the first clock has rst_n = 0 instead (architecture.md, Timing: every flip-flop, so r0 to r7 too, all
// outputs 0, no protocol pin enabled), and soft_rst is free.
  reg rs_second = 1'b0;
  always @(posedge clk) rs_second <= 1'b1;
`ifdef HARD_RESET
  wire hard = 1'b1;
`else
  wire hard = 1'b0;
`ifndef RESET_CONTROL
  always @* if (!rs_second) assume (soft_rst);
`else
  always @* if (!rs_second) assume (!soft_rst);                // the control: without a soft reset the claims must fail
`endif
`endif

  reg [63:0] c_r;
  reg [9:0]  c_start1;
  reg [15:0] c_fetch_ins;
  integer    ci;
  always @(posedge clk) begin
    for (ci = 0; ci < 8; ci = ci + 1)                          // the byte of a load of the clock before still lands
      c_r[8*ci +: 8] <= (p_ldw && p_ldw_a == {H, ci[2:0]}) ? dm_rdata : h_r[8*ci +: 8];
    c_start1    <= start1;
    c_fetch_ins <= fetch_ins;
  end

  always @* if (!rs_second && !hard) begin
    R_no_request: assert (!(in_pop || out_push || pin_pop || pout_push || dm_req || pel_arm || sel_we || cap_arm ||
                            cap_stop || gpo_we || dly_we || rx_arm || tx_start || su_wr || su_rd));
    R_no_inject:  assert (!inj_ack);
    R_fetch:      assert (soft_rst_next || fetch_addr == start1);          // the first word of the second hart
    R_want:       assert (p_want_oe == 8'd0 && p_want_out == 8'd0 && p_pad_pb_oe == 8'd0);    // every pin released
  end
  always @* if (rs_second) begin
    R_slot:       assert (p_slot == 1'b0);                                 // the first hart of the core goes first
    R_ins:        assert (p_ins == (hard ? 16'd0 : c_fetch_ins) && !p_injx);
    R_r:          assert (h_r == (hard ? 64'd0 : c_r));
    R_pc:         assert (h_pc == ((H && !hard) ? c_start1 : 10'd0));
    R_ret:        assert (h_ret == 10'd0);
    R_flags:      assert ({h_z, h_c} == 2'b00);
    R_halted:     assert (!h_halted);
    R_late:       assert (!h_late && !h_tg_late);
    R_timer:      assert (h_count == 16'd0 && h_period == 16'd0 && !h_freeze && h_prescale == 3'd0 && h_unit == 7'd0);
    R_crc:        assert (h_crc == 16'd0 && h_poly == 16'd0);
    R_pins:       assert (h_out == 8'd0 && h_oe == 8'd0);
    R_ev:         assert (p_evf == 4'd0);
    R_tg:         assert (h_tg_n == 16'd0 && h_tg_k == 12'd0 && h_tg_m == 12'd0 && !h_tg_pend);
    R_gpo:        assert (gpo == 6'd0);
    R_ref:        assert ({pel_ref_oe, pel_ref_pol, pel_ref_pin} == 5'd0);
    R_ldw:        assert (!p_ldw);                                         // nothing of before the reset lands later
    R_pads:       assert (pin_oe == 8'd0 && (!hard || pin_out == 8'd0));   // no pad drives its pin
  end
