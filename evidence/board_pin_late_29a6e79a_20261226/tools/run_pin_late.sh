#!/bin/bash
# 설정 비트가 손상된 핀(J55-8)이 정상 핀(J87-2, J87-4)보다 늦게 오르는지 보드에서 재는 실행기: 같은 짧은 펌웨어로 핀을 하나씩 구동하고 ILA 로 세 번씩 기록함. USB 핀(J87-6, J55-6)은 구동하지 않음(등록 PREREG_pin_late.md)
# usage: PRECHECK_ONLY=1 bash run_pin_late.sh (board untouched) | GO=1 bash run_pin_late.sh (once) | DRY=<stub file> bash run_pin_late.sh (nothing real is touched)
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/PREREG_pin_late.md
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm; BITF=zcu104_demo_dm_strip.bit; LTXF=zcu104_demo_dm.ltx; BIT_WANT=29a6e79ac805c7219203e7b2b2bfda50
B0=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh; ZE=$Y03/zcu_exec_y03.sh
M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
Z=${ZCU_HOST:-<board>}; RD=pinlate; G=/usr/bin/grep
FILES="$HERE/run_pin_late.sh $HERE/pin_board.py $HERE/pin_late.py $HERE/pin_edges.pe $HERE/make_images.py $HERE/images_pin.json $M/ila_cap3.tcl $HP/pe_demo.py $B/$BITF $B/$LTXF"
RES=/dev/null; CHIP_ON=0
say() { echo "$(date +%T) $*" | tee -a $RES; }
stop() { say "PINLATE_STOP $1"; exit ${2:-2}; }

