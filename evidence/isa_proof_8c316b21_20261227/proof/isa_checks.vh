// 증명의 가정, 비교(assert), 도달 시험(cover)을 모은 것
//
// OPS     one bit per opcode (instr[15:12]): the group of instructions of this run
// RUNS    1: the hart executes in clock A; 0: it does not (run bit off, or halted), with any word
// Every comparison has a name; the name is what a failing run prints.

  // ---- the group ----------------------------------------------------------------------------------------------------
  wire a_exec  = a_injx || (a_run && !a_halted);             // injected words run whatever run and halted say
  wire claim   = defined && OPS[a_instr[15:12]] && (a_exec == RUNS);

`ifndef FROM_RESET
  // ---- assumptions of the proof from any state ----------------------------------------------------------------------
  reg [1:0] age = 2'd0;
  always @(posedge clk) if (age != 2'd3) age <= age + 2'd1;
  always @* begin
    assume (!soft_rst);                                        // A1: no soft reset in the two clocks
    if (age == 2'd0) begin
      assume (own);                                            // the first clock is a clock A of the hart
`ifndef NO_INV
      assume (inv_all);                                        // I1 to I3, proven by run_state.py
`endif
      assume (OPS[p_ins[15:12]]);                              // the group
      assume ((p_injx || (run[H] && !h_halted)) == RUNS);
    end
  end
`endif

  // ---- what the core asked for in clock A ---------------------------------------------------------------------------
  reg         k_in_pop, k_out_push, k_pin_pop, k_pout_push, k_mem, k_mem_we, k_mem_skip, k_steal;
  reg         k_arm, k_arm_hart, k_arm_val, k_sel_we, k_sel_pol, k_sel_oe, k_cap_arm, k_cap_stop, k_gpo_we;
  reg         k_dly_we, k_rx_arm, k_tx_start, k_su_wr, k_su_rd, k_srn, k_peer_gpo_we, k_peer_sel_we;
  reg  [7:0]  k_out_data, k_wdata, k_arm_off, k_tx_len;
  reg  [9:0]  k_mem_byte, k_fetch;
  reg  [2:0]  k_arm_pin, k_sel_pin, k_dly_sel;
  reg  [5:0]  k_gpo_wd, k_gpo, k_peer_gpo;
  reg  [4:0]  k_su_sel, k_ref, k_peer_sel;
  always @(posedge clk) if (own) begin
    k_in_pop <= in_pop;  k_out_push <= out_push;  k_pin_pop <= pin_pop;  k_pout_push <= pout_push;
    k_out_data <= out_data;
    k_mem <= dm_req;  k_mem_we <= dm_we;  k_mem_byte <= mem_byte;  k_wdata <= dm_wdata;  k_mem_skip <= dm_skip;
    k_steal <= mem_steal;
    k_arm <= pel_arm;  k_arm_hart <= pel_arm_hart;  k_arm_pin <= pel_arm_pin;  k_arm_val <= pel_arm_val;
    k_arm_off <= pel_arm_off;
    k_sel_we <= sel_we;  k_sel_pin <= sel_pin;  k_sel_pol <= sel_pol;  k_sel_oe <= sel_oe;
    k_cap_arm <= cap_arm;  k_cap_stop <= cap_stop;  k_gpo_we <= gpo_we;  k_gpo_wd <= gpo_wd;
    k_dly_we <= dly_we;  k_dly_sel <= dly_sel;  k_rx_arm <= rx_arm;  k_tx_start <= tx_start;  k_tx_len <= tx_len;
    k_su_wr <= su_wr;  k_su_rd <= su_rd;  k_su_sel <= su_sel;
    k_fetch <= fetch_addr;  k_srn <= soft_rst_next;
    k_gpo <= gpo;  k_peer_gpo_we <= peer_gpo_we;  k_peer_gpo <= peer_gpo;
    k_ref <= {pel_ref_oe, pel_ref_pol, pel_ref_pin};  k_peer_sel_we <= peer_sel_we;
    k_peer_sel <= {peer_sel_oe, peer_sel_pol, peer_sel_pin};
  end
  reg  [15:0] b_fetch_ins, b_inj_word;
  always @(posedge clk) if (!own) begin b_fetch_ins <= fetch_ins;  b_inj_word <= inj_word; end

