#!/bin/bash
# shift 장치(pe_pblock.v)를 기능마다 일부러 약하게 만든 사본으로 test_su 의 해당 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_su.sh [jobs] [name-regex]   (default 3 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list: name @ sed script on src/pe_pblock.v @ test name in test_su.py.
# A control is "caught" when the sed changed the file and the selected test fails; it
# "SURVIVED" when the weakened RTL still passes, and is NOT_APPLIED when the sed did nothing.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-3}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t su_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name script filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  mkdir "$T/src" "$T/test"
  ln -s "$ROOT/docs" "$T/docs"   # test_su_usb_ref reads its reference trace from docs/line_unit_record
  if ! sed -e "$script" "$ROOT/src/pe_pblock.v" > "$T/src/pe_pblock.v" 2> "$LOG/$name.sed"; then
    echo "CONTROL $name SED_ERROR ($(head -1 "$LOG/$name.sed"))"; return; fi
  if cmp -s "$ROOT/src/pe_pblock.v" "$T/src/pe_pblock.v"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  cp "$ROOT"/test/test_su.py "$ROOT"/test/test_su_pinchk.py "$ROOT"/test/test_su_rxs.py "$ROOT"/test/test_su_line.py "$ROOT"/test/test_su_pair.py "$ROOT"/test/test_su_usb_ref.py "$ROOT"/test/test_su_fast.py "$ROOT"/test/test_su_rxs_end_e2.py "$ROOT"/test/tb_su.v "$ROOT"/test/Makefile.su "$T/test/"
  ( cd "$T/test" && timeout 3600 make -f Makefile.su -B NODUMP=1 SU_SRC="$T/src" COCOTB_TEST_FILTER="$filter" \
      COCOTB_TEST_MODULES=test_su,test_su_pinchk,test_su_rxs,test_su_line,test_su_pair,test_su_usb_ref,test_su_fast,test_su_rxs_end_e2 \
      > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  # a planted bug that does not compile proves nothing: no simulator image means BUILD_ERROR
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif ! compgen -G "$T/test/sim_build/*/sim.vvp" > /dev/null; then echo "CONTROL $name BUILD_ERROR (no sim.vvp; see $LOG/$name.log)"
  elif [ "$n" -eq 0 ]; then echo "CONTROL $name NO_TESTS (no selected test ran: $filter; see $LOG/$name.log)"
  elif [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# one-segment bits (W01/W11 = 0) also with a unit shorter than two clocks (pin-level checker)
pinchk_unit2_const@s/wire unit2    = hme ?/wire unit2    = 1'b1; wire unit2_x = hme ?/@test_pinchk_
# one-segment choice updated every clock instead of held from the bit start (pin-level checker)
pinchk_seg_per_clock@s/if (t_bit) one_seg <= one_seg_n;/if (1'b1) one_seg <= one_seg_n;/@test_pinchk_
# one-segment choice not held: the bit end follows the current settings (pin-level checker)
pinchk_seg_live@s/wire seg_last = ph || one_seg;/wire seg_last = ph || one_seg_n;/@test_pinchk_
# a DIVI write takes effect one clock late (pin-level checker, write phase sweep)
pinchk_divi_late@s/R_DIVI: divi   <= wdata;/R_DIVI: ;/;s/  reg  pre, wcfg_q;/  reg  pre, wcfg_q, divi_pv; reg [7:0] divi_pd;/;s/      wcfg_q <= wr_ok \&\& !tx_wsel;/      wcfg_q <= wr_ok \&\& !tx_wsel; divi_pv <= wr_ok \&\& sel == R_DIVI; divi_pd <= wdata; if (divi_pv) divi <= divi_pd;/@test_pinchk_
# pad rule staging of release -> high removed: the CLKC write sweep with half-clock units sees it
hoff_no_up_first@s/wire \[7:0\] up_first   = ~pin_oe/wire [7:0] up_first   = 8'd0 \& ~pin_oe/@test_half_clock_off_in_frame
# CLKC bit 1 applied at once inside a frame (no hm_f): defect 5
hm_live@s/wire        hme    = act ? hm_f : hm;/wire        hme    = hm;/@test_half_clock_toggle_in_frame
# fractional divider: the carry never adds a clock
frac_no_carry@s/xc    <= acc_rs ? f0_c : f_c;/xc    <= 1'b0;/@test_fraction
# fractional divider: the accumulator starts at 0 (the first carry one unit late)
frac_start_zero@s/facc  <= !fon ? 12'd0 : f0_c ? f0_sub\[11:0\] : f0_add\[11:0\];/facc  <= 12'd0;/@test_fraction
# stuffing one bit early (after n - 1 equal bits)
stuff_n_minus_1@s/wire       need_st = st_on \&\& (run_a == stn);/wire       need_st = st_on \&\& (run_a == stn - 4'd1);/@test_can_stuffing
# RX keeps the stuff bits (no destuffing)
destuff_keeps@s/wire       take_b = sv \&\& s_r \&\& !is_st \&\& sp_ok;/wire       take_b = sv \&\& s_r \&\& sp_ok;/@test_usb_nrzi_stuffing
# RX NRZI decoding inverted
nrzi_inverted@s/wire       nrz    = rnrzi ? (s_v\[0\] == rprev) : s_v\[0\];/wire       nrz    = rnrzi ? (s_v[0] != rprev) : s_v[0];/@test_usb_nrzi_stuffing
# sample strobe one unit later than SMP
strobe_late@s/if (m_seg1 \&\& smp != 2'd0 \&\& j == smp - 2'd1) begin/if (m_seg1 \&\& smp != 2'd0 \&\& j == smp) begin/@test_qspi_flash
# MSB first on four lanes: the two nibbles not swapped into send order
lane_order@s/(l == 2'd1) ? {v\[1:0\], v\[3:2\], v\[5:4\], v\[7:6\]} : {v\[3:0\], v\[7:4\]};/(l == 2'd1) ? {v[1:0], v[3:2], v[5:4], v[7:6]} : v;/@test_lanes_order_lengths
# CPHA ignored for the clock pin
cpha_ignored@s/: (ca \&\& (cp ^ cpha)));/: (ca \&\& cp));/@test_spi_modes
# table: segment 0 lengths of the two bit values swapped
table_len_swap@s/scnt   <= tbl ? (nb_one ? w10 : w00) : 8'd1;/scnt   <= tbl ? (nb_one ? w00 : w10) : 8'd1;/@test_ws2812
# a receive-only word drives the lanes
rxonly_drives@s/nx_drv   = (hk != K_RXO);/nx_drv   = 1'b1;/@test_qspi_flash
# device mode: launch on the sample edge without EARLY
device_launch@s/wire e_lau    = early ? e_smp : (cpha ? lead : trail);/wire e_lau    = early ? e_smp : (cpha ? trail : lead);/@test_device_spi
# arbitration: after a loss the SU keeps driving
arb_no_stop@s/wire       frc   = lost \&\& rbstop \&\& mst;/wire       frc   = 1'b0;/@test_can_arbitration
# RX overrun not flagged
no_overrun_flag@s/if (rp_v \&\& !rspace \&\& !fb_rx \&\& !fr_drop \&\& !rmerge) over <= 1'b1;/if (1'b0) over <= 1'b1;/@test_fifo_flags
# LSB-first RX bits not placed at their position in the word
lsb_rx_place@s/(rsr | ({4'd0, rdv} << rcnt\[2:0\]))/(rsr | {4'd0, rdv})/@test_lanes_order_lengths
# pad rule: release -> high in one edge
pad_up_both@s/wire \[7:0\] up_first   = ~pin_oe/wire [7:0] up_first   = 8'd0 \& ~pin_oe/@test_pad_rule
# pad rule: high -> release in one edge
pad_down_both@s/wire \[7:0\] down_first =  pin_oe/wire [7:0] down_first = 8'd0 \&  pin_oe/@test_pad_rule
# two-entry TX FIFO never full: a push overwrites a queued entry
tx_never_full@s/wire        tfull  = tcnt\[1\];/wire        tfull  = 1'b0;/@test_fifo_flags
# strobe line one stage short: SMP 3 is lost
stb_short@s/end else if (j < 2) begin/end else if (j < 1) begin/@test_onewire
# clear leaves the enable register
clear_keeps_ctrl@/end else if (clear) begin/,/end else if (wr_ok) begin/ s/ctrl <= 8'd0; pins <= 8'd0;/pins <= 8'd0;/@test_reset_and_clear
# emode 3 boundaries (test_su_rxs, Hermes review of 5cf765ee): DIVI 0 = 256, sample at the frame end
rxs_divi0_768@s/ : hn_base) + {9'd0, rx_cy};/ : {(divi == 8'd0), hn_base[8:0]}) + {9'd0, rx_cy};/@test_su_rxs_cadence
# r5: rxs_end_sample_data keeps its edit, which lands in the emode 2 branch (e2r) since the emode 3 line
# gained its v_lo2 terms; test_su_rxs_frames did not catch it there, test_su_rxs_end_e2 (r5, sub2) does.
# rxs_end_sample_data_e3 is the edit the control first meant: the frame-end sample of emode 3 taken as data.
rxs_end_sample_data@s/          s_r <= c_data \&\& !c_end;/          s_r <= c_data;/@test_su_rxs_end_e2
rxs_end_sample_data_e3@s/          s_r <= c_data \&\& !c_end \&\& !v_lo2 \&\& !v_lo2_q;/          s_r <= c_data \&\& !v_lo2 \&\& !v_lo2_q;/@test_su_rxs_frames
# G12 symbol bits against a line-mode frame (test_su_line, Hermes (2)): no symbol push while a frame is fed
sym_tx_during_frame@s/  wire        s_push = sym_tx \&\& sl_v \&\& (f_room || (dt \&\& nb_pop)) \&\& !fb_busy;/  wire        s_push = sym_tx \&\& sl_v \&\& (f_room || (dt \&\& nb_pop));/@test_line_frame_and_symbol_bits
# 4f direct shift (test_su_fast): one stage only (nb is the peek, as before 4f): bits repeat
# post-hoc (2026-11-30 09:18, after the first run): it survived the first test_su_fast_tx2, which then
# got its idle-before/after assert
fast_one_stage@s/  wire dt       = t_bit \&\& dir;/  wire dt       = 1'b0;/@test_su_fast_tx2
# 4f: seg1 ignored for the segment count: two clocks a bit
fast_seg1_ignored@s/(nb_kind == K_RAW))) || dir;/(nb_kind == K_RAW)));/@test_su_fast_tx2
# 4f: a full FIFO popped in the clock does not take the symbol bit: one-bit entries leave gaps
fast_no_full_push@s/(f_room || (dt \&\& nb_pop))/(f_room)/@test_su_fast_sym1
# 4f: the entry kind is not checked: an RXW entry is shifted as data bits, no dmis
# post-hoc (2026-11-30 09:18, after the first run): the d_miss part was added after this control
# survived with dh_ok alone (dmis was still set); since 10:5x the control is on RXW (raw stays in the frame)
fast_kind_unchecked@s/  wire        dh_ok  = dh_v \&\& (dhead\[14:13\] != K_RXO);   \/\/ TXD, TXO or raw/  wire        dh_ok  = dh_v;/;s/  wire        d_miss   = !d_more \&\& dh_v \&\& (dhead\[14:13\] == K_RXO);/  wire        d_miss   = 1'b0;/@test_su_fast_kind_miss
# 4f tail (sub3 11-30): a raw head ends the direct frame again, as in db7a34dc (dmis, idle clocks)
fast_tail_as_raw@s/  wire        dh_ok  = dh_v \&\& (dhead\[14:13\] != K_RXO);   \/\/ TXD, TXO or raw/  wire        dh_ok  = dh_v \&\& !dhead[14];/;s/  wire        d_miss   = !d_more \&\& dh_v \&\& (dhead\[14:13\] == K_RXO);/  wire        d_miss   = !d_more \&\& dh_v \&\& dhead[14];/@test_su_fast_tail
# 4f: lanes 0 and 1 swapped in the direct stage (bound to the 4d+ gate run)
fast_lane_swap@s/  wire \[3:0\]  nn_cur   = d_more ? take(nbp_tsr, nb_wl) :/  wire [3:0] nn_sw = take(nbp_tsr, nb_wl); wire [3:0]  nn_cur   = d_more ? {nn_sw[3:2], nn_sw[0], nn_sw[1]} :/@test_su_fast_tx2
# 4f (director 11-30): the direct latch follows every bit again (dir_f <= dir): after a raw entry the frame stays at two clocks a bit.
# Post-hoc change (31.5a, after the result): the target was test_su_fast_raw_mid; with dir's new term (sf && d_cfg)
# this planted bug SURVIVED there (verdict kept). test_su_fast_stuf_in_frame is a separate point of observation of the
# same planted bug (STUF set inside a direct frame, then a raw entry), where it is caught. No equivalence is claimed.
fast_latch_per_bit@s/      dir_f  <= act ? (seg1 \&\& (dir_f || (d_cfg \&\& sf))) : (seg1 \&\& d_cfg \&\& nb_ok);/      dir_f  <= dir;/@test_su_fast_stuf_in_frame
# 4f (b), sub2 third review: stuffing allowed in a direct frame again: a STUF write inside it puts a stuff bit after the raw entry
fast_stuff_in_frame@s/                      !(seg1 \&\& act \&\& dir_f);/                      1'b1;/@test_su_fast_stuf_in_frame
# 4f A3 (director 11-30): seg1 set inside a frame acts at once instead of at the next frame
fast_seg1_on_at_once@s/      dir_f  <= act ? (seg1 \&\& (dir_f || (d_cfg \&\& sf))) : (seg1 \&\& d_cfg \&\& nb_ok);/      dir_f  <= act ? (seg1 \&\& (dir_f || d_cfg)) : (seg1 \&\& d_cfg \&\& nb_ok);/@test_su_fast_seg1_on_in_frame
# 31.5a: seg1 ignored in table mode (two clocks a bit on the pair)
fast_tbl_seg1_ignored@s/(nb_kind == K_RAW))) || dir;/(nb_kind == K_RAW)));/@test_su_fast_tbl
# 31.5a: table mode left out of the direct condition
fast_tbl_cfg_off@s/                       (!tbl || (w00 == 8'd1 \&\& w10 == 8'd1 \&\& w01 == 8'd0 \&\& w11 == 8'd0));/                       !tbl;/@test_su_fast_tbl
# 31.5a (A): direct only from a frame start (bee4f3cf): a DIVI 1 write inside a seg1 frame keeps the old path
rate_frame_start_only@s/(act ? (dir_f || (sf \&\& d_cfg)) : /(act ? dir_f : /;s/(seg1 \&\& (dir_f || (d_cfg \&\& sf)))/(dir_f \&\& seg1)/@test_su_fast_rate_up
# 31.5a (A): the switch only through the dir_f flip-flop (one clock late): a bit start in the clock of the write
rate_edge_same_clock@s/(act ? (dir_f || (sf \&\& d_cfg)) : /(act ? dir_f : /@test_su_fast_rate_up
# 31.5a (A): stuffing set is not checked, so a DIVI 1 write switches a stuffed frame to direct
rate_stuf_ignored@s/(divi == 8'd1) \&\& !hme \&\& !fon \&\& !st_cfg \&\&/(divi == 8'd1) \&\& !hme \&\& !fon \&\&/@test_su_fast_rate_stuf_blocks
# 31.5a (A): no sf, so a seg1 write inside a frame switches at once
rate_no_sf@s/(act ? (dir_f || (sf \&\& d_cfg)) : /(act ? (dir_f || d_cfg) : /;s/(seg1 \&\& (dir_f || (d_cfg \&\& sf)))/(seg1 \&\& (dir_f || d_cfg))/@test_su_fast_seg1_on_in_frame
# 31.5a: every RUNL from 2 (test_su_tbl_divi_sweep): one segment a bit lost at DIVI 2 (unit2 only from 3 on)
tbl_divi2_two_segments@s/: (divi != 8'd1);/: (divi > 8'd2);/@test_su_tbl_divi_sweep
# 31.5a: the sweep reaches every value: one segment a bit lost at DIVI 200 alone
tbl_divi200_only@s/: (divi != 8'd1);/: (divi != 8'd1) \&\& (divi != 8'd200);/@test_su_tbl_divi_sweep
# G12 pair receive (test_su_pair): the sample on lane rxp alone instead of the XOR of the pair
pair_rx_lane0_only@s/  wire       pr_e  = pair_rx \&\& ((rin\[0\] ^ rin\[1\]) != xr_q);/  wire       pr_e  = pair_rx \&\& (rin[0] != xr_q);/@test_su_pair_spacing
# G7 raw entry held for more units (test_su_usb_ref): the hold ignored, the fraction restarted on every held unit
raw_hold_ignored@s/      nx_rrep  = (hk == K_RXO) ? hd : (hk == K_RAW) ? {3'd0, hd\[6:2\]} : 8'd0;/      nx_rrep  = (hk == K_RXO) ? hd : 8'd0;/@test_su_usb_raw_hold
raw_hold_restarts@s/      nx_cur   = {2'b00, cur\[1:0\]};/      nx_cur   = {cur[3], 1'b0, cur[1:0]};/@test_su_usb_raw_hold
# 31.5 B2: the CRC absorber back to two bits a clock without the load clock (5 clocks a byte)
crc_two_bits_a_clock@s/        crc <= adv4(crc, ca_byte\[3:0\], cpoly); cab <= {4'd0, ca_byte\[7:4\]}; cac <= 3'd1;/        cab <= ca_byte; cac <= 3'd4;/; s/        crc <= adv4(crc, cab\[3:0\], cpoly); cab <= cab >> 4; cac <= cac - 3'd1;/        crc <= adv(adv(crc, cab[0], cpoly), cab[1], cpoly); cab <= cab >> 2; cac <= cac - 3'd1;/@test_line_rx_crc_byte_every_4_clocks
# 31.6 3: repeat compression of the RX FIFO (SMP bit 5)
rpt_pop_ignores_repeats@s/  wire        rpop_e = (rpop \&\& (rr_h == 4'd0)) || rxn_pop;   \/\/ the read frees the head entry/  wire        rpop_e = rpop || rxn_pop;/@test_rx_repeat_compression
# RXN (4a): RXN takes the entry only without repeats (its repeats are lost)
rxn_one_copy@s/  wire        rpop_e = (rpop \&\& (rr_h == 4'd0)) || rxn_pop;/  wire        rpop_e = (rpop \&\& (rr_h == 4'd0)) || (rxn_pop \&\& rr_h == 4'd0);/@test_rxn_batch_pop
# RXN: SNAP set from the entry after the head
rxn_snap_wrong@s/else if (rxn_pop) begin snap <= {rhead_h, rhead};/else if (rxn_pop) begin snap <= {rqhv[2*rrp_n +: 2], rqv[8*rrp_n +: 8]};/@test_rxn_batch_pop
rpt_no_saturation@s/                         (rr_t != 4'd15) \&\& !(rpop_e \&\& rqc == 1);/                         !(rpop_e \&\& rqc == 1);/@test_rx_repeat_compression
rpt_merges_any_value@s/({rp_h, rp_d} == r_tail)/1'b1/@test_rx_repeat_compression
# pair double change flag (SLNK bit 4, 11-26)
pdbl_never_set@s/    else if (p_dbl) pdbl <= 1'b1;/    else if (1'b0) pdbl <= 1'b1;/@test_su_pair_double_flag
pdbl_no_w1c@s/    else if (slnk_we \&\& wdata\[4\]) pdbl <= 1'b0;/    else if (1'b0) pdbl <= 1'b0;/@test_su_pair_double_flag
LIST
# every control must be caught; NOT_APPLIED, SED_ERROR, NO_TESTS and SURVIVED fail the run
total=$(grep -c "^CONTROL " "$LOG/summary.txt"); caught=$(grep -c "^CONTROL .* caught " "$LOG/summary.txt")
[ "$total" -gt 0 ] && [ "$caught" -eq "$total" ] && echo "CONTROLS_SU_ALL PASS ($caught of $total caught)" || { echo "CONTROLS_SU_ALL FAIL ($caught of $total caught)"; exit 1; }
