#!/bin/bash
# (ADD3) 고친 clkfollow 펌웨어의 재시험: run_clkfollow_sweep.sh 와 같은 절차와 같은 전 주기 훑기에, 가까운 주기 짝(새 이미지와, 대조로 처음 이미지)을 더한 실행기
# v4 칩 pelper 의 첫 실기 확인: ZCU104 의 K3b 비트에 clkfollow_tx(REF P2, OUT P1)를 올리고 G474 가 기준 펄스열을 낸 뒤 응답 edge 를 잡아 판정하는 보드 실행기 (run_k3b_v4_rep.sh 의 안전 장치를 그대로 옮김, 달라진 곳은 PREREG_board_clkfollow 3 절)
# usage: PRECHECK_ONLY=1 bash run_clkfollow_board.sh   (board, G474 and VCP untouched)   |   CF_GO=1 bash run_clkfollow_board.sh   (stop early: touch <O>/STOP)
set -u
R=<work>
KR=$(cd "$(dirname "$0")" && pwd)                         # this folder
K=$R/GATE/v3v4_20261222/board_k3b_v4_20261224             # k3b_board.py (board side, unchanged), the K3b wiring
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03         # the K3b v4 bit (c16c4d8b on the allow-list), unchanged
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=$HOME/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Z=${ZCU_HOST:-<account>@<address>}; ZD=pe_cf                # board folder of this run (the K3b runs use pe_k3b)
IMG=$KR/chip_add3/images_board_clkfollow.json; JUDGE=$KR/judge_board_clkfollow.py
HOSTBIN=$KR/g474_add1/g474_clkfollow_hse.bin; SIMVCP=$KR/sim/out/vcp_sim.txt
PREREG=$KR/PREREG_board_clkfollow.md                      # the stamped copy of PREREG_board_clkfollow_DRAFT.md
stop() { echo "CF_STOP $*"; exit ${2:-2}; }
eval "$(python3 -B $KR/sweep_lists.py shell)" || stop "sweep_lists.py shell"
NEAR=$(python3 -B $KR/near_lists.py list); [ "$(wc -w <<< "$NEAR")" = 1140 ] || stop "near_lists.py list"
eval "$(python3 -B $KR/cf_common.py --shell)" || stop "cf_common.py --shell"   # ORDER, ECHO_PERIODS, MAIN_ROUNDS, CTL_ROUNDS, CAL_REPEATS

# ---- 1. checks without the board (PREREG 3.1)
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
grep -q "^j87_8 .* LIVE .*g_pad\[3\]" $B/oe_check_e3.txt || stop "j87_8 is not a LIVE output in the OE check (the chip could not drive PA6)"
python3 $B/contention_check_k3b.py --fw spi_master --presets 0 --bits map1c,k3b > /dev/null || stop "contention (spi_master: PA5 out as here, PA4/PA7 out where here they are inputs)" 10
python3 $B/contention_check_k3b.py --bits map1c,k3b,health_input,idle > /dev/null || stop "contention (all presets)" 10
for pn in pad_in; do grep -q "\"name\": \"$pn\"" $B/$LTXF || stop "probe $pn not in $LTXF"; done
[ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
for a in $KR/PREREG_board_clkfollow_ADD*.md; do [ ! -e "$a" ] || [ -f "$a.ots" ] || stop "$a not stamped"; done
for f in $KR/run_clkfollow_add3.sh $KR/near_lists.py $KR/judge_add3.py $KR/sweep_lists.py $KR/judge_sweep.py $KR/judge_add1_strict.py $KR/cf_common.py $KR/cf_loop.py $JUDGE $IMG $HOSTBIN \
         $KR/chip_add3/make_images_add3.py $KR/chip/cf_echo.pe $KR/chip/cf_cal.pe $KR/chip/clkfollow_tx_board.pe $KR/chip_add3/clkfollow_tx_board.pe $KR/chip_add3/clkfollow_tx_board_ctl.pe \
         $KR/g474_add1/main_clkfollow.c $KR/sim/test_board_clkfollow.py $SIMVCP $K/k3b_board.py $B/$BITF; do
  [ -f $PREREG.ots ] || break
  cat $PREREG $KR/PREREG_board_clkfollow_ADD*.md 2>/dev/null | grep -q "$(sha256sum < $f | cut -c1-64)" || stop "$(basename $f) differs from $(basename $PREREG)"
done
python3 -B $JUDGE --selftest $SIMVCP > /dev/null || stop "judge self-test"
python3 -B $KR/judge_sweep.py --selftest > /dev/null || stop "sweep judge self-test"
python3 -B $KR/judge_add3.py --selftest > /dev/null || stop "ADD3 judge self-test"
python3 -B $JUDGE --sim $SIMVCP > /dev/null || stop "judge on the simulation text is not AGREES (the prediction)"
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PRECHECK_PASS run_clkfollow_add3 bit $(md5sum < $B/$BITF | cut -c1-32) (board, G474 and VCP untouched)"; exit 0
fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
[ -n "${CF_GO:-}" ] || stop "CF_GO not set: the director starts the board run"

# ---- 2. board (PREREG 3.2)
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/clkfollow_fix_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts
cp $0 $KR/cf_common.py $KR/cf_loop.py $JUDGE $IMG $HOSTBIN $KR/g474_add1/main_clkfollow.c $KR/judge_add1_strict.py $KR/sweep_lists.py $KR/judge_sweep.py $KR/near_lists.py $KR/judge_add3.py $PREREG* $KR/PREREG_board_clkfollow_ADD*.md* $K/k3b_board.py $O/05_scripts/
RES=$O/RESULT_lines.txt; : > $RES; LOG=$O/04_capture_data/vcp.txt
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
echo "JANE $(date '+%F %T') clkfollow pid $$ (stop: touch $O/STOP)" > /tmp/jane_zcu104.owner
CUR=$O/03_logs/current.tsv; export CF_STOP=$O/STOP CF_CUR=$CUR
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)\t$(date '+%F %T')\t/" >> $CUR; sleep 60; done; }   # epoch, time, VCCINT mA, 3.3 V mA, PL temperature raw, regulator temperature mC
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=0
g474_restore() {   # as run_k3b_v4_rep.sh: write the original back, verify, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL
  [ $G474_DONE = 1 ] && return 0; G474_DONE=1
  local src=$O/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src 2>/dev/null | cut -c1-64)" = $G474_ORIG_SHA ] || src=$R/40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src | cut -c1-64)" = $G474_ORIG_SHA ] || { echo "G474_RESTORE FAIL (no original image)" | tee -a $RES; return 1; }
  $CLI -c port=SWD sn=$SN -w $src 0x08000000 -v -rst > $O/03_logs/g474_restore.log 2>&1
  grep -q "Download verified successfully" $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (write or verify, g474_restore.log)" | tee -a $RES; return 1; }
  timeout 2 tail -f /dev/null
  bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (no HOLD answer)" | tee -a $RES; return 1; }
  echo "G474_RESTORE OK $(basename $(dirname $(dirname $src)))/03_logs/g474_flash_before.bin verified, HOLD" | tee -a $RES; }
