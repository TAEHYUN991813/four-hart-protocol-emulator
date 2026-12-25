#!/bin/bash
# G474 I2C 창 시험(판 3)의 보드 실행기: 비트 c16c4d8b(preset 0 + PADS bit 18)의 칩을 I2C 대상으로, G474 I2C2(PA9 SCL = S0, PA8 SDA = S1)를 호스트로 TIMINGR 설정마다 호스트의 훑기와 칩 스스로의 탐색을 함(run_ka.sh 의 보드·G474 단계를 그대로 따름)
# usage: PRECHECK_ONLY=1 bash run_i2c_g474.sh   (board untouched)   |   I2C_DEV=1 bash run_i2c_g474.sh   (the four development settings, before the registration; no verdict)
#        I2C_GO=1 bash run_i2c_g474.sh   (the registered run)
set -u
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
K=$R/GATE/v3v4_20261222/board_k3b_v4_20261224; KR=$(cd "$(dirname "$0")" && pwd); GD=$(cd "$KR/.." && pwd)   # K: k3b_board.py (board side, unchanged)
DEV=${I2C_DEV:-}; N=${N:-40}; N1=${N1:-20}; N2=${N2:-10}; NDEV=${NDEV:-10}   # searches per setting; C1, C2 searches; development searches
W=$R/07_WT/v4_r6_docs_stack_sub3_20261225                                  # tools/peasm.py of the submitted tree (images)
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=/home/th/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
Z=${ZCU_HOST:-<board>}
IMG=$KR/images_i2c_g474.json; HOSTBIN=$GD/g474/build/g474_i2c_host_flash.bin; PLAN=$KR/plan_i2c_g474.tsv; PREREG=$KR/PREREG_i2c_g474.md
FW=$GD/chip/i2c_target_g474.pe
stop() { echo "I2C_G474_STOP $*"; exit ${2:-2}; }

# ---- 1. checks without the board
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
[ "$(md5sum < $B/$BITF | cut -c1-8)" = c16c4d8b ] || stop "the bit is not c16c4d8b"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
python3 -B $KR/judge_i2c_g474.py --selftest || stop "judge self-test"
python3 -B $KR/make_images_i2c_g474.py $W /dev/shm/images_i2c_g474_check.json > /dev/null && cmp -s /dev/shm/images_i2c_g474_check.json $IMG || stop "images_i2c_g474.json is not what make_images_i2c_g474.py writes from $FW"
if [ -z "$DEV" ]; then
  python3 -I $KR/make_plan_i2c_g474.py $FW | cmp -s - $PLAN || stop "plan_i2c_g474.tsv is not what make_plan_i2c_g474.py writes (constants set? firmware changed?)"
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for f in $IMG $HOSTBIN $PLAN $FW $KR/run_i2c_g474.sh $KR/i2c_g474_pc.py $KR/judge_i2c_g474.py $KR/make_plan_i2c_g474.py $KR/make_images_i2c_g474.py $GD/g474/g474_i2c_host.c $GD/g474/common.h $K/k3b_board.py $B/$BITF; do
    [ -f $PREREG.ots ] || break
    grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG)"
  done
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PRECHECK_PASS run_i2c_g474 bit c16c4d8b host $(sha256sum < $HOSTBIN | cut -c1-16) images $(sha256sum < $IMG | cut -c1-16) (board, G474 and VCP untouched)"; exit 0
fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
[ -n "${I2C_GO:-}$DEV" ] || stop "I2C_GO not set: the director starts the board run"

# ---- 2. board
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/i2c_g474${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
cp $0 $KR/i2c_g474_pc.py $KR/judge_i2c_g474.py $KR/make_plan_i2c_g474.py $KR/make_images_i2c_g474.py $KR/dev_constants_i2c_g474.py $IMG $PLAN $FW $PREREG* $GD/g474/g474_i2c_host.c $GD/g474/common.h $HOSTBIN $K/k3b_board.py $O/05_scripts/ 2>/dev/null
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
echo "JANE $(date '+%F %T') i2c_g474 pid $$" > /tmp/jane_zcu104.owner
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; sleep 10; done; }
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=0
g474_restore() {   # as run_ka.sh ADD2: write the original back, verify, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL in RESULT_lines.txt
  [ $G474_DONE = 1 ] && return 0; G474_DONE=1
  local src=$O/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src 2>/dev/null | cut -c1-64)" = $G474_ORIG_SHA ] || src=$R/40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin
  [ "$(sha256sum < $src | cut -c1-64)" = $G474_ORIG_SHA ] || { echo "G474_RESTORE FAIL (no original image)" | tee -a $RES; return 1; }
  $CLI -c port=SWD sn=$SN -w $src 0x08000000 -v -rst > $O/03_logs/g474_restore.log 2>&1
  grep -q "Download verified successfully" $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (write or verify, g474_restore.log)" | tee -a $RES; return 1; }
  timeout 2 tail -f /dev/null
  bash $R/REGRESS_b1pb_20261126/g474_state.sh hold $O/03_logs/g474_restore.log || { echo "G474_RESTORE FAIL (no HOLD answer)" | tee -a $RES; return 1; }
  echo "G474_RESTORE OK $(basename $(dirname $(dirname $src)))/03_logs/g474_flash_before.bin verified, HOLD" | tee -a $RES; }
