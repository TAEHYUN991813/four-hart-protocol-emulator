#!/bin/bash
# SD 카드 보드 시험의 실행기: 계획표의 줄마다 G474 이미지(우리 프로그램, 첫 시험의 Zephyr 셸, DMA 를 끈 셸 nodma_*, 타이머 박자로 보내는 셸 paced_*)와 칩 프로그램을 올리고 셸에 명령을 보내고, 판정기와 두 번째 집계를 돌린 뒤 G474 원본을 되돌림 (보드·G474 단계는 run_tune.sh 와 run_units.sh 그대로)
# usage: PRECHECK_ONLY=1 bash run_sdcard.sh   (board untouched)   |   PRINT_HASHES=1 bash run_sdcard.sh   (the table for the registration)
#        SDCARD_DEV=1 [PLAN=<tsv>] bash run_sdcard.sh   (development, the judge's words are only information)   |   SDCARD_GO=1 [PLAN=<tsv>] bash run_sdcard.sh   (the registered run)
#        plans: plan_third.tsv (when PLAN is not given) and, with the full path, plan_third_dev.tsv or plan_third_dev2.tsv for the development runs before it
# plan columns (tab): row, host image, chip image, role, seconds, steps with ';' between them, row with the true range
set -u
R=<work>
KR=$(cd "$(dirname "$0")" && pwd); W=$(dirname "$KR"); DEV=${SDCARD_DEV:-}; PLAN=$(realpath "${PLAN:-$KR/plan_third.tsv}")
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=<home>/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
Z=${ZCU_HOST:-<board>}; PREREG=$KR/PREREG_sdcard.md; IMG=$KR/images_sdcard.json
STOPPED=
stop() { STOPPED="SDCARD_STOP $1"; echo "$STOPPED"; exit ${2:-2}; }        # after the devices were touched, restore() says it once more as the last line
hostbin() { case $1 in truth) echo $KR/g474/build/g474_truth.bin ;; nodma_*|paced_*) echo $KR/host_nodma/images/$1/zephyr.bin ;; *) echo $W/host/images/max_$1/zephyr.bin ;; esac; }
hostsums() { case $1 in nodma_*|paced_*) echo $KR/host_nodma/images/SHA256SUMS ;; *) echo $W/host/images/SHA256SUMS ;; esac; }

# ---- 1. checks without the board
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
[ "$(md5sum < $B/$BITF | cut -c1-8)" = c16c4d8b ] || stop "the bit is not c16c4d8b"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
mapfile -t ROWS < <(grep -v '^#' "$PLAN" | grep -v '^$'); [ ${#ROWS[@]} -gt 0 ] || stop "no row in $PLAN"
[ -s $IMG ] || stop "no $IMG"
HOSTS=
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p host key role sec steps ref <<< "$r"
  [ -n "${ref:-}" ] || stop "row $p has not seven columns"
  python3 -I -c "import json, sys; sys.exit(0 if sys.argv[2] in json.load(open(sys.argv[1])) else 1)" $IMG $key || stop "row $p: no key $key in $(basename $IMG)"
  [ -s "$(hostbin $host)" ] || stop "row $p: no image $(hostbin $host)"
  case " $HOSTS " in *" $host "*) ;; *) HOSTS="$HOSTS $host" ;; esac