# ---- what touches the board, the G474 or the JTAG cable (the dry run replaces these functions)
mm() { ZCU_HOST=$Z ZE_TIMEOUT=${ZT:-120} bash $ZE mmio $RD "$@"; }
chip() { mm env PE_PRESET=0 PYTHONDONTWRITEBYTECODE=1 python3 -B pin_board.py images_pin.json "$@"; }
zssh() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z "$@"; }
arm_ila() { cd $M && export ILA_POS=64 && exec timeout 400 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap3.tcl -tclargs $B/$LTXF $1 trig "${@:2}"; }
gate() { bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "$1"; }
g474() { bash $R/REGRESS_b1pb_20261126/fwid_check.sh $O/03_logs/fwid.txt && bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/fwid.txt; }
board_load() {
  zssh "mkdir -p ~/$RD/pehost" && scp -q $HP/pe_demo.py $HERE/pin_board.py $HERE/images_pin.json $Z:$RD/ && scp -q $V/host/pehost/*.py $Z:$RD/pehost/ || return 1
  scp -q $B/$BITF $Z:$RD/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$RD/zcu104_demo.bit chip v4k3b_8c316b21_y03_dm && echo BIT_LOADED; }
guard() { source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; chip_guard $Z $RD ${BIT_WANT:0:8}; }
boot_id() { mm cat /proc/sys/kernel/random/boot_id 2>&1 | $G -oE '^[0-9a-f-]{36}$' | tail -1; }
current() { zssh 'echo "$(cat /sys/class/hwmon/hwmon0/curr2_input) $(cat /sys/class/hwmon/hwmon1/curr2_input)"'; }
idle_bit() { bash $Y03/idle_board_y03.sh; }
board_free() { [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true; }
own() { echo "JANE $(date '+%F %T') pin_late pid $$" > /tmp/jane_zcu104.owner; }
disown_board() { rm -f /tmp/jane_zcu104.owner; }
OUTDIR=$R/40_BOARD_EVIDENCE_20261119
[ -n "${DRY:-}" ] && { source "$DRY" || exit 2; }

# ---- 1. checks without the board
python3 -I -B $HERE/pin_late.py --selftest | tail -1 | $G -q PASS || stop "judge self-test"
[ "$(md5sum < $B/$BITF | cut -c1-32)" = $BIT_WANT ] || stop "bit is not $BIT_WANT"
$G -q '^OE_CHECK PASS' $B/oe_check_dm.txt || stop "OE check not PASS"
for p in "j55_io\[7\]" j87_rd j87_4; do
  $G -qE "^$p .* LIVE .* DRIVE 8 SLEW SLOW " $B/oe_check_dm.txt || stop "$p is not LIVE with DRIVE 8 SLEW SLOW in the OE check"
  l=$($G -E "^PORT $p " $B/port_rows_dm.txt); [ -n "$l" ] && ! echo "$l" | $G -q "damaged rows: X" || stop "wiring of $p uses a damaged FPGA row"; done
C1=$(python3 -B $B0/contention_check_k3b.py --fw g5b,idle --presets 0 --bits map1c,k3b 2>&1) || stop "contention" 10
if [ -z "${DRY:-}" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for f in $FILES; do [ -f $PREREG ] && $G -q "$(sha256sum < $f | cut -c1-64)" $PREREG || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $f) not in the table of $(basename $PREREG)" || stop "$(basename $f) differs from $(basename $PREREG)"; }; done
  allow_local $B/$BITF || stop "bit not in allow_md5.txt" 11
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then board_free && echo "BOARD_FREE yes" || echo "BOARD_FREE no"; echo "PRECHECK_PASS run_pin_late (board and G474 untouched)"; exit 0; fi
[ -n "${GO:-}${DRY:-}" ] || stop "GO not set"
[ -z "${DRY:-}" ] && ls -d $OUTDIR/pin_late_29a6e79a_* > /dev/null 2>&1 && stop "this test has already run once"
board_free || stop "the board has an owner or the soak lock is held" 3

# ---- 2. board: owner, G474, pin gate, bit
O=$OUTDIR/pin_late_29a6e79a_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts; RES=$O/RESULT_lines.txt; : > $RES; L=$O/03_logs
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
own; cp $FILES $PREREG* $O/05_scripts/ 2>/dev/null; rm -f $O/05_scripts/$BITF; echo "$C1" > $L/contention.txt
cleanup() { [ $CHIP_ON = 1 ] && { idle_bit > $L/restore.txt 2>&1; tail -1 $L/restore.txt; CHIP_ON=0; }; disown_board; }
trap cleanup EXIT
g474 || stop "the G474 does not run the regression firmware or did not take HOLD" 6
gate "before pin_late" || stop "pin gate before" 9
say "CURRENT before load: $(current) (VCCINT mA, 3.3 V mA)"
CHIP_ON=1; board_load > $L/load.txt 2>&1; $G -q BIT_LOADED $L/load.txt || stop "bit not loaded" 4
say "CURRENT after load: $(current)"
guard >> $O/chip_guard.log 2>&1 || stop "chip guard"
BOOT0=$(boot_id); [ -n "$BOOT0" ] || stop "boot id unreadable"; echo "$BOOT0" > $L/boot.txt
chip idle > $L/idle.board.txt 2>&1; $G -q "^STOPPED RTL_REV 0x10" $L/idle.board.txt || stop "the chip is not RTL_REV 0x10"

# ---- 3. three rounds, one capture a pin; again only when the capture tool gives no file
one() {   # one <round> <pin> <trigger on pad_oe>
  local n=r$1_$2 t k AP
  for t in 1 2 3; do
    ( arm_ila $O/04_capture_data/$n.csv pad_oe "$3" ) > $L/$n.vivado.log 2>&1 & AP=$!
    for k in $(seq 150); do $G -q '^ARMED' $L/$n.vivado.log && break; kill -0 $AP 2>/dev/null || break; sleep 1; done
    if $G -q '^ARMED' $L/$n.vivado.log; then chip run $2 > $L/$n.board.txt 2>&1; for k in $(seq 40); do kill -0 $AP 2>/dev/null || break; sleep 1; done; fi
    kill $AP 2>/dev/null; wait $AP 2>/dev/null
    [ -s $O/04_capture_data/$n.csv ] && { say "CAPTURE $n: $($G START $L/$n.board.txt | cut -d' ' -f2-)"; return 0; }
    say "NO_CAPTURE $n (try $t): $(tail -1 $L/$n.vivado.log | cut -c1-120)"; mv $L/$n.vivado.log $L/$n.vivado.try$t.log
  done; return 1; }
for r in 1 2 3; do
  one $r J87_4 "eq8'bXXXRXXXX" && one $r J55_8 "eq8'bRXXXXXXX" && one $r J87_2 "eq8'bXXXXXRXX" || { say "round $r not complete"; break; }
done

# ---- 4. judgement, idle bit, pin gate
B1=$(boot_id); echo "$B1" >> $L/boot.txt; [ "$B1" = "$BOOT0" ] && say "BOOT same" || say "BOOT CHANGED or unreadable: '$B1' after '$BOOT0'"
say "CURRENT at the end: $(current)"
python3 -I -B $HERE/pin_late.py $O | tee -a $RES $O/judge.txt
trap - EXIT; cleanup
gate "after pin_late" || say "PIN_GATE_AFTER changed: see gate.log"
echo "PINLATE_RUN_DONE $O $($G -o 'PIN_LATE_JUDGE [A-Z_]*' $O/judge.txt | tail -1)" | tee -a $RES
