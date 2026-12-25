#!/bin/bash
# 기능마다 RTL 을 일부러 약하게 만든 사본을 임시 폴더에 만들고 해당 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls.sh [jobs] [name-regex]   (default 4 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list below: name @ file in src/ @ sed script @ test module @ test name regex.
# Files joined by + (a.v+b.v) take the same sed script each, and each must change.
# A file given as firmware/name.pe is a firmware file instead: the copy then has its own
# firmware folder with that one file changed and the RTL as it is.
# A control passes ("caught") when the sed changed the file and at least one selected test
# fails; it fails when the weakened RTL still passes, or when the sed did not apply.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-4}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t pe_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name file script mod filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  cp -r "$ROOT/src" "$T/src"
  local from to f1 links="macro firmware tools spec"
  case "$file" in firmware/*) cp -r "$ROOT/firmware" "$T/firmware"; links="macro tools spec";; esac
  for f1 in ${file//+/ }; do   # a+b.v: the same sed script on each src file, each must change
    from="$ROOT/src/$f1"; to="$T/src/$f1"
    case "$f1" in firmware/*) from="$ROOT/$f1"; to="$T/$f1";; esac
    if ! sed -e "$script" "$from" > "$to" 2> "$LOG/$name.sed"; then
      echo "CONTROL $name SED_ERROR ($(head -1 "$LOG/$name.sed"))"; return; fi
    if cmp -s "$from" "$to"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  done
  for d in $links; do ln -s "$ROOT/$d" "$T/$d"; done
  mkdir "$T/test"; cp "$ROOT"/test/*.py "$ROOT"/test/tb.v "$ROOT"/test/Makefile "$T/test/"
  ( cd "$T/test" && timeout 7200 make -B COCOTB_TEST_MODULES="$mod" COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  rm -f "$T/test/tb.fst"
  # a planted bug that does not compile proves nothing: no simulator image means BUILD_ERROR
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif ! compgen -G "$T/test/sim_build/*/sim.vvp" > /dev/null; then echo "CONTROL $name BUILD_ERROR (no sim.vvp; see $LOG/$name.log)"
  elif [ "$n" -eq 0 ]; then echo "CONTROL $name NO_TESTS (no selected test ran: $mod $filter; see $LOG/$name.log)"
  elif [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $mod $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $mod $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# R1 per-hart pins
r1_shared_reg@pe_core.v@s/      outA    <= outB_n;/      outA    <= outA_n;/;s/      oeA     <= oeB_n;/      oeA     <= oeA_n;/;s/      outB    <= outA_n;/      outB    <= outB_n;/;s/      oeB     <= oeA_n;/      oeB     <= oeB_n;/@test_dual_role@test_dual_i2c_same_pins
r1_no_hart1_oe@pe_core.v@s/assign own_oe   = oeA_n | oeB_n;/assign own_oe   = slot ? oeB_n : oeA_n;/@test_dual_role@test_dual_i2c_same_pins
r1_high_wins@pe_core.v@s/8'd0 : (drive_high \& ~drive_low);/8'd0 : drive_high;/@test_dual_role@test_wired_and_truth_table
r1_shared_reg_tt@pe_core.v@s/      outA    <= outB_n;/      outA    <= outA_n;/;s/      oeA     <= oeB_n;/      oeA     <= oeA_n;/;s/      outB    <= outA_n;/      outB    <= outB_n;/;s/      oeB     <= oeA_n;/      oeB     <= oeB_n;/@test_dual_role@test_wired_and_truth_table
r1_fire_wrong_hart@pe_core.v@s/if (pel_fire_hart == slot) outA_n/if (pel_fire_hart != slot) outA_n/@test_pel@test_pel_direct
# W12 pad timing: release -> high and high -> release change one pad bit per edge
w12_up_both@pe_pad.v@s/  wire \[7:0\] up_first   = /  wire [7:0] up_first   = 8'd0 \& /@test_dual_role@test_pad_one_bit_per_edge
w12_down_both@pe_pad.v@s/  wire \[7:0\] down_first = /  wire [7:0] down_first = 8'd0 \& /@test_dual_role@test_pad_one_bit_per_edge
# W11 waitp2: the second pin wakes the wait and C names it
w11_waitp2_no_pin2@pe_core.v@s/wire       pin2_hit = ins\[5\] \&\& /wire       pin2_hit = 1'b0 \&\& /@test_isa2@test_waitp2
w11_waitp2_c_pin_a@pe_core.v@s/if (ins\[5\] \&\& !ins\[3\]) c_d = pin2_hit;/if (ins[5] \&\& !ins[3]) c_d = !pin2_hit;/@test_isa2@test_waitp2
w11_eeprom_no_pin2@pe_core.v@s/wire       pin2_hit = ins\[5\] \&\& /wire       pin2_hit = 1'b0 \&\& /@test_eeprom93@test_mw_2mhz
# R2 extended instructions
r2_adc_no_cin@pe_core.v@s/{8'd0, is_sub ^ use_c}/{8'd0, is_sub}/@test_isa2@test_adc_sbc
r2_sbc_no_borrow@pe_core.v@s/{8'd0, is_sub ^ use_c}/{8'd0, is_sub | use_c}/@test_isa2@test_adc_sbc
r2_rlc_fill0@pe_core.v@s/rf_wdata = {rd_val\[6:0\], alu_x && c_q};/rf_wdata = {rd_val[6:0], 1'b0};/@test_isa2@test_rlc_rrc
r2_rrc_fill0@pe_core.v@s/rf_wdata = {alu_x && c_q, rd_val\[7:1\]};/rf_wdata = {1'b0, rd_val[7:1]};/@test_isa2@test_rlc_rrc
r2_par_7bit@pe_core.v@s/c_d = ^rf_wdata;/c_d = ^rf_wdata[6:0];/@test_isa2@test_parity_all_values
r2_par_not_and@pe_core.v@s/alu_f == 3'd0 || alu_f == 3'd3 || alu_f\[2:1\] == 2'b10/alu_f == 3'd0/@test_isa2@test_parity_all_values
r2_jtab_no_plus1@pe_core.v@s/pc_q\[8:0\] + {1'b0, rs_val} + 9'd1}/pc_q[8:0] + {1'b0, rs_val}}/@test_isa2@test_jtab
r2_jtab_8bit@pe_core.v@s/BR_JTAB: pc_d = {pc_q\[9\], pc_q\[8:0\] + {1'b0, rs_val} + 9'd1};/BR_JTAB: pc_d = {pc_q[9:8], pc_q[7:0] + rs_val + 8'd1};/@test_isa2@test_jtab
# 1024-word program memory (int5 C): segments, ljmp/lcall, ldx/stx, START1 bits 9:8
c_ljmp_9bit@pe_core.v@s/          pc_d = ins\[9:0\];/          pc_d = {pc_q[9], ins[8:0]};/@test_isa2@test_segments_ljmp_ldx
c_wrap_10bit@pe_core.v@s/wire \[9:0\]  pc_inc = {pc_q\[9\], pc_q\[8:0\] + 9'd1};/wire [9:0]  pc_inc = pc_q + 10'd1;/@test_isa2@test_segments_ljmp_ldx
c_near_segment0@pe_core.v@s/wire \[9:0\]  pc_tgt = {pc_q\[9\], target};/wire [9:0]  pc_tgt = {1'b0, target};/@test_isa2@test_segments_ljmp_ldx
c_ldx_page_ignored@project.v@s/dm_x ? {dm_page, dm_addr}/dm_x ? {2'b00, dm_addr}/@test_isa2@test_segments_ljmp_ldx
c_start1_bit9_lost@pe_hostif.v@s/else start1 <= {start1\[1:0\], rx_byte};/else start1 <= {1'b0, start1[0], rx_byte};/@test_isa2@test_start1_and_status_bit9
# Two cores (int5 A): core 1's commands, peer FIFOs, four-hart pads, core 0 wins shared registers
a_gpo_core1_wins@pe_core.v@s/if (peer_gpo_we \&\& !gpo_we) gpo <= peer_gpo;/if (peer_gpo_we) gpo <= peer_gpo;/@test_core1@test_shared_regs_core0_wins
a_peer_fifo_own@project.v@s/      .pin_data (p10_rdata),/      .pin_data (p01_rdata),/@test_core1@test_peer_fifo
a_pads_core0_only@pe_core.v@s/wire \[7:0\] drive_low  = own_low | peer_low;/wire [7:0] drive_low  = own_low;/@test_core1@test_four_harts_wired_and
a_start3_ignored@pe_hostif.v@s/if (hstart3) start3 <= {2'b0, rx_byte};/if (1'b0) start3 <= {2'b0, rx_byte};/@test_core1@test_core1_host_commands
a_chip_peer_own@project.v@s/      .pin_data (p10_rdata),/      .pin_data (p01_rdata),/@test_iss_chip@test_iss_chip_random
a_chip_gpo_core1_wins@pe_core.v@s/if (peer_gpo_we \&\& !gpo_we) gpo <= peer_gpo;/if (peer_gpo_we) gpo <= peer_gpo;/@test_iss_chip@test_iss_chip_random
a_chip_sel_core1_wins@pe_core.v@s/if (peer_sel_we \&\& !sel_we) begin/if (peer_sel_we) begin/@test_iss_chip@test_iss_chip_random
r2_tpre_ignored@pe_core.v@s/!frz_q && ptick)/!frz_q)/@test_isa2@test_tpre_periods
r2_tend_any_tick@pe_core.v@s/assign     tmr_end  = tmr_zero \&\& ptick;/assign     tmr_end  = tmr_zero;/@test_isa2@test_tpre_
r2_tset_keeps_pre@pe_core.v@/OP_TSET: begin/,/end/ s/pre_d = 7'd0;//@test_isa2@test_tpre_first_period_and_timeout
r2_psc_shared@pe_core.v@s/wire \[2:0\]  psc_q = pscA;/wire [2:0]  psc_q = slot ? pscB : pscA;/@test_isa2@test_tpre_periods
# Deep capture and trigger (docs/capture.md, Checks)
cap_ring_keeps_65@pe_capture.v@s/(count\[8:0\] == {pre_q, 6'd0})/(count[8:0] == {pre_q, 6'd1})/@test_capture_deep@test_pretrigger_boundary
cap_rising_as_falling@pe_capture.v@s/(tedge\[3\] && epin && !elast)/(tedge[3] \&\& !epin \&\& elast)/@test_capture_deep@test_trigger_conditions
cap_draddr_no_lookahead@pe_hostif.v@s/(cap_rdeep ? {cap_addr\[8\], rx_byte} : {3'd0, rx_byte\[5:0\]}) :/cap_addr :/@test_capture_deep@test_pretrigger_ring_wraps_and_fills_512
cap_deep_ends_511@pe_capture.v@s/(deep_on ? 9'd511 : 9'd31)/(deep_on ? 9'd510 : 9'd31)/@test_capture_deep@test_deep_full_512
cap_read_no_base@pe_capture.v@s/assign mem_addr  = base + (mem_we ? count\[8:0\] : draddr);/assign mem_addr  = mem_we ? base + count[8:0] : draddr;/@test_capture_deep@test_pretrigger_boundary
cap_cfg_keeps_trigger@pe_hostif.v@/^                  cap_tmask    <= 8'd0;$/d;/^                  cap_tedge    <= 5'd0;$/d@test_capture_deep@test_default_mode_unchanged
# Default capture in the capture SRAM (int5 B0): CAP_R view of the entries
cap_view_never@pe_capture.v@s/assign view = !vaddr\[5\] \&\& capview\[vaddr\[4:0\]\];/assign view = 1'b0;/@test@test_event_capture
cap_view_kept_on_deep_arm@pe_capture.v@s/if (arm \&\& deep \&\& !clear) capview <= 32'd0;/if (1'b0) capview <= 32'd0;/@test_capture_deep@test_default_capture_view
cap_view_kept_on_fb_write@pe_capture.v@s/if (fbw \&\& !fbw_word\[5\]) capview/if (1'b0) capview/@test_capture_deep@test_default_capture_view
cap_view_no_lookahead@pe_hostif.v@s/: {3'd0, rx_byte\[5:0\]}) :/: {3'd0, cap_addr[5:0]}) :/@test_capture_deep@test_default_mode_unchanged
# Shared SRAM of the core (pe_shm, int5 B1)
shm_cache_1word@pe_shm.v@s/wire        lr_need = l_busy \&\& (v != 4'b1111);/wire        lr_need = l_busy \&\& !v[0];/;s/wire        lr_miss = l_busy \&\& !(v\[0\] \&\& v\[1\]);/wire        lr_miss = l_busy \&\& !v[0];/@test_shm@test_shm_rmii100_stress
shm_no_read_ahead@pe_shm.v@s/wire sel_p  = !busy_u \&\& !h_req \&\& !w_pend \&\& p_need;/wire sel_p  = 1'b0;/@test_shm@test_shm_host_read_ahead
shm_no_late_write@pe_core.v@s/\.we_b   (ldw_pend),/.we_b   (1'b0),/@test@test_data_memory_ld_st
shm_no_zero_fill@pe_shm.v@s/      if (init) ic <= ic + 8'd1;/      ic <= 8'd128;/@test_shm@test_shm_zero_fill
# Reset synchronizer (project.v): the blocks' reset released by rst_n itself, or one edge early
reset_no_sync@project.v@s/negedge rst_s)/negedge rst_n)/;s/if (!rst_s)/if (!rst_n)/;s/(rst_s),/(rst_n),/@test_reset_sync@test_release_sweep_internal_reset_on_clock_edge
reset_one_stage@project.v@s/      rst_s <= rst_m;/      rst_s <= 1'b1;/@test_reset_sync@test_release_sweep_internal_reset_on_clock_edge
# reset_no_sync_state (the same edit, judged by test_reset_release test_release_time_sweep_state) is out
# since r5: its test saw the edit through u_usb.ph, the one register whose value depended on the release
# time, and u_usb left the design on 2026-11-30; on 8c316b21 the state test passes with the edit (rerun of
# 2026-12-24 on fb566984). The edit itself is still caught, by reset_no_sync above.
reset_one_stage_exposure@project.v@s/      rst_s <= rst_m;/      rst_s <= 1'b1;/@test_reset_release@test_first_clock_exposure
# STATUS revision byte and dropped-write flag (pe_hostif.v)
st_rev_filler@pe_hostif.v@s/4'd11:   tx_next = RTL_REV;/4'd11:   tx_next = 8'h50;/@test_status_ext@test_rtl_revision_byte
st_rev_in_byte12@pe_hostif.v@s/4'd11:   tx_next = RTL_REV;/4'd12:   tx_next = RTL_REV;/@test_status_ext@test_rtl_revision_byte
st_wdrop_never@pe_hostif.v@s/wire        w_lost = byte_valid \&\& run_any/wire        w_lost = 1'b0 \&\& run_any/@test_status_ext@test_dropped_write_flag
st_wdrop_no_data@pe_hostif.v@s/((state == S_PW_LO) || (state == S_DW \&\& hram(prog_addr\[7:0\])));/(state == S_PW_LO);/@test_status_ext@test_dropped_write_flag
st_wdrop_any_addr@pe_hostif.v@s/(state == S_DW \&\& hram(prog_addr\[7:0\])));/(state == S_DW));/@test_status_ext@test_dropped_write_flag
st_wdrop_core0_only@pe_hostif.v@s/wire        w_lost = byte_valid \&\& run_any/wire        w_lost = byte_valid \&\& (|run[1:0])/@test_status_ext@test_dropped_write_flag
st_wdrop_not_sticky@pe_hostif.v@s/      else if (w_lost) wdrop <= 1'b1;/      else wdrop <= w_lost;/@test_status_ext@test_dropped_write_flag
st_wdrop_no_clear@pe_hostif.v@s/      if (soft_rst) wdrop <= 1'b0;/      if (1'b0) wdrop <= 1'b0;/@test_status_ext@test_dropped_write_flag
usb_rx_write_lost_on_store@pe_shm.v@s/wire        push = w_we \&\& !w_full;/wire        push = w_we \&\& !w_full \&\& !(h_req \&\& h_we);/@test_usb_pb_fw@test_pbfw_store_while_rx_pb
# Fine USB edges (branch int5 part D2, docs/usb_fs.md)
d2_taps_swapped@pe_dly.v@s/(fine_tsel == 2'd1) ? tap_q\[5:0\] : (fine_tsel == 2'd2) ? tap_q\[11:6\]/(fine_tsel == 2'd1) ? tap_q[11:6] : (fine_tsel == 2'd2) ? tap_q[5:0]/@test_su_chip@test_su_chip_fine_edges
d2_fine_without_usb@pe_dly.v@s/wire \[3:0\]  fp      = fine_on ? fine_pins : 4'd0;/wire [3:0]  fp      = fine_q ? 4'b0011 : 4'd0;/@test_dly@test_dly_fine_bit_outside_usb
d2_fine_bit_not_read@pe_dly.v@s/{en_q\[sel0\], fine_q \&\& sel0 == 3'd0, tap_q/{en_q[sel0], 1'b0, tap_q/@test_dly@test_dly_registers
# Panel 2026-11-14 (R-5): the calibration switches a line only while its input is still
x_cal_onq_immediate@pe_dly.v@s/      on_q    <= (soft_rst ? 8'd0 : en_q) \& ((still \& {8{cal_ok}}) | (~still \& on_q));/      on_q    <= (soft_rst || !cal_ok) ? 8'd0 : en_q;/@test_dly@test_dly_cal_switch_no_runt
# Panel 2026-11-14 (V-8): the lockstep of the int6 ISA additions mixed with the tick generator instructions
x_tick_carry_inverted_isa3@pe_tickgen.v@s/wire        f_c   = fon \&\& !f_sub\[13\];/wire        f_c   = fon \&\& f_sub[13];/@test_isa3@test_isa3_tick_lockstep
# (the carry control above survives the 12 seeds of the two-core test: they set a fraction 6 times only)
x_tick_counts_stopped_chip@pe_tickgen.v@s/if (run \&\& on) begin/if (on) begin/@test_iss_chip@test_iss_chip_isa3_tick
# Debug unit (pe_dbg, branch int6, docs/debug.md)
dbg_bp_next_word@pe_dbg.v@s/: pc\[10\*h+:10\]) == bp_pc\[10\*h+:10\]);/: pc[10*h+:10]) == (bp_pc[10*h+:10] + 10'd1));/@test_dbg@test_dbg_breakpoint
dbg_bp_stale_after_reset@pe_dbg.v@s/((soft_rst ? pc_rst\[10\*h+:10\] : pc\[10\*h+:10\]) == /((pc[10*h+:10]) == /@test_dbg@test_dbg_breakpoint
dbg_bp_holds_other_hart@pe_dbg.v@s/  assign go       = (run \& ~bpm) |/  assign go       = (run \& ~{bpm[2], bpm[3], bpm[0], bpm[1]}) |/@test_dbg@test_dbg_breakpoint
dbg_step_held_by_bp@pe_dbg.v@s/  assign go       = (run \& ~bpm) | (step \& mine \& {4{!hold}}) | step2;/  assign go       = ((run | (step \& mine \& {4{!hold}}) | step2) \& ~bpm);/@test_dbg@test_dbg_breakpoint
dbg_hit_never_set@pe_dbg.v@s/if (run\[h\] \&\& bpm\[h\] \&\& !step\[h\] \&\& !halted\[h\]) hit\[h\] <= 1'b1;/if (1'b0) hit[h] <= 1'b1;/@test_dbg@test_dbg_breakpoint
dbg_step_not_spent@pe_dbg.v@s/  wire \[3:0\] spent = mine \& {4{!soft_rst \&\& !hold}};/  wire [3:0] spent = 4'd0;/@test_dbg@test_dbg_step
dbg_step_other_hart@pe_dbg.v@s/((we \&\& waddr == 4'd8) ? wdata\[3:0\] : 4'd0)/((we \&\& waddr == 4'd8) ? {wdata[2], wdata[3], wdata[0], wdata[1]} : 4'd0)/@test_dbg@test_dbg_step
dbg_inj_other_hart@pe_core.v@s/wire inj_ld = inj_req \&\& (slot != inj_hart) \&\& !soft_rst;/wire inj_ld = inj_req \&\& (slot == inj_hart) \&\& !soft_rst;/@test_dbg@test_dbg_inject
dbg_inj_other_core@pe_dbg.v@s/assign inj_req  = {inj_v \&\& inj_h\[1\], inj_v \&\& !inj_h\[1\]};/assign inj_req  = {inj_v \&\& !inj_h[1], inj_v \&\& inj_h[1]};/@test_dbg@test_dbg_inject
dbg_inj_moves_pc@pe_core.v@s/ || (inj_x \&\& !inj_jmp)) pc_d = pc_q;/) pc_d = pc_q;/@test_dbg@test_dbg_inject
dbg_inj_jmp_ignored@pe_core.v@s/wire       inj_jmp = (op == OP_BR \&\& cond == BR_JMP) ||/wire       inj_jmp = 1'b0 \&\& (op == OP_BR \&\& cond == BR_JMP) ||/@test_dbg@test_dbg_inject
dbg_inj_needs_run@pe_core.v@s/ \&\& !hlt_q) || inj_x) \&\& !soft_rst;/ \&\& !hlt_q) || (inj_x \&\& (slot ? run[1] : run[0]))) \&\& !soft_rst;/@test_dbg@test_dbg_inject
dbg_inj_drops_fetched_word@pe_core.v@s/ || (inj_x \&\& !inj_jmp)) pc_d = pc_q;/ || (inj_x \&\& !inj_jmp \&\& hlt_q)) pc_d = pc_q;/@test_dbg@test_dbg_inject
dbg_flags_swapped@pe_core.v@s/assign flags    = {z1_q, c1_q, z0_q, c0_q};/assign flags    = {c1_q, z1_q, c0_q, z0_q};/@test_dbg@test_dbg_inject
dbg_lockstep_inj_ticks_timer@pe_core.v@s/    tmr_d      = (tmr_q != 16'd0 \&\& !frz_q \&\& ptick) ? tmr_q - 16'd1 : tmr_q;/    tmr_d      = (tmr_q != 16'd0 \&\& !frz_q \&\& ptick \&\& !inj_x) ? tmr_q - 16'd1 : tmr_q;/@test_dbg@test_dbg_lockstep
# ISA additions of branch int6 (docs/isa3.md)
isa3_h_lands_at_once@pe_core.v@s/    if (exec \&\& !half_w) begin/    if (exec) begin/@test_isa3@test_isa3_half_tick
isa3_h_never_lands@pe_core.v@s/      hp_v    <= exec \&\& half_w;/      hp_v    <= exec \&\& half_w \&\& slot;/@test_isa3@test_isa3_half_tick
isa3_twait_t_no_toggle@pe_core.v@s/if (ins\[11\]) out_d = out_q ^ (8'd1 << ins\[10:8\]);/if (1'b0) out_d = out_q ^ (8'd1 << ins[10:8]);/@test_isa3@test_isa3_twait_t
isa3_twait_t_while_waiting@pe_core.v@s/          SYS_TWAIT: begin/          SYS_TWAIT: begin\n            if (ins[11]) out_d = out_q ^ (8'd1 << ins[10:8]);/@test_isa3@test_isa3_twait_t
isa3_waitm_mask_ignored@pe_core.v@s/(((pins_in \& rd_val) == (rs_val \& rd_val)) != val)/((pins_in == rs_val) != val)/@test_isa3@test_isa3_waitm
isa3_waitm_ne_ignored@pe_core.v@s/(((pins_in \& rd_val) == (rs_val \& rd_val)) != val)/((pins_in \& rd_val) == (rs_val \& rd_val))/@test_isa3@test_isa3_waitm
isa3_waite_no_flags@pe_core.v@s/wire \[7:0\] ev_now   = {evf, /wire [7:0] ev_now   = {4'd0, /@test_isa3@test_isa3_waite
isa3_evc_does_nothing@pe_core.v@s/if (exec \&\& evc_c \&\& ins\[10\]) evf\[ins\[9:8\]\] <= 1'b0;/if (1'b0) evf[ins[9:8]] <= 1'b0;/@test_isa3@test_isa3_waite
isa3_waite_no_timer_event@pe_core.v@s/wire \[7:0\] ev_now   = {evf, tmr_end, /wire [7:0] ev_now   = {evf, 1'b0, /@test_isa3@test_isa3_waite
isa3_waite_no_fifo_event@pe_core.v@s/tmr_end, !out_full, !in_empty, 1'b0};/tmr_end, !out_full, 1'b0, 1'b0};/@test_isa3@test_isa3_waite
isa3_evf_survives_soft_reset@pe_core.v@0,/      evf     <= 4'd0;/!s/      evf     <= 4'd0;/      evf     <= evf;/@test_isa3@test_isa3_lockstep
# Where int6 features meet (test_int6_cross.py, 2026-11-14 review)
x_cs_no_filter@pe_hostif.v@s/  wire      selected = !(cs_s\[1\] \&\& cs_hi == 2'd3);/  wire      selected = !cs_s[1];/@test_int6_cross@test_cs_glitch_ignored
x_cs_filter_short@pe_hostif.v@s/  wire      selected = !(cs_s\[1\] \&\& cs_hi == 2'd3);/  wire      selected = !(cs_s[1] \&\& cs_hi >= 2'd2);/@test_int6_cross@test_cs_glitch_ignored
x_h_full_byte@pe_core.v@s/      outB_n = (outB \& ~hp_mo) | (hp_out \& hp_mo);/      outB_n = slot ? hp_out : (outB \& ~hp_mo) | (hp_out \& hp_mo);/@test_int6_cross@test_h_write_keeps_pel_bit
x_h1_full_byte@pe_core.v@s/      outB_n = (outB \& ~hp_mo) | (hp_out \& hp_mo);/      outB_n = slot ? (outB \& ~hp_mo) | (hp_out \& hp_mo) : hp_out;/@test_int6_cross@test_h_write_keeps_pel_bit
x_h_same_bit_xor@pe_core.v@s/  wire \[7:0\] h_mo  = h_pin ? pin_mask : (out_d ^ out_q);/  wire [7:0] h_mo  = out_d ^ out_q;/@test_int6_cross@test_h_same_bit_pel
# Panel 2026-11-15 (V2-3): the port form lands only the changed bits; the one-pin mask on slot 1
x_h_port_full_byte@pe_core.v@s/  wire \[7:0\] h_mo  = h_pin ? pin_mask : (out_d ^ out_q);/  wire [7:0] h_mo  = h_pin ? pin_mask : 8'hFF;/@test_int6_cross@test_h_port_form_pel
x_h1_same_bit_xor@pe_core.v@s/        hp_mo   <= h_mo;/        hp_mo   <= slot ? out_d ^ out_q : h_mo;/@test_int6_cross@test_h_same_bit_pel
x_step_lost_in_mbist@pe_dbg.v@s/  wire \[3:0\] spent = mine \& {4{!soft_rst \&\& !hold}};/  wire [3:0] spent = mine \& {4{!soft_rst}};/@test_int6_cross@test_step_waits_for_mbist
x_step_width_raw@pe_dbg.v@s/  assign go       = (run \& ~bpm) | (step \& mine \& {4{!hold}}) | step2;/  assign go       = (run \& ~bpm) | step;/@test_int6_cross@test_step_is_one_tick
x_step_one_clock@pe_dbg.v@s/  assign go       = (run \& ~bpm) | (step \& mine \& {4{!hold}}) | step2;/  assign go       = (run \& ~bpm) | (step \& mine \& {4{!hold}});/@test_int6_cross@test_step_is_one_tick
# Panel 2026-11-14 (R-4, V-6): a step write must not re-arm a step spent in the same clock; step2 on every hart
x_step_rearm@pe_dbg.v@s/      step <= (step \& ~spent) | ((we \&\& waddr == 4'd8) ? wdata\[3:0\] : 4'd0);/      if (we \&\& waddr == 4'd8) step <= step | wdata[3:0]; else step <= step \& ~spent;/@test_int6_cross@test_step_not_rearmed
x_step2_h0_only@pe_dbg.v@s/        step2\[h\] <= step\[h\] \&\& mine\[h\] \&\& !hold \&\& !soft_rst;/        step2[h] <= (h == 0) \&\& step[h] \&\& mine[h] \&\& !hold \&\& !soft_rst;/@test_int6_cross@test_step_is_one_tick
# Panel 2026-11-14 (R-3, V-6): nothing runs during MBIST; a new injection group drops a waiting word
x_inj_during_mbist@project.v@s/      .inj_req (inj_req\[0\] \&\& !mb_busy),/      .inj_req (inj_req[0]),/@test_int6_cross@test_inject_waits_for_mbist
# Panel 2026-11-15 (V2-2): the same hold on core 1's injection (project.v, inj_req[1])
x_inj1_during_mbist@project.v@s/      .inj_req (inj_req\[1\] \&\& !mb_busy),/      .inj_req (inj_req[1]),/@test_int6_cross@test_inject_waits_for_mbist_core1
x_inj_retarget@pe_dbg.v@s/^            inj_v <= 1'b0;$/            inj_v <= inj_v;/;s/^            inj_v       <= 1'b0;$/            inj_v       <= inj_v;/@test_int6_cross@test_inject_retarget_dropped
# SpaceWire node on the Protocol Block (firmware/spw_pb.pe, docs/spacewire.md; the DS line unit
# pe_spw and its five spw_* controls left with step 4): one planted bug in place of each of them
spw_pb_par_even@firmware/spw_pb.pe@s/^        ldi r0, 0xFF            ; CTRL all on: drop and fill pairs, odd parity, rx, tx$/        ldi r0, 0xF7/@test_spw@test_spw_pb_tx_line
spw_pb_first_null_p1@pe_sym.v@s/ttail <= 1'b0; st_fill/ttail <= 1'b1; st_fill/@test_spw@test_spw_pb_tx_line
spw_pb_no_reset@firmware/spw_pb.pe@s/^        jz er_c                 ; D = S = 0: nothing to reset/        jmp er_c/@test_spw@test_spw_pb_reset_order
spw_pb_reset_gap_long@firmware/spw_pb.pe@s/^        pbwrite TXD, r0             ; falls one Run bit, 2 clocks = 40 ns, later)/        pbwrite TXD, r0\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop/@test_spw@test_spw_pb_reset_order
spw_pb_disc_short@firmware/spw_pb.pe@s/^.equ QCLK, 38 /.equ QCLK, 30 /@test_spw@test_spw_pb_disconnect_time
spw_pb_null_kept@firmware/spw_pb.pe@s/^        ldi r0, 0xFF            ; CTRL all on: drop and fill pairs, odd parity, rx, tx$/        ldi r0, 0xBF/@test_spw@test_spw_pb_link
# Delay lines of P0 to P3 (pe_dly, int5 D1, docs/dly.md)
d_tap_off_by_one@pe_dly.v@s/wire \[47:0\] x = {{(47-NT){t\[NT\]}}, t, a};/wire [47:0] x = {{(48-NT){t[NT]}}, t};/@test_dly@test_dly_output_taps
d_tap_pair_swapped@pe_dly.v@s/pe_dly_mux4 u_m (.d(x\[4\*g+:4\]), .s(tap\[1:0\]), .y(m1\[g\]));/pe_dly_mux4 u_m (.d(x[4*g+:4]), .s({tap[1], tap[0] ^ (g == 5 ? 1'b1 : 1'b0)}), .y(m1[g]));/@test_dly@test_dly_output_taps
d_tap_top_group@pe_dly.v@s/pe_dly_mux4 u_m3 (.d({t\[NT\], m2}), .s(tap\[5:4\]), .y(m3));/pe_dly_mux4 u_m3 (.d({m2[0], m2}), .s(tap[5:4]), .y(m3));/@test_dly@test_dly_output_taps
d_oe_other_register@pe_dly.v@s/u_oe  (.a(oe_in\[i\]),  .tap(otap\[6\*i+:6\]), .on(oon\[i\]), .y(oe_dly\[i\]));/u_oe  (.a(oe_in[i]),  .tap(tap_q[6*i+24+:6]), .on(oon[i]), .y(oe_dly[i]));/@test_dly@test_dly_output_taps
d_oe_tap_plus_one@pe_dly.v@s/u_oe  (.a(oe_in\[i\]),  .tap(otap\[6\*i+:6\]), .on(oon\[i\]), .y(oe_dly\[i\]));/u_oe  (.a(oe_in[i]),  .tap(otap[6*i+:6] ^ 6'd1), .on(oon[i]), .y(oe_dly[i]));/@test_dly@test_dly_output_taps
d_oe_not_delayed@project.v@s/assign uio_oe  = {pad_oe\[7:4\], dly_oe};/assign uio_oe  = pad_oe;/@test_dly@test_dly_output_taps
d_out_p0_not_delayed@project.v@s/assign uio_out = {pad_out\[7:4\], dly_out};/assign uio_out = {pad_out[7:4], dly_out[3:1], pad_out[0]};/@test_dly@test_dly_output_taps
d_in_other_register@pe_dly.v@s/.tap(tap_q\[6\*i+24+:6\]), .on(on_q\[i+4\]),/.tap(tap_q[6*i+:6]), .on(on_q[i]),/@test_dly@test_dly_input_taps
d_in_not_delayed@project.v@s/wire \[7:0\] pins_d = {uio_in\[7:4\], pin_dly};/wire [7:0] pins_d = uio_in;/@test_dly@test_dly_input_taps
d_in_tap_off_by_one@pe_dly.v@s/wire \[47:0\] x = {{(47-NT){t\[NT\]}}, t, a};/wire [47:0] x = {{(48-NT){t[NT]}}, t};/@test_dly@test_dly_input_taps
d_reset_not_bypass@pe_dly.v@0,/en_q  <= 8'd0;/s//en_q  <= 8'h0F;/@test_dly@test_dly_registers
d_soft_reset_keeps@pe_dly.v@s/    end else if (soft_rst) begin/    end else if (1'b0) begin/@test_dly@test_dly_reset_bypass
d_on_after_soft_reset@pe_dly.v@s/      on_q    <= (soft_rst ? 8'd0 : en_q) \&/      on_q    <= (en_q | on_q) \&/@test_dly@test_dly_reset_bypass
d_cal_fail_ignored@pe_dly.v@s/      on_q    <= (soft_rst ? 8'd0 : en_q) \& ((still \& {8{cal_ok}}) | (~still \& on_q));/      on_q    <= soft_rst ? 8'd0 : en_q;/@test_dly@test_dly_calibration_out_of_range
d_cal_min_ignored@pe_dly.v@s/cal_ok <= (cnt >= CAL_MIN) \&\& !(cnt > CAL_MAX);/cal_ok <= !(cnt > CAL_MAX);/@test_dly@test_dly_calibration_out_of_range
d_cal_max_ignored@pe_dly.v@s/cal_ok <= (cnt >= CAL_MIN) \&\& !(cnt > CAL_MAX);/cal_ok <= (cnt >= CAL_MIN);/@test_dly@test_dly_calibration_out_of_range
d_cal_compare_inverted@pe_dly.v@s/if (cs_s\[j\] != cs_s\[1\]) cnt = j\[5:0\] - 6'd1;/if (cs_s[j] == cs_s[1]) cnt = j[5:0] - 6'd1;/@test_dly@test_dly_calibration_corners
d_cal_counts_one_more@pe_dly.v@s/if (cs_s\[j\] != cs_s\[1\]) cnt = j\[5:0\] - 6'd1;/if (cs_s[j] != cs_s[1]) cnt = j[5:0];/@test_dly@test_dly_calibration_corners
d_cal_sampled_late@pe_dly.v@s/if (cal_cnt == 6'd1) cs_m <= cal_t;/if (cal_cnt == 6'd2) cs_m <= cal_t;/@test_dly@test_dly_calibration_corners
d_cal_not_read@pe_core.v@s/assign dly_rcal = ins\[6\];/assign dly_rcal = 1'b0;/@test_dly@test_dly_registers
d_bit6_reads_enable@pe_dly.v@s/{en_q\[sel0\], fine_q \&\& sel0 == 3'd0, tap_q\[6\*sel0+:6\]};/{en_q[sel0], en_q[sel0], tap_q[6*sel0+:6]};/@test_dly@test_dly_registers
d_core1_wins@pe_dly.v@s/if (we0 \&\& sel0 == k\[2:0\]) begin/if (we0 \&\& sel0 == k[2:0] \&\& !(we1 \&\& sel1 == k[2:0])) begin/@test_dly@test_dly_core0_wins
d_core1_write_lost@pe_dly.v@s/end else if (we1 \&\& sel1 == k\[2:0\]) begin/end else if (we1 \&\& !we0 \&\& sel1 == k[2:0]) begin/@test_dly@test_dly_core0_wins
d_train_tap_off_by_one@pe_dly.v@s/wire \[47:0\] x = {{(47-NT){t\[NT\]}}, t, a};/wire [47:0] x = {{(48-NT){t[NT]}}, t};/@test_dly@test_dly_skew_training
a_chip_dly_core1_wins@pe_dly.v@s/if (we0 \&\& sel0 == k\[2:0\]) begin/if (we0 \&\& sel0 == k[2:0] \&\& !(we1 \&\& sel1 == k[2:0])) begin/@test_iss_chip@test_iss_chip_random
a_chip_dly_write_lost@pe_dly.v@s/end else if (we1 \&\& sel1 == k\[2:0\]) begin/end else if (we1 \&\& !we0 \&\& sel1 == k[2:0]) begin/@test_iss_chip@test_iss_chip_random
a_chip_dly_soft_reset_keeps@pe_dly.v@s/    end else if (soft_rst) begin/    end else if (1'b0) begin/@test_iss_chip@test_iss_chip_random
# Eye training firmware (firmware/dly_train.pe, int5 D3, docs/dly.md): one line of the firmware changed
f_train_run_end@firmware/dly_train.pe@s/sub r3, r0              ; the middle/nop                     ; the middle/@test_dly_train@test_train_input_corners
f_train_no_count@firmware/dly_train.pe@s/addi r5, 1              ; a wrong byte/nop/@test_dly_train@test_train_input_corners
f_train_map_shift@firmware/dly_train.pe@s/^tmap:   ldi r0, MAP             ; map store/tmap:   ldi r0, MAP+1/@test_dly_train@test_train_input_corners
f_train_wrong_line@firmware/dly_train.pe@s/^        jz sro$/        jmp sro/@test_dly_train@test_train_input_corners
f_train_no_range_check@firmware/dly_train.pe@s/jnc norng               ; out of range: the line stays off/nop/@test_dly_train@test_train_out_of_range
f_train_drift_inverted@firmware/dly_train.pe@s/jc cnext                ; moved/jnc cnext               ; moved/@test_dly_train@test_train_retrain_rule
f_train_relim_ignored@firmware/dly_train.pe@s/jnc cfar                ; too far/nop                     ; too far/@test_dly_train@test_train_retrain_rule
f_train_scale_no_ratio@firmware/dly_train.pe@s/^smul:   add r0, r7  /smul:   add r0, r2  /@test_dly_train@test_train_retrain_rule
f_train_scale_no_round@firmware/dly_train.pe@s/shr r0                  ; r0 = cal0 . 2, for rounding/ldi r0, 0/@test_dly_train@test_train_retrain_rule
f_train_no_lost@firmware/dly_train.pe@s/jnc lost                ; out of range now/nop/@test_dly_train@test_train_retrain_rule
f_train_out_no_host@firmware/dly_train.pe@s/rxb r5                  ; it answers/nop                     ; it answers/@test_dly_train@test_train_output_host_assisted
f_train_out_run_end@firmware/dly_train.pe@s/sub r3, r0              ; the middle/nop                     ; the middle/@test_dly_train@test_train_output_host_assisted
# and the RTL under it: every tap one too far
f_train_rtl_tap_off_by_one@pe_dly.v@s/wire \[47:0\] x = {{(47-NT){t\[NT\]}}, t, a};/wire [47:0] x = {{(48-NT){t[NT]}}, t};/@test_dly_train@test_train_input_corners
# R7 fractional tick generator in the core (int6, docs/tickgen.md)
r7_dly_decode_wide@pe_core.v@s/end else if (ins\[4:3\] == 2'b01 \&\& !ins\[5\]) begin/end else if (ins[4:3] == 2'b01) begin/;s/if (ins\[7:6\] == 2'b10) begin/if (ins[7]) begin/@test_tickgen_chip@test_tick_decode
r7_no_stall@pe_core.v@s/else if (!tg_ready) pc_d = pc_q;/else if (!tg_ready) pc_d = pc_d;/@test_tickgen_chip@test_tick_square_waves
r7_late_not_ored@pe_core.v@s/assign late     = {late1_q | tg_late_h\[1\], late0_q | tg_late_h\[0\]};/assign late     = {late1_q, late0_q};/@test_tickgen_chip@test_tick_late_reset_stop
r7_run_ignores_halt@pe_core.v@s/\.run  (run\[0\] \&\& !hlt0_q),/.run  (run[0]),/@test_tickgen_chip@test_tick_late_reset_stop
r7_no_clear@pe_core.v@s/\.clear(soft_rst),/.clear(1'b0),/@test_tickgen_chip@test_tick_late_reset_stop
r7_wsel_swapped@pe_core.v@s/\.wsel (ins\[7:6\]),/.wsel ({ins[6], ins[7]}),/@test_tickgen_chip@test_tick_square_waves
r7_wdata_swapped@pe_core.v@s/\.wdata({rd_val, rs_val}),/.wdata({rs_val, rd_val}),/@test_tickgen_chip@test_tick_square_waves
r7_take_other_slot@pe_core.v@s/\.take (exec \&\& slot \&\& tf_take_c),/.take (exec \&\& !slot \&\& tf_take_c),/@test_tickgen_chip@test_tick_square_waves
r7_nb_z_inverted@pe_core.v@s/if (ins\[0\]) z_d = !tg_ready;/if (ins[0]) z_d = tg_ready;/@test_iss_diff@test_iss_random_tick
# MBIST in the chip (int6): host commands 0x48/0x49, BIST pins of the five macros, func_hold
mb_prog_not_held@pe_progmem1k.v@s/wire       men = !bist_hold;/wire       men = 1'b1;/@test_mbist_chip@test_datasheet_rule_at_the_macros
mb_capmem_not_held@pe_progmem.v@s/wire       men = !bist_hold;/wire       men = 1'b1;/@test_mbist_chip@test_datasheet_rule_at_the_macros
mb_shm_not_held@pe_shm.v@s/\.men  (s_men \&\& !bist_hold),/.men  (s_men),/@test_mbist_chip@test_datasheet_rule_at_the_macros
mb_hold_wrong_macro@project.v@s/\.bist_hold(mb_hold\[3\]),/.bist_hold(mb_hold[0]),/@test_mbist_chip@test_datasheet_rule_at_the_macros
mb_en_missing_prog1@project.v@s/\.bist_en  (mb_en\[3\]),/.bist_en  (1'b0),/@test_mbist_chip@test_all_macros_pass
mb_en_missing_shm1@project.v@s/\.bist_en  (mb_en\[4\]),/.bist_en  (1'b0),/@test_mbist_chip@test_all_macros_pass
mb_en_swapped@project.v@s/\.bist_en  (mb_en\[1\]),/.bist_en  (mb_en[9]),/;s/\.bist_en  (mb_en\[2\]),/.bist_en  (mb_en[1]),/;s/mb_en\[9\]/mb_en[2]/@test_mbist_chip@test_datasheet_rule_at_the_macros
mb_dout_swapped@project.v@s/\.dout(mb_dout1), \.syn_in(mb_syn0)/.dout(capmem_rdata), .syn_in(mb_syn0)/;s/\.dout(capmem_rdata), \.syn_in(mb_syn1)/.dout(mb_dout1), .syn_in(mb_syn1)/@test_mbist_chip@test_fault_is_found
mb_bist_clk_off@pe_progmem1k.v@s/\.A_BIST_CLK (sram_clk),/.A_BIST_CLK (1'b0),/@test_mbist_chip@test_all_macros_pass
mb_big_wrong@project.v@s/\.BIG(5'b01001)/.BIG(5'b00001)/@test_mbist_chip@test_all_macros_pass
mb_big_wrong_fault@project.v@s/\.BIG(5'b01001)/.BIG(5'b00001)/@test_mbist_chip@test_fault_is_found
mb_no_run_refusal@pe_hostif.v@s/(state == S_MBIST) \&\& (run == 4'd0);/(state == S_MBIST);/@test_mbist_chip@test_refused_while_a_hart_runs
mb_refusal_core0_only@pe_hostif.v@s/(state == S_MBIST) \&\& (run == 4'd0);/(state == S_MBIST) \&\& (run[1:0] == 2'd0);/@test_mbist_chip@test_refused_while_a_hart_runs
mb_index_off_by_one@pe_hostif.v@s/assign mb_idx     = stat_idx;/assign mb_idx     = stat_idx + 4'd1;/@test_mbist_chip@test_all_macros_pass
mb_index_no_increment@pe_hostif.v@s/S_MBIST_R: stat_idx <= stat_idx + 4'd1;/S_MBIST_R: stat_idx <= stat_idx;/@test_mbist_chip@test_all_macros_pass
mb_ctrl_runs_in_test@pe_hostif.v@s/run      <= mb_busy ? 4'd0 : /run      <= /@test_mbist_chip@test_run_blocks_start_and_writes
mb_writes_in_test@pe_hostif.v@s/|run\[1:0\]) || mb_busy;/|run[1:0]);/@test_mbist_chip@test_run_blocks_start_and_writes
mb_read_ahead_kept@pe_shm.v@s/      if (bist_hold) pv <= 1'b0;//@test_mbist_chip@test_firmware_after_mbist
mb_soft_reset_stops@project.v@/pe_mbist #/,/);/ s/\.rst_n     (rst_s),/.rst_n     (rst_s \&\& !soft_rst),/@test_mbist_chip@test_soft_reset_during_run
mb_cfg_alg_lost@pe_hostif.v@s/assign mb_cfg     = rx_byte;/assign mb_cfg     = {4'd0, rx_byte[3:0]};/@test_mbist_chip@test_all_macros_pass
# Shift unit in the chip (int7): decode, owner, stall, .nb, pins, host command, soft reset, MBIST
su_decode_ins3@pe_core.v@s/wire       su_op    = (op == OP_X) \&\& !ins\[11\] \&\& ins\[4\];/wire       su_op    = (op == OP_X) \&\& !ins[11] \&\& (ins[4] || ins[3]);/@test_tickgen_chip@test_tick_decode_all
su_decode_no_ins11@pe_core.v@s/wire       su_op    = (op == OP_X) \&\& !ins\[11\] \&\& ins\[4\];/wire       su_op    = (op == OP_X) \&\& ins[4];/@test_iss_diff@test_iss_random_su
su_owner_ignored@pe_core.v@s/wire       su_mine  = slot ? su_own\[1\] : su_own\[0\];/wire       su_mine  = 1'b1;/@test_su_chip@test_su_chip_owner
su_owner_swapped@project.v@s/\.su_own      ({su_owner\[0\], !su_owner\[0\]}),/.su_own      ({!su_owner[0], su_owner[0]}),/@test_su_chip@test_su_chip_owner
su_no_stall@pe_core.v@s/          end else if (su_stall) begin/          end else if (1'b0) begin/@test_su_chip@test_su_chip_spi_master
su_nb_no_z@pe_core.v@/end else if (su_stall) begin/,/else pc_d = pc_q;/ s/if (ins\[6\]) z_d = 1'b1;/if (ins[6]) z_d = z_q;/@test_su_chip@test_su_chip_owner
su_other_keeps_rd@pe_core.v@/if (!su_mine) begin/,/end else if (su_stall) begin/ s/rf_we    = 1'b1;/rf_we    = 1'b0;/@test_su_chip@test_su_chip_owner
su_sel_bit4_lost@pe_core.v@s/assign su_sel   = {ins\[5\], ins\[3:0\]};/assign su_sel   = {1'b0, ins[3:0]};/@test_su_chip@test_su_chip_spi_master
su_wired_and_no_low@project.v@s/\.peer_low (c1_low | pb_low1),/.peer_low (c1_low),/@test_su_chip@test_su_chip_wired_and
pad_no_half@project.v@s/  wire \[7:0\] core_pad = core_pin_out ^ core_pin_x;/  wire [7:0] core_pad = core_pin_out;/@test_su_chip@test_su_chip_half_clock_pads
# r5: since daf85266 (2026-12-08) .fine_tsel(su_tsel) is on two lines (the Protocol Block's output and the
# delay lines' input); the edit is limited to the delay lines' instance (an output tied to 2'd0 did not build)
pad_fine_not_su@project.v@/ u_dly (/,/);/ s/\.fine_tsel(su_tsel),/.fine_tsel(2'd0),/@test_su_chip@test_su_chip_fine_edges
su_wired_and_no_oe@project.v@s/\.peer_oe  (c1_oe | pb_oe),/.peer_oe  (c1_oe),/@test_su_chip@test_su_chip_uart
su_pad_direct@project.v@s/wire \[7:0\] pad_oe  = core_pin_oe;/wire [7:0] pad_oe  = (core_pin_oe | su_oe);/;s/wire \[7:0\] pad_out = core_pad;/wire [7:0] pad_out = (core_pad | (su_out \& su_oe));/@test_su_chip@test_su_chip_uart
su_cmd_wrong_bit@pe_hostif.v@s/S_SU_OWN: su_owner <= rx_byte\[1:0\];/S_SU_OWN: su_owner <= {rx_byte[0], rx_byte[1]};/@test_su_chip@test_su_chip_owner
su_no_soft_reset@project.v@/pe_pblock u_pblock (/,/);/ s/\.clear   (soft_rst),/.clear   (1'b0),/@test_su_chip@test_su_chip_reset_mbist
su_mbist_clears@project.v@/pe_pblock u_pblock (/,/);/ s/\.clear   (soft_rst),/.clear   (soft_rst || mb_busy),/@test_su_chip@test_su_chip_reset_mbist
su_pins_in_early@project.v@/pe_pblock u_pblock (/,/);/ s/\.pins_in (su_pin_s),/.pins_in (su_pin_m),/@test_iss_diff@test_iss_random_su
# Second Protocol Block (core 1, u_pblock1, 4a2): its pins, its owner hart, the owner bit, its
# refused settings (a path from the other core into a block's hart port: formal/run_formal_pbiso.sh)
pb1_no_pads@project.v@s/ | (su1_oe \& ~su1_v1);/;/;s/ | (su1_oe \& ~(su1_v1 ^ su1_flip));/;/;s/= su_oe | su1_oe;/= su_oe;/@test_two_pb@test_two_pb_uart_and_spi
pb1_no_hart@project.v@s/\.su_own      ({su_owner\[1\], !su_owner\[1\]}),/.su_own      (2'b00),/@test_two_pb@test_two_pb_uart_and_spi
pb1_owner_bit0@project.v@s/\.su_own      ({su_owner\[1\], !su_owner\[1\]}),/.su_own      ({su_owner[0], !su_owner[0]}),/@test_su_chip@test_su_chip_owner
pb1_owner_ignored@project.v@s/\.su_own      ({su_owner\[1\], !su_owner\[1\]}),/.su_own      (2'b11),/@test_su_chip@test_su_chip_owner
pb1_lcfg_taken@pe_pblock.v@s/wire        hl_we  = wr_ok \&\& (ADV != 0) \&\& /wire        hl_we  = wr_ok \&\& /@test_two_pb@test_two_pb_lcfg_refused_rx_kept
pb1_no_late@pe_pblock.v@s/ || st_sup || adv0_rej) cfg_late/ || st_sup) cfg_late/@test_two_pb@test_two_pb_late_stops_setup
# G5 edge timing: the falling-edge sample replaced by the rising one (one sample per clock)
edge_no_fall@pe_pblock.v@s/  wire        eb     = fin_r\[0\] ^ edgr\[5\];/  wire        eb     = rin[0] ^ edgr[5];/@test_su_edge@test_su_edge_interval_sum
# G5 edge timing: the falling-edge sample wired to one fixed lane (P4) instead of rxp
edge_fall_lane_fixed@pe_pblock.v@s/  wire \[7:0\]  fin_r  = rotr(pins_fin, rxp);/  wire [7:0]  fin_r  = rotr(pins_fin, 3'd4);/@test_su_edge@test_su_edge_interval_sum
# G5 emode 2: MIDMIN ignored for the a sample (cell boundaries taken as middle edges)
edge_midmin_ignored@pe_pblock.v@s/  wire        c_m0   = e0 \&\& (c_since >= midmin);/  wire        c_m0   = e0;/@test_su_edge@test_su_edge_classify_receive
# G5 emode 2: the bit read from the sample before the edge instead of after it
edge_bit_before@pe_pblock.v@s/  wire        c_bit  = c_m1 ? eb : ea;/  wire        c_bit  = c_m1 ? ea : elast;/@test_su_edge@test_su_edge_classify_receive
# G5 emode 2: the frame never ends (no fend, frame stays 1)
edge_end_never@pe_pblock.v@s/  wire        c_end  = e_act \&\& emode\[1\] \&\& c_data \&\& c_stop;/  wire        c_end  = 1'b0;/;s/        end else if (c_stop) begin/        end else if (1'b0) begin/@test_su_edge@test_su_edge_frame_noise
# G10 in the chip: the rule's drop does not stop the words (FIFO push not gated)
frule_drop_ignored@pe_pblock.v@s/  wire rpush_ok = rp_v \&\& rspace \&\& !fb_rx \&\& !fr_drop \&\& !rmerge;/  wire rpush_ok = rp_v \&\& rspace \&\& !fb_rx \&\& !rmerge;/@test_su_edge@test_su_edge_frame_rules
# G10 in the chip: the frame start never reaches the rules (positions run on across frames)
frule_no_start@pe_pblock.v@s/    else if (clear || fr_start) fr_idx <= 11'd0;/    else if (clear) fr_idx <= 11'd0;/@test_su_edge@test_su_edge_frame_rules
frule_lane_rearm_ignored@pe_pblock.v@s/  wire        c_stop = h_late || (c_quiet \&\& !vln) || fr_rq || /  wire        c_stop = h_late || (c_quiet \&\& !vln) || /@test_su_edge@test_su_edge_lane_rearm
# G5-b edge-resynchronized sampling (emode 3, test_su_usb_rx)
rxs_no_resync@pe_pblock.v@s/      if (ed) rx_step = {1'b0, 10'd0, finit};/      if (1'b0) rx_step = {1'b0, 10'd0, finit};/@test_su_usb_rx@test_su_usb_rx_slow
rxs_sample_at_edge@pe_pblock.v@s/      else rx_step = {h1 == rx_hf, h1, fr};/      else rx_step = {h1 == 9'd1, h1, fr};/@test_su_usb_rx@test_su_usb_rx_slow
rxs_no_fraction@pe_pblock.v@s/  wire        rx_cy  = fon \&\& !rx_fs\[12\];/  wire        rx_cy  = 1'b0;/@test_su_usb_rx@test_su_usb_rx_fast
# r5: the emode 3 line this control meant gained !v_lo2 && !v_lo2_q (5ef6c02e, 2026-12-04), and the edit
# then landed on the emode 2 line of the same text; it is moved back to the emode 3 line
rxs_sync_bit_data@pe_pblock.v@s/          s_r <= c_data \&\& !c_end \&\& !v_lo2 \&\& !v_lo2_q;/          s_r <= 1'b1;/@test_su_usb_rx@test_su_usb_rx_nominal
rxs_keep_partial@pe_pblock.v@s/        if (r_done || r_fl || ((e3 || e2r) \&\& c_end)) begin/        if (r_done || r_fl) begin/@test_su_usb_rx@test_su_usb_rx_nominal
# G8 in the chip: the pulse never reaches the lanes
pulse_no_drive@pe_pblock.v@s/  wire       p_on     = p_drv \&\& !act \&\& on;/  wire       p_on     = 1'b0;/@test_su_edge@test_su_edge_pulse_pins
pulse_soft_reset_drives@pe_pblock.v@s/  wire       p_on     = p_drv \&\& !act \&\& on;/  wire       p_on     = p_drv \&\& !act \&\& en \&\& (mode != M_OFF);/@test_su_edge@test_su_edge_pulse_soft_reset
pulse_drives_unit_off@pe_pblock.v@s/  wire       p_on     = p_drv \&\& !act \&\& on;/  wire       p_on     = p_drv \&\& !act \&\& !clear;/@test_su_edge@test_su_edge_pulse_unit_off
# G12 lane pair and symbol link (test_su_sym)
sym_pair_no_toggle@pe_pblock.v@s/      csl  = (k == 0) ? ps_ref ^ (clv_in == lv_prev) : ps_ref;/      csl  = ps_ref;/@test_su_sym@test_su_sym_pair_bytes
sym_pair_end_idle@pe_pblock.v@s/  wire       didle_p = pair_tx ? pd_ref : didle;/  wire       didle_p = didle;/@test_su_sym@test_su_sym_pair_bytes
sym_pair_rx_one_lane@pe_pblock.v@s/  wire       pr_e  = pair_rx \&\& ((rin\[0\] ^ rin\[1\]) != xr_q);/  wire       pr_e  = pair_rx \&\& (rin[0] != xr_q);/@test_su_sym@test_su_sym_pair_bytes
sym_rx_no_high@pe_pblock.v@s/      rp_h <= sym_rx ? sy_d\[9:8\] : {1'b0, r_tl};/      rp_h <= {1'b0, r_tl};/@test_su_sym@test_su_sym_rx
sym_tx_no_push@pe_pblock.v@s/  wire        s_push = sym_tx \&\& sl_v \&\& (f_room || (dt \&\& nb_pop)) \&\& !fb_busy;/  wire        s_push = 1'b0;/@test_su_sym@test_su_sym_tx
sym_rx_words@pe_pblock.v@s/      rp_v <= (sym_rx ? sy_v : (e_act \&\& !e3 \&\& !e2r) ? e_push : rpush) \&\& !rflush;/      rp_v <= ((e_act \&\& !e3 \&\& !e2r) ? e_push : rpush) \&\& !rflush;/@test_su_sym@test_su_sym_rx
sym_no_resync@pe_pblock.v@s/  assign s_sync = sym_rx \&\& (!sym_rx_q || rflush);/  assign s_sync = sym_rx \&\& !sym_rx_q;/@test_su_sym@test_su_sym_resync
# outputs known through reset (test_reset_x, plan 28.14 (a)): the pad output flip-flops lose their reset value
reset_x_pad_out@pe_pad.v@s/^      pin_out <= 8'd0;$/      pin_out <= pin_out;/@test_reset_x@test_outputs_known
# G6 start pattern and quiet watch (test_su_g6)
g6_mask_ignored@pe_pblock.v@s/(((sp_next ^ spv) \& spm) == 12'd0)/((sp_next ^ spv) == 12'd0)/@test_su_g6@test_su_g6_start_pattern
g6_match_is_data@pe_pblock.v@s/  assign sp_ok = !sp_on || sp_m;/  assign sp_ok = !sp_on || sp_m || sp_hit;/@test_su_g6@test_su_g6_start_pattern
g6_flush_keeps_match@pe_pblock.v@s/      if (!sp_on || rflush || fr_end) begin sp_m/      if (!sp_on || fr_end) begin sp_m/@test_su_g6@test_su_g6_start_pattern
g6_quiet_no_restart@pe_pblock.v@s/      q_cnt  <= (qiet == 8'd0 || q_src != q_last || !q_go) ? 8'd0 :/      q_cnt  <= (qiet == 8'd0 || !q_go) ? 8'd0 :/@test_su_g6@test_su_g6_quiet
g6_quiet_off_by_one@pe_pblock.v@s/{1'b0, q_cnt} + 9'd1 >= {1'b0, qiet} \&\& q_src/{1'b0, q_cnt} >= {1'b0, qiet} \&\& q_src/@test_su_g6@test_su_g6_quiet
g6_quiet_equal_only@pe_pblock.v@s/{1'b0, q_cnt} + 9'd1 >= {1'b0, qiet} \&\& q_src/{1'b0, q_cnt} + 9'd1 == {1'b0, qiet} \&\& q_src/@test_su_g6@test_su_g6_quiet_lowered
# G1 to G3 in the chip, line mode through the host (test_su_linemode)
lm_line_w_ignored@pe_hostif.v@s/              lw_we <= 1'b1;/              lw_we <= 1'b0;/@test_su_linemode@test_su_linemode_tx
lm_shm_not_busy@project.v@s/  wire        l_busy   = su_fbbusy;/  wire        l_busy   = 1'b0;/@test_su_linemode@test_su_linemode_tx
lm_done_no_end@project.v@s/  assign su_rxend = su_rxarm \&\& ((su_fre \&\& !fr_drop) || su_qev);/  assign su_rxend = su_rxarm \&\& (1'b0 || su_qev);/@test_su_linemode@test_su_linemode_rx
lm_dropped_frame_ends@project.v@s/  assign su_rxend = su_rxarm \&\& ((su_fre \&\& !fr_drop) || su_qev);/  assign su_rxend = su_rxarm \&\& (su_fre || su_qev);/@test_su_linemode@test_su_linemode_rx_filter
lm_rx_store_after_done@project.v@s/      .rx_on   (su_rxarm),/      .rx_on   (1'b1),/@test_su_linemode@test_su_linemode_rx_done_holds
lm_rx_store_64@pe_pblock.v@s/  wire        r_room   = (rx_len\[10:1\] < {3'd0, r_lim});/  wire        r_room   = (rx_len < 11'd64);/@test_su_linemode@test_su_linemode_rx_store
lm_rx_store_txbase_ignored@pe_pblock.v@s/  wire \[6:0\]  r_lim    = (txbase\[5:0\] == 6'd0) ? 7'd64 : {1'b0, txbase\[5:0\]};/  wire [6:0]  r_lim    = 7'd64;/@test_su_linemode@test_su_linemode_rx_store
lm_rx_no_flush@pe_pblock.v@s/      end else if (fb_rx \&\& rx_on \&\& fr_end \&\& rx_len\[0\] \&\& r_room \&\& !rbw) rfl <= 1'b1;/      end/@test_su_linemode@test_su_linemode_rx_store
lm_tail_not_pushed@pe_pblock.v@s/  wire \[2:0\]  f_end  = tail\[7\] ? 3'd6 : 3'd0;   \/\/ the state after a frame's last entry/  wire [2:0]  f_end  = 3'd0;/@test_su_linemode@test_su_linemode_tail
lm_tail_lane_value@pe_pblock.v@s/: tail\[6:0\]}/: tail[6:2], 2'b00}/@test_su_linemode@test_su_linemode_tail
lm_idle_zero_ignored@pe_pblock.v@s/  wire        pz     = smpr\[6\];/  wire        pz     = 1'b0;/@test_su_linemode@test_su_linemode_idle_zero
g6_qpair_ignored@pe_pblock.v@s/  wire        q_src = qpair ? (rin\[0\] ^ rin\[1\]) : rin\[0\];/  wire        q_src = rin[0];/@test_su_g6@test_su_g6_quiet_pair
g6_qarm1_ignored@pe_pblock.v@s/  wire        q_go  = !qarm1 || q_armd;   \/\/ counting allowed/  wire        q_go  = 1'b1;/@test_su_g6@test_su_g6_quiet_pair
lm_etx_any_hart@pe_core.v@s/            if (!su_mine) ;/            if (1'b0) ;/@test_su_linemode@test_su_linemode_owner
lm_erxw_any_hart@pe_core.v@s/            if (!su_mine) z_d = 1'b1;/            if (1'b0) z_d = 1'b1;/@test_su_linemode@test_su_linemode_owner
lm_no_cfg_hold@project.v@s/      .cfg_hold(l_busy || rx_own),/      .cfg_hold(1'b0),/@test_su_linemode@test_su_linemode_switch_waits
# step 4 (pe_rmii removed): the hold of a switch by the Protocol Block's own frame, and by its own armed receive
# lm_cfg_hold_no_busy (cfg_hold without l_busy) is equivalent since pe_rmii was removed (step 4):
# l_busy = su_fbbusy, the same signal pe_pblock's cfg_ok already checks (!fb_busy). Both together:
lm_cfg_hold_no_busy_both@project.v+pe_pblock.v@s/      .cfg_hold(l_busy || rx_own),/      .cfg_hold(rx_own),/;s/  wire        cfg_ok = cfg_we \&\& !fb_go \&\& !fb_busy \&\& !cfg_hold;/  wire        cfg_ok = cfg_we \&\& !fb_go \&\& !cfg_hold;/@test_su_linemode@test_su_linemode_switch_waits
lm_cfg_hold_no_rxown@project.v@s/      .cfg_hold(l_busy || rx_own),/      .cfg_hold(l_busy),/@test_su_linemode@test_su_linemode_switch_waits
# 4f commit 3: RMII 100 Mbit/s on the Protocol Block (test_su_lmod_tx100)
# the emode 3 receiver's samples at DIVI 1 hold the transmit start again (rx_idle sees them): no frame starts
lmod100_e3_holds_tx@pe_pblock.v@s/  wire rx_idle = !dl_any \&\& !stb \&\& (pair_rx || e3_d || (!sv/  wire rx_idle = !dl_any \&\& !stb \&\& (pair_rx || (!sv/@test_su_lmod@test_su_lmod_tx100
# rmii_pb.pe at 100 Mbit/s without SLNK seg1: two clocks a dibit, the PHY model reads wrong dibits
lmod100_no_seg1@firmware/rmii_pb.pe@s/        ldi r0, 0x20            ; SLNK seg1/        ldi r0, 0x00            ; SLNK seg1/@test_su_lmod@test_su_lmod_tx100
# an arm request not taken leaves done of the frame before (01d722a6 for capture and transmit): rxwait reads it as new
rx_void_line_off@project.v@s/    end else if (rx_void) begin/    end else if (1'b0) begin/@test_rx_arm_void@test_rx_void_capture_line
# the same for RMII on the Protocol Block (rmii_pb.pe): done of the frame before stays after a request not taken
rx_void_line_off_rmii@project.v@s/    end else if (rx_void) begin/    end else if (1'b0) begin/@test_rx_arm_void@test_rx_void_rmii_capture
# the 01d722a6 form: a refused line-mode arm drops an armed receive
arm_refuse_disarms@project.v@s/    end else if (rx_take_lm) begin/    end else if (rx_arm \&\& lm_rx) begin/; s/      su_rxarm  <= 1'b1;/      su_rxarm  <= su_rxeok;/@test_rx_arm_void@test_rx_void_own_kept
# 31.5a (A): direct only from a frame start (bee4f3cf): SpaceWire's switch from Started to Run at DIVI 1 is a long bit
rate_frame_start_only_spw@pe_pblock.v@s/(act ? (dir_f || (sf \&\& d_cfg)) : /(act ? dir_f : /;s/(seg1 \&\& (dir_f || (d_cfg \&\& sf)))/(dir_f \&\& seg1)/@test_spw@test_spw_pb_tx_line50
# a line-mode arm taken whatever EDGE emode is (4f commit 5 removed): emode 0 and 1 arms are taken
rx_arm_any_emode@project.v@s/  wire        rx_take_lm = rx_arm \&\& lm_rx \&\& su_rxeok;/  wire        rx_take_lm = rx_arm \&\& lm_rx;/@test_su_linemode@test_su_linemode_rx_arm_needs_edge
# crc_ok counts the nibble left in the absorber only with eend again (the 4b form): net.pe reads a bad FCS at the done
# r5: since 5ef6c02e (2026-12-04, vln ends one clock after v_lo2_q) the done of RMII 100 comes with the absorber
# empty, crc_fin equals crc there and test_su_lmod_net100 cannot see this edit (rerun of 2026-12-24 on fb566984:
# SURVIVED); judged by the emode 2 test that asserts a done with the last nibble still in the absorber (cac 1)
lmod100_crc_late@pe_pblock.v@s/  assign crc_ok = (crc_fin == cres)/  assign crc_ok = ((eend ? crc_fin : crc) == cres)/@test_su_linemode@test_su_linemode_rx_crc_e2_end_fast
LIST
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_ALL FAIL ($caught of $total caught)"; exit 1; }
