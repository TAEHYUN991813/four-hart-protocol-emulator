// hart 의 상태를 회로에서 읽는 선(probe), 두 클록에서 받아 두는 값, 모델에 주는 입력
//
// The registers of the core in barrel order: set A belongs to the hart that owns this clock, set B to the other one.
// So hart HART is in set A in its clock A and again two clocks later, and in set B in its clock B.

  (* keep *) wire        p_slot;     // probe p_slot   u_core.slot
  (* keep *) wire [15:0] p_ins;      // probe p_ins    u_core.ins
  (* keep *) wire        p_injx;     // probe p_injx   u_core.inj_x
  (* keep *) wire [9:0]  p_pcA;      // probe p_pcA    u_core.pcA
  (* keep *) wire [9:0]  p_lrA;      // probe p_lrA    u_core.lrA
  (* keep *) wire [15:0] p_tmrA;     // probe p_tmrA   u_core.tmrA
  (* keep *) wire [15:0] p_perA;     // probe p_perA   u_core.perA
  (* keep *) wire        p_frzA;     // probe p_frzA   u_core.frzA
  (* keep *) wire        p_zA;       // probe p_zA     u_core.zA
  (* keep *) wire        p_cA;       // probe p_cA     u_core.cA
  (* keep *) wire        p_hltA;     // probe p_hltA   u_core.hltA
  (* keep *) wire        p_lateA;    // probe p_lateA  u_core.lateA
  (* keep *) wire [15:0] p_crcA;     // probe p_crcA   u_core.crcA
  (* keep *) wire [15:0] p_polyA;    // probe p_polyA  u_core.polyA
  (* keep *) wire [2:0]  p_pscA;     // probe p_pscA   u_core.pscA
  (* keep *) wire [6:0]  p_preA;     // probe p_preA   u_core.preA
  (* keep *) wire [9:0]  p_pcB;      // probe p_pcB    u_core.pcB
  (* keep *) wire [9:0]  p_lrB;      // probe p_lrB    u_core.lrB
  (* keep *) wire [15:0] p_tmrB;     // probe p_tmrB   u_core.tmrB
  (* keep *) wire [15:0] p_perB;     // probe p_perB   u_core.perB
  (* keep *) wire        p_frzB;     // probe p_frzB   u_core.frzB
  (* keep *) wire        p_zB;       // probe p_zB     u_core.zB
  (* keep *) wire        p_cB;       // probe p_cB     u_core.cB
  (* keep *) wire        p_hltB;     // probe p_hltB   u_core.hltB
  (* keep *) wire        p_lateB;    // probe p_lateB  u_core.lateB
  (* keep *) wire [15:0] p_crcB;     // probe p_crcB   u_core.crcB
  (* keep *) wire [15:0] p_polyB;    // probe p_polyB  u_core.polyB
  (* keep *) wire [2:0]  p_pscB;     // probe p_pscB   u_core.pscB
  (* keep *) wire [6:0]  p_preB;     // probe p_preB   u_core.preB
  (* keep *) wire [7:0]  p_outA;     // probe p_outA   u_core.outA
  (* keep *) wire [7:0]  p_oeA;      // probe p_oeA    u_core.oeA
  (* keep *) wire [7:0]  p_outB;     // probe p_outB   u_core.outB
  (* keep *) wire [7:0]  p_oeB;      // probe p_oeB    u_core.oeB
  (* keep *) wire [127:0] p_rf;      // probe p_rf     u_core.u_rf.flat
  (* keep *) wire        p_ldw;      // probe p_ldw    u_core.ldw_pend
  (* keep *) wire [3:0]  p_ldw_a;    // probe p_ldw_a  u_core.ldw_addr
  (* keep *) wire [3:0]  p_evf;      // probe p_evf    u_core.evf
  (* keep *) wire [15:0] p_tg_n0;    // probe p_tg_n0    u_core.g_tg.u_tg0.n
  (* keep *) wire [15:0] p_tg_cnt0;  // probe p_tg_cnt0  u_core.g_tg.u_tg0.cnt
  (* keep *) wire        p_tg_last0; // probe p_tg_last0 u_core.g_tg.u_tg0.last
  (* keep *) wire        p_tg_xc0;   // probe p_tg_xc0   u_core.g_tg.u_tg0.xc
  (* keep *) wire [11:0] p_tg_k0;    // probe p_tg_k0    u_core.g_tg.u_tg0.k
  (* keep *) wire [11:0] p_tg_m0;    // probe p_tg_m0    u_core.g_tg.u_tg0.m
  (* keep *) wire [11:0] p_tg_acc0;  // probe p_tg_acc0  u_core.g_tg.u_tg0.acc
  (* keep *) wire        p_tg_pend0; // probe p_tg_pend0 u_core.g_tg.u_tg0.pend
  (* keep *) wire        p_tg_late0; // probe p_tg_late0 u_core.g_tg.u_tg0.late
  (* keep *) wire [15:0] p_tg_n1;    // probe p_tg_n1    u_core.g_tg.u_tg1.n
  (* keep *) wire [15:0] p_tg_cnt1;  // probe p_tg_cnt1  u_core.g_tg.u_tg1.cnt
  (* keep *) wire        p_tg_last1; // probe p_tg_last1 u_core.g_tg.u_tg1.last
  (* keep *) wire        p_tg_xc1;   // probe p_tg_xc1   u_core.g_tg.u_tg1.xc
  (* keep *) wire [11:0] p_tg_k1;    // probe p_tg_k1    u_core.g_tg.u_tg1.k
  (* keep *) wire [11:0] p_tg_m1;    // probe p_tg_m1    u_core.g_tg.u_tg1.m
  (* keep *) wire [11:0] p_tg_acc1;  // probe p_tg_acc1  u_core.g_tg.u_tg1.acc
  (* keep *) wire        p_tg_pend1; // probe p_tg_pend1 u_core.g_tg.u_tg1.pend
  (* keep *) wire        p_tg_late1; // probe p_tg_late1 u_core.g_tg.u_tg1.late
  (* keep *) wire [7:0] p_want_out;   // probe p_want_out u_core.u_pad.want_out
  (* keep *) wire [7:0] p_want_oe;    // probe p_want_oe  u_core.u_pad.want_oe
  (* keep *) wire [7:0] p_pad_pb_oe;  // probe p_pad_pb_oe u_core.u_pad.pb_oe
  (* keep *) wire [7:0] p_pad_flip;   // probe p_pad_flip u_core.u_pad.pb_flip
  (* keep *) wire [7:0] p_pad_low;    // probe p_pad_low  u_core.u_pad.others_low

  // ---- the state of hart HART in this clock, under the names of the model ------------------------------------------
  wire        own   = (p_slot == H);            // this is the hart's own clock
  wire [63:0] h_r        = H ? p_rf[127:64] : p_rf[63:0];
  wire        h_z        = own ? p_zA    : p_zB;
  wire        h_c        = own ? p_cA    : p_cB;
  wire [9:0]  h_pc       = own ? p_pcA   : p_pcB;
  wire [9:0]  h_ret      = own ? p_lrA   : p_lrB;
  wire        h_halted   = own ? p_hltA  : p_hltB;
  wire        h_late     = own ? p_lateA : p_lateB;
  wire [15:0] h_count    = own ? p_tmrA  : p_tmrB;
  wire [15:0] h_period   = own ? p_perA  : p_perB;
  wire        h_freeze   = own ? p_frzA  : p_frzB;
  wire [2:0]  h_prescale = own ? p_pscA  : p_pscB;
  wire [6:0]  h_unit     = own ? p_preA  : p_preB;
  wire [15:0] h_crc      = own ? p_crcA  : p_crcB;
  wire [15:0] h_poly     = own ? p_polyA : p_polyB;
  wire [7:0]  h_out      = own ? p_outA  : p_outB;
  wire [7:0]  h_oe       = own ? p_oeA   : p_oeB;
  wire [15:0] h_tg_n     = H ? p_tg_n1    : p_tg_n0;
  wire [11:0] h_tg_k     = H ? p_tg_k1    : p_tg_k0;
  wire [11:0] h_tg_m     = H ? p_tg_m1    : p_tg_m0;
  wire [15:0] h_tg_cnt   = H ? p_tg_cnt1  : p_tg_cnt0;
  wire        h_tg_xc    = H ? p_tg_xc1   : p_tg_xc0;
  wire        h_tg_last  = H ? p_tg_last1 : p_tg_last0;
  wire [11:0] h_tg_acc   = H ? p_tg_acc1  : p_tg_acc0;
  wire        h_tg_pend  = H ? p_tg_pend1 : p_tg_pend0;
  wire        h_tg_late  = H ? p_tg_late1 : p_tg_late0;
  // Clocks left of the period of the tick generator, this one included: the circuit counts cnt down to 1 and adds one
  // clock at its end when xc is set.
  wire [16:0] h_tg_left  = {1'b0, h_tg_cnt} + {16'd0, h_tg_xc};
