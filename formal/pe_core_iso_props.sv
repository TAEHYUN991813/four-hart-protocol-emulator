// pe_core 두 벌에 hart 1 쪽만 다른 입력을 주고 hart 0 의 동작과 내부 상태가 같음을 k-induction 과 PDR 로 무한 길이까지 증명하는 miter
`default_nettype none

module pe_core_iso_props (
    input wire        clk,
    input wire        rst_n,
    input wire        soft_rst,
    input wire        soft_rst_next,
    input wire        run0,
    input wire        run1_a,
    input wire        run1_b,
    input wire [9:0]  start1_a,
    input wire [9:0]  start1_b,
    input wire [15:0] ins_a,
    input wire [15:0] ins_b,
    input wire [7:0]  pins_in,
    input wire [4:0]  gpi,
    input wire        in_empty,
    input wire [7:0]  in_data,
    input wire        out_full,
    // Branch int5: the peer FIFOs and the other core's pin drives and shared-register
    // writes come from outside this core, the same in both copies.
    input wire        pin_empty,
    input wire [7:0]  pin_data,
    input wire        pout_full,
    input wire [7:0]  pb_oe,      // the Protocol Block's half-clock flips (pe_pad), shared as peer_*
    input wire [7:0]  pb_flip,
    input wire [7:0]  other_low,
    input wire [7:0]  peer_low,
    input wire [7:0]  peer_high,
    input wire [7:0]  peer_oe,
    input wire        peer_gpo_we,
    input wire [5:0]  peer_gpo,
    input wire        peer_sel_we,
    input wire [2:0]  peer_sel_pin,
    input wire        peer_sel_pol,
    input wire        peer_sel_oe,
    // The data memory is shared on purpose (a channel between harts, like the FIFOs):
    // what a load returns is an input, equal in both copies in the cycle after hart 0
    // executed (the late write, branch int5), and so are the grant of the shared SRAM, its
    // skip (I/O register or dropped store) and the I/O byte in hart 0's cycle.
    input wire [7:0]  dm_rdata_a,
    input wire [7:0]  dm_rdata_b,
    input wire        dm_gnt_a,
    input wire        dm_gnt_b,
    input wire        dm_skip_a,
    input wire        dm_skip_b,
    input wire        dm_io_a,
    input wire        dm_io_b,
    input wire [7:0]  dm_io_rdata_a,
    input wire [7:0]  dm_io_rdata_b,
    // The delay line registers (branch int5 part D1) are shared by all harts, a channel
    // like the data memory: what dlyr returns is an input, equal in both copies in hart
    // 0's cycle.
    input wire [7:0]  dly_rdata_a,
    input wire [7:0]  dly_rdata_b,
    input wire        tx_busy,
    input wire        rx_own,
    input wire        rx_done,
    input wire        rx_crc_ok,
    input wire [10:0] rx_len,
    input wire        pel_fire,
    input wire        pel_fire_hart,
    input wire [2:0]  pel_fire_pin,
    input wire        pel_fire_val,
    input wire        pel_fire_oe,
    input wire        pel_busy,
    // Debug unit (int6): an injected word for hart 0 is the same in both copies; one for
    // hart 1 may differ.
    input wire        inj_hart,
    input wire        inj_req_a,
    input wire        inj_req_b,
    input wire [15:0] inj_word_a,
    input wire [15:0] inj_word_b,
    // Shift unit (int7): its owner, chosen by the host (SU_OWN), is taken in the first cycle
    // and kept; what the unit answers (read data, stall) is an input of each copy.
    input wire        su_owner_in,
    input wire [7:0]  su_rdata_a,
    input wire [7:0]  su_rdata_b,
    input wire        su_stall_a,
    input wire        su_stall_b
);

  wire [9:0] fetch_addr_a, fetch_addr_b, pc0_a, pc0_b, pc1_a, pc1_b;
  wire [7:0] pin_out_a, pin_out_b, pin_oe_a, pin_oe_b, out_data_a, out_data_b;
  wire [5:0] gpo_a, gpo_b;
  wire [1:0] halted_a, halted_b, late_a, late_b;
  wire       in_pop_a, in_pop_b, out_push_a, out_push_b, dm_we_a, dm_we_b, dm_req_a, dm_req_b;
  wire       dm_x_a, dm_x_b;
  wire       pin_pop_a, pin_pop_b, pout_push_a, pout_push_b, gpo_we_a, gpo_we_b, sel_we_a, sel_we_b;
  wire [7:0] own_low_a, own_low_b, own_high_a, own_high_b, own_oe_a, own_oe_b;
  wire [5:0] gpo_wd_a, gpo_wd_b;
  wire [2:0] sel_pin_a, sel_pin_b;
  wire       sel_pol_a, sel_pol_b, sel_oe_a, sel_oe_b;
  wire [1:0] dm_page_a, dm_page_b;
  wire [7:0] dm_addr_a, dm_addr_b, eth_len_a, eth_len_b;
  wire       rx_arm_a, rx_arm_b, eth_start_a, eth_start_b;
  wire [7:0] dm_wdata_a, dm_wdata_b;
  wire       cap_arm_a, cap_arm_b, cap_stop_a, cap_stop_b;
  wire       pel_arm_a, pel_arm_b, pel_arm_val_a, pel_arm_val_b, pel_ref_pol_a, pel_ref_pol_b;
  wire       pel_arm_hart_a, pel_arm_hart_b;
  wire [2:0] pel_arm_pin_a, pel_arm_pin_b, pel_ref_pin_a, pel_ref_pin_b;
  wire [7:0] pel_arm_off_a, pel_arm_off_b;
  wire       dly_we_a, dly_we_b, dly_rcal_a, dly_rcal_b;
  wire [2:0] dly_sel_a, dly_sel_b;
  // strengthening observers
  wire        slot_a, slot_b, frz_a, frz_b, z_a, z_b, c_a, c_b;
  wire [15:0] insq_a, insq_b, tmr_a, tmr_b, per_a, per_b, crc_a, crc_b, poly_a, poly_b;
  wire [7:0]  out0_a, out0_b, oe0_a, oe0_b;
  wire [2:0]  psc_a, psc_b;
  wire [6:0]  pre_a, pre_b;
  wire [9:0]  lr_a, lr_b;
  wire [127:0] rf_a, rf_b;
  wire [4:0]   ldw_a, ldw_b;
  wire [71:0]  tg_a, tg_b;          // tick generator of hart 0 (int6)
  wire [3:0]   evf_a, evf_b;        // event flags of the core (int6)
  wire [32:0]  hp_a, hp_b;          // hart 0's waiting .h write with its masks (int6)
  wire         injx_a, injx_b;      // ins is an injected word (int6)
  wire         su_wr_a, su_wr_b, su_rd_a, su_rd_b;   // shift unit port (int7)
  wire [4:0]   su_sel_a, su_sel_b;
  reg          su_owner;            // 0: hart 0 owns the shift unit, 1: hart 1
  always @(posedge clk) if (init) su_owner <= su_owner_in;

  pe_core a (
      .clk(clk), .rst_n(rst_n), .soft_rst(soft_rst), .soft_rst_next(soft_rst_next), .run({run1_a, run0}), .start1(start1_a),
      .fetch_addr(fetch_addr_a), .fetch_ins(ins_a), .pins_in(pins_in), .gpi(gpi),
      .pin_out(pin_out_a), .pin_oe(pin_oe_a), .gpo(gpo_a),
      .in_empty(in_empty), .in_data(in_data), .in_pop(in_pop_a),
      .out_full(out_full), .out_data(out_data_a), .out_push(out_push_a),
      .pin_empty(pin_empty), .pin_data(pin_data), .pin_pop(pin_pop_a), .pout_full(pout_full),
      .pout_push(pout_push_a), .peer_low(peer_low), .peer_high(peer_high), .peer_oe(peer_oe), .pb_oe(pb_oe), .pb_flip(pb_flip), .other_low(other_low), .pin_x(),
      .own_low(own_low_a), .own_high(own_high_a), .own_oe(own_oe_a), .peer_gpo_we(peer_gpo_we),
      .peer_gpo(peer_gpo), .peer_sel_we(peer_sel_we), .peer_sel_pin(peer_sel_pin),
      .peer_sel_pol(peer_sel_pol), .gpo_we(gpo_we_a), .gpo_wd(gpo_wd_a), .sel_we(sel_we_a),
      .sel_pin(sel_pin_a), .sel_pol(sel_pol_a), .peer_sel_oe(peer_sel_oe), .sel_oe(sel_oe_a),
      .dm_req(dm_req_a), .dm_we(dm_we_a), .dm_addr(dm_addr_a), .dm_wdata(dm_wdata_a), .dm_rdata(dm_rdata_a),
      .dm_gnt(dm_gnt_a), .dm_skip(dm_skip_a), .dm_io(dm_io_a), .dm_io_rdata(dm_io_rdata_a),
      .dm_x(dm_x_a), .dm_page(dm_page_a),
      .tx_busy(tx_busy), .rx_own(rx_own), .rx_done(rx_done), .rx_crc_ok(rx_crc_ok), .rx_len(rx_len),
      .rx_arm(rx_arm_a), .tx_start(eth_start_a), .tx_len(eth_len_a),
      .cap_arm(cap_arm_a), .cap_stop(cap_stop_a), .halted(halted_a), .late(late_a), .pc0(pc0_a), .pc1(pc1_a),
      .pel_fire(pel_fire), .pel_fire_hart(pel_fire_hart), .pel_fire_pin(pel_fire_pin), .pel_fire_val(pel_fire_val), .pel_fire_oe(pel_fire_oe),
      .pel_busy(pel_busy), .pel_arm(pel_arm_a), .pel_arm_hart(pel_arm_hart_a), .pel_arm_pin(pel_arm_pin_a), .pel_arm_val(pel_arm_val_a), .pel_arm_off(pel_arm_off_a),
      .pel_ref_pin(pel_ref_pin_a), .pel_ref_pol(pel_ref_pol_a), .pel_ref_oe(),
      .dly_we(dly_we_a), .dly_sel(dly_sel_a), .dly_rcal(dly_rcal_a), .dly_rdata(dly_rdata_a),
      .dbg_slot(slot_a), .dbg_ins(insq_a), .dbg_h0_out(out0_a), .dbg_h0_oe(oe0_a), .dbg_h0_lr(lr_a), .dbg_h0_tmr(tmr_a), .dbg_h0_per(per_a),
      .dbg_h0_crc(crc_a), .dbg_h0_poly(poly_a), .dbg_h0_psc(psc_a), .dbg_h0_pre(pre_a),
      .dbg_h0_frz(frz_a), .dbg_h0_z(z_a), .dbg_h0_c(c_a), .dbg_rf(rf_a), .dbg_ldw(ldw_a),
      .dbg_h0_tg(tg_a), .dbg_evf(evf_a), .dbg_h0_hp(hp_a), .dbg_injx(injx_a),
      .inj_req(inj_req_a), .inj_hart(inj_hart), .inj_word(inj_word_a), .inj_ack(), .slot_o(), .flags(),
      .su_own({su_owner, !su_owner}), .su_wr(su_wr_a), .su_rd(su_rd_a), .su_sel(su_sel_a),
      .su_rdata(su_rdata_a), .su_stall(su_stall_a)
  );

  pe_core b (
      .clk(clk), .rst_n(rst_n), .soft_rst(soft_rst), .soft_rst_next(soft_rst_next), .run({run1_b, run0}), .start1(start1_b),
      .fetch_addr(fetch_addr_b), .fetch_ins(ins_b), .pins_in(pins_in), .gpi(gpi),
      .pin_out(pin_out_b), .pin_oe(pin_oe_b), .gpo(gpo_b),
      .in_empty(in_empty), .in_data(in_data), .in_pop(in_pop_b),
      .out_full(out_full), .out_data(out_data_b), .out_push(out_push_b),
      .pin_empty(pin_empty), .pin_data(pin_data), .pin_pop(pin_pop_b), .pout_full(pout_full),
      .pout_push(pout_push_b), .peer_low(peer_low), .peer_high(peer_high), .peer_oe(peer_oe), .pb_oe(pb_oe), .pb_flip(pb_flip), .other_low(other_low), .pin_x(),
      .own_low(own_low_b), .own_high(own_high_b), .own_oe(own_oe_b), .peer_gpo_we(peer_gpo_we),
      .peer_gpo(peer_gpo), .peer_sel_we(peer_sel_we), .peer_sel_pin(peer_sel_pin),
      .peer_sel_pol(peer_sel_pol), .gpo_we(gpo_we_b), .gpo_wd(gpo_wd_b), .sel_we(sel_we_b),
      .sel_pin(sel_pin_b), .sel_pol(sel_pol_b), .peer_sel_oe(peer_sel_oe), .sel_oe(sel_oe_b),
      .dm_req(dm_req_b), .dm_we(dm_we_b), .dm_addr(dm_addr_b), .dm_wdata(dm_wdata_b), .dm_rdata(dm_rdata_b),
      .dm_gnt(dm_gnt_b), .dm_skip(dm_skip_b), .dm_io(dm_io_b), .dm_io_rdata(dm_io_rdata_b),
      .dm_x(dm_x_b), .dm_page(dm_page_b),
      .tx_busy(tx_busy), .rx_own(rx_own), .rx_done(rx_done), .rx_crc_ok(rx_crc_ok), .rx_len(rx_len),
      .rx_arm(rx_arm_b), .tx_start(eth_start_b), .tx_len(eth_len_b),
      .cap_arm(cap_arm_b), .cap_stop(cap_stop_b), .halted(halted_b), .late(late_b), .pc0(pc0_b), .pc1(pc1_b),
      .pel_fire(pel_fire), .pel_fire_hart(pel_fire_hart), .pel_fire_pin(pel_fire_pin), .pel_fire_val(pel_fire_val), .pel_fire_oe(pel_fire_oe),
      .pel_busy(pel_busy), .pel_arm(pel_arm_b), .pel_arm_hart(pel_arm_hart_b), .pel_arm_pin(pel_arm_pin_b), .pel_arm_val(pel_arm_val_b), .pel_arm_off(pel_arm_off_b),
      .pel_ref_pin(pel_ref_pin_b), .pel_ref_pol(pel_ref_pol_b), .pel_ref_oe(),
      .dly_we(dly_we_b), .dly_sel(dly_sel_b), .dly_rcal(dly_rcal_b), .dly_rdata(dly_rdata_b),
      .dbg_slot(slot_b), .dbg_ins(insq_b), .dbg_h0_out(out0_b), .dbg_h0_oe(oe0_b), .dbg_h0_lr(lr_b), .dbg_h0_tmr(tmr_b), .dbg_h0_per(per_b),
      .dbg_h0_crc(crc_b), .dbg_h0_poly(poly_b), .dbg_h0_psc(psc_b), .dbg_h0_pre(pre_b),
      .dbg_h0_frz(frz_b), .dbg_h0_z(z_b), .dbg_h0_c(c_b), .dbg_rf(rf_b), .dbg_ldw(ldw_b),
      .dbg_h0_tg(tg_b), .dbg_evf(evf_b), .dbg_h0_hp(hp_b), .dbg_injx(injx_b),
      .inj_req(inj_req_b), .inj_hart(inj_hart), .inj_word(inj_word_b), .inj_ack(), .slot_o(), .flags(),
      .su_own({su_owner, !su_owner}), .su_wr(su_wr_b), .su_rd(su_rd_b), .su_sel(su_sel_b),
      .su_rdata(su_rdata_b), .su_stall(su_stall_b)
  );

  // Start in reset.
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // Which hart owns this cycle, tracked outside the DUT (same rule as the spec).
  reg slot;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) slot <= 1'b0;
    else if (soft_rst) slot <= 1'b0;
    else slot <= !slot;

  // The host raises soft_rst_next exactly one cycle before soft_rst.
  reg soft_rst_next_q;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) soft_rst_next_q <= 1'b0;
    else soft_rst_next_q <= soft_rst_next;
  always @(*) if (!init) assume (soft_rst == soft_rst_next_q);

  // Synchronous program memory: the address given in one cycle comes back as the word
  // of the next cycle and is registered for the cycle after. Hart 0 executes in that
  // cycle when this one is a hart-1 cycle or a soft reset, so the word is assumed equal
  // in both copies then, as long as the addresses given for hart 0 one cycle earlier
  // (a hart-0 cycle, or the cycle that announces a soft reset) are equal: asserted below.
  wire fetch0 = slot || soft_rst;
  always @(*) if (fetch0) assume (ins_a == ins_b);
  always @(*) if (slot) assume (dm_rdata_a == dm_rdata_b);
  always @(*) if (!inj_hart) assume (inj_req_a == inj_req_b && inj_word_a == inj_word_b);
  // The event flags of waite, evs and evc (int6) are shared by the two harts on purpose, a
  // channel like the data memory: what hart 0 sees in its cycle is the same in both copies.
  always @(*) if (!slot) assume (evf_a == evf_b);
  always @(*) if (!slot) assume (dm_gnt_a == dm_gnt_b && dm_skip_a == dm_skip_b && dm_io_a == dm_io_b &&
                                 dm_io_rdata_a == dm_io_rdata_b && dly_rdata_a == dly_rdata_b);
  // The shift unit's state belongs to its owner (int7): its answers in hart 0's cycle are the
  // same in both copies when hart 0 owns it (only hart 0 reaches it then: asserted below, as
  // is that hart 0's accesses are the same). When hart 1 owns it they may differ: hart 0
  // must not depend on them.
  always @(*) if (!slot && !su_owner) assume (su_rdata_a == su_rdata_b && su_stall_a == su_stall_b);

  // Original claims (same as pe_core_iso_props.sv).
  always @(*) begin
    if (rst_n && !init) begin
      assert (pc0_a == pc0_b);
      assert (halted_a[0] == halted_b[0]);
      assert (late_a[0] == late_b[0]);
      if (soft_rst_next || (!slot && !soft_rst)) assert (fetch_addr_a == fetch_addr_b);
      if (!slot) begin
        assert (out_data_a == out_data_b);
        assert (in_pop_a == in_pop_b);
        assert (out_push_a == out_push_b);
        assert (pin_pop_a == pin_pop_b);
        assert (pout_push_a == pout_push_b);
        assert (gpo_we_a == gpo_we_b);
        if (gpo_we_a) assert (gpo_wd_a == gpo_wd_b);
        assert (sel_we_a == sel_we_b);
        if (sel_we_a) assert (sel_pin_a == sel_pin_b && sel_pol_a == sel_pol_b && sel_oe_a == sel_oe_b);
        // Delay line registers: hart 0 writes the same register (the byte is dm_wdata,
        // asserted with out_data above: both are rd) and reads the same one.
        assert (dly_we_a == dly_we_b);
        assert (dly_sel_a == dly_sel_b && dly_rcal_a == dly_rcal_b);
        if (dly_we_a) assert (dm_wdata_a == dm_wdata_b);
        // Data memory access of hart 0: same address, and the same byte when it stores.
        assert (dm_req_a == dm_req_b);
        assert (dm_we_a == dm_we_b);
        assert (dm_addr_a == dm_addr_b);
        assert (dm_x_a == dm_x_b && dm_page_a == dm_page_b);
        if (dm_we_a) assert (dm_wdata_a == dm_wdata_b);
        // Ethernet requests of hart 0: arming the receiver, starting a send and its length.
        assert (rx_arm_a == rx_arm_b);
        assert (eth_start_a == eth_start_b);
        if (eth_start_a) assert (eth_len_a == eth_len_b);
        assert (cap_arm_a == cap_arm_b);
        assert (cap_stop_a == cap_stop_b);
        // A launch request of hart 0 is the same in both copies (pin, value, offset).
        assert (pel_arm_a == pel_arm_b);
        if (pel_arm_a) assert (pel_arm_hart_a == pel_arm_hart_b && pel_arm_pin_a == pel_arm_pin_b
                               && pel_arm_val_a == pel_arm_val_b && pel_arm_off_a == pel_arm_off_b);
        // Shift unit (int7): hart 0's accesses are the same in both copies (register, data),
        // and none at all when hart 1 owns the unit.
        assert (su_wr_a == su_wr_b && su_rd_a == su_rd_b);
        if (su_wr_a || su_rd_a) assert (su_sel_a == su_sel_b);
        if (su_wr_a) assert (dm_wdata_a == dm_wdata_b);
        if (su_owner) assert (!su_wr_a && !su_rd_a);
      end
      // When hart 0 owns the unit, hart 1 never reaches it: its state is hart 0's.
      if (slot && !su_owner) assert (!su_wr_a && !su_rd_a && !su_wr_b && !su_rd_b);
      // Pin drive of hart 0: its own output and enable registers, which go into the pins'
      // wired AND, are the same whatever hart 1 drives. The launcher is a shared block whose
      // fire (with the arming hart, see pe_pel_props.sv) is an input here.
      assert (out0_a == out0_b);
      assert (oe0_a == oe0_b);
    end
  end

  // Strengthening: every piece of hart-0 state is identical in A and B.
  always @(*) begin
    if (rst_n && !init) begin
      assert (slot_a == slot);
      assert (slot_b == slot);
      assert (lr_a == lr_b);
      assert (tmr_a == tmr_b);
      assert (per_a == per_b);
      assert (crc_a == crc_b);
      assert (poly_a == poly_b);
      assert (psc_a == psc_b);
      assert (pre_a == pre_b);
      assert (frz_a == frz_b);
      assert (z_a == z_b);
      assert (c_a == c_b);
      assert (rf_a[63:0] == rf_b[63:0]);          // hart 0 register file words 0..7
      // The tick generator of hart 0 (src/pe_tickgen.v, int6): N, k, M, the counter, the
      // accumulator, the carry, the pending tick and the late flag. Hart 0's twait.f reads
      // only this generator and only hart 0 writes it.
      assert (tg_a == tg_b);
      // Hart 0's .h write that waits for the next clock with the masks of the bits it lands,
      // and an injected word in hart 0's cycle (int6). Since 1ea8457 one staging set serves
      // both harts (dbg_h0_hp[32] = valid and hart 0's): its data is hart 0's only then.
      assert (hp_a[32] == hp_b[32]);
      if (hp_a[32]) assert (hp_a == hp_b);
      if (!slot) assert (injx_a == injx_b);
      // The late write of a load (register file port B) never writes the bank of the
      // hart that owns this cycle: it is the load of the other hart, one cycle earlier.
      // A pending write into hart 0's bank is the same in both copies.
      if (ldw_a[4]) assert (ldw_a[3] != slot);
      if (ldw_b[4]) assert (ldw_b[3] != slot);
      if (slot) assert ((ldw_a[4] && !ldw_a[3]) == (ldw_b[4] && !ldw_b[3]));
      if (slot && ldw_a[4] && !ldw_a[3]) assert (ldw_a[2:0] == ldw_b[2:0]);
      if (!slot) assert (insq_a == insq_b);       // the instruction hart 0 executes now
    end
  end

`ifdef REACH
  always @(*) if (rst_n && !init) assert (pc1_a == pc1_b);
`endif

endmodule
