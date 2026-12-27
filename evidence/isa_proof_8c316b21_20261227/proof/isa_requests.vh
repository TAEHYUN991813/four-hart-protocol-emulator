// 클록 A 에서 코어가 밖에 요청한 것과 모델의 요청을 비교하는 부분
  always @* if (v_a && claim) begin
    Q_in_pop:    assert (k_in_pop == q_in_pop);
    Q_out_push:  assert (k_out_push == q_out_push);
    Q_peer_pop:  assert (k_pin_pop == q_peer_pop);
    Q_peer_push: assert (k_pout_push == q_peer_push);
    if (k_out_push || k_pout_push) begin Q_fifo_data: assert (k_out_data == q_fifo_data); end
    Q_mem:       assert (k_mem == q_mem);
    Q_steal:     assert (k_steal == q_steal);
    if (k_mem) begin
      Q_mem_we:    assert (k_mem_we == q_mem_we);
      Q_mem_addr:  assert (k_mem_byte == q_mem_addr);
      Q_mem_drop:  assert (k_mem_skip == q_mem_drop);
    end
    if (k_mem && k_mem_we) begin Q_mem_wdata: assert (k_wdata == q_mem_wdata); end
    Q_arm:       assert (k_arm == q_arm);
    if (k_arm) begin
      Q_arm_hart: assert (k_arm_hart == H);
      Q_arm_pin:  assert (k_arm_pin == q_arm_pin);
      Q_arm_val:  assert (k_arm_val == q_arm_val);
      Q_arm_off:  assert (k_arm_off == q_arm_off);
    end
    Q_pelsel:    assert (k_sel_we == q_pelsel);
    if (k_sel_we) begin Q_pelsel_d: assert ({k_sel_oe, k_sel_pol, k_sel_pin} == {q_pelsel_oe, q_pelsel_pol, q_pelsel_pin}); end
    Q_cap_on:    assert (k_cap_arm == q_cap_on);
    Q_cap_off:   assert (k_cap_stop == q_cap_off);
    Q_gpo:       assert (k_gpo_we == q_gpo);
    if (k_gpo_we) begin Q_gpo_d: assert (k_gpo_wd == q_gpo_data); end
    Q_dly:       assert (k_dly_we == q_dly);
    if (k_dly_we) begin Q_dly_d: assert ({k_dly_sel, k_wdata} == {q_dly_sel, q_dly_data}); end
    Q_rx_arm:    assert (k_rx_arm == q_rx_arm);
    Q_tx_frame:  assert (k_tx_start == q_tx_frame);
    if (k_tx_start) begin Q_tx_len: assert (k_tx_len == q_tx_len); end
    Q_pb_rd:     assert (k_su_rd == q_pb_rd);
    Q_pb_wr:     assert (k_su_wr == q_pb_wr);
    if (k_su_rd || k_su_wr) begin Q_pb_sel: assert (k_su_sel == q_pb_sel); end
    if (k_su_wr) begin Q_pb_wdata: assert (k_wdata == q_pb_wdata); end
    // the word at the hart's next PC is fetched (the host announces a soft reset one clock ahead: then it is word 0)
    if (!k_srn) begin Q_fetch: assert (k_fetch == x_pc); end
    // the general outputs and the reference of the launcher: this hart's write, else one of core 1 (Two cores), else kept
    Q_gpo_reg:   assert (gpo == (q_gpo ? q_gpo_data : k_peer_gpo_we ? k_peer_gpo : k_gpo));
    Q_ref_reg:   assert ({pel_ref_oe, pel_ref_pol, pel_ref_pin} ==
                         (q_pelsel ? {q_pelsel_oe, q_pelsel_pol, q_pelsel_pin} : k_peer_sel_we ? k_peer_sel : k_ref));
  end
