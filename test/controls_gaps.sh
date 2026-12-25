#!/bin/bash
# 보강한 판정마다 펌웨어 한 줄이나 시험 모델 한 값을 일부러 바꾼 사본을 만들고 해당 시험이 FAIL 하는지(대조군) 확인하는 스크립트
# Usage: controls_gaps.sh [jobs] [name-regex]   (default 4 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list below: name @ file (firmware/..., test/... or src/...) @ sed script @ test module @ test name.
# The checks these controls belong to are the ones added for docs/test_gaps.md ("fixed" there).
# A control passes ("caught") when the sed changed the file and at least one selected test
# fails; it fails when the changed copy still passes, or when the sed did not apply.
# Unlike controls.sh the fault is mostly in a copy of the firmware or of the test's model; a few are in src/.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-4}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t pe_controls_gaps.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name file script mod filter <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  for d in macro tools spec host; do ln -s "$ROOT/$d" "$T/$d"; done
  cp -r "$ROOT/firmware" "$ROOT/src" "$T/"
  mkdir "$T/test"; cp "$ROOT"/test/*.py "$ROOT"/test/tb.v "$ROOT"/test/Makefile "$T/test/"
  cp -r "$ROOT/test/judges" "$T/test/judges" 2>/dev/null
  sed -e "$script" "$ROOT/$file" > "$T/$file"
  if cmp -s "$ROOT/$file" "$T/$file"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  # the 10BASE-T modules run on the Protocol Block (tools/ci_shards.py RUNS: ETH_PB, eth_pb_mode)
  local pb="" mods="$mod"
  case "$mod" in test_eth|test_eth_rx|test_net|test_udp) pb="ETH_PB=1"; mods="eth_pb_mode,$mod";; esac
  ( cd "$T/test" && timeout 7200 make -B NODUMP=1 $pb COCOTB_TEST_MODULES="$mods" COCOTB_TEST_FILTER="$filter" > "$LOG/$name.log" 2>&1 )
  local rc=$?
  local x="$T/test/results.xml" n=0 f=0
  [ -f "$x" ] && { n=$(( $(grep -c "<testcase" "$x") - $(grep -c "<skipped" "$x") )); f=$(grep -c "<failure" "$x"); }
  rm -rf "$T/test/sim_build"
  if [ "$rc" -eq 124 ]; then echo "CONTROL $name TIME_LIMIT (stopped by timeout, no verdict; see $LOG/$name.log)"
  elif [ "$n" -gt 0 ] && [ "$f" -gt 0 ]; then echo "CONTROL $name caught ($f of $n tests FAIL: $mod $filter)"
  else echo "CONTROL $name SURVIVED ($f of $n tests FAIL: $mod $filter)"; fi
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# Ethernet receiver, SLIP, SWD, SWO, PIC ICSP, DS18B20
gap_ethrx_jitter14_as_9@test/test_eth_rx.py@s/jitter_ps=14000/jitter_ps=9000/@test_eth_rx@test_rx_jitter_margin_monte_carlo
gap_slip_empty_counted_short@firmware/slip_ppp.pe@s/jz r_new                ; nothing before it/jz r_sht/@test_slip_ppp@test_slip_rx
gap_swdg_default_retry_60@firmware/swd_host_gen.pe@s/^\.equ RETRY, 100/.equ RETRY, 60/@test_swd_gen@test_swdg_host_wait_fault
gap_swo_stim_counted_as_hw@firmware/swo.pe@s/st r0, C_STIM/st r0, C_HW/@test_swo@test_swo_loopback
gap_pic_model_no_tdh_sample@test/test_picicsp.py@s/and self.mode and not self.driving:/and False:/@test_picicsp@test_pic_programmer
gap_ds18b20_never_busy@firmware/ds18b20.pe@s/^\.equ LOOP, 0/.equ LOOP, 1/@test_ds18b20@test_ds18b20_realtime_conversion
gap_ds18b20_presence_50us@firmware/ds18b20.pe@s/^\.equ T120, 3000 /.equ T120, 1250 /@test_ds18b20@test_ds18b20_realtime_conversion
# design checks: auto-baud, capture time stamps, dual-role I2C, table judge, I2C injector
gap_autobaud_timer_starts_2_ticks_late@firmware/autobaud.pe@s/^        tsetr r6, r6/        nop\n        nop\n        tsetr r6, r6/@test@test_autobaud_slow
gap_capture_dt_starts_at_1@src/pe_capture.v@/if (wr) begin/{n;s/8'd0/8'd1/}@test@test_event_capture
gap_capture_dt_starts_at_1_deep@src/pe_capture.v@/if (wr) begin/{n;s/8'd0/8'd1/}@test_capture_deep@test_default_mode_unchanged
gap_dual_fmp_tlow_setting_9@test/test_dual_role.py@s/dual_i2c(b, 11, 4, stretch=stretch, tsu=8)/dual_i2c(b, 9, 4, stretch=stretch, tsu=8)/@test_dual_role@test_dual_i2c_fm_plus_needs_stretch
gap_spec_drive_1ns_late@test/test_spec.py@s/await Timer(tm - t, unit="ns")/await Timer(tm - t + 1, unit="ns")/@test_spec@test_spec_spi
gap_inject_i2c_short_su_sto@firmware/inject_i2c.pe@/^stop:/,/^        ret/{/rel SCL/{n;s/tsetr r0, r5/tset 5/}}@test_inject@test_i2c_clean
# I2C, I3C, SPI, UART, bridge, memories, AVSBus, SGPIO
gap_i3c_ctrl_start_header_pushpull@firmware/i3c_ctrl.pe@s/^st1:    shout.od r3, SDA/st1:    shout r3, SDA/@test_i3c@test_i3c_ctrl
gap_i3c_ctrl_daa_address_pushpull@firmware/i3c_ctrl.pe@s/^da5:    ldi r2, 1/da5:    ldi r2, 0/@test_i3c@test_i3c_ctrl
gap_avs_master_crc_check_off@firmware/avsbus.pe@s/^        ldi r1, 0xE0$/        ldi r1, 0x00/@test_avsbus@test_avs_master
gap_sniff_stop_count_zero@firmware/i2c_sniff.pe@s/^        sub r2, r1/        sub r2, r2/@test_i2c_sniff@test_sniff_speeds
gap_eeprom93_do_400ns_late@firmware/eeprom93.pe@s/^        shout r0, DO/        tset 10\n        twait\n        shout r0, DO/@test_eeprom93@test_mw_ops
gap_sgpio_reset_60_steps@firmware/sgpio.pe@s/^        ldi r0, 64$/        ldi r0, 60/@test_sgpio@test_sgpio_target
gap_eeprom24_sda_3600ns_late@firmware/eeprom24.pe@s/^tb:     shout.od r0, SDA/tb:     tset 90\n        twait\n        shout.od r0, SDA/@test_eeprom24@test_eeprom_linux_at24
gap_eeprom256_sda_3600ns_late@firmware/eeprom256.pe@s/^tb:     shout.od r0, SDA/tb:     tset 90\n        twait\n        shout.od r0, SDA/@test_eeprom256_fram@test_24c256_linux_at24
gap_i2c_master_sda_3800ns_late@firmware/i2c_master_gen.pe@s/^x_bit:  shout.od r0, SDA/x_bit:  ldi r6, 95\nx_dly:  djnz r6, x_dly\n        shout.od r0, SDA/@test_i2c@test_i2c_master_default_100k
gap_bridge_any_address@firmware/i2c_uart_bridge.pe@s/^        xor r3, r0/        xor r3, r3/@test_bridge@test_bridge_wrong_address
gap_bridge_uart_msb_first@firmware/i2c_uart_bridge.pe@s/shout.lsb r0, TX/shout r0, TX/@test_bridge@test_bridge_fm
gap_uart_ovr_counts_2@firmware/uart_gen.pe@/^rxovr:/{n;s/addi r1, 1/addi r1, 2/}@test_uart@test_uart_overrun
gap_uart_autobaud_half_shift@firmware/uart_gen.pe@s/^rxab1:  ldi r1, 2 /rxab1:  ldi r1, 1 /@test_uart@test_uart_autobaud
gap_uart_sample_17_ticks_early@firmware/uart_gen.pe@s/^        addi r5, -5/        addi r5, -22/@test_uart@test_uart_rate_tolerance
gap_uart_rx_6_nops_after_stop@firmware/uart_gen.pe@s/^        jz rxovr/        nop\n        nop\n        nop\n        nop\n        nop\n        nop\n        jz rxovr/@test_uart@test_uart_max_speed
gap_uart_rx_6_nops_after_ff@firmware/uart_gen.pe@s/^        txb r0                ; the second 0xFF.*/&\n        nop\n        nop\n        nop\n        nop\n        nop\n        nop/@test_uart@test_uart_report_speed
gap_uart_tx_bit_high_byte_0@firmware/uart_gen.pe@s/^        ld r2, BITH$/        ldi r2, 0/@test_uart@test_uart_slowest
gap_ipmb_idle_40us@firmware/ipmb.pe@s/^\.equ TIDLE, 1375 /.equ TIDLE, 1000 /@test_i2c_maps@test_ipmb_bus
gap_spi_fill_byte_a5@firmware/spi_master_gen.pe@s/^bf:     ld r0, FILL/bf:     ldi r0, 0xA5/@test_spi@test_spi_master_speed
gap_i2c_target_step_fixed_4@firmware/i2c_target_gen.pe@s/^        ld r7, S_STEP/        ldi r7, STEP/@test_i2c@test_i2c_target_skew
gap_w25q_quad_6b_single@firmware/w25q_quad.pe@s/^        cmpi r6, 0x6B           ; 6Bh: the same 8 dummy/        cmpi r6, 0x6C           ; 6Bh: the same 8 dummy/@test_w25q_quad@test_w25q_quad_mode3_speed
gap_device_i2c_ack_step_3@firmware/i2c_target.pe@/^ackl:/,/^al:/s/tset STEP/tset 3/@test_device@test_i2c_target_skew
gap_device_spi_byte3_no_delay@firmware/spi_device.pe@s/^d6:     djnz r3, d6/d6:     ldi r3, 0/@test_device@test_spi_device_skew
# J1850, MIL-STD-1553, KNX, K-Line, CEC, RDM, PROFIBUS, CAN, ARINC 429
gap_j1850_no_ifs@firmware/j1850.pe@s/ldi r6, 0x1D            ; IFS/ldi r6, 0x00            ; IFS/@test_j1850@test_j1850_tx
gap_1553_bc_timeout_short@firmware/mil1553.pe@s/^\.equ BCTMO, 300/.equ BCTMO, 297/@test_mil1553@test_1553_bc
gap_1553_rt_no_rsp_count@firmware/mil1553.pe@s/st r0, RRSP/nop/@test_mil1553@test_1553_rt
gap_1553_loop_no_rsp_count@firmware/mil1553.pe@s/st r0, RRSP/nop/@test_mil1553@test_1553_loop
gap_j1850_loop_order@firmware/j1850.pe@/djnz r1, ti1/{n;s/ldi r0, 1/mov r0, r4/;n;n;s/mov r0, r4/ldi r0, 1/}@test_j1850@test_j1850_loopback
gap_knx_tx_pitch_12@firmware/knx.pe@/still sending/s/twait/nop  /@test_knx@test_knx_tx
gap_knx_rt_idle_half@firmware/knx.pe@s/^\.equ I1H, 0x0A/.equ I1H, 0x05/@test_knx@test_knx_realtime
gap_kline_ecu_p2_short@firmware/kline.pe@s/ldi r1, 10              ; P2:/ldi r1, 2               ; P2:/@test_kline@test_kline_ecu_fast
gap_can_arb_trailer@firmware/can.pe@s/^tlost:  ldi r7, 0x40/tlost:  ldi r7, 0x00/@test_can@test_can_arbitration
gap_can_biterr_trailer@firmware/can.pe@s/ldi r7, 0x20            ; sent dominant/ldi r7, 0x00            ; sent dominant/@test_can@test_can_bit_error
gap_can_dist_bit_plus1@firmware/can_dist.pe@s/^\(        ld r4, BIDX .*\)$/\1\n        addi r4, 1/@test_can_dist@test_can_dist_bit_position
gap_arinc_ls_rate@firmware/arinc429.pe@s/ldi r1, 0xE8/ldi r1, 0xD8/@test_arinc429@test_arinc_tx_ls
gap_can_gen_no_filter@firmware/can_gen.pe@s/jnz tin                 ; filtered out/nop                     ; filtered out/@test_can_gen@test_can_gen_filter
gap_rdm_uid_cmp_last_byte@firmware/rdm.pe@s/jnz ucr/nop/@test_rdm@test_rdm_discovery
gap_pb_hunt_5_bits@firmware/profibus.pe@s/^sync:   ldi r7, 22/sync:   ldi r7, 5/@test_profibus@test_pb_errors
gap_cec_ack_long@firmware/cec.pe@/ldi r5, 0$/{n;s/ldi r6, 30/ldi r6, 37/}@test_cec@test_cec_receive
gap_cec_next_frame_5@firmware/cec.pe@/^tok:/,/jmp tend/s/ldi r2, 7/ldi r2, 5/@test_cec@test_cec_transmit
gap_kline_tester_w4_20@firmware/kline.pe@/st r0, T_KB2/{n;s/ldi r1, 30/ldi r1, 20/}@test_kline@test_kline_tester
gap_kline_tester_p4_2@firmware/kline.pe@s/ldi r1, 5               ; P4/ldi r1, 2               ; P4/@test_kline@test_kline_tester
gap_kline_tester_p3_40@firmware/kline.pe@s/ldi r1, 55              ; P3/ldi r1, 40              ; P3/@test_kline@test_kline_tester
gap_kline_tester_w5_200@firmware/kline.pe@s/        ldi r1, 150$/        ldi r1, 100/@test_kline@test_kline_tester
gap_knx_arb_ack_17@firmware/knx.pe@s/ldi r4, 14              ; 15 idle/ldi r4, 16              ; 15 idle/@test_knx@test_knx_arbitration
# XY2-100, ADB, EnDat, LED strips, DALI generator, VGA, Wiegand, Qi, NMEA, gamepad, S.BUS
gap_xy2_type_010@firmware/xy2.pe@83,84s/low/high/;97,98s/high/low/@test_xy2@test_xy2_period_sweep
gap_adb_host_stop_35us@firmware/adb.pe@352s/ldi r2, 13/ldi r2, 7/@test_adb@test_adb_host
gap_led_sk_ack@firmware/ws2812.pe@s/txb r4/txb r3/@test_led@test_sk6812_slot_sweep
gap_ws2812_sweep_ack@firmware/ws2812.pe@s/txb r4/txb r3/@test_ws2812@test_ws2812_slot_sweep
gap_led_sk_slot10@firmware/ws2812.pe@s/DEFSLOT, 8/DEFSLOT, 10/@test_led@test_sk6812_rgbw
gap_led_apa_end_frame@firmware/apa102.pe@56s/0xFF/0xFE/@test_led@test_apa102_half_sweep
gap_ws2812_full_lsb@firmware/ws2812.pe@s/shout r0, DIN/shout.lsb r0, DIN/@test_ws2812@test_ws2812_full_buffer
gap_wiegand_tend_150@firmware/wiegand.pe@s/ldi r3, 250/ldi r3, 150/@test_wiegand@test_wiegand_panel_timeout
gap_vga_join_no_vsync_wait@firmware/vga.pe@118s/waitp VS, 0/nop/@test_vga@test_vga_hart1_joins_late
gap_pegen_dali_variant@test/test_pegen.py@s/zero=\[0, 1\], one=\[1, 0\]/zero=[1, 1], one=[1, 0]/@test_pegen@test_pegen_dali
gap_adb_srq_sample_265us@firmware/adb.pe@359s/tset 2 .*/tset 2500\n        twait/@test_adb@test_adb_srq_host
gap_endat_enc_3us_timeout@firmware/endat.pe@/^ebit:/s/waitp CLK, 0/tset 75\n        waitp.to CLK, 0/@test_endat@test_endat_encoder
gap_qi_short_preamble_counted@firmware/qi.pe@142s/jc  rx0/jc  rxq/;225s/^        ld/rxq:    ld/@test_qi@test_qi_decoder
gap_endat_master_no_status1@firmware/endat.pe@98s/txb r0/nop/@test_endat@test_endat_master
gap_nmea_bad_checksum_stores_hour@firmware/nmea.pe@207a\        ldi r1, TT\n        ld r0, [r1]\n        st r0, R_RMC@test_nmea@test_nmea_sentences
gap_joy_console_no_stop_status0@firmware/joybus.pe@153s/ldi r0, 2/ldi r0, 0/@test_gamepad@test_joy_console
gap_qi_stop_as_parity@firmware/qi.pe@219s/ldi r0, 2/ldi r0, 1/@test_qi@test_qi_decoder
gap_sbus_rx_no_stop_check@firmware/rcser.pe@335s/jnz rsbad/nop/@test_rcser@test_sbus_rx
LIST
caught=$(grep -c " caught " "$LOG/summary.txt"); total=$(wc -l < "$LOG/summary.txt")
echo "logs: $LOG"
[ "$caught" -eq "$total" ] && echo "CONTROLS_GAPS PASS ($caught of $total caught)" || { echo "CONTROLS_GAPS FAIL ($caught of $total caught)"; exit 1; }