restore() { [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=; if [ $CHIP_ON = 1 ]; then ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END" 2>/dev/null; sleep 2
              ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')"; fi
            bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; rm -f /tmp/jane_zcu104.owner; }
trap restore EXIT
cur_log & LOGPID=$!
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before i2c_g474 $BITMD5" || stop "pin gate before" 9
# G474: flash backup (must be the original f9c168c2), the host program written and verified, then every pin of the shared lines analog
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || { G474_DONE=1; stop "G474 backup is not the original f9c168c2 (nothing written)"; }
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
$CLI -c port=SWD sn=$SN -w $HOSTBIN 0x08000000 -v -rst > $O/03_logs/g474_flash.log 2>&1 || stop "G474 flash or verify"
sleep 1
$CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 1 -r32 0x48000400 1 > $O/03_logs/g474_regs.log 2>&1 || stop "G474 register read"
python3 - $O/03_logs/g474_regs.log > $O/03_logs/g474_pins.txt <<'EOF'; PRC=$?
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
ma, mb = v[:2]; m = lambda r, k: (r >> 2 * k) & 3
pa = {k: m(ma, k) for k in (4, 5, 6, 7, 8, 9, 10, 15)}; pb = {k: m(mb, k) for k in (3, 5, 13)}
ok = all(x == 3 for x in pa.values()) and all(x == 3 for x in pb.values()) and m(ma, 13) == 2 and m(ma, 14) == 2
print("G474_PINS MODER_A %08x MODER_B %08x: shared-line pins analog %s, PA13/PA14 SWD %d %d -> %s" % (ma, mb, pa | {"B%d" % k: x for k, x in pb.items()}, m(ma, 13), m(ma, 14), "OK" if ok else "NOT OK"))
sys.exit(0 if ok else 1)
EOF
tee -a $RES < $O/03_logs/g474_pins.txt; [ $PRC = 0 ] || stop "G474 pins are not all analog before cfg (bus_pins_detach)"
python3 - $VCP > $O/03_logs/g474_hello.txt 2>&1 <<'EOF' || stop "no BM_STATUS from the G474 program on the VCP"
import serial, sys, time
s = serial.Serial(sys.argv[1], 115200, timeout=3); time.sleep(0.2); s.reset_input_buffer(); s.write(b"status\n")
for _ in range(4):
    r = s.readline().decode(errors="replace").strip()
    if r.startswith("BM_STATUS"): print("G474_HELLO", r); sys.exit(0)
sys.exit(1)
EOF
tee -a $RES < $O/03_logs/g474_hello.txt
# chip: bit with PADS bit 18 off, J87-8 (S1) not driven by the chip (ILA pad_in[3] constant)
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $K/k3b_board.py $IMG $Z:pe_k3b/ && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/pe_k3b/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z pe_k3b $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now > $O/03_logs/ila_s1.txt 2>&1 )
python3 - $O/04_capture_data/s1_idle.csv <<'EOF' || stop "J87-8 changes with PADS bit 18 off (something drives it)"
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "pad_in" in n][0]
vals = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
ch = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
print("J87_8_IDLE samples %d level0 %d level1 %d changes %d" % (len(vals), vals.count(0), vals.count(1), ch))
sys.exit(0 if len(vals) > 1000 and ch == 0 and vals.count(1) == len(vals) else 1)
EOF
board_up() {   # board_up <key> <seconds>: the image loaded, PADS bit 18 on, until END or the time limit (k3b_board.py, unchanged)
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1
  ( ZCU_HOST=$Z ZE_TIMEOUT=$(( $2 + 120 )) bash $ZE mmio pe_k3b python3 -B k3b_board.py $(basename $IMG) $1 $2 >> $O/03_logs/board_$1.txt 2>&1 & )
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $1 ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; sleep 3; }
part() {   # part <name> <key> <seconds> <mode> <searches> <settings...>
  local name=$1 key=$2 sec=$3; shift 3
  board_up $key $sec || { sleep 20; board_up $key $sec; } || stop "board not ready twice ($name)"
  timeout $(( sec - 30 )) python3 -B $KR/i2c_g474_pc.py "$1" $VCP $O/run_main/$name.txt "${@:2}" > $O/run_main/$name.out 2>&1; echo "PART $name rc $? $(tail -1 $O/run_main/$name.txt)" | tee -a $RES
  board_down
}
# ---- 3. measurement
if [ -n "$DEV" ]; then
  S=$(python3 -I -c "import sys; sys.path.insert(0, '$KR'); import make_plan_i2c_g474 as m; print(' '.join('%d:%s' % (i, t[2:]) for i, t in enumerate(m.DEV)))")
  part dev i2c_auto 3600 dev $NDEV $S
  python3 -B $KR/dev_constants_i2c_g474.py $O/run_main/dev.txt | tee $O/run_main/dev_constants.txt | tee -a $RES
else
  mapfile -t ARGS < <(grep -v '^#' $PLAN | awk -F'\t' '{print $2 ":" substr($3, 3)}')
  C=${ARGS[0]}                                           # the controls use the first setting of the plan
  part run i2c_auto 7200 run $N "${ARGS[@]}"
  part c1 i2c_auto 1800 tamper $N1 $C
  part c2 i2c_ordinary 1800 ordinary $N2 $C
  python3 -B $KR/judge_i2c_g474.py $PLAN $N $N1 $N2 $O/run_main/run.txt $O/run_main/c1.txt $O/run_main/c2.txt | tee $O/judge.txt | tee -a $RES
fi
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
# ---- 4. idle
restore; trap - EXIT; CHIP_ON=0
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after i2c_g474 $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "I2C_G474_DONE $O $([ -n "$DEV" ] && grep -o 'DEV_CONSTANTS.*' $RES | tail -1 || grep -o 'I2C_WINDOW_JUDGE [A-Z]*' $RES | tail -1)" | tee -a $RES