restore() { [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=; if [ $CHIP_ON = 1 ]; then ssh -o BatchMode=yes $Z "touch ~/$ZD/K3B_END" 2>/dev/null; sleep 2
              ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio $ZD python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')"; fi
            bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; rm -f /tmp/jane_zcu104.owner; }
trap restore EXIT
cur_log & LOGPID=$!
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before clkfollow $BITMD5" || stop "pin gate before" 9
# 3.2.2 G474 flash backup (must be the original f9c168c2), 3.2.3 flash the clkfollow host and verify
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || { G474_DONE=1; stop "G474 backup is not the original f9c168c2 (nothing written)"; }
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
$CLI -c port=SWD sn=$SN -w $HOSTBIN 0x08000000 -v -rst > $O/03_logs/g474_flash.log 2>&1 || stop "G474 flash or verify"
sleep 1
# 3.2.4 pins of the G474 as the firmware sets them (SWD register reads): PA4 PA7 inputs, PA5 AF1, PA6 AF2 and TIM3 CH1 an input
$CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 4 -r32 0x48000020 4 -r32 0x40000418 4 -r32 0x4800000C 4 > $O/03_logs/g474_regs.log 2>&1 || stop "G474 register read"
python3 - $O/03_logs/g474_regs.log > $O/03_logs/g474_pins.txt <<'EOF'; PRC=$?
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
moder, afrl, ccmr1, pupdr = v[:4]
m = lambda k: (moder >> 2 * k) & 3
ok = m(4) == 0 and m(7) == 0 and m(5) == 2 and m(6) == 2 and (afrl >> 20) & 0xF == 1 and (afrl >> 24) & 0xF == 2 and ccmr1 & 3 == 1
print("G474_PINS MODER %08x (PA4 %d PA5 %d PA6 %d PA7 %d) AFRL %08x (PA5 AF%d PA6 AF%d) TIM3_CCMR1 %08x (CC1S %d) PUPDR %08x -> %s" % (
    moder, m(4), m(5), m(6), m(7), afrl, (afrl >> 20) & 0xF, (afrl >> 24) & 0xF, ccmr1, ccmr1 & 3, pupdr, "OK" if ok else "NOT OK"))
sys.exit(0 if ok else 1)
EOF
tee -a $RES < $O/03_logs/g474_pins.txt; [ $PRC = 0 ] || stop "G474 pins are not as main_clkfollow.c sets them (PA6 must be an input)"
# 3.2.5 bit with PADS bit 18 off; J87-8 level through the ILA (pad_in[3])
ssh -o BatchMode=yes $Z "mkdir -p ~/$ZD/pehost" && scp -q $HP/pe_demo.py $K/k3b_board.py $IMG $Z:$ZD/ && scp -q $V/host/pehost/*.py $Z:$ZD/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:$ZD/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$ZD/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z $ZD $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now > $O/03_logs/ila_s1.txt 2>&1 )
python3 - $O/04_capture_data/s1_idle.csv <<'EOF' || stop "J87-8 changes with PADS bit 18 off (something drives it)"
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "pad_in" in n][0]
vals = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
ch = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
print("J87_8_IDLE samples %d level0 %d level1 %d changes %d" % (len(vals), vals.count(0), vals.count(1), ch))
sys.exit(0 if len(vals) > 1000 and ch == 0 else 1)
EOF
board_up() {   # board_up <image key> <seconds>: k3b_board.py loads the image, switches PADS bit 18 on and writes K3B_READY
  ssh -o BatchMode=yes $Z "rm -f ~/$ZD/K3B_READY ~/$ZD/K3B_END; test ! -e ~/$ZD/K3B_READY" || return 1
  ( ZCU_HOST=$Z ZE_TIMEOUT=$(( $2 + 120 )) bash $ZE mmio $ZD python3 -B k3b_board.py $(basename $IMG) $1 $2 >> $O/03_logs/board_$1.txt 2>&1 & )
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $1 ' ~/$ZD/K3B_READY" 2>/dev/null && return 0; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/$ZD/K3B_END"; sleep 3; }
loop() { python3 -B $KR/cf_loop.py $VCP $LOG "$@" | tee -a $RES; return ${PIPESTATUS[0]}; }
pcmds() { for p in "$@"; do printf 'P%s; ' $p; done; }
# 3.2.6 clock source of the G474 (no chip image needed)
loop ID none 0 I || stop "G474 does not answer 'I'"
grep -o "CF ID CLK [A-Z0-9]*" $LOG | tail -1 | tee -a $RES
# 3.2.7 wiring: echo image, three bursts, every edge back within 0..60 ticks; X 66
board_up cf_echo 120 || stop "board not ready (echo image)"
loop ECHO cf_echo 1 $(pcmds $ECHO_PERIODS); RC=$?
board_down
[ $RC = 0 ] || stop "echo step stopped"
python3 -B $JUDGE --gate echo $LOG | tee -a $RES | tail -1 | grep -q "GATE echo PASS" || stop "wiring check FAIL: recorded as a wiring problem, not as a chip result" 5
# 3.2.8 measurement: CAL, MAIN (6 rounds in one load), CAL, CTL (2 rounds in one load), CAL
cal_set() {
  board_up cf_cal 120 || { echo "CAL $1 board not ready" | tee -a $RES; return 1; }
  loop CAL cf_cal $1 $(for k in $(seq $CAL_REPEATS); do printf 'C '; done); local rc=$?
  board_down; return $rc
}
cal_set 1 || stop "CAL 1 stopped"
python3 -B $JUDGE --gate cal $LOG | tee -a $RES | tail -1 | grep -q "GATE cal PASS" || stop "CAL gate FAIL (clock ratio not measured): not a chip result" 6
RC=0
for s in $(seq $SWEEPS); do for b in $(seq $BLOCKS); do                     # ADD2: every whole tick period once per sweep, five loads of the image per sweep
  board_up cf_main 900 || stop "board not ready (main image, sweep $s block $b)"
  loop MAIN cf_main $s$b $(pcmds $(python3 -B $KR/sweep_lists.py main $s $b)); RC=$?
  board_down; [ $RC = 0 ] || break 2
  cal_set $s$b; RC=$?; [ $RC = 0 ] || break 2
done; done
for ph in "NEAR cf_main 201" "NEAROLD cf_old 202"; do                        # ADD3: the near pairs, corrected firmware then the first one, one load each
  [ $RC = 0 ] || break; set -- $ph
  board_up $2 600 || stop "board not ready ($2, near pairs)"
  loop $1 $2 1 $(pcmds $NEAR); RC=$?
  board_down; [ $RC = 0 ] || break
  cal_set $3; RC=$?
done
if [ $RC = 0 ]; then
  board_up cf_ctl 600 || stop "board not ready (control image)"
  loop CTL cf_ctl 1 $(pcmds $(python3 -B $KR/sweep_lists.py ctl)); RC=$?
  board_down
fi
[ $RC = 0 ] && cal_set 99
[ -e $O/STOP ] && echo "STOPPED early by the STOP file at $(date -r $O/STOP '+%F %T')" | tee -a $RES
python3 -B $KR/judge_add3.py $LOG > $O/judge_add3.txt 2>&1; tail -60 $O/judge_add3.txt | tee -a $RES
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio $ZD python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
# 3.2.9 idle
restore; trap - EXIT; CHIP_ON=0
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after clkfollow $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "CF_BOARD_DONE $O $(grep -o 'CF_ADD3 [A-Z_]*' $RES | tail -1)" | tee -a $RES
