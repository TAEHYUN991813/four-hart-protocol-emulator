#!/bin/bash
# clock phase 시험의 보드 실행기: G474 에 호스트 프로그램을 쓰고, 목록(plan_phase.tsv)의 줄마다 칩 프로그램을 올려 명령을 보내고, 판정기와 두 번째 집계를 돌린 뒤 G474 원본을 되돌림 (보드·G474 단계는 selftune 의 run_tune.sh 그대로)
# usage: PRECHECK_ONLY=1 bash run_phase.sh   (board untouched)   |   PRINT_HASHES=1 bash run_phase.sh   (the table for the registration)
#        PHASE_DEV=1 bash run_phase.sh   (development, plan_dev.tsv, judged but without a verdict)   |   PHASE_GO=1 bash run_phase.sh   (the registered run)
# plan columns (tab): row, image key, role, seconds, commands with ';' between them, predicted first..last right offset
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
KR=$(cd "$(dirname "$0")" && pwd); W=$(dirname "$KR"); DEV=${PHASE_DEV:-}; P=plan_phase.tsv; [ -z "$DEV" ] || P=plan_dev.tsv; PLAN=$(realpath "${PLAN:-$KR/$P}")
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=$HOME/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
BYID=/dev/serial/by-id                                   # the serial number of the ST-LINK and the address of the board are looked up below, not written here
PREREG=$KR/PREREG_spi_phase.md; HOSTBIN=$W/g474/build/g474_phase.bin; IMG=$KR/images_phase.json
stop() { echo "PHASE_STOP $1"; exit ${2:-2}; }

# ---- 1. checks without the board
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
[ "$(md5sum < $B/$BITF | cut -c1-8)" = c16c4d8b ] || stop "the bit is not c16c4d8b"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
[ -s $HOSTBIN ] && [ -s $IMG ] || stop "the host program or the images are missing"
mapfile -t ROWS < <(grep -v '^#' "$PLAN" | grep -v '^$'); [ ${#ROWS[@]} -gt 0 ] || stop "no row in $PLAN"
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p key role sec cmds win <<< "$r"
  [ -n "${win:-}" ] || stop "row $p has not six columns"
  python3 -I -c "import json, sys; sys.exit(0 if sys.argv[2] in json.load(open(sys.argv[1])) else 1)" $IMG $key || stop "row $p: no key $key in $(basename $IMG)"
done
FILES="$PLAN $KR/run_phase.sh $KR/tune_board.py $KR/tune_pc.py $KR/judge_phase.py $KR/recount_phase.pl $IMG $KR/make_images_phase.py $KR/make_plan_phase.py $HOSTBIN $W/g474/main_phase.c $W/g474/startup.c $W/g474/g474.ld $W/g474/build_phase.sh $(ls $W/fw/*.pe | tr '\n' ' ') $W/fw/make_fixed.py $B/$BITF"
for f in $FILES; do [ -s $f ] || stop "missing $f"; done
if [ -n "${PRINT_HASHES:-}" ]; then for f in $FILES; do echo "$(sha256sum < $f | cut -c1-64)  $(basename $f)"; done; exit 0; fi
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for f in $FILES; do grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG)"; done
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_phase ${#ROWS[@]} rows of $(basename $PLAN), bit c16c4d8b (board, G474 and VCP untouched)"; exit 0; fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ -n "${PHASE_GO:-}$DEV" ] || stop "PHASE_GO not set: the director starts the board run"
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
VCP=$(ls $BYID/usb-STMicroelectronics_STLINK-V3_*-if02 2>/dev/null); [ "$(wc -w <<< "$VCP")" = 1 ] || stop "not exactly one STLINK-V3 is connected"
SN=${VCP##*STLINK-V3_}; SN=${SN%-if02}; [ -z "$(fuser $(readlink -f $VCP) 2>/dev/null)" ] || stop "the serial port of the ST-LINK is in use"
Z=${ZCU_HOST:-$(sed -n 's/^Z=${ZCU_HOST:-\(.*\)}$/\1/p' $ZE)}; [ -n "$Z" ] || stop "no address of the board"

# ---- 2. board
( set -C; echo "JANE $(date '+%F %T') spi_phase pid $$" > /tmp/jane_zcu104.owner ) 2>/dev/null || stop "another runner took the board just now"
trap 'rm -f /tmp/jane_zcu104.owner' EXIT
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/spi_phase${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
for f in $FILES; do case $f in *.bit) ;; *) cp $f $O/05_scripts/ ;; esac; done
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)\t/" >> $CUR; sleep 5; done; }
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=1      # 1: nothing to give back (yet)
g474_restore() {   # as run_units.sh: write the original back, verify, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL in RESULT_lines.txt
  [ $G474_DONE = 1 ] && return 0; G474_DONE=1
  local src=$O/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src 2>/dev/null | cut -c1-64)" = $G474_ORIG_SHA ] || src=$R/40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src | cut -c1-64)" = $G474_ORIG_SHA ] || { echo "G474_RESTORE FAIL (no original image)" | tee -a $RES; return 1; }
  $CLI -c port=SWD sn=$SN -w $src 0x08000000 -v -rst > $O/03_logs/g474_restore.log 2>&1
  grep -q "Download verified successfully" $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (write or verify, g474_restore.log)" | tee -a $RES; return 1; }
  sleep 2
  bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (no HOLD answer)" | tee -a $RES; return 1; }
  echo "G474_RESTORE OK $(basename $(dirname $(dirname $src)))/03_logs/g474_flash_before.bin verified, HOLD" | tee -a $RES; }