done
FIRSTHOST=$(cut -f2 <<< "${ROWS[0]}"); [ "$FIRSTHOST" = truth ] || stop "the first row has to use our own host program (it drives no line by itself)"
FILES="$PLAN $KR/run_sdcard.sh $KR/ila_series.tcl $KR/sdcard_board.py $KR/sdcard_pc.py $KR/truth_pc.py $KR/judge_sdcard.py $KR/recount_sdcard.pl $KR/card_layout.tsv $IMG $KR/make_images_sdcard.py $KR/make_plan_sdcard.py $KR/check_pins.py $KR/expected_pins.json $KR/g474/main_truth.c $KR/g474/startup.c $KR/g474/g474.ld $KR/g474/build_truth.sh $(ls $KR/fw/*.pe | tr '\n' ' ') $(for h in $HOSTS; do hostbin $h; done | tr '\n' ' ') $B/$BITF"
case "$HOSTS" in *nodma_*|*paced_*) FILES="$FILES $KR/host_nodma/nodma.conf $KR/host_nodma/log.conf $KR/host_nodma/paced.overlay $KR/host_nodma/build.sh" ;; esac
for f in $FILES; do [ -s $f ] || stop "missing $f"; done
rel() { case $1 in $W/*) echo ${1#$W/} ;; *) basename $1 ;; esac; }
if [ -n "${PRINT_HASHES:-}" ]; then for f in $FILES; do echo "$(sha256sum < $f | cut -c1-64)  $(rel $f)"; done; exit 0; fi
python3 -B $KR/make_images_sdcard.py --check || stop "images_sdcard.json is not what fw/ and card_layout.tsv give"
python3 -B $KR/check_pins.py --check > /dev/null || stop "check_pins.py --check does not pass"
for h in $HOSTS; do [ $h = truth ] || grep -q "$(sha256sum < $(hostbin $h) | cut -c1-64)" $(hostsums $h) || stop "host image $h is not the one of $(hostsums $h)"; done
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for f in $FILES; do grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(rel $f) differs from $(basename $PREREG)"; done
fi
for f in $W/fw_third/sd_card*.pe; do cmp -s $f $KR/fw/$(basename $f) || echo "NOTE: $(basename $f) of the kit is not the one in $W/fw_third"; done
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_sdcard ${#ROWS[@]} rows of $(basename $PLAN), host images$HOSTS, bit c16c4d8b (board, G474 and VCP untouched)"; exit 0; fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ -n "${SDCARD_GO:-}$DEV" ] || stop "SDCARD_GO not set: the director starts the board run"
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"

# ---- 2. board
( set -C; echo "JANE $(date '+%F %T') sdcard pid $$" > /tmp/jane_zcu104.owner ) 2>/dev/null || stop "another runner took the board just now"
trap 'rm -f /tmp/jane_zcu104.owner' EXIT
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/sdcard${DEV:+_dev}_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
for f in $FILES; do case $f in *.bit) ;; *) mkdir -p $O/05_scripts/$(dirname $(rel $f)); cp $f $O/05_scripts/$(rel $f) ;; esac; done
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)\t/" >> $CUR; sleep 5; done; }
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=1      # 1: nothing to give back (yet)
# captures during the rows with a step "ila:..": Vivado is started once, before the first of them, and stays until the last row is over
SHOTS=$O/04_capture_data/pause; export SDCARD_ILA=$SHOTS; SHOTPID=
shots_up() {
  [ -z "$SHOTPID" ] || return 0; mkdir -p $SHOTS
  for t in 1 2 3; do     # as for s1_idle.csv: cs_server does not start every time
    rm -f $SHOTS/ready $SHOTS/stop
    ( cd $M && exec bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $KR/ila_series.tcl -tclargs $B/$LTXF $SHOTS ) >> $O/03_logs/ila_series.txt 2>&1 & SHOTPID=$!
    for i in $(seq 100); do [ -e $SHOTS/ready ] && { echo "CAPTURES_READY try $t" | tee -a $RES; return 0; }; kill -0 $SHOTPID 2>/dev/null || break; sleep 1; done
    kill $SHOTPID 2>/dev/null; wait $SHOTPID 2>/dev/null; echo "CAPTURES_NOT_READY try $t of 3" | tee -a $RES
  done
  SHOTPID=none; }        # the rows run without captures; the judge then says "pause NOT MEASURED"
shots_down() { case "$SHOTPID" in ""|none) SHOTPID=; return 0 ;; esac; touch $SHOTS/stop; for i in $(seq 40); do kill -0 $SHOTPID 2>/dev/null || break; sleep 1; done; kill $SHOTPID 2>/dev/null; wait $SHOTPID 2>/dev/null; SHOTPID=; rm -f $SHOTS/ready; }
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
            shots_down
            pkill -P $$ -x timeout                       # ended by a signal: our own PC program must not reset the G474 while the original is written
            if [ $CHIP_ON = 1 ]; then CHIP_ON=0; ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END" 2>/dev/null; sleep 2
              ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.p.spi_slave(False); c.p.uio_drive(0, 0); c.stop(); print('STOPPED')"; fi
            bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; g474_restore; rm -f /tmp/jane_zcu104.owner; [ -z "$STOPPED" ] || echo "$STOPPED" | tee -a $RES; }
trap restore EXIT
cur_log & LOGPID=$!
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before sdcard $BITMD5" || stop "pin gate before" 9
# G474: flash backup, must be the original f9c168c2; nothing is written before that
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || stop "G474 backup is not the original f9c168c2 (nothing written)"
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
G474_NOW=
flash_unit() {   # flash_unit <host image>: written and verified once, then the pins of the shared lines read and compared with what this image has to set up
  [ "$G474_NOW" = "$1" ] && return 0
  local bin=$(hostbin $1) log=$O/03_logs/g474_flash_$1.log reg=$O/03_logs/g474_regs_$1.log
  G474_DONE=0                                            # from here on the original has to be written back
  $CLI -c port=SWD sn=$SN -w $bin 0x08000000 -v -rst > $log 2>&1 && grep -q "Download verified successfully" $log || { echo "G474 $1: write or verify failed"; return 1; }
  sleep 2
  # an image without DMA leaves the bus asleep while the core waits, and the probe then reads the same wrong word everywhere: halt the core for the reading, then let it run on
  local h= u=; case $1 in nodma_*) h=-halt u=-run;; esac
  $CLI -c port=SWD sn=$SN mode=HOTPLUG $h $(python3 -I -c "import json, sys; print(' '.join('-r32 %s 1' % r[1] for r in json.load(open(sys.argv[1]))))" $KR/expected_pins.json) $u > $reg 2>&1 || { echo "G474 $1: register read failed"; return 1; }
  python3 -I - $reg $1 $KR/expected_pins.json <<'PY' | tee -a $RES
import json, re, sys
got = {int(a, 16): int(v, 16) for a, v in re.findall(r"0x([0-9A-Fa-f]{8})\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())}
regs = [(n, int(a, 16), int(m, 16), int(v, 16)) for n, a, m, v in json.load(open(sys.argv[3]))]
if sys.argv[2] == "truth":                               # our program: every pin of the shared lines analog until a command comes, PA13 and PA14 left to the debug probe
    mode = {n: got.get(a, 0) for n, a, _, _ in regs}
    pins = [("GPIOA_MODER", k, 3) for k in (4, 5, 6, 7, 8, 9, 10, 15)] + [("GPIOB_MODER", k, 3) for k in (3, 5, 13)] + [("GPIOA_MODER", 13, 2), ("GPIOA_MODER", 14, 2)]
    bad = ["%s pin %d mode %d" % (n, k, mode[n] >> 2 * k & 3) for n, k, w in pins if mode[n] >> 2 * k & 3 != w]
else:                                                    # the Zephyr host: as its devicetree says (check_pins.py)
    bad = ["%s %s, expected %08x in the bits %08x" % (n, "%08x" % got[a] if a in got else "not read", v, m) for n, a, m, v in regs if a not in got or got[a] & m != v]
print("G474_PINS %s %s -> %s" % (sys.argv[2], " ".join("%s=%s" % (n, "%08x" % got[a] if a in got else "?") for n, a, _, _ in regs), "OK" if not bad else "NOT OK: " + "; ".join(bad)))
PY
  tail -1 $RES | grep -q -- '-> OK$' || { echo "G474 $1: pins not as expected"; return 1; }
  if [ $1 = truth ]; then
    python3 - $VCP <<'PY' | tee -a $RES
import serial, sys, time
s = serial.Serial(sys.argv[1], 115200, timeout=3); time.sleep(0.2); s.reset_input_buffer(); s.write(b"hello\n")
r = ""
for _ in range(4):
    r = s.readline().decode(errors="replace").strip()
    if r.startswith("TUNE ERR hello"): break
print("G474_HELLO", r or "NONE")                          # an unknown command: the program answers and no pin changes
PY
    tail -1 $RES | grep -q 'G474_HELLO TUNE ERR hello$' || { echo "G474 truth: no answer on the VCP"; return 1; }
  fi
  G474_NOW=$1; return 0; }
flash_unit truth || stop "G474 program truth"            # before the bit is loaded: from here on the G474 drives no shared line by itself
# chip: bit with PADS bit 18 off, J87-8 (S1) not driven by the chip (ILA pad_in[3] constant)
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $KR/sdcard_board.py $IMG $Z:pe_k3b/ && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
{ scp -q $B/$BITF $Z:pe_k3b/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/pe_k3b/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z pe_k3b $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
source /tools/Xilinx/Vivado/2023.1/settings64.sh >/dev/null 2>&1
for t in 1 2 3; do       # Vivado's cs_server does not start every time: then there is no file and nothing was measured, and the capture is tried again
  ( cd $M && timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl -tclargs $B/$LTXF $O/04_capture_data/s1_idle.csv now >> $O/03_logs/ila_s1.txt 2>&1 )
  [ -s $O/04_capture_data/s1_idle.csv ] && break; echo "ILA_NO_FILE try $t of 3" | tee -a $RES; sleep 30
done
[ -s $O/04_capture_data/s1_idle.csv ] || stop "no capture of J87-8 in three tries (tool error)" 5
python3 - $O/04_capture_data/s1_idle.csv <<'PY' || stop "J87-8 changes with PADS bit 18 off (something drives it)"
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "pad_in" in n][0]
vals = [int(r[i], 16) >> 3 & 1 for r in rows[2:] if len(r) > i]
ch = sum(1 for a, b in zip(vals, vals[1:]) if a != b)
print("J87_8_IDLE samples %d level0 %d level1 %d changes %d" % (len(vals), vals.count(0), vals.count(1), ch))
sys.exit(0 if len(vals) > 1000 and ch == 0 and vals.count(1) == len(vals) else 1)
PY
BPID=
board_up() {   # board_up <row> <key> <seconds>: the board script in the background until K3B_READY names the key
  local name=$1 key=$2 sec=$3
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1
  ZCU_HOST=$Z ZE_TIMEOUT=$(( sec + 120 )) bash $ZE mmio pe_k3b python3 -B sdcard_board.py $(basename $IMG) $key $sec >> $O/03_logs/board_$name.txt 2>&1 & BPID=$!
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $key ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; kill -0 $BPID 2>/dev/null || return 1; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; for i in $(seq 60); do kill -0 $BPID 2>/dev/null || break; sleep 1; done; }
export SDCARD_RESET="$CLI -c port=SWD sn=$SN -rst"       # sdcard_pc.py runs it with the VCP open, so that the boot banner is in the log
part() {   # part <row> <host image> <key> <seconds> <steps>
  local name=$1 host=$2 key=$3 sec=$4 pc=sdcard_pc.py out=$O/run_main/$1 c rc; IFS=';' read -ra c <<< "$5"
  [ $host = truth ] && { pc=truth_pc.py; out=$out.txt; }
  case "$5" in *ila:*|*long:*) shots_up ;; esac
  flash_unit $host || stop "G474 image $host ($name)"    # the chip is stopped and PADS bit 18 off while the flash is written
  board_up $name $key $sec || { sleep 20; board_up $name $key $sec; } || stop "board not ready twice ($name)"
  timeout $sec python3 -B $KR/$pc $VCP $out "${c[@]}" > $O/run_main/$name.out 2>&1; rc=$?
  board_down; cp $O/03_logs/board_$name.txt $O/run_main/${name}_board.txt
  echo "ROW_RUN $name rc $rc $(grep -c 'Bad data CRC$' $O/run_main/$name.txt 2>/dev/null) lines \"Bad data CRC\"" | tee -a $RES
  sed "s/^/BOARD $name /" $O/03_logs/board_$name.txt | grep -v ' DUMP [12] core . addr 0xa0' | tail -n 7 | cut -c1-200 | tee -a $RES
}

# ---- 3. measurement
for r in "${ROWS[@]}"; do IFS=$'\t' read -r p host key role sec steps ref <<< "$r"; part "$p" "$host" "$key" "$sec" "$steps" < /dev/null; done
shots_down
python3 -B $KR/judge_sdcard.py $PLAN $O/run_main $SHOTS > $O/judge.txt; perl $KR/recount_sdcard.pl $PLAN $O/run_main $SHOTS > $O/recount.txt
cat $O/judge.txt $O/recount.txt | tee -a $RES
[ -z "$(ls $SHOTS/*.csv 2>/dev/null)" ] || nice -n 19 xz -1 $SHOTS/*.csv
if cmp -s <(grep '^COUNT ' $O/judge.txt) <(grep '^COUNT ' $O/recount.txt); then A=yes; else A=no; fi; echo "COUNTS_AGREE $A" | tee -a $RES
VERDICT=FAIL; grep -q '^SDCARD_JUDGE PASS$' $O/judge.txt && grep -q '^RECOUNT_END trouble 0$' $O/recount.txt && [ $A = yes ] && VERDICT=PASS
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # must be 0x10
grep -q '^RTL_REV 0x10$' $RES || { echo "RTL_REV is not 0x10" | tee -a $RES; VERDICT=FAIL; }
[ -z "$DEV" ] || VERDICT="development (the judge would say $VERDICT)"

# ---- 4. idle
restore; trap - EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after sdcard $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "SDCARD_DONE $O $VERDICT" | tee -a $RES