`ifndef FROM_RESET
`ifdef ALL_WORDS
  always @* if (v_a) begin D_defined: assert (defined); end    // the word without its unused bits is in the manual
`endif
  // ---- after clock A ------------------------------------------------------------------------------------------------
  wire is_load = (a_instr[15:12] == 4'hD && !a_instr[8]) ||
                 (a_instr[15:11] == 5'b11110 && !a_instr[7] && a_instr[4:3] == 2'b00);
  always @* if (v_a && claim) begin
    A_z:        assert (h_z == n_z);
    A_c:        assert (h_c == n_c);
    A_pc:       assert (h_pc == x_pc);
    A_ret:      assert (h_ret == n_ret);
    A_halted:   assert (h_halted == x_halted);
    A_late:     assert (h_late == n_late);
    A_count:    assert (h_count == n_count);
    A_period:   assert (h_period == n_period);
    A_freeze:   assert (h_freeze == n_freeze);
    A_prescale: assert (h_prescale == n_prescale);
    A_unit:     assert (h_unit == n_unit);
    A_crc:      assert (h_crc == n_crc);
    A_poly:     assert (h_poly == n_poly);
    if (is_load) begin A_r_ld: assert (h_r == a_r); end        // a load changes rd one clock later (Shared SRAM)
    else begin         A_r:    assert (h_r == x_r); end
`ifndef NO_PINS
    A_out:      assert (h_out == a_out);
    A_oe:       assert (h_oe == a_oe);
    A_ev:       assert (p_evf == n_ev);
`endif
  end
`ifndef NO_REQ
`include "isa_requests.vh"
`endif

  // ---- after clock B: the state of the hart after the tick ------------------------------------------------------------
  always @* if (v_b && claim) begin
    B_r:        assert (h_r == x_r);
    B_z:        assert (h_z == n_z);
    B_c:        assert (h_c == n_c);
    B_pc:       assert (h_pc == x_pc);
    B_ret:      assert (h_ret == n_ret);
    B_halted:   assert (h_halted == x_halted);
    B_late:     assert (h_late == n_late);
    B_count:    assert (h_count == n_count);
    B_period:   assert (h_period == n_period);
    B_freeze:   assert (h_freeze == n_freeze);
    B_prescale: assert (h_prescale == n_prescale);
    B_unit:     assert (h_unit == n_unit);
    B_crc:      assert (h_crc == n_crc);
    B_poly:     assert (h_poly == n_poly);
    // the next word of the hart is the one that was fetched for it, or one of the debug unit
    B_ins:      assert (p_ins == (p_injx ? b_inj_word : b_fetch_ins));
    B_pc_o:     assert ((H ? pc1 : pc0) == x_pc);
    B_halted_o: assert (halted[H] == x_halted);
    B_flags_o:  assert (flags[2*H +: 2] == {n_z, n_c});
`ifndef NO_PINS
    B_out:      assert (h_out == n_out);
    B_oe:       assert (h_oe == n_oe);
`endif
`ifndef NO_TG
    B_tg_n:     assert (h_tg_n == n_tg_n);
    B_tg_k:     assert (h_tg_k == n_tg_k);
    B_tg_m:     assert (h_tg_m == n_tg_m);
    B_tg_left:  assert (n_tg_n == 16'd0 || h_tg_left == x_tg_left);    // no meaning while the generator is stopped
    B_tg_acc:   assert (n_tg_n == 16'd0 || h_tg_acc == x_tg_acc);
    B_tg_pend:  assert (h_tg_pend == x_tg_pend);
    B_tg_late:  assert (h_tg_late == x_tg_late);
    B_late_o:   assert (late[H] == x_late_status);
`endif
  end

`else
  // ---- covers: a run from reset in which the instruction ends in this tick. No comparison is in this mode: the solver
  // stops at the first cover whose run breaks one, and calls the covers it did not try "unreached".
  genvar f;
  generate for (f = 1; f <= 102; f = f + 1) begin : cov
    isa_form_cover c (.hit(v_b && claim && exec && ends && form == f));
  end endgenerate
`endif
