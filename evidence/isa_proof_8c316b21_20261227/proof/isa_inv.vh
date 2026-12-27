// 도달할 수 없는 레지스터 조합을 걸러 내는 불변식: 리셋에서 출발한 귀납법으로 따로 증명한다(run_state.py)
//
// Each one is assumed for the first clock of a proof from any state, and proven for every clock after a reset by
// induction (with INV_PROOF): it holds after a reset, and one clock with any inputs keeps it.
  // I1: a load whose byte is still to come belongs to the hart that does not own this clock.
  wire inv_ldw   = !p_ldw || (p_ldw_a[3] != p_slot);
  // I2: the ticks of a timer unit that are over are fewer than the ticks of a unit (2^n), for both harts.
  wire inv_unitA = ((p_preA & (7'h7F << p_pscA)) == 7'd0);
  wire inv_unitB = ((p_preB & (7'h7F << p_pscB)) == 7'd0);
  // I3: the clock counter of a tick generator that runs (N not 0) is at least 1; the flag last says that it is 1.
  wire inv_tg0   = (p_tg_last0 == (p_tg_cnt0 == 16'd1)) && (p_tg_n0 == 16'd0 || p_tg_cnt0 != 16'd0);
  wire inv_tg1   = (p_tg_last1 == (p_tg_cnt1 == 16'd1)) && (p_tg_n1 == 16'd0 || p_tg_cnt1 != 16'd0);
  wire inv_all   = inv_ldw && inv_unitA && inv_unitB && inv_tg0 && inv_tg1;

`ifdef INV_PROOF
  // The proof of the facts: in the first clock either rst_n is low and the state is anything, or the facts hold; every
  // input is free, soft reset and the words of the debug unit too. In the next clock the facts must hold (again).
  reg inv_second = 1'b0;
  always @(posedge clk) inv_second <= 1'b1;
`ifndef INV_CONTROL
  always @* if (!inv_second) assume (!rst_n || inv_all);
`endif
  always @* if (inv_second) begin
    I1_ldw:   assert (inv_ldw);
    I2_unitA: assert (inv_unitA);
    I2_unitB: assert (inv_unitB);
    I3_tg0:   assert (inv_tg0);
    I3_tg1:   assert (inv_tg1);
  end
`endif
