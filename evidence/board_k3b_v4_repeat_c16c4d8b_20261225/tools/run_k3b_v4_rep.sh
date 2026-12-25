#!/bin/bash
# K3b v4 반복: 칩이 스스로 찾는 탐색을 정한 시간 동안 되풀이해 재현성과 읽기 오류 수를 재는 보드 실행기 (run_k3b_v4_main.sh 의 사본, 달라진 곳은 PREREG_k3b_v4_rep 2 절)
# usage: PRECHECK_ONLY=1 bash run_k3b_v4_rep.sh   (board untouched)   |   K3B_GO=1 S1=<1 단계 증거 폴더> [REP_S=<초>] bash run_k3b_v4_rep.sh   (stop early: touch <O>/run_main/STOP)
set -u
R=<work>
K=$R/GATE/v3v4_20261222/board_k3b_v4_20261224; KR=$(cd "$(dirname "$0")" && pwd)   # rep: K = the registered folder of the morning run, KR = this one
REP_S=${REP_S:-28800}; SEG_S=${SEG_S:-1500}   # the board side ends an mmio command after 1800 s, so the time is cut into segments; each one loads the chip firmware again
W=$R/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03   # v4: the new bit, not built yet (README_PREP.md 1)
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
CLI=<home>/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI
SN=<ST-LINK serial>; VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_${SN}-if02
BITF=zcu104_demo_e3_strip.bit; LTXF=zcu104_demo_e3.ltx
Z=${ZCU_HOST:-<account>@<address>}
IMG_MAIN=$W/pel_auto/images_pel_auto2.json; IMG_WIRE=$W/pel_sweep/images_pel_sweep.json
JUDGE=$K/judge_auto2.py; PRED=$K/prediction_k3b_20261123.json
HOSTBIN=$R/07_WT/v2_docs_wip_20261222/evidence/board_k3b_pel_auto2_0eeefc8d_20261123/logs/g474_spi_autooff2.bin
P1=$K/prediction_k3b_v4_stage1.json
stop() { echo "K3B_STOP $*"; exit ${2:-2}; }