restore() { [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
            if [ $CHIP_ON = 1 ]; then CHIP_ON=0; ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END" 2>/dev/null; sleep 2
              ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')"; fi
            bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; rm -f /tmp/jane_zcu104.owner; }
trap restore EXIT
cur_log & LOGPID=$!
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before spi_phase $BITMD5" || stop "pin gate before" 9
# G474: flash backup (must be the original f9c168c2), the host program written and verified, every pin of the shared lines analog, one answer on the VCP
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || stop "G474 backup is not the original f9c168c2 (nothing written)"
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
G474_DONE=0                                              # from here on the original has to be written back
$CLI -c port=SWD sn=$SN -w $HOSTBIN 0x08000000 -v -rst > $O/03_logs/g474_flash.log 2>&1 && grep -q "Download verified successfully" $O/03_logs/g474_flash.log || stop "G474 write or verify"
sleep 1
$CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 1 -r32 0x48000400 1 > $O/03_logs/g474_regs.log 2>&1 || stop "G474 register read"
python3 - $O/03_logs/g474_regs.log <<'EOF' | tee -a $RES
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
ma, mb = v[:2]; m = lambda r, k: (r >> 2 * k) & 3
pa = {k: m(ma, k) for k in (4, 5, 6, 7, 8, 9, 10, 15)}; pb = {k: m(mb, k) for k in (3, 5, 13)}
ok = all(x == 3 for x in pa.values()) and all(x == 3 for x in pb.values()) and m(ma, 13) == 2 and m(ma, 14) == 2
print("G474_PINS MODER_A %08x MODER_B %08x: shared-line pins analog %s, PA13/PA14 SWD %d %d -> %s" % (ma, mb, pa | {"B%d" % k: x for k, x in pb.items()}, m(ma, 13), m(ma, 14), "OK" if ok else "NOT OK"))
EOF
tail -1 $RES | grep -q -- '-> OK$' || stop "G474 pins not all analog"
python3 - $VCP <<'EOF' | tee -a $RES
import serial, sys, time
s = serial.Serial(sys.argv[1], 115200, timeout=3); time.sleep(0.2); s.reset_input_buffer(); s.write(b"hello\n")
r = ""
for _ in range(4):
    r = s.readline().decode(errors="replace").strip()
    if r.startswith("TUNE ERR hello"): break
print("G474_HELLO", r or "NONE")                          # an unknown command: the program answers and no pin changes
EOF
tail -1 $RES | grep -q 'G474_HELLO TUNE ERR hello$' || stop "no answer of the host program on the VCP"
# chip: bit with PADS bit 18 off, J87-8 (S1) not driven by the chip (ILA pad_in[3] constant)
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $KR/tune_board.py $IMG $Z:pe_k3b/ && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon /home/${Z%@*}/pe_k3b/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z pe_k3b $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
for t in 1 2 3; do       # Vivado's cs_server does not start every time: then there is no file and nothing was measured, and the capture is tried again
  ( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now >> $O/03_logs/ila_s1.txt 2>&1 )
  [ -s $O/04_capture_data/s1_idle.csv ] && break; echo "ILA_NO_FILE try $t of 3" | tee -a $RES; sleep 30
done
[ -s $O/04_capture_data/s1_idle.csv ] || stop "no capture of J87-8 in three tries (tool error)" 5
python3 - $O/04_capture_data/s1_idle.csv <<'EOF' || stop "J87-8 changes with PADS bit 18 off (something drives it)"
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "pad_in" in n][0]
vals = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
ch = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
print("J87_8_IDLE samples %d level0 %d level1 %d changes %d" % (len(vals), vals.count(0), vals.count(1), ch))
sys.exit(0 if len(vals) > 1000 and ch == 0 and vals.count(1) == len(vals) else 1)
EOF
BPID=
board_up() {   # board_up <row> <key> <seconds>: the board script in the background until K3B_READY names the key
  local name=$1 key=$2 sec=$3
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1
  ZCU_HOST=$Z ZE_TIMEOUT=$(( sec + 120 )) bash $ZE mmio pe_k3b python3 -B tune_board.py $(basename $IMG) $key $sec >> $O/03_logs/board_$name.txt 2>&1 & BPID=$!
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $key ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; kill -0 $BPID 2>/dev/null || return 1; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; for i in $(seq 60); do kill -0 $BPID 2>/dev/null || break; sleep 1; done; }
part() {   # part <row> <key> <seconds> <commands>
  local name=$1 key=$2 sec=$3 c rc; IFS=';' read -ra c <<< "$4"
  board_up $name $key $sec || { sleep 20; board_up $name $key $sec; } || stop "board not ready twice ($name)"
  timeout $sec python3 -B $KR/tune_pc.py $VCP $O/run_main/$name.txt "${c[@]}" > $O/run_main/$name.out 2>&1; rc=$?
  echo "ROW_RUN $name rc $rc $(date +%T) $(sed -n 's/^TUNE PAIRS n=\([0-9]*\) seed=[0-9]* wrong=\([0-9]*\) .*/\1 \2/p' $O/run_main/$name.txt 2>/dev/null | awk '{n += $1; w += $2} END {printf "%d runs of pairs, %d wrong of %d reads", NR, w, n}')" | tee -a $RES
  board_down; sed "s/^/BOARD $name /" $O/03_logs/board_$name.txt | tail -n 4 | cut -c1-200 | tee -a $RES
}

