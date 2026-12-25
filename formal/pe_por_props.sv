// 칩 최상위에서 전원 직후(START 전)와 멈춘 hart 가 칩 밖으로 부작용을 내지 않음을 증명하는 성질
`default_nettype none

// Power-on and stopped-hart safety of the whole chip, with no assumption on the inputs
// (ui_in, uio_in and the read data of the program memory are free in every cycle) other
// than starting in reset.
//
// A hart acts only through these channels (all gated by exec in src/pe_core.v):
//   its own state:   register file bytes {slot, rd}, its pe_hart_regs (pc, lr, tmr, per,
//                    frozen, z, c, halted, late, crc, poly, psc, pre), its pin output and enable
//                    registers (outN_q, oeN_q; uio_out/uio_oe are their wired AND)
//   shared outputs:  gpo (uo_out[7:2]), pel_ref (pin, polarity, pelsel.oe)
//   strobes:         in_pop, out_push, dm_we (data memory and frame buffer), rx_arm,
//                    tx_start, cap_arm, cap_stop, pel_arm
// The strobes are also checked where they arrive in the top level ("sinks"), so a wiring
// path around the core is caught. The one effect not gated by exec is a PEL fire: it
// carries out a launch armed earlier (pel_arm is gated by exec) in the output register of
// the hart that armed it, so STOP allows it, and POR shows that no reservation exists
// before START.
//
// POR  From a chip reset until the host sends a CTRL byte with a run bit set (START), and
//      whatever the program memory holds: the run bits stay 0, no strobe fires, no request
//      reaches a block unless the host made it, both harts and the register file keep their
//      reset values (pc1 = START1 at the last soft reset, set by the host), uio_out =
//      uio_oe = 0, uo_out[7:1] = 0, and the launcher holds no reservation.
// STOP At any time: the run bits change only by a host CTRL byte; a hart that may not act
//      in a cycle (not its slot, run bit 0, halted, or soft reset) keeps its state and its
//      pin registers (but for the one bit of a PEL fire it armed), or takes the clear values
//      on a soft reset; in a cycle where neither hart acts no strobe fires, no request
//      reaches a block unless the host made it, uio_oe (but at the pin of a PEL fire armed with
//      pelsel.oe, v2), gpo and pel_ref keep their values
//      (0 after a soft reset), uio_out keeps its value except at the pin of a PEL fire (and
//      after a soft reset is 1 only where the pad drove high: the staged move below), a pad
//      that was in the staged state moves to the wired AND, and uo_out[1] (core data
//      ready) does not rise. A soft reset
//      also stops the line units at once: in the next clock no unit is busy and
//      uo_out[6] = uo_out[7] (both low), and uio_oe[1:0] = 0.
// PAD  At any time (docs/dual_role.md, Pad timing): no pad changes its output and its
//      enable bit at one edge, except from (enable 0, output 1) to (enable 1, output 0);
//      a driven pad shows exactly the wired AND of the two harts' pin registers (enabled
//      by one of them, high only if one drives high and none low); a released pad with
//      output 1 (the staged state) lasts one clock.
// DLY  The delay lines of P0 to P3 (branch int5 part D1, docs/dly.md): before START the
//      eight registers are 0 and no line delays (reset leaves every line bypassed); a
//      dlyw strobe is a hart's strobe like the others; in a cycle after one where no hart
//      acted the registers keep their values, 0 after a soft reset; a line delays only if
//      its register had the enable bit one clock before, and none does in the clock after
//      a soft reset. (The proof reads the taps as wires, so uio_out and uio_oe are the pad
//      registers whatever the lines select, and the calibration never comes in range:
//      the claims about the line select are about the registers and the soft reset.)
// LINE The receive arm and the frame start that the Protocol Block takes (rx_arm, line_go)
//      are sinks: only a host command or a running hart reaches them.
// TICK The fractional tick generators, one per hart (src/pe_tickgen.v, int6): before START
//      all four hold their reset values (stopped, N = k = M = 0, no pending tick, late flag
//      clear); a generator whose hart could not run in a clock (run bit 0 or halted) keeps
//      its state across that clock, and takes the reset values after a soft reset. (It
//      counts in every clock while its hart may run, not only in the hart's slot, so the
//      claim is about the run bit and the halt, not about acting.)
// MBIST Until the host sends the configuration byte of an MBIST command (0x48, branch int6,
//      docs/mbist.md), at the pins of all five SRAM macros: A_BIST_EN = 0 and A_BIST_MEN =
//      0, and the functional memory enable is not held (A_MEN = 1 on the program and
//      capture macros, A_MEN = the arbiter's request on the two shared SRAMs); the
//      controller is idle with no macro selected or held. So a chip whose host never uses
//      MBIST has its memories on the functional port in every clock. At any time: no hart
//      starts while a test runs (a CTRL byte then leaves the run bits 0).
// SU   The shift unit of core 0 (src/pe_pblock.v, branch int7, docs/pblock.md) is reached only by
//      pbread/pbwrite of its owner hart: su_wr and su_rd are strobes of core 0 like the others (none
//      before START, none in a clock where no hart of core 0 acts). From reset, and again
//      after every soft reset, until the owner writes its CTRL register the unit's CTRL is 0
//      and it drives no pin (enable 0; its output bit may be 1 in the clock after a soft
//      reset only, with the enable 0). Its pin flip-flops are one more driver of the pads'
//      wired AND (PAD), taken by the pad registers at the next edge (none in a soft reset
//      clock). The unit runs on its own once started, like a line unit: the STOP claim that
//      the pads keep their values in a clock where no hart acts holds when the unit's drive
//      did not change either.
// uo_out[0] (MISO) is the host's own protocol and is not asserted.
module pe_por_props (
    input wire       clk,
    input wire       rst_n,
    input wire       ena,
    input wire [7:0] ui_in,
    input wire [7:0] uio_in
);

  wire [7:0] uo_out, uio_out, uio_oe;

  tt_um_taehyun9999_protocol_emulator dut (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(ena), .clk(clk), .rst_n(rst_n)
  );

  // Internal nets of dut. run_formal_por.sh turns every "probe" line into a Yosys
  // "connect -set <wire> <net>" after flatten (Yosys reads no hierarchical references,
  // and connect takes one net, so groups are put together in Verilog below).
  // probe rst_i      dut.rst_s
  // probe run        dut.run
  // probe soft_rst   dut.soft_rst
  // probe start1     dut.start1
  // probe halted     dut.halted
  // probe core_slot  dut.u_core.slot
  // probe core1_slot dut.u_core1.slot
  // probe h0_pc      dut.u_core.u_hart0.pc
  // probe h0_lr      dut.u_core.u_hart0.lr
  // probe h0_tmr     dut.u_core.u_hart0.tmr
  // probe h0_per     dut.u_core.u_hart0.per
  // probe h0_frz     dut.u_core.u_hart0.frozen
  // probe h0_z       dut.u_core.u_hart0.z
  // probe h0_c       dut.u_core.u_hart0.c
  // probe h0_hlt     dut.u_core.u_hart0.halted
  // probe h0_late    dut.u_core.u_hart0.late
  // probe h0_crc     dut.u_core.u_hart0.crc
  // probe h0_poly    dut.u_core.u_hart0.poly
  // probe h0_psc     dut.u_core.u_hart0.psc
  // probe h0_pre     dut.u_core.u_hart0.pre
  // probe h1_pc      dut.u_core.u_hart1.pc
  // probe h1_lr      dut.u_core.u_hart1.lr
  // probe h1_tmr     dut.u_core.u_hart1.tmr
  // probe h1_per     dut.u_core.u_hart1.per
  // probe h1_frz     dut.u_core.u_hart1.frozen
  // probe h1_z       dut.u_core.u_hart1.z
  // probe h1_c       dut.u_core.u_hart1.c
  // probe h1_hlt     dut.u_core.u_hart1.halted
  // probe h1_late    dut.u_core.u_hart1.late
  // probe h1_crc     dut.u_core.u_hart1.crc
  // probe h1_poly    dut.u_core.u_hart1.poly
  // probe h1_psc     dut.u_core.u_hart1.psc
  // probe h1_pre     dut.u_core.u_hart1.pre
  // probe h0_out     dut.u_core.out0_q
  // probe h0_oe      dut.u_core.oe0_q
  // probe h1_out     dut.u_core.out1_q
  // probe h1_oe      dut.u_core.oe1_q
  // probe rf         dut.u_core.u_rf.flat
  // probe s_in_pop   dut.in_pop
  // probe s_out_push dut.out_push
  // probe s_dm_we    dut.dm_we
  // probe s_rx_arm   dut.core_rx_arm
  // probe s_eth_tx   dut.core_eth_start
  // probe s_cap_arm  dut.core_arm
  // probe s_cap_stop dut.core_stop
  // probe s_pel_arm  dut.pel_arm0
  // probe gpo        dut.gpo
  // probe ref_pin    dut.pel_ref_pin
  // probe ref_pol    dut.pel_ref_pol
  // probe ref_oe     dut.pel_ref_oe
  // probe k_dmem_we  dut.shm_hwe
  // probe start3     dut.start3
  // probe h2_pc     dut.u_core1.u_hart0.pc
  // probe h2_lr     dut.u_core1.u_hart0.lr
  // probe h2_tmr    dut.u_core1.u_hart0.tmr
  // probe h2_per    dut.u_core1.u_hart0.per
  // probe h2_frz    dut.u_core1.u_hart0.frozen
  // probe h2_z      dut.u_core1.u_hart0.z
  // probe h2_c      dut.u_core1.u_hart0.c
  // probe h2_hlt    dut.u_core1.u_hart0.halted
  // probe h2_late   dut.u_core1.u_hart0.late
  // probe h2_crc    dut.u_core1.u_hart0.crc
  // probe h2_poly   dut.u_core1.u_hart0.poly
  // probe h2_psc    dut.u_core1.u_hart0.psc
  // probe h2_pre    dut.u_core1.u_hart0.pre
  // probe h3_pc     dut.u_core1.u_hart1.pc
  // probe h3_lr     dut.u_core1.u_hart1.lr
  // probe h3_tmr    dut.u_core1.u_hart1.tmr
  // probe h3_per    dut.u_core1.u_hart1.per
  // probe h3_frz    dut.u_core1.u_hart1.frozen
  // probe h3_z      dut.u_core1.u_hart1.z
  // probe h3_c      dut.u_core1.u_hart1.c
  // probe h3_hlt    dut.u_core1.u_hart1.halted
  // probe h3_late   dut.u_core1.u_hart1.late
  // probe h3_crc    dut.u_core1.u_hart1.crc
  // probe h3_poly   dut.u_core1.u_hart1.poly
  // probe h3_psc    dut.u_core1.u_hart1.psc
  // probe h3_pre    dut.u_core1.u_hart1.pre
  // probe h2_out     dut.u_core1.out0_q
  // probe h2_oe      dut.u_core1.oe0_q
  // probe h3_out     dut.u_core1.out1_q
  // probe h3_oe      dut.u_core1.oe1_q
  // probe rf1        dut.u_core1.u_rf.flat
  // probe ldw1_pend  dut.u_core1.ldw_pend
  // probe ldw1_addr  dut.u_core1.ldw_addr
  // probe s_in_pop1  dut.in_pop1
  // probe s_out_psh1 dut.out_push1
  // probe s_dm_req1  dut.dm_req1
  // probe s_pel_arm1 dut.pel_arm1
  // probe s_p01_push dut.p01_push
  // probe s_p01_pop  dut.p01_pop
  // probe s_p10_push dut.p10_push
  // probe s_p10_pop  dut.p10_pop
  // probe c1_gpo_we  dut.c1_gpo_we
  // probe c1_sel_we  dut.c1_sel_we
  // probe ldw_pend   dut.u_core.ldw_pend
  // probe ldw_addr   dut.u_core.ldw_addr
  // probe k_fb_we    dut.fb_we
  // probe k_cap_arm  dut.u_capture.arm
  // probe k_host_arm dut.host_arm
  // probe k_cap_stop dut.u_capture.stop
  // probe k_host_stp dut.host_stop
  // probe k_rx_req   dut.rx_arm_req
  // probe k_tx_req   dut.tx_start
  // probe k_line_arm dut.rx_arm
  // probe k_line_go  dut.line_go
  // probe pel_fire   dut.pel_fire
  // probe fire_hart  dut.pel_fire_hart
  // probe fire_pin   dut.pel_fire_pin
  // probe fire_val   dut.pel_fire_val
  // probe fire_oe    dut.pel_fire_oe
  // probe pel_pend   dut.u_pel.pend
  // probe arm_acc    dut.u_pel.arm_acc
  // probe tx_busy   dut.tx_busy
  // probe host_sel   dut.u_host.selected
  // probe host_bv    dut.u_host.byte_valid
  // probe host_state dut.u_host.state
  // probe host_rx    dut.u_host.rx_byte
  // probe dly_en     dut.u_dly.en_q
  // probe dly_tap    dut.u_dly.tap_q
  // probe dly_on     dut.u_dly.on_q
  // probe s_dly_we0  dut.dly_we0
  // probe s_dly_we1  dut.dly_we1
  // probe dbg_step   dut.u_dbg.step
  // probe dbg_step2  dut.u_dbg.step2
  // probe dbg_injv   dut.u_dbg.inj_v
  // probe dbg_we     dut.dbg_we
  // probe inj_x0     dut.u_core.inj_x
  // probe inj_x1     dut.u_core1.inj_x
  // probe hpc0_v     dut.u_core.hp_v
  // probe hpc1_v     dut.u_core1.hp_v
  // probe g0_n      dut.u_core.g_tg.u_tg0.n
  // probe g0_cnt    dut.u_core.g_tg.u_tg0.cnt
  // probe g0_k      dut.u_core.g_tg.u_tg0.k
  // probe g0_m      dut.u_core.g_tg.u_tg0.m
  // probe g0_acc    dut.u_core.g_tg.u_tg0.acc
  // probe g0_last   dut.u_core.g_tg.u_tg0.last
  // probe g0_xc     dut.u_core.g_tg.u_tg0.xc
  // probe g0_pend   dut.u_core.g_tg.u_tg0.pend
  // probe g0_late   dut.u_core.g_tg.u_tg0.late
  // probe g1_n      dut.u_core.g_tg.u_tg1.n
  // probe g1_cnt    dut.u_core.g_tg.u_tg1.cnt
  // probe g1_k      dut.u_core.g_tg.u_tg1.k
  // probe g1_m      dut.u_core.g_tg.u_tg1.m
  // probe g1_acc    dut.u_core.g_tg.u_tg1.acc
  // probe g1_last   dut.u_core.g_tg.u_tg1.last
  // probe g1_xc     dut.u_core.g_tg.u_tg1.xc
  // probe g1_pend   dut.u_core.g_tg.u_tg1.pend
  // probe g1_late   dut.u_core.g_tg.u_tg1.late
  // probe g2_n      dut.u_core1.g_tg.u_tg0.n
  // probe g2_cnt    dut.u_core1.g_tg.u_tg0.cnt
  // probe g2_k      dut.u_core1.g_tg.u_tg0.k
  // probe g2_m      dut.u_core1.g_tg.u_tg0.m
  // probe g2_acc    dut.u_core1.g_tg.u_tg0.acc
  // probe g2_last   dut.u_core1.g_tg.u_tg0.last
  // probe g2_xc     dut.u_core1.g_tg.u_tg0.xc
  // probe g2_pend   dut.u_core1.g_tg.u_tg0.pend
  // probe g2_late   dut.u_core1.g_tg.u_tg0.late
  // probe g3_n      dut.u_core1.g_tg.u_tg1.n
  // probe g3_cnt    dut.u_core1.g_tg.u_tg1.cnt
  // probe g3_k      dut.u_core1.g_tg.u_tg1.k
  // probe g3_m      dut.u_core1.g_tg.u_tg1.m
  // probe g3_acc    dut.u_core1.g_tg.u_tg1.acc
  // probe g3_last   dut.u_core1.g_tg.u_tg1.last
  // probe g3_xc     dut.u_core1.g_tg.u_tg1.xc
  // probe g3_pend   dut.u_core1.g_tg.u_tg1.pend
  // probe g3_late   dut.u_core1.g_tg.u_tg1.late
  // probe mb_en      dut.mb_en
  // probe mb_hold    dut.mb_hold
  // probe mb_busy    dut.mb_busy
  // probe m0_ben     dut.u_prog.u_sram.A_BIST_EN
  // probe m1_ben     dut.u_shm.u_sram.u_sram.A_BIST_EN
  // probe m2_ben     dut.u_capmem.u_sram.A_BIST_EN
  // probe m3_ben     dut.u_prog1.u_sram.A_BIST_EN
  // probe m4_ben     dut.u_shm1.u_sram.u_sram.A_BIST_EN
  // probe m0_bmen    dut.u_prog.u_sram.A_BIST_MEN
  // probe m1_bmen    dut.u_shm.u_sram.u_sram.A_BIST_MEN
  // probe m2_bmen    dut.u_capmem.u_sram.A_BIST_MEN
  // probe m3_bmen    dut.u_prog1.u_sram.A_BIST_MEN
  // probe m4_bmen    dut.u_shm1.u_sram.u_sram.A_BIST_MEN
  // probe m0_men     dut.u_prog.u_sram.A_MEN
  // probe m1_men     dut.u_shm.u_sram.u_sram.A_MEN
  // probe m2_men     dut.u_capmem.u_sram.A_MEN
  // probe m3_men     dut.u_prog1.u_sram.A_MEN
  // probe m4_men     dut.u_shm1.u_sram.u_sram.A_MEN
  // probe shm_req    dut.u_shm.s_men
  // probe shm1_req   dut.u_shm1.s_men
  // probe su_oe      dut.su_oe
  // probe su_out     dut.su_out
  // probe s_su_wr    dut.su_wr
  // probe s_su_rd    dut.su_rd
  // probe su_sel     dut.su_sel
  // probe su_ctrl    dut.u_pblock.ctrl
  // probe su_wd      dut.dm_wdata
  // probe su_clkc    dut.u_pblock.clkc
  // probe su_x       dut.u_pblock.pin_x
  // probe su_xp      dut.u_pblock.xpend
  // probe pad_x      dut.u_core.u_pad.pin_x
  // probe pad_xp     dut.u_core.u_pad.xpend
  // probe su_hmf     dut.u_pblock.hm_f
  // probe su1_oe     dut.su1_oe
  // probe su1_out    dut.su1_out
  // probe s_su1_wr   dut.su1_wr
  // probe s_su1_rd   dut.su1_rd
  // probe su1_sel    dut.su1_sel
  // probe su1_ctrl   dut.u_pblock1.ctrl
  // probe su1_wd     dut.dm_wdata1
  // probe su1_clkc   dut.u_pblock1.clkc
  // probe su1_x      dut.u_pblock1.pin_x
  // probe su1_xp     dut.u_pblock1.xpend
  // probe su1_hmf    dut.u_pblock1.hm_f
  wire         rst_i;             // the reset the blocks see (reset synchronizer of src/project.v)
  wire [3:0]   run, halted;
  wire         soft_rst, core_slot, core1_slot, pel_fire, fire_val, fire_oe, pel_pend, tx_busy;
  wire [1:0]   fire_hart;
  wire [7:0]   h0_out, h0_oe, h1_out, h1_oe, h2_out, h2_oe, h3_out, h3_oe;
  wire [9:0]   start1, start3;
  wire [9:0]   h0_pc, h0_lr, h1_pc, h1_lr, h2_pc, h2_lr, h3_pc, h3_lr;
  wire [15:0]  h2_tmr, h2_per, h2_crc, h2_poly, h3_tmr, h3_per, h3_crc, h3_poly;
  wire         h2_frz, h2_z, h2_c, h2_hlt, h2_late, h3_frz, h3_z, h3_c, h3_hlt, h3_late;
  wire [2:0]   h2_psc, h3_psc;
  wire [6:0]   h2_pre, h3_pre;
  wire [127:0] rf1;
  wire         ldw1_pend, s_in_pop1, s_out_psh1, s_dm_req1, s_pel_arm1, s_p01_push, s_p01_pop;
  wire         s_p10_push, s_p10_pop, c1_gpo_we, c1_sel_we;
  wire [3:0]   ldw1_addr;
  wire [15:0]  h0_tmr, h0_per, h0_crc, h0_poly, h1_tmr, h1_per, h1_crc, h1_poly;
  wire         h0_frz, h0_z, h0_c, h0_hlt, h0_late, h1_frz, h1_z, h1_c, h1_hlt, h1_late;
  wire [2:0]   h0_psc, h1_psc;
  wire [6:0]   h0_pre, h1_pre;
  wire [127:0] rf;                // hart 0 words 0..7 in [63:0], hart 1 words 8..15 in [127:64]
  wire         s_in_pop, s_out_push, s_dm_we, s_rx_arm, s_eth_tx, s_cap_arm, s_cap_stop, s_pel_arm;
  wire         k_dmem_we, k_fb_we, k_cap_arm, k_host_arm, k_cap_stop, k_host_stp, ldw_pend;
  wire [3:0]   ldw_addr;
  wire         k_rx_req, k_tx_req, k_line_arm, k_line_go;
  wire [5:0]   gpo;
  wire [2:0]   ref_pin, fire_pin;
  wire         ref_pol, ref_oe, arm_acc;
  wire         host_sel, host_bv;
  wire [5:0]   host_state;
  wire [7:0]   host_rx;
  wire [7:0]   dly_en, dly_on;
  wire [47:0]  dly_tap;
  wire         s_dly_we0, s_dly_we1;
  wire [3:0]   dbg_step, dbg_step2;
  wire         dbg_injv, dbg_we, inj_x0, inj_x1;
  // A .h pin write (branch int6) waits one clock: it lands in the hart's pin registers in
  // the clock after the hart acted. Each core has one staging set (1ea8457): the write waits
  // in the other hart's clock, so it is hart 0's (2's) when the slot is 1 and hart 1's (3's)
  // when it is 0.
  wire         hpc0_v, hpc1_v;
  wire         hp0_v = hpc0_v && core_slot, hp1_v = hpc0_v && !core_slot;
  wire         hp2_v = hpc1_v && core1_slot, hp3_v = hpc1_v && !core1_slot;
  wire [3:0]   hp_v = {hp3_v, hp2_v, hp1_v, hp0_v};
  reg  [3:0]   hp_q;
  wire [55:0]  dly = {dly_en, dly_tap};
  // Tick generators of harts 0 to 3: {n, cnt, k, m, acc, last, xc, pend, late}.
  wire [15:0]  g0_n, g0_cnt, g1_n, g1_cnt, g2_n, g2_cnt, g3_n, g3_cnt;
  wire [11:0]  g0_k, g0_m, g0_acc, g1_k, g1_m, g1_acc, g2_k, g2_m, g2_acc, g3_k, g3_m, g3_acc;
  wire         g0_last, g0_xc, g0_pend, g0_late, g1_last, g1_xc, g1_pend, g1_late;
  wire         g2_last, g2_xc, g2_pend, g2_late, g3_last, g3_xc, g3_pend, g3_late;
  wire [71:0]  g0 = {g0_n, g0_cnt, g0_k, g0_m, g0_acc, g0_last, g0_xc, g0_pend, g0_late};
  wire [71:0]  g1 = {g1_n, g1_cnt, g1_k, g1_m, g1_acc, g1_last, g1_xc, g1_pend, g1_late};
  wire [71:0]  g2 = {g2_n, g2_cnt, g2_k, g2_m, g2_acc, g2_last, g2_xc, g2_pend, g2_late};
  wire [71:0]  g3 = {g3_n, g3_cnt, g3_k, g3_m, g3_acc, g3_last, g3_xc, g3_pend, g3_late};
  // A generator counts only while its hart may run (src/pe_core.v: run bit and not halted).
  // A generator counts while its hart's run bit or a debug step is there and it is not
  // halted; an injected tfn (debug unit) writes it whatever run and halt say. A step is one
  // tick of the hart, so its second clock (step2 in pe_dbg) moves the generator as well.
  wire [3:0]   g_stop = (~(run | dbg_step | dbg_step2) | {h3_hlt, h2_hlt, h1_hlt, h0_hlt}) &
                        ~{inj_x1 && slot, inj_x1 && !slot, inj_x0 && slot, inj_x0 && !slot};
  wire [4:0]   mb_en, mb_hold;
  wire         mb_busy, shm_req, shm1_req;
  wire         m0_ben, m1_ben, m2_ben, m3_ben, m4_ben, m0_bmen, m1_bmen, m2_bmen, m3_bmen, m4_bmen;
  wire         m0_men, m1_men, m2_men, m3_men, m4_men;
  // The macro pins, in macro number order (0 u_prog, 1 u_shm, 2 u_capmem, 3 u_prog1, 4 u_shm1).
  wire [4:0]   pin_ben  = {m4_ben, m3_ben, m2_ben, m1_ben, m0_ben};
  wire [4:0]   pin_bmen = {m4_bmen, m3_bmen, m2_bmen, m1_bmen, m0_bmen};
  wire [4:0]   pin_men  = {m4_men, m3_men, m2_men, m1_men, m0_men};
  // What the functional memory enable is when nothing holds it.
  wire [4:0]   func_men = {shm1_req, 1'b1, 1'b1, shm_req, 1'b1};

  wire [98:0] h0 = {h0_pc, h0_lr, h0_tmr, h0_per, h0_frz, h0_z, h0_c, h0_hlt, h0_late, h0_crc, h0_poly,
                    h0_psc, h0_pre};
  wire [98:0] h1 = {h1_pc, h1_lr, h1_tmr, h1_per, h1_frz, h1_z, h1_c, h1_hlt, h1_late, h1_crc, h1_poly,
                    h1_psc, h1_pre};
  wire [98:0] h2 = {h2_pc, h2_lr, h2_tmr, h2_per, h2_frz, h2_z, h2_c, h2_hlt, h2_late, h2_crc, h2_poly,
                    h2_psc, h2_pre};
  wire [98:0] h3 = {h3_pc, h3_lr, h3_tmr, h3_per, h3_frz, h3_z, h3_c, h3_hlt, h3_late, h3_crc, h3_poly,
                    h3_psc, h3_pre};
  // Strobes of core 1 (branch int5): its host FIFOs, its shared SRAM, its launcher arm,
  // the peer FIFOs from and to it, and its writes of gpo and the launcher reference.
  wire [8:0]  strobes1 = {s_in_pop1, s_out_psh1, s_dm_req1, s_pel_arm1, s_p01_pop, s_p10_push,
                          c1_gpo_we, c1_sel_we, 1'b0};
  wire [1:0]  pstrobes0 = {s_p01_push, s_p10_pop};   // core 0's peer FIFO ops
  // Shift unit (int7): its pins, the owner's access strobes, the register number and CTRL.
  wire [7:0]  su_oe, su_out, su_ctrl;
  wire [7:0]  su_wd, su_clkc, su_x, su_xp, pad_x, pad_xp;
  wire        s_su_wr, s_su_rd;
  wire        su_hmf;             // CLKC bit 1 held for the frame (ba4a7119): part of the invariant below
  wire [4:0]  su_sel;
  // The second Protocol Block (core 1, u_pblock1, ADV 0; 4a2): the same signals.
  wire [7:0]  su1_oe, su1_out, su1_ctrl, su1_wd, su1_clkc, su1_x, su1_xp;
  wire        s_su1_wr, s_su1_rd, su1_hmf;
  wire [4:0]  su1_sel;
  wire [1:0]  strobes_su1 = {s_su1_wr, s_su1_rd};
  wire [9:0]  strobes = {s_su_wr, s_su_rd, s_in_pop, s_out_push, s_dm_we, s_rx_arm, s_eth_tx,
                         s_cap_arm, s_cap_stop, s_pel_arm};
  wire [4:0]  pel_ref = {ref_pin, ref_pol, ref_oe};
  // The same requests where they arrive in the top level, minus what the host asked for:
  // a hart store asking the shared SRAM (data memory or frame buffer; the host has its own
  // port), a frame buffer store, a capture arm or stop, a receiver arm, a transmitter
  // start that the host did not command. Catches a wiring path that goes around the core
  // strobes.
  wire [5:0]  sinks = {k_dmem_we, k_fb_we, k_cap_arm && !k_host_arm,
                       k_cap_stop && !k_host_stp, k_line_arm && !k_rx_req, k_line_go && !k_tx_req};

  // Start in reset. The blocks are reset by rst_i, which the synchronizer in the top level
  // releases two clocks after rst_n, so every claim below is about the clocks in which
  // rst_i is high, and the registers of this file are reset by it as well. (async2sync
  // turns an asynchronous reset into a synchronous one: one clock after rst_n was low,
  // rst_i is low, and one clock after that the blocks hold their reset values.)
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);
  // The Protocol Block's half-clock units (CLK bit 1) stay off: this model has one clock, so it
  // cannot show a falling-edge pad change. Then every falling-edge part is 0 and the pads are
  // the rising-edge wired AND checked below; the half-clock pads are proven by
  // run_formal_pad.sh (P1 to P5) and run_formal_su_pins.sh.
  always @(*) if (s_su_wr && su_sel == 5'd3) assume (!su_wd[1]);
  always @(*) if (!init) assert (!su_clkc[1] && !su_hmf && su_x == 8'd0 && su_xp == 8'd0 && pad_x == 8'd0 && pad_xp == 8'd0);
  always @(*) if (s_su1_wr && su1_sel == 5'd3) assume (!su1_wd[1]);
  always @(*) if (!init) assert (!su1_clkc[1] && !su1_hmf && su1_x == 8'd0 && su1_xp == 8'd0);

  // Which hart owns this cycle, tracked outside the DUT (same rule as the spec).
  reg slot;
  always @(posedge clk or negedge rst_i)
    if (!rst_i) slot <= 1'b0;
    else if (soft_rst) slot <= 1'b0;
    else slot <= !slot;

  // A hart may act in a cycle only if it owns it, its run bit is set, it is not halted and
  // the cycle is not a soft reset. Derived here from the host's run bits, not from exec.
  // Debug unit (branch int6): a step counts as the run bit (a breakpoint only takes clocks
  // away), and the clock of an injected word is the hart's whatever run and halted say.
  wire act0 = !slot && (((run[0] || dbg_step[0]) && !halted[0]) || inj_x0) && !soft_rst;
  wire act1 =  slot && (((run[1] || dbg_step[1]) && !halted[1]) || inj_x0) && !soft_rst;
  // Core 1 (harts 2, 3) owns the same clocks as core 0 (one soft reset clears both slots).
  wire act2 = !slot && (((run[2] || dbg_step[2]) && !halted[2]) || inj_x1) && !soft_rst;
  wire act3 =  slot && (((run[3] || dbg_step[3]) && !halted[3]) || inj_x1) && !soft_rst;

  // The host accepts a CTRL byte (command 0x01, then this byte) in this cycle; START means
  // one with a run bit set. S_CTRL = 1 in pe_hostif.
  wire ctrl_wr   = host_sel && host_bv && (host_state == 6'd1);
  // A write to the debug unit (DBG_W) can run a hart too, so it counts as a START.
  wire start_cmd = (ctrl_wr && ((host_rx[1:0] != 2'b00) || (host_rx[4:3] != 2'b00)) && !mb_busy) ||
                   dbg_we;
  // The host's configuration byte of an MBIST command arrives in this cycle (S_MBIST = 35).
  wire mbist_wr  = host_bv && (host_state == 6'd35);

  // SU: the drive the pad registers took from the unit at the last edge (none in a soft
  // reset clock), and whether the owner wrote CTRL since reset or the last soft reset.
  reg [7:0] su_oe_p, su_out_p;
  reg       su_ctrl_seen;
  always @(posedge clk or negedge rst_i)
    if (!rst_i) begin
      su_oe_p      <= 8'd0;
      su_out_p     <= 8'd0;
      su_ctrl_seen <= 1'b0;
    end else begin
      su_oe_p  <= soft_rst ? 8'd0 : su_oe;
      su_out_p <= soft_rst ? 8'd0 : su_out;
      if (soft_rst) su_ctrl_seen <= 1'b0;
      else if (s_su_wr && su_sel == 5'd0) su_ctrl_seen <= 1'b1;
    end
  // The same for u_pblock1, whose owner is a hart of core 1.
  reg [7:0] su1_oe_p, su1_out_p;
  reg       su1_ctrl_seen;
  always @(posedge clk or negedge rst_i)
    if (!rst_i) begin
      su1_oe_p      <= 8'd0;
      su1_out_p     <= 8'd0;
      su1_ctrl_seen <= 1'b0;
    end else begin
      su1_oe_p  <= soft_rst ? 8'd0 : su1_oe;
      su1_out_p <= soft_rst ? 8'd0 : su1_out;
      if (soft_rst) su1_ctrl_seen <= 1'b0;
      else if (s_su1_wr && su1_sel == 5'd0) su1_ctrl_seen <= 1'b1;
    end

  reg started;          // a START was accepted since the last chip reset
  reg [9:0] pc1_host;   // the hart 1 start address the host gave at the last soft reset
  reg [9:0] pc3_host;   // the same for hart 3 (START3)
  reg mbist_sent;       // an MBIST configuration byte arrived since the last chip reset
  always @(posedge clk or negedge rst_i)
    if (!rst_i) begin
      started  <= 1'b0;
      pc1_host <= 10'd0;
      pc3_host <= 10'd0;
      mbist_sent <= 1'b0;
    end else begin
      if (mbist_wr) mbist_sent <= 1'b1;
      if (start_cmd) started <= 1'b1;
      if (soft_rst) pc1_host <= start1;
      if (soft_rst) pc3_host <= start3;
    end

  // Values of the previous cycle, for the "keeps its value" claims.
  reg         prev_ok = 1'b0;   // the previous cycle was out of reset
  reg  [3:0]  act_q, run_q, ctrl_run_q;
  reg  [98:0] h2_q, h3_q;
  reg [127:0] rf1_q;
  reg  [7:0]  h2_out_q, h2_oe_q, h3_out_q, h3_oe_q;
  reg  [9:0]  start3_q;
  reg         ldw1_q;
  reg  [3:0]  ldw1_addr_q;
  reg         srst_q, ctrl_q, fire_q, fire_val_q, fire_oe_q, arm_acc_q, rdy_q, ldw_q, mb_busy_q;
  reg  [1:0]  fire_hart_q;
  reg  [3:0]  ldw_addr_q;
  reg  [7:0]  h0_out_q, h0_oe_q, h1_out_q, h1_oe_q;
  reg  [9:0]  start1_q;
  reg  [98:0] h0_q, h1_q;
  reg [127:0] rf_q;
  reg  [7:0]  pout_q, poe_q;
  reg  [5:0]  gpo_q;
  reg  [4:0]  ref_q;
  reg  [2:0]  fire_pin_q;
  reg  [55:0] dly_q;
  reg  [71:0] g0_q, g1_q, g2_q, g3_q;
  reg  [3:0]  g_stop_q;
  reg  [7:0]  su_oe_pq, su_out_pq, su1_oe_pq, su1_out_pq;
  always @(posedge clk) begin
    su_oe_pq   <= su_oe_p;
    su_out_pq  <= su_out_p;
    su1_oe_pq  <= su1_oe_p;
    su1_out_pq <= su1_out_p;
    prev_ok    <= rst_i && !init;
    act_q      <= {act3, act2, act1, act0};
    hp_q       <= hp_v;
    run_q      <= run;
    ctrl_q     <= ctrl_wr;
    mb_busy_q  <= mb_busy;
    ctrl_run_q <= {host_rx[4:3], host_rx[1:0]};
    h2_q       <= h2;
    h3_q       <= h3;
    rf1_q      <= rf1;
    h2_out_q   <= h2_out;
    h2_oe_q    <= h2_oe;
    h3_out_q   <= h3_out;
    h3_oe_q    <= h3_oe;
    start3_q   <= start3;
    ldw1_q     <= ldw1_pend;
    ldw1_addr_q <= ldw1_addr;
    srst_q     <= soft_rst;
    start1_q   <= start1;
    h0_q       <= h0;
    h1_q       <= h1;
    rf_q       <= rf;
    pout_q     <= uio_out;
    poe_q      <= uio_oe;
    gpo_q      <= gpo;
    ref_q      <= pel_ref;
    fire_q     <= pel_fire;
    fire_hart_q <= fire_hart;
    h0_out_q   <= h0_out;
    h0_oe_q    <= h0_oe;
    h1_out_q   <= h1_out;
    h1_oe_q    <= h1_oe;
    fire_pin_q <= fire_pin;
    fire_val_q <= fire_val;
    fire_oe_q  <= fire_oe;
    arm_acc_q  <= arm_acc;
    rdy_q      <= uo_out[1];
    ldw_q      <= ldw_pend;
    ldw_addr_q <= ldw_addr;
    dly_q      <= dly;
    g0_q       <= g0;
    g1_q       <= g1;
    g2_q       <= g2;
    g3_q       <= g3;
    g_stop_q   <= g_stop;
  end
  wire chk = prev_ok && rst_i;   // this cycle and the previous one are out of reset

  // A hart's output register after a cycle in which it did not act: unchanged but for the
  // bit a PEL fire it armed sets. uio_out with no hart acting: unchanged but at that pin.
  wire [7:0] fire_mask = 8'd1 << fire_pin_q;
  wire [7:0] h0_out_exp = (fire_q && !fire_oe_q && fire_hart_q == 2'd0)
                          ? ((h0_out_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h0_out_q;
  wire [7:0] h1_out_exp = (fire_q && !fire_oe_q && fire_hart_q == 2'd1)
                          ? ((h1_out_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h1_out_q;
  wire [7:0] h2_out_exp = (fire_q && !fire_oe_q && fire_hart_q == 2'd2)
                          ? ((h2_out_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h2_out_q;
  wire [7:0] h3_out_exp = (fire_q && !fire_oe_q && fire_hart_q == 2'd3)
                          ? ((h3_out_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h3_out_q;
  // v2 C1: a launch armed with pelsel.oe sets the enable bit of its pin instead.
  wire [7:0] h0_oe_exp  = (fire_q && fire_oe_q && fire_hart_q == 2'd0)
                          ? ((h0_oe_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h0_oe_q;
  wire [7:0] h1_oe_exp  = (fire_q && fire_oe_q && fire_hart_q == 2'd1)
                          ? ((h1_oe_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h1_oe_q;
  wire [7:0] h2_oe_exp  = (fire_q && fire_oe_q && fire_hart_q == 2'd2)
                          ? ((h2_oe_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h2_oe_q;
  wire [7:0] h3_oe_exp  = (fire_q && fire_oe_q && fire_hart_q == 2'd3)
                          ? ((h3_oe_q & ~fire_mask) | (fire_val_q ? fire_mask : 8'd0)) : h3_oe_q;
  wire [7:0] pout_keep  = fire_q ? ~fire_mask : 8'hFF;
  // PAD: the wired AND of the hart pin registers as they now stand, and the staged state
  // (released, output 1) of the pads in this clock and the last.
  wire [7:0] w_oe       = h0_oe | h1_oe | h2_oe | h3_oe | su_oe_p | su1_oe_p;
  wire [7:0] w_low      = (h0_oe & ~h0_out) | (h1_oe & ~h1_out) | (h2_oe & ~h2_out) | (h3_oe & ~h3_out) |
                          (su_oe_p & ~su_out_p) | (su1_oe_p & ~su1_out_p);
  wire [7:0] w_out      = ((h0_oe & h0_out) | (h1_oe & h1_out) | (h2_oe & h2_out) | (h3_oe & h3_out) |
                           (su_oe_p & su_out_p) | (su1_oe_p & su1_out_p)) & ~w_low;
  // The unit's drive taken at this edge is the one taken at the last edge.
  wire       su_keep    = (su_oe_p == su_oe_pq) && ((su_oe_p & su_out_p) == (su_oe_pq & su_out_pq)) &&
                          (su1_oe_p == su1_oe_pq) && ((su1_oe_p & su1_out_p) == (su1_oe_pq & su1_out_pq));
  wire [7:0] stg        = ~uio_oe & uio_out;
  wire [7:0] stg_q      = ~poe_q & pout_q;
  // Pins whose pad changed both bits, other than from the staged state to driven low.
  wire [7:0] two_bits   = (uio_oe ^ poe_q) & (uio_out ^ pout_q) & ~(stg_q & uio_oe & ~uio_out);

  always @(*) begin
    if (rst_i && !init) begin
      assert (core_slot == slot);
      assert (core1_slot == slot);

      // MBIST: until the host sends it, every macro is on its functional port.
      if (!mbist_sent) begin
        assert (pin_ben == 5'd0);
        assert (pin_bmen == 5'd0);
        assert (pin_men == func_men);
        assert (mb_en == 5'd0 && mb_hold == 5'd0 && !mb_busy);
      end

      // SU: no CTRL write by the owner since reset or the last soft reset, so CTRL is 0 and
      // the unit drives no pin.
      if (!su_ctrl_seen) begin
        assert (su_ctrl == 8'd0);
        assert (su_oe == 8'd0);
        if (!srst_q) assert (su_out == 8'd0);
      end
      if (!su1_ctrl_seen) begin
        assert (su1_ctrl == 8'd0);
        assert (su1_oe == 8'd0);
        if (!srst_q) assert (su1_out == 8'd0);
      end

      // POR: before START.
      if (!started) begin
        assert (!su_ctrl_seen);
        assert (!su1_ctrl_seen);
        assert (run == 4'b0000);
        assert (dbg_step == 4'd0 && !dbg_injv && !inj_x0 && !inj_x1);
        assert (hp_v == 4'd0);
        assert (strobes == 10'd0);
        assert (strobes1 == 9'd0 && pstrobes0 == 2'd0);
        assert (strobes_su1 == 2'd0);
        assert (h2 == 99'd0);
        assert (h3 == {pc3_host, 89'd0});
        assert ({h2_out, h2_oe, h3_out, h3_oe} == 32'd0);
        assert (rf1 == 128'd0);
        assert (sinks == 6'd0);
        assert (h0 == 99'd0);
        assert (h1 == {pc1_host, 89'd0});
        assert ({h0_out, h0_oe, h1_out, h1_oe} == 32'd0);
        assert (rf == 128'd0);
        assert (uio_out == 8'd0);
        assert (uio_oe == 8'd0);
        assert (uo_out[7:1] == 7'd0);
        assert (gpo == 6'd0);
        assert (pel_ref == 5'd0);
        assert (!pel_pend);
        assert (!pel_fire);
        // DLY: every line bypassed.
        assert (dly == 56'd0);
        assert (dly_on == 8'd0);
        assert (!s_dly_we0 && !s_dly_we1);
        // TICK: every generator stopped and cleared.
        assert ({g0, g1, g2, g3} == 288'd0);
      end

      // STOP, same cycle: no hart acts, no strobe fires and no request reaches a block
      // unless the host made it.
      if (!act0 && !act1) begin
        assert (strobes == 10'd0);
        assert (pstrobes0 == 2'd0);
        assert (!s_dly_we0);
      end
      if (!act2 && !act3) assert (strobes1 == 9'd0 && strobes_su1 == 2'd0 && !s_dly_we1);
      if (!act0 && !act1 && !act2 && !act3) assert (sinks == 6'd0);

      // PAD, same cycle: a driven pad shows the wired AND exactly.
      assert ((uio_oe & ~w_oe) == 8'd0);
      assert ((uio_oe & (uio_out ^ w_out)) == 8'd0);
    end

    // PAD, across one clock: one bit per edge but (0, 1) -> (1, 0); the staged state lasts
    // one clock and then shows the wired AND.
    if (chk) begin
      assert (two_bits == 8'd0);
      assert ((stg_q & stg) == 8'd0);
      assert ((stg_q & ((uio_oe ^ w_oe) | (uio_out ^ w_out))) == 8'd0);
    end

    // STOP, across one clock.
    if (chk) begin
      assert (run == (ctrl_q ? (mb_busy_q ? 4'd0 : ctrl_run_q) : run_q));
      // MBIST: no injected word executes on either core while the self test runs (a word
      // executes the clock after its load, so the self test of the clock before counts).
      if (mb_busy_q) assert (!inj_x0 && !inj_x1);
      // A load writes its register one clock after it executed (branch int5): only a
      // pending late write of a load the hart executed itself changes its register file.
      if (ldw_pend) assert (act_q[ldw_addr[3]]);
      // A waiting .h write is the hart's own, of the clock before.
      assert ((hp_v & ~act_q) == 4'd0);
      if (!act_q[0]) begin
        assert (h0 == (srst_q ? 99'd0 : h0_q));
        if (!(ldw_q && !ldw_addr_q[3])) assert (rf[63:0] == rf_q[63:0]);
        if (!hp_q[0]) begin
            assert (h0_oe == (srst_q ? 8'd0 : h0_oe_exp));
            assert (h0_out == (srst_q ? 8'd0 : h0_out_exp));
        end
      end
      if (ldw1_pend) assert (act_q[{1'b1, ldw1_addr[3]}]);
      if (!act_q[2]) begin
        assert (h2 == (srst_q ? 99'd0 : h2_q));
        if (!(ldw1_q && !ldw1_addr_q[3])) assert (rf1[63:0] == rf1_q[63:0]);
        if (!hp_q[2]) begin
            assert (h2_oe == (srst_q ? 8'd0 : h2_oe_exp));
            assert (h2_out == (srst_q ? 8'd0 : h2_out_exp));
        end
      end
      if (!act_q[3]) begin
        assert (h3 == (srst_q ? {start3_q, 89'd0} : h3_q));
        if (!(ldw1_q && ldw1_addr_q[3])) assert (rf1[127:64] == rf1_q[127:64]);
        if (!hp_q[3]) begin
            assert (h3_oe == (srst_q ? 8'd0 : h3_oe_exp));
            assert (h3_out == (srst_q ? 8'd0 : h3_out_exp));
        end
      end
      if (!act_q[1]) begin
        assert (h1 == (srst_q ? {start1_q, 89'd0} : h1_q));
        if (!(ldw_q && ldw_addr_q[3])) assert (rf[127:64] == rf_q[127:64]);
        if (!hp_q[1]) begin
            assert (h1_oe == (srst_q ? 8'd0 : h1_oe_exp));
            assert (h1_out == (srst_q ? 8'd0 : h1_out_exp));
        end
      end
      if (act_q == 4'b0000 && hp_q == 4'b0000 && (srst_q || su_keep)) begin
        // A pad in the staged state completes its move (PAD above), whoever acts. The shift
        // unit, once started, moves the pads on its own (SU above): not while its drive stays.
        assert ((uio_oe & (srst_q ? 8'hFF : (~stg_q & (fire_oe_q ? pout_keep : 8'hFF)))) ==
                ((srst_q ? 8'd0 : poe_q) & (srst_q ? 8'hFF : (~stg_q & (fire_oe_q ? pout_keep : 8'hFF)))));
        assert ((uio_out & (srst_q ? 8'hFF : (pout_keep & ~stg_q))) ==
                ((srst_q ? (pout_q & poe_q) : (pout_q & pout_keep & ~stg_q))));
      end
      if (act_q == 4'b0000 && hp_q == 4'b0000) begin
        assert (gpo == (srst_q ? 6'd0 : gpo_q));
        assert (pel_ref == (srst_q ? 5'd0 : ref_q));
        assert (!uo_out[1] || rdy_q);
        assert (dly == (srst_q ? 56'd0 : dly_q));
      end
      // DLY: a line delays only if its register asked for it; none after a soft reset.
      assert ((dly_on & ~dly_q[55:48]) == 8'd0);
      if (srst_q) assert (dly_on == 8'd0);
      if (srst_q) assert (!tx_busy && uo_out[6] == uo_out[7] && uio_oe[1:0] == 2'b00);
      // TICK: the generator of a hart that could not run keeps its state; reset values
      // after a soft reset.
      if (srst_q) assert ({g0, g1, g2, g3} == 288'd0);
      if (g_stop_q[0]) assert (g0 == (srst_q ? 72'd0 : g0_q));
      if (g_stop_q[1]) assert (g1 == (srst_q ? 72'd0 : g1_q));
      if (g_stop_q[2]) assert (g2 == (srst_q ? 72'd0 : g2_q));
      if (g_stop_q[3]) assert (g3 == (srst_q ? 72'd0 : g3_q));
      // PEL: an accepted arm takes the pelsel.oe of that clock (v2 C1).
      if (arm_acc_q) assert (fire_oe == ref_q[0]);
    end
  end

`ifdef REACH
  // Vacuity control, expected to FAIL: the host can start a hart and a running hart does
  // drive the protocol pins, so the claims above are about a design that can act.
  always @(*) if (rst_i && !init) assert (uio_oe == 8'd0);
`endif
`ifdef REACH_MBIST
  // Vacuity control, expected to FAIL: the host's MBIST command does raise A_BIST_EN.
  always @(*) if (rst_i && !init) assert (pin_ben == 5'd0);
`endif

endmodule

// Program memory for the proof: the PDK macro is a black box in src/, here its read data
// is free in every cycle. This covers any content, including the undefined words after
// power-on, and even a memory that returns a different word on every read.
module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [8:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [8:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
  assign A_DOUT = $anyseq;
endmodule

// The 1024-word program memory (branch int5): read data free in every cycle, as above.
module RM_IHPSG13_1P_1024x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [9:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [9:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
  assign A_DOUT = $anyseq;
endmodule