# ---- 1. checks without the board (PREREG 3 절)
want() { [ "$(sha256sum < "$1" | cut -c1-16)" = "$2" ] || stop "$1 is not $2"; }
want $PRED 9f023bcf01c0aa92; want $IMG_MAIN fd7b79cc6a92e1cb; want $JUDGE 8e95ed0a1451b514; want $HOSTBIN 06f51c29b3b08011
[ -f $B/$BITF ] || stop "no bit $B/$BITF"
grep -q '^OK: design stays out of the damaged area' $B/strip_e3.out 2>/dev/null || stop "strip not OK ($B/strip_e3.out)"
grep -q '^OE_CHECK PASS' $B/oe_check_e3.txt || stop "OE check not PASS"
grep -q "^j87_8 .* LIVE .*g_pad\[3\]" $B/oe_check_e3.txt || stop "j87_8 is not a LIVE output in the OE check (the chip could not drive MISO)"
python3 $B/contention_check_k3b.py --fw spi_master --presets 0 --bits map1c,k3b > /dev/null || stop "contention (spi_master)" 10
python3 $B/contention_check_k3b.py --bits map1c,k3b,health_input,idle > /dev/null || stop "contention (all presets)" 10
for pn in pad_in; do grep -q "\"name\": \"$pn\"" $B/$LTXF || stop "probe $pn not in $LTXF"; done
[ -f $KR/PREREG_k3b_v4_rep.md.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: PREREG_k3b_v4_rep.md not stamped yet" || stop "PREREG_k3b_v4_rep.md not stamped"; }
for a in $KR/PREREG_k3b_v4_rep_ADD*.md; do [ ! -e "$a" ] || [ -f "$a.ots" ] || stop "$a not stamped"; done
for f in $IMG_MAIN $IMG_WIRE $JUDGE $HOSTBIN $KR/run_k3b_v4_rep.sh $KR/rep_loop.py $KR/rep_common.py $KR/judge_rep.py $K/k3b_board.py $K/make_prediction.py $K/sweep_judge_k3b.py $K/wiring_judge_r3.py $P1 $B/$BITF; do
  [ -f $KR/PREREG_k3b_v4_rep.md.ots ] || break
  cat $KR/PREREG_k3b_v4_rep.md $KR/PREREG_k3b_v4_rep_ADD*.md 2>/dev/null | grep -q "$(sha256sum < $f | cut -c1-64)" || stop "$(basename $f) differs from PREREG_k3b_v4_rep"
done
python3 $K/wiring_judge_r3.py --selftest || stop "wiring judge self-test"
python3 $K/make_prediction.py --selftest || stop "prediction self-test"
if [ -n "${PRECHECK_ONLY:-}" ]; then
  echo "PRECHECK_PASS run_k3b_v4_rep bit $(md5sum < $B/$BITF | cut -c1-32) (board, G474 and VCP untouched)"; exit 0
fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"   # v4: from wait_r4.sh
[ -n "${K3B_GO:-}" ] || stop "K3B_GO not set: the director starts the board run"
# the same prediction as the morning run, stamped, and made again here from the raw files of stage 1
[ -f $P1.ots ] || stop "$P1 has no stamp"
TP=$(mktemp); python3 $K/make_prediction.py "${S1:?stage 1 evidence folder}/run_sweep" $TP && cmp -s $TP $P1 || stop "the stamped prediction is not the one the stage 1 files give"; rm -f $TP

# ---- 2. board (PREREG 4 절)
BITMD5=$(md5sum < $B/$BITF | cut -c1-8); MAP=$(basename $B | sed 's/^zcu104_demo_//')
O=$R/40_BOARD_EVIDENCE_20261119/k3b_v4_rep_${BITMD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_wiring $O/run_main
cp $0 $KR/rep_loop.py $KR/rep_common.py $KR/judge_rep.py $KR/PREREG_k3b_v4_rep*.md* $K/k3b_board.py $K/wiring_judge_r3.py $K/make_prediction.py $K/sweep_judge_k3b.py $P1 $P1.ots $IMG_MAIN $IMG_WIRE $JUDGE $O/05_scripts/
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=
echo "JANE $(date '+%F %T') k3b_v4_rep pid $$ (stop: touch $O/run_main/STOP)" > /tmp/jane_zcu104.owner   # rep: the board is ours for hours
CUR=$O/03_logs/current.tsv
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)\t$(date '+%F %T')\t/" >> $CUR; sleep 60; done; }   # epoch, time, VCCINT mA, 3.3 V mA, PL temperature raw, regulator temperature mC
G474_ORIG_SHA=f9c168c24752cd750dea5c15c89c05e3f7638525941f1679bb2127c521454005; G474_DONE=0
g474_restore() {   # ADD2: write the original back, verify, then HOLD through g474_state.sh; one line G474_RESTORE OK|FAIL in RESULT_lines.txt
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
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before k3b_v4_rep $BITMD5" || stop "pin gate before" 9
# 4.2 G474 flash backup, 4.3 flash the K3b host firmware and verify, 4.4 PA6 released (SWD register reads)
$CLI -c port=SWD sn=$SN mode=HOTPLUG -u 0x08000000 0x80000 $O/03_logs/g474_flash_before.bin > $O/03_logs/g474_backup.log 2>&1 || stop "G474 backup read"
[ "$(stat -c %s $O/03_logs/g474_flash_before.bin 2>/dev/null)" = 524288 ] || stop "G474 backup is not 524288 bytes"
[ "$(sha256sum < $O/03_logs/g474_flash_before.bin | cut -c1-64)" = $G474_ORIG_SHA ] || { G474_DONE=1; stop "G474 backup is not the original f9c168c2 (nothing written)"; }
sha256sum $O/03_logs/g474_flash_before.bin | tee -a $O/03_logs/md5.txt
$CLI -c port=SWD sn=$SN -w $HOSTBIN 0x08000000 -v -rst > $O/03_logs/g474_flash.log 2>&1 || stop "G474 flash or verify"
sleep 1
$CLI -c port=SWD sn=$SN mode=HOTPLUG -r32 0x48000000 4 -r32 0x48000020 4 -r32 0x40013000 4 > $O/03_logs/g474_regs.log 2>&1 || stop "G474 register read"
python3 - $O/03_logs/g474_regs.log <<'EOF' || stop "G474 PA6 is not the SPI1 MISO input"
import re, sys
v = [int(x, 16) for x in re.findall(r"0x4[0-9A-Fa-f]{7}\s*:\s*([0-9A-Fa-f]{8})", open(sys.argv[1]).read())]
moder, afrl, cr1 = v[:3]
ok = (moder >> 12) & 3 == 2 and (afrl >> 24) & 0xF == 5 and ((cr1 >> 6) & 1 == 0 or (cr1 >> 2) & 1 == 1)   # ADD2: SPE 0 (SPI not on the pins) or MSTR 1 (MISO an input)
print("G474_PA6 MODER %08x (PA6 %d) AFRL %08x (PA6 AF%d) SPI1_CR1 %08x (SPE %d MSTR %d) -> %s" % (
    moder, (moder >> 12) & 3, afrl, (afrl >> 24) & 0xF, cr1, (cr1 >> 6) & 1, (cr1 >> 2) & 1, "RELEASED" if ok else "NOT RELEASED"))
sys.exit(0 if ok else 1)
EOF
# 4.5 bit with PADS bit 18 off; J87-8 level through the ILA (pad_in[3])
ssh -o BatchMode=yes $Z "mkdir -p ~/pe_k3b/pehost" && scp -q $HP/pe_demo.py $K/k3b_board.py $IMG_MAIN $IMG_WIRE $Z:pe_k3b/ && scp -q $V/host/pehost/*.py $Z:pe_k3b/pehost/ || stop "copy to board" 4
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
sys.exit(0 if len(vals) > 1000 and ch == 0 else 1)
EOF
# VCP helper: send the commands, collect what the G474 prints
vcp_run() {   # vcp_run <out file> <command ...>
  python3 - "$VCP" "$@" <<'EOF'
import os, select, subprocess, sys, time
dev, out, cmds = sys.argv[1], sys.argv[2], sys.argv[3:]
subprocess.run(["stty", "-F", dev, "115200", "raw", "-echo"], check=True)
fd = os.open(dev, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
def drain(quiet=2.0, limit=60.0):
    buf, last, end = b"", time.time(), time.time() + limit
    while time.time() < end and time.time() - last < quiet:
        r, _, _ = select.select([fd], [], [], 0.1)
        if r:
            d = os.read(fd, 65536)
            if d: buf += d; last = time.time()
    return buf.decode(errors="replace").replace("\r", "")
drain(0.5, 2.0)
with open(out, "a") as f:
    for c in cmds:
        f.write("# %.3f send %s\n" % (time.time(), c)); os.write(fd, c.encode()); f.write(drain(2.0 if c[0] in "FR" else 3.0, 120.0)); f.flush()
EOF
}
board_up() {   # board_up <key> <seconds> [off]
  ssh -o BatchMode=yes $Z "rm -f ~/pe_k3b/K3B_READY ~/pe_k3b/K3B_END; test ! -e ~/pe_k3b/K3B_READY" || return 1   # r4: an old READY file is not this image
  ( ZCU_HOST=$Z ZE_TIMEOUT=$(( $2 + 120 )) bash $ZE mmio pe_k3b python3 -B k3b_board.py $(basename $3) $1 $2 ${4:-} >> $O/03_logs/board_$1.txt 2>&1 & )
  for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $1 ' ~/pe_k3b/K3B_READY" 2>/dev/null && return 0; sleep 1; done; return 1
}
board_down() { ssh -o BatchMode=yes $Z "touch ~/pe_k3b/K3B_END"; sleep 3; }
# 4.6 wiring: fixed offset 0, one command 6, all 32 reads must be 00 a5 5a c3 3c
board_up pel_sweep_g474 120 $IMG_WIRE 0 || stop "board not ready (wiring image)"
vcp_run $O/run_wiring/vcp.txt 6
board_down
python3 $K/wiring_judge_r3.py $O/run_wiring/vcp.txt | tee -a $RES
grep -q "^WIRING PASS" $RES || stop "wiring check FAIL: recorded as a wiring problem, not as a K3b result" 5
# 4.7 main measurement
T_END=$(( $(date +%s) + REP_S )); SEG=0; LOOP_RC=0
while [ $LOOP_RC = 0 ] && [ $(( T_END - $(date +%s) )) -ge 60 ]; do
  SEG=$((SEG + 1)); SD=$O/run_main/seg$(printf %02d $SEG); mkdir -p $SD
  LEFT=$(( T_END - $(date +%s) )); [ $LEFT -gt $SEG_S ] && LEFT=$SEG_S
  board_up pel_auto2 $((LEFT + 120)) $IMG_MAIN || { sleep 20; board_up pel_auto2 $((LEFT + 120)) $IMG_MAIN; } || { echo "SEG $SEG $(date '+%F %T') board not ready twice, the measurement ends here" | tee -a $RES; break; }
  python3 -B $KR/rep_loop.py $VCP $SD $LEFT $CUR > $SD/loop.out 2>&1; LOOP_RC=$?
  echo "SEG $SEG $(tail -1 $SD/loop.out)" | tee -a $RES
  board_down
done
python3 -B $KR/judge_rep.py $O/run_main/seg*/vcp.txt.gz > $O/run_main/judge.txt 2>&1; tee -a $RES < $O/run_main/judge.txt
ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio pe_k3b python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES   # v4: must be 0x10 (PREREG 6)
# 4.8 idle
restore; trap - EXIT; CHIP_ON=0
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after k3b_v4_rep $BITMD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "K3B_V4_REP_DONE $O $(grep -o 'REP_JUDGE [A-Z_]*' $RES | tail -1)" | tee -a $RES