# ---- 3. measurement
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p key role sec cmds win <<< "$r"; part "$p" "$key" "$sec" "$cmds" < /dev/null; done
python3 -B $KR/judge_phase.py $PLAN $O/run_main > $O/judge.txt; perl $KR/recount_phase.pl $PLAN $O/run_main > $O/recount.txt
grep -v '^COUNT ' $O/judge.txt | tee -a $RES; grep -v '^COUNT ' $O/recount.txt | tee -a $RES
if cmp -s <(grep '^COUNT ' $O/judge.txt) <(grep '^COUNT ' $O/recount.txt); then A=yes; else A=no; fi; echo "COUNTS_AGREE $A, $(grep -c '^COUNT ' $O/judge.txt) lines" | tee -a $RES
VERDICT=FAIL; grep -q '^PHASE_JUDGE PASS$' $O/judge.txt && grep -q '^RECOUNT_END trouble 0$' $O/recount.txt && [ $A = yes ] && VERDICT=PASS
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
grep -q '^RTL_REV 0x10$' $RES || { echo "RTL_REV is not 0x10" | tee -a $RES; VERDICT=FAIL; }
[ -z "$DEV" ] || VERDICT="development run, no verdict (by the rules it would be $VERDICT)"

# ---- 4. idle
restore; trap - EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after spi_phase $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "PHASE_DONE $O $VERDICT" | tee -a $RES
