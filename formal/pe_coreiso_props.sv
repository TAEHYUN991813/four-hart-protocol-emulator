// 칩 두 벌에 같은 핀, host 입력을 주고 코어 1 의 프로그램과 메모리만 다르게 해 코어 0 의 상태, 요청, 공유 레지스터의 코어 0 우선이 같음을 증명하는 miter
`default_nettype none

// Core isolation (branch int5, part A). Two copies of the chip, a and b, get the same
// pins, host link and reset, and the same read data from core 0's program SRAM, core 0's
// shared SRAM and the capture SRAM (run_formal_coreiso.sh connects them); the read data
// of core 1's two SRAMs is free and independent in each copy, so core 1 runs anything in
// either copy. The claim: core 0 is the same in both copies, except through the channels
// it is meant to share with core 1:
//   - the peer FIFOs (the byte and "empty" core 0 reads from p10, "full" of p01),
//   - the launcher (busy, fire and its hart, pin and value: core 1 may arm and reselect it),
//   - the pins (the wired AND is outside: both copies see the same uio_in),
//   - the general outputs and the launcher reference, which core 1 may write; but a write
//     of core 0 always lands (the clock after it, gpo and the reference are core 0's
//     value in both copies), and so does a launcher arm of core 0 (the reservation taken
//     is core 0's in both copies),
//   - the delay line registers (branch int5 part D1), which core 1 may write and core 0
//     reads with dlyr: the byte core 0's read port shows is assumed equal; a write of core
//     0 always lands (the clock after it, that register is the same in both copies).
// The shift unit of core 0 (int7, src/pe_pblock.v) is not a channel: core 1 has no unit and no
// way to reach this one (its pbread/pbwrite do nothing), so the unit's pins, FIFOs, configuration,
// engine and owner are asserted equal too.
// The channels are assumed equal; everything else of core 0 is asserted equal: the slot,
// the instruction register, both harts' registers and pin registers, the register file
// and its late load write, the requests to its program SRAM, its shared SRAM (hart, host
// and line-unit side) and the capture SRAM, its FIFO counts, the capture and the line
// units.
module pe_coreiso_props (
    input wire        clk,
    input wire        rst_n,
    input wire        ena,
    input wire [7:0]  ui_in,
    input wire [7:0]  uio_in,
    input wire [15:0] d_prog0,
    input wire [15:0] d_shm0,
    input wire [15:0] d_cap,
    // Read data of core 1's program and shared SRAMs, free and different in each copy.
    input wire [15:0] d_prog1_a,
    input wire [15:0] d_prog1_b,
    input wire [15:0] d_shm1_a,
    input wire [15:0] d_shm1_b
);

  wire [7:0] uo_a, uio_out_a, uio_oe_a, uo_b, uio_out_b, uio_oe_b;
  tt_um_taehyun9999_protocol_emulator a (
      .ui_in(ui_in), .uo_out(uo_a), .uio_in(uio_in), .uio_out(uio_out_a), .uio_oe(uio_oe_a),
      .ena(ena), .clk(clk), .rst_n(rst_n));
  tt_um_taehyun9999_protocol_emulator b (
      .ui_in(ui_in), .uo_out(uo_b), .uio_in(uio_in), .uio_out(uio_out_b), .uio_oe(uio_oe_b),
      .ena(ena), .clk(clk), .rst_n(rst_n));

  // Internal nets, connected by run_formal_coreiso.sh ("cprobe NAME NET": wires NAME_a and
  // NAME_b to a.NET and b.NET).
  // Internal nets, connected by run_formal_coreiso.sh: each "cprobe NAME WIDTH NET" line
  // makes wires NAME_a and NAME_b connected to a.NET and b.NET.
  // cprobe rsti 1 rst_s
  // cprobe slot 1 u_core.slot
  // cprobe ins 16 u_core.ins
  // cprobe h0pc 10 u_core.u_hart0.pc
  // cprobe h0lr 10 u_core.u_hart0.lr
  // cprobe h0tmr 16 u_core.u_hart0.tmr
  // cprobe h0per 16 u_core.u_hart0.per
  // cprobe h0crc 16 u_core.u_hart0.crc
  // cprobe h0poly 16 u_core.u_hart0.poly
  // cprobe h0frozen 1 u_core.u_hart0.frozen
  // cprobe h0z 1 u_core.u_hart0.z
  // cprobe h0c 1 u_core.u_hart0.c
  // cprobe h0halted 1 u_core.u_hart0.halted
  // cprobe h0late 1 u_core.u_hart0.late
  // cprobe h0psc 3 u_core.u_hart0.psc
  // cprobe h0pre 7 u_core.u_hart0.pre
  // cprobe h1pc 10 u_core.u_hart1.pc
  // cprobe h1lr 10 u_core.u_hart1.lr
  // cprobe h1tmr 16 u_core.u_hart1.tmr
  // cprobe h1per 16 u_core.u_hart1.per
  // cprobe h1crc 16 u_core.u_hart1.crc
  // cprobe h1poly 16 u_core.u_hart1.poly
  // cprobe h1frozen 1 u_core.u_hart1.frozen
  // cprobe h1z 1 u_core.u_hart1.z
  // cprobe h1c 1 u_core.u_hart1.c
  // cprobe h1halted 1 u_core.u_hart1.halted
  // cprobe h1late 1 u_core.u_hart1.late
  // cprobe h1psc 3 u_core.u_hart1.psc
  // cprobe h1pre 7 u_core.u_hart1.pre
  // cprobe out0_q 8 u_core.out0_q
  // cprobe oe0_q 8 u_core.oe0_q
  // cprobe out1_q 8 u_core.out1_q
  // cprobe oe1_q 8 u_core.oe1_q
  // cprobe rf 128 u_core.u_rf.flat
  // cprobe ldwp 1 u_core.ldw_pend
  // cprobe ldwa 4 u_core.ldw_addr
  // cprobe pg_addr 10 u_prog.u_sram.A_ADDR
  // cprobe pg_men 1 u_prog.u_sram.A_MEN
  // cprobe pg_wen 1 u_prog.u_sram.A_WEN
  // cprobe pg_din 16 u_prog.u_sram.A_DIN
  // cprobe pg_bm 16 u_prog.u_sram.A_BM
  // cprobe sh_addr 9 u_shm.u_sram.u_sram.A_ADDR
  // cprobe sh_men 1 u_shm.u_sram.u_sram.A_MEN
  // cprobe sh_wen 1 u_shm.u_sram.u_sram.A_WEN
  // cprobe sh_din 16 u_shm.u_sram.u_sram.A_DIN
  // cprobe sh_bm 16 u_shm.u_sram.u_sram.A_BM
  // cprobe cp_addr 9 u_capmem.u_sram.A_ADDR
  // cprobe cp_men 1 u_capmem.u_sram.A_MEN
  // cprobe cp_wen 1 u_capmem.u_sram.A_WEN
  // cprobe cp_din 16 u_capmem.u_sram.A_DIN
  // cprobe cp_bm 16 u_capmem.u_sram.A_BM
  // cprobe incnt 3 in_count
  // cprobe outcnt 3 out_count
  // cprobe ebusy 1 tx_busy
  // cprobe rxown 1 rx_own
  // cprobe cstate 2 cap_state
  // cprobe ccount 10 cap_count
  // cprobe dmreq 1 dm_req
  // cprobe dmgnt 1 dm_gnt
  // cprobe gpowe0 1 u_core.gpo_we
  // cprobe selwe0 1 u_core.sel_we
  // cprobe arm0 1 pel_arm0
  // cprobe gpo 6 u_core.gpo
  // cprobe refp 3 u_core.pel_ref_pin
  // cprobe refo 1 u_core.pel_ref_pol
  // cprobe rvh 2 u_pel.fire_hart
  // cprobe rvp 3 u_pel.fire_pin
  // cprobe rvv 1 u_pel.fire_val
  // cprobe rvpend 1 u_pel.pend
  // cprobe c_p10d 8 p10_rdata
  // cprobe c_p10e 1 p10_empty
  // cprobe c_p01f 1 p01_full
  // cprobe c_pbusy 1 pel_busy
  // cprobe c_fire 1 pel_fire
  // cprobe c_fh 2 pel_fire_hart
  // cprobe c_fp 3 pel_fire_pin
  // cprobe c_fv 1 pel_fire_val
  // cprobe c_dlyrd 8 dly_rdata0
  // cprobe dlywe0 1 dly_we0
  // cprobe dlysel0 3 dly_sel0
  // cprobe dlyen 8 u_dly.en_q
  // cprobe dlytap 48 u_dly.tap_q
  // cprobe suout 8 su_out
  // cprobe suoe 8 su_oe
  // cprobe suown 2 su_owner
  // cprobe suctrl 8 u_pblock.ctrl
  // cprobe supins 8 u_pblock.pins
  // cprobe supin2 8 u_pblock.pin2
  // cprobe sutq0 15 u_pblock.tq0
  // cprobe sutq1 15 u_pblock.tq1
  // cprobe sutcnt 2 u_pblock.tcnt
  // cprobe surqv 128 u_pblock.rqv
  // cprobe surqc 5 u_pblock.rqc
  // cprobe suact 1 u_pblock.act
  // cprobe sucur 4 u_pblock.cur
  // cprobe suucnt 9 u_pblock.ucnt
  // cprobe suund 1 u_pblock.under
  // cprobe suovr 1 u_pblock.over
  // cprobe sulost 1 u_pblock.lost
  // cprobe suserr 1 u_pblock.serr
  wire [0:0] rsti_a, rsti_b;   // the reset the blocks see (reset synchronizer of src/project.v)
  wire [0:0] slot_a, slot_b;
  wire [15:0] ins_a, ins_b;
  wire [9:0] h0pc_a, h0pc_b;
  wire [9:0] h0lr_a, h0lr_b;
  wire [15:0] h0tmr_a, h0tmr_b;
  wire [15:0] h0per_a, h0per_b;
  wire [15:0] h0crc_a, h0crc_b;
  wire [15:0] h0poly_a, h0poly_b;
  wire [0:0] h0frozen_a, h0frozen_b;
  wire [0:0] h0z_a, h0z_b;
  wire [0:0] h0c_a, h0c_b;
  wire [0:0] h0halted_a, h0halted_b;
  wire [0:0] h0late_a, h0late_b;
  wire [2:0] h0psc_a, h0psc_b;
  wire [6:0] h0pre_a, h0pre_b;
  wire [9:0] h1pc_a, h1pc_b;
  wire [9:0] h1lr_a, h1lr_b;
  wire [15:0] h1tmr_a, h1tmr_b;
  wire [15:0] h1per_a, h1per_b;
  wire [15:0] h1crc_a, h1crc_b;
  wire [15:0] h1poly_a, h1poly_b;
  wire [0:0] h1frozen_a, h1frozen_b;
  wire [0:0] h1z_a, h1z_b;
  wire [0:0] h1c_a, h1c_b;
  wire [0:0] h1halted_a, h1halted_b;
  wire [0:0] h1late_a, h1late_b;
  wire [2:0] h1psc_a, h1psc_b;
  wire [6:0] h1pre_a, h1pre_b;
  wire [7:0] out0_q_a, out0_q_b;
  wire [7:0] oe0_q_a, oe0_q_b;
  wire [7:0] out1_q_a, out1_q_b;
  wire [7:0] oe1_q_a, oe1_q_b;
  wire [127:0] rf_a, rf_b;
  wire [0:0] ldwp_a, ldwp_b;
  wire [3:0] ldwa_a, ldwa_b;
  wire [9:0] pg_addr_a, pg_addr_b;
  wire [0:0] pg_men_a, pg_men_b;
  wire [0:0] pg_wen_a, pg_wen_b;
  wire [15:0] pg_din_a, pg_din_b;
  wire [15:0] pg_bm_a, pg_bm_b;
  wire [8:0] sh_addr_a, sh_addr_b;
  wire [0:0] sh_men_a, sh_men_b;
  wire [0:0] sh_wen_a, sh_wen_b;
  wire [15:0] sh_din_a, sh_din_b;
  wire [15:0] sh_bm_a, sh_bm_b;
  wire [8:0] cp_addr_a, cp_addr_b;
  wire [0:0] cp_men_a, cp_men_b;
  wire [0:0] cp_wen_a, cp_wen_b;
  wire [15:0] cp_din_a, cp_din_b;
  wire [15:0] cp_bm_a, cp_bm_b;
  wire [2:0] incnt_a, incnt_b;
  wire [2:0] outcnt_a, outcnt_b;
  wire [0:0] ebusy_a, ebusy_b;
  wire [0:0] rxown_a, rxown_b;
  wire [1:0] cstate_a, cstate_b;
  wire [9:0] ccount_a, ccount_b;
  wire [0:0] dmreq_a, dmreq_b;
  wire [0:0] dmgnt_a, dmgnt_b;
  wire [0:0] gpowe0_a, gpowe0_b;
  wire [0:0] selwe0_a, selwe0_b;
  wire [0:0] arm0_a, arm0_b;
  wire [5:0] gpo_a, gpo_b;
  wire [2:0] refp_a, refp_b;
  wire [0:0] refo_a, refo_b;
  wire [1:0] rvh_a, rvh_b;
  wire [2:0] rvp_a, rvp_b;
  wire [0:0] rvv_a, rvv_b;
  wire [0:0] rvpend_a, rvpend_b;
  wire [7:0] c_p10d_a, c_p10d_b;
  wire [0:0] c_p10e_a, c_p10e_b;
  wire [0:0] c_p01f_a, c_p01f_b;
  wire [0:0] c_pbusy_a, c_pbusy_b;
  wire [0:0] c_fire_a, c_fire_b;
  wire [1:0] c_fh_a, c_fh_b;
  wire [2:0] c_fp_a, c_fp_b;
  wire [0:0] c_fv_a, c_fv_b;
  wire [7:0] c_dlyrd_a, c_dlyrd_b;
  wire [0:0] dlywe0_a, dlywe0_b;
  wire [2:0] dlysel0_a, dlysel0_b;
  wire [7:0] dlyen_a, dlyen_b;
  wire [47:0] dlytap_a, dlytap_b;
  wire [7:0] suout_a, suout_b, suoe_a, suoe_b, suctrl_a, suctrl_b, supins_a, supins_b;
  wire [7:0] supin2_a, supin2_b;
  // the RX FIFO entries and count of pe_pblock (depth `PE_SU_RXD of src/pe_pblock.v; two before B6)
  wire [8*`PE_SU_RXD-1:0] surqv_a, surqv_b;
  wire [$clog2(`PE_SU_RXD+1)-1:0] surqc_a, surqc_b;
  wire [1:0] suown_a, suown_b;
  wire [0:0] suact_a, suact_b;
  wire [14:0] sutq0_a, sutq0_b, sutq1_a, sutq1_b;
  wire [1:0] sutcnt_a, sutcnt_b;
  wire [3:0] sucur_a, sucur_b;
  wire [0:0] suund_a, suund_b, suovr_a, suovr_b, sulost_a, sulost_b, suserr_a, suserr_b;
  wire [8:0] suucnt_a, suucnt_b;

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // Channels shared with core 1 on purpose.
  always @(*) assume (c_p10d_a == c_p10d_b && c_p10e_a == c_p10e_b && c_p01f_a == c_p01f_b && c_pbusy_a == c_pbusy_b && c_fire_a == c_fire_b && c_fh_a == c_fh_b && c_fp_a == c_fp_b && c_fv_a == c_fv_b);
  always @(*) assume (c_dlyrd_a == c_dlyrd_b);

  reg gpowe_q, selwe_q, arm0_q, dlywe_q;
  reg [2:0] dlysel_q;
  always @(posedge clk) begin
    dlywe_q  <= dlywe0_a;
    dlysel_q <= dlysel0_a;
    gpowe_q <= gpowe0_a;
    selwe_q <= selwe0_a;
    arm0_q  <= arm0_a;
  end

  always @(*) begin
    if (rsti_a && rsti_b && !init) begin
      assert (slot_a == slot_b);
      assert (ins_a == ins_b);
      assert (h0pc_a == h0pc_b);
      assert (h0lr_a == h0lr_b);
      assert (h0tmr_a == h0tmr_b);
      assert (h0per_a == h0per_b);
      assert (h0crc_a == h0crc_b);
      assert (h0poly_a == h0poly_b);
      assert (h0frozen_a == h0frozen_b);
      assert (h0z_a == h0z_b);
      assert (h0c_a == h0c_b);
      assert (h0halted_a == h0halted_b);
      assert (h0late_a == h0late_b);
      assert (h0psc_a == h0psc_b);
      assert (h0pre_a == h0pre_b);
      assert (h1pc_a == h1pc_b);
      assert (h1lr_a == h1lr_b);
      assert (h1tmr_a == h1tmr_b);
      assert (h1per_a == h1per_b);
      assert (h1crc_a == h1crc_b);
      assert (h1poly_a == h1poly_b);
      assert (h1frozen_a == h1frozen_b);
      assert (h1z_a == h1z_b);
      assert (h1c_a == h1c_b);
      assert (h1halted_a == h1halted_b);
      assert (h1late_a == h1late_b);
      assert (h1psc_a == h1psc_b);
      assert (h1pre_a == h1pre_b);
      assert (out0_q_a == out0_q_b);
      assert (oe0_q_a == oe0_q_b);
      assert (out1_q_a == out1_q_b);
      assert (oe1_q_a == oe1_q_b);
      assert (rf_a == rf_b);
      assert (ldwp_a == ldwp_b);
      assert (ldwa_a == ldwa_b);
      assert (pg_addr_a == pg_addr_b);
      assert (pg_men_a == pg_men_b);
      assert (pg_wen_a == pg_wen_b);
      assert (pg_din_a == pg_din_b);
      assert (pg_bm_a == pg_bm_b);
      assert (sh_addr_a == sh_addr_b);
      assert (sh_men_a == sh_men_b);
      assert (sh_wen_a == sh_wen_b);
      assert (sh_din_a == sh_din_b);
      assert (sh_bm_a == sh_bm_b);
      assert (cp_addr_a == cp_addr_b);
      assert (cp_men_a == cp_men_b);
      assert (cp_wen_a == cp_wen_b);
      assert (cp_din_a == cp_din_b);
      assert (cp_bm_a == cp_bm_b);
      assert (incnt_a == incnt_b);
      assert (outcnt_a == outcnt_b);
      assert (ebusy_a == ebusy_b);
      assert (rxown_a == rxown_b);
      assert (cstate_a == cstate_b);
      assert (ccount_a == ccount_b);
      assert (dmreq_a == dmreq_b);
      assert (dmgnt_a == dmgnt_b);
      assert (gpowe0_a == gpowe0_b);
      assert (selwe0_a == selwe0_b);
      assert (arm0_a == arm0_b);
      // Core 0's writes of the shared registers and its launcher arm always land.
      if (gpowe_q) assert (gpo_a == gpo_b);
      if (selwe_q) assert (refp_a == refp_b && refo_a == refo_b);
      if (arm0_q) assert (rvh_a == rvh_b && rvp_a == rvp_b && rvv_a == rvv_b && rvpend_a == rvpend_b);
      // Delay line registers: core 0 asks the same in both copies, and its write lands.
      assert (dlywe0_a == dlywe0_b);
      if (dlywe0_a) assert (dlysel0_a == dlysel0_b);
      if (dlywe_q) assert (dlyen_a[dlysel_q] == dlyen_b[dlysel_q] &&
                           dlytap_a[6*dlysel_q+:6] == dlytap_b[6*dlysel_q+:6]);
      // Shift unit of core 0 (int7): the same in both copies, whatever core 1 runs.
      assert (suout_a == suout_b && suoe_a == suoe_b && suown_a == suown_b);
      assert (suctrl_a == suctrl_b && supins_a == supins_b && supin2_a == supin2_b);
      assert (sutq0_a == sutq0_b && sutq1_a == sutq1_b && sutcnt_a == sutcnt_b);
      assert (surqv_a == surqv_b && surqc_a == surqc_b);
      assert (suact_a == suact_b && sucur_a == sucur_b && suucnt_a == suucnt_b);
      assert (suund_a == suund_b && suovr_a == suovr_b && sulost_a == sulost_b && suserr_a == suserr_b);
    end
  end

  // Vacuity control (REACH), expected to FAIL: core 1 does behave differently in the two
  // copies. The probe is connected in every run, the claim exists only with REACH.
  wire [9:0] c1pc_a, c1pc_b;
  // cprobe c1pc 10 u_core1.u_hart0.pc
`ifdef REACH
  always @(*) if (rsti_a && rsti_b && !init) assert (c1pc_a == c1pc_b);
`endif

endmodule
