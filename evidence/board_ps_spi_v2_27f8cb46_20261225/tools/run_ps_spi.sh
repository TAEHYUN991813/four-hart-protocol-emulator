#!/bin/bash
# PS SPI0(spidev) 호스트로 v4 칩의 K3b 자체 탐색을 다시 하는 보드 실행기(등록 PREREG_ps_spi): 읽기 전용 0 단계, 리셋 해제, overlay, 배선·훑기·본 시험·대조군·분포, 정리 (지휘만 실행)
# usage: PRECHECK_ONLY=1 bash run_ps_spi.sh            board untouched: files, bit gates, judges' self-tests
#        R_ONLY=1 PS_GO=1 bash run_ps_spi.sh           0 단계(R0~R7)만, 지금 올라가 있는 칩 비트로 읽기만
#        PS_GO=1 bash run_ps_spi.sh                    전체(0 단계 결과가 멈춤 조건에 걸리면 거기서 끝)
# Every board command goes through zcu_exec_y03.sh (loadon, mmio). No separate ssh/sudo/devmem.
set -u
R=<work>
P=$(cd "$(dirname "$0")" && pwd); K=$R/GATE/v3v4_20261222/board_k3b_v4_20261224
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh; ZE=$Y03/zcu_exec_y03.sh
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
WI=$R/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo            # the K3b v4 image files (PREREG_k3b_v4 9 절)
IMG_MAIN=$WI/pel_auto/images_pel_auto2.json; IMG_WIRE=$WI/pel_sweep/images_pel_sweep.json
B=$P/build; BITF=zcu104_demo_strip.bit; LTXF=zcu104_demo.ltx
Z=${ZCU_HOST:-<account>@<address>}; RD=ps_hosts
JUDGE=$K/judge_auto2.py; G474PRED=$K/prediction_k3b_v4_stage1.json
CMDS="6 7 F37 6 R 6 R 7"
OFFS=$(seq -64 60 | tr '\n' ' ')
stop() { echo "PS_STOP $1" | tee -a ${RES:-/dev/null}; [ "${2:-2}" = 50 ] && NOCLEAN=1; exit ${2:-2}; }
want() { [ "$(sha256sum < "$1" | cut -c1-16)" = "$2" ] || stop "$1 is not $2"; }

# ---- 1. checks without the board
want $IMG_MAIN fd7b79cc6a92e1cb; want $JUDGE 8e95ed0a1451b514
for f in $P/board/ps_board.py $P/board/ps_regs.py $P/board/r_readonly.sh $P/board/ps_overlay.sh $P/overlay/ps_spi0.dtbo $K/sweep_judge_k3b.py $K/make_prediction.py $K/wiring_judge_r3.py; do [ -f $f ] || stop "missing $f"; done
python3 $K/wiring_judge_r3.py --selftest > /dev/null || stop "wiring judge self-test"
python3 $K/sweep_judge_k3b.py --selftest > /dev/null || stop "sweep judge self-test"
(cd $K && python3 make_prediction.py --selftest > /dev/null) || stop "prediction self-test"
if [ -z "${R_ONLY:-}" ]; then
  [ -f $B/$BITF ] || stop "no bit $B/$BITF"
  grep -q '^OK: design stays out of the damaged area' $B/strip.out 2>/dev/null || stop "strip_bit not OK ($B/strip.out)"
  grep -q '^CONTENTION_CHECK PASS: 0 violations' $B/contention.txt 2>/dev/null || stop "contention not 0"
  grep -q '^BANK67 0 BANK68 0' $B/bank_ports.txt 2>/dev/null || stop "bank 67/68 ports not 0"
  grep -q 'UNUSEDPIN Pullnone' $B/bitgen_props.txt 2>/dev/null || stop "UNUSEDPIN not Pullnone"
  grep -q '^EMIO_ROWS_GE240 0' $B/emio_rows.txt 2>/dev/null || stop "EMIO routing reaches INT row 240 or above"
  grep -q '^EQUIV preset<7 SUCCESS' $P/equiv/equiv_result.txt || stop "equivalence (presets 0-6) not proven"
fi
PREREG=$P/PREREG_ps_spi.md
[ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
# every file of the registration's hash table must be the file that runs (as run_cmp.sh 34-37)
for f in $P/run_ps_spi.sh $P/make_prediction_one.py $P/board/ps_board.py $P/board/ps_regs.py $P/board/r_readonly.sh $P/board/ps_overlay.sh \
         $P/overlay/ps_spi0.dts $P/overlay/ps_spi0.dtbo $P/zcu104_demo_ps/rtl/zcu104_demo_top.v $P/zcu104_demo_ps/rtl/ps_emio_glue.v $B/$BITF $B/$LTXF; do
  grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG) (changed after the hash table)"
done
if [ -n "${PRECHECK_ONLY:-}" ]; then
  [ -n "${DRY_MAIN:-}" ] && { echo "DRY judge on $DRY_MAIN:"; python3 $JUDGE --min-repeat 0 $DRY_MAIN ${DRY_PRED:-$G474PRED} | tail -6; }
  echo "PRECHECK_PASS run_ps_spi (board untouched)"; exit 0
fi
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"

O=$R/40_BOARD_EVIDENCE_20261119/ps_spi_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_sweep6 $O/run_sweep7
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
echo "JANE $(date '+%F %T') ps_spi pid $$ (stop: touch $O/STOP)" > /tmp/jane_zcu104.owner   # as run_cmp.sh 52
CHIP_ON=0; OVL=0; V0=""; NOCLEAN=0; LOGPID=
CUR=$O/03_logs/current.tsv
cur_sample() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null; }
cur_log() { local hi=0 l v; while :; do   # as run_cmp.sh 54: epoch, time, VCCINT mA, 3.3 V mA, PL temperature raw, regulator temperature mC
    l=$(cur_sample); echo "$l" | sed "s/^/$(date +%s)\t$(date '+%F %T')\t/" >> $CUR
    v=$(echo "$l" | awk '{print $2}'); if [ -n "$v" ] && [ "$v" -gt 1100 ] 2>/dev/null; then hi=$((hi + 1)); else hi=0; fi
    [ $hi -ge 2 ] && touch $O/CUR_STOP; sleep 60; done; }
cur_line() { echo "CURRENT $1: VCCINT/3.3V/PLtemp/regtemp $(cur_sample | tr '\t' ' ') (mA, mA, raw, mC)" | tee -a $RES; }
cleanup() {
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  if [ "$NOCLEAN" = 1 ]; then echo "CLEANUP SKIPPED: board rebooted, nothing touched, owner file kept" | tee -a $RES; return; fi
  [ "$OVL" = 1 ] && { mm bash ps_overlay.sh remove ps_spi0 >> $O/03_logs/overlay.txt 2>&1; OVL=0
    clk_snap after_remove; echo "CLK before overlay -> after removal: $(clk_cmp before_overlay after_remove)" >> $RES
    grep -h "SPI0_REF_CTRL" $O/03_logs/regs_after_remove.txt >> $RES; }
  [ -n "$V0" ] && mm python3 ps_regs.py restore $V0 >> $O/03_logs/reset.txt 2>&1
  [ "$CHIP_ON" = 1 ] && { bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; CHIP_ON=0; }
  grep -h "PS_REG\|PS_OVL" $O/03_logs/reset.txt $O/03_logs/overlay.txt 2>/dev/null | tail -4 >> $RES
  rm -f /tmp/jane_zcu104.owner; }
trap cleanup EXIT
cur_log & LOGPID=$!
cur_check() { [ -e $O/CUR_STOP ] && stop "3.3 V current above 1100 mA twice in a row (current.tsv): stop"; [ -e $O/STOP ] && stop "STOP file"; }
cp $0 $P/board/*.py $P/board/*.sh $P/overlay/*.dts $P/overlay/*.dtbo $P/PREREG_ps_spi.md* $O/05_scripts/ 2>/dev/null
mm() { ZCU_HOST=$Z ZE_TIMEOUT=${ZT:-900} bash $ZE mmio $RD "$@"; }
BOOT0=""
boot_check() {   # registration 6: a changed boot (panic reboot -> FSBL turns VADJ on) stops everything
  local o; o=$(mm cat /proc/sys/kernel/random/boot_id 2>&1)
  if echo "$o" | grep -q "another boot\|no state (fresh boot"; then stop "BOOT CHANGED ($1): the board rebooted, VADJ may be on (FSBL). Stop, report to the director, touch nothing" 50; fi
  local b; b=$(echo "$o" | grep -oE '^[0-9a-f-]{36}$' | tail -1)
  [ -z "$BOOT0" ] && BOOT0=$b
  [ -n "$b" ] && [ "$b" = "$BOOT0" ] || stop "BOOT CHANGED or unreadable ($1): '$b' vs '$BOOT0'. Stop, report to the director" 50
  echo "BOOT_OK $1 $b" >> $O/03_logs/boot.txt; cur_check; }

# ---- 2. copy to the board (the same files the K3b runner copies, plus ours)
ssh -o BatchMode=yes $Z "mkdir -p ~/$RD/pehost" && scp -q $HP/pe_demo.py $P/board/ps_board.py $P/board/ps_regs.py $P/board/r_readonly.sh $P/board/ps_overlay.sh \
  $P/overlay/ps_spi0.dtbo $IMG_MAIN $IMG_WIRE $Z:$RD/ && scp -q $V/host/pehost/*.py $Z:$RD/pehost/ || stop "copy to board" 4

# ---- 3. stage 0: read only, with the chip bit that is loaded now (registration 4)
mm bash r_readonly.sh > $O/03_logs/r_readonly.txt 2>&1
grep -q "^R_READONLY_DONE" $O/03_logs/r_readonly.txt || stop "stage 0 not read (mmio refused? see r_readonly.txt; the director loads an allowed chip bit and runs R_ONLY=1 again)" 6
BOOT0=$(grep -oE "^R0 boot_id [0-9a-f-]{36}" $O/03_logs/r_readonly.txt | awk '{print $3}')
for c in CONFIG_SPI_CADENCE CONFIG_SPI_SPIDEV; do grep -qE "^R1 $c=(y|m)" $O/03_logs/r_readonly.txt || stop "$c not y/m (stage 0 stop)" 7; done
grep -q "^R2 overlays dir: /sys/kernel/config" $O/03_logs/r_readonly.txt || stop "no configfs overlays (stage 0 stop)" 7
grep -q "^R3 spi@ff040000 status" $O/03_logs/r_readonly.txt && ! grep -q "^R3 spi@ff040000 status missing" $O/03_logs/r_readonly.txt || stop "no spi@ff040000 node (stage 0 stop)" 7
grep -q "^R4 PS_REG RST_LPD_IOU2" $O/03_logs/r_readonly.txt || stop "ps_regs.py read failed (stage 0 stop)" 7
grep -E "^R(1 CONFIG|2|3|4)" $O/03_logs/r_readonly.txt | tee -a $RES
[ -n "${R_ONLY:-}" ] && { echo "PS_R_ONLY_DONE $O" | tee -a $RES; exit 0; }

# ---- 4. the new bit
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before ps_spi" || stop "pin gate before" 9   # as run_cmp.sh 71
cur_line before_load
BITMD5=$(md5sum < $B/$BITF | cut -c1-8)
{ scp -q $B/$BITF $Z:$RD/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$RD/zcu104_demo.bit chip ps_hosts_$BITMD5 && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
cur_line after_load
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; chip_guard $Z $RD $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
boot_check after_load

# ---- 5. SPI0 reset (registration 5), only if held
mm python3 ps_regs.py read > $O/03_logs/reset.txt 2>&1
V=$(grep -oE "RST_LPD_IOU2 0xFF5E0238 = 0x[0-9A-F]{8}" $O/03_logs/reset.txt | awk '{print $4}')
[ -n "$V" ] || stop "RST_LPD_IOU2 not read"
if [ $(( V >> 3 & 1 )) = 1 ]; then
  V0=$V
  mm python3 ps_regs.py release-spi0 >> $O/03_logs/reset.txt 2>&1 || stop "release-spi0 failed (see reset.txt)"
  echo "RESET SPI0 released: RST_LPD_IOU2 $V0 -> $(printf 0x%08X $(( V0 & ~0x8 )))" | tee -a $RES
else echo "RESET SPI0 already released ($V), nothing written" | tee -a $RES; fi
boot_check after_reset

# ---- 6. overlay, SCK rates (registration 2a: SPI0_REF asked at 134 MHz; only SPI0 may change)
clk_snap() { mm python3 ps_regs.py read > $O/03_logs/regs_$1.txt 2>&1; mm cat /sys/kernel/debug/clk/clk_summary > $O/03_logs/clk_$1.txt 2>&1; }
clk_cmp() {   # every clock line outside spi0 must keep its rate; prints CLK_SAME or CLK_CHANGED <names>
  python3 - $O/03_logs/clk_$1.txt $O/03_logs/clk_$2.txt <<'PY'
import sys
def rates(f):
    d = {}
    for line in open(f, errors="replace"):
        w = line.split()
        if len(w) >= 5 and w[1].isdigit() and w[4].isdigit():
            d[w[0]] = int(w[4])
    return d
a, b = rates(sys.argv[1]), rates(sys.argv[2])
ch = sorted(n for n in set(a) | set(b) if "spi0" not in n and a.get(n) != b.get(n))
spi = " ".join("%s %s->%s" % (n, a.get(n), b.get(n)) for n in sorted(set(a) | set(b)) if "spi0" in n)
print(("CLK_SAME" if not ch else "CLK_CHANGED " + " ".join("%s:%s->%s" % (n, a.get(n), b.get(n)) for n in ch)) + " | spi0: " + spi + " | lines %d %d" % (len(a), len(b)))
PY
}
clk_snap before_overlay
mm bash ps_overlay.sh apply ps_spi0 > $O/03_logs/overlay.txt 2>&1; OVL=1
grep -q "^PS_OVL dev /dev/spidev" $O/03_logs/overlay.txt || stop "no spidev after the overlay (overlay.txt)"
grep -qi "mode fault\|probe.*fail\|error" $O/03_logs/overlay.txt && stop "driver error after the overlay (overlay.txt)"
boot_check after_overlay
mm bash r_readonly.sh > $O/03_logs/r_after_overlay.txt 2>&1
clk_snap after_overlay
C=$(clk_cmp before_overlay after_overlay); echo "CLK before->after overlay: $C" | tee -a $RES
case "$C" in CLK_SAME*) ;; *) stop "a clock other than SPI0 changed with the overlay (registration 2a)";; esac
grep "SPI0_REF_CTRL" $O/03_logs/regs_before_overlay.txt $O/03_logs/regs_after_overlay.txt | tee -a $RES
REF=$(grep -E "^R5 +spi0_ref " $O/03_logs/r_after_overlay.txt | awk '{print $6}')
[ -n "$REF" ] && [ "$REF" -gt 0 ] 2>/dev/null || stop "spi0_ref rate not read or 0 (r_after_overlay.txt)"
HZ6=$(( REF / 128 )); HZ7=$(( REF / 256 ))
if [ $(( REF >= 120000000 && REF <= 144000000 )) = 1 ]; then BRS="6 7"; FALLBACK=0
else BRS="7"; FALLBACK=1; CMDS="7 F37 7 R 7"; fi   # registration 2a: outside 120-144 MHz -> /256 only
echo "SCK spi0_ref $REF Hz: BR6 = /128 = $HZ6 Hz, BR7 = /256 = $HZ7 Hz (tags only); rates used: BR${BRS// / BR}$([ $FALLBACK = 1 ] && echo ' (FALLBACK: spi0_ref outside 120-144 MHz, /256 only)')" | tee -a $RES $O/03_logs/sck.txt

# ---- 7. wiring check (registration 7.3) with the ILA on the lock read's 40 SCK falls
source /tools/Xilinx/Vivado/2023.1/settings64.sh > /dev/null 2>&1
M=$R/MORNING_RETEST_20261126; PH=$R/PMOD_HEALTH_20261125
# the board loads the image and sets preset 7 first (WIRE_READY), then waits 90 s; the ILA is armed only then,
# because in preset 0 probe1 is pad_oe (bit 3 is 0 there) and would trigger at once
ssh -o BatchMode=yes $Z "rm -f ~/$RD/WIRE_READY"
WBR=${BRS%% *}
( mm python3 ps_board.py wire $(basename $IMG_WIRE) pel_sweep_g474 $HZ6 $HZ7 wire 90 $WBR > $O/03_logs/board_wire.txt 2>&1 ) &
WP=$!
for i in $(seq 120); do ssh -o BatchMode=yes $Z "test -f ~/$RD/WIRE_READY" 2>/dev/null && break; sleep 1; done
( cd $M && ILA_POS=256 timeout 300 bash $PH/vivado_cs_guard.sh vivado -mode batch -nojournal -nolog -notrace -source $M/ila_cap2.tcl \
    -tclargs $B/$LTXF $O/04_capture_data/sck_edges.csv trig ila_oe_or_ps "eq8'bXXXX0XXX" > $O/03_logs/ila_sck.txt 2>&1 )
wait $WP
grep -q "^ILA_DONE" $O/03_logs/ila_sck.txt || echo "ILA_SCK not captured (information only): $(grep -m1 -E 'ILA_NO_TRIGGER|ARMED|ERROR' $O/03_logs/ila_sck.txt)" | tee -a $RES
scp -q "$Z:$RD/wire*.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/wire*.txt"
# the wiring judge reads 'AUTO2 BR6' lines only; with the fallback (BR7) the tag is relabelled for it, nothing else
sed "s/AUTO2 BR$WBR /AUTO2 BR6 /" $O/03_logs/wire.txt > $O/03_logs/wire_for_judge.txt
python3 $K/wiring_judge_r3.py $O/03_logs/wire_for_judge.txt | tee -a $RES
grep -q "^WIRING PASS" $RES || stop "wiring check FAIL: recorded as a wiring problem, not as a K3b result" 5
python3 - $O/04_capture_data/sck_edges.csv > $O/03_logs/sck_intervals.txt <<'EOF' || true
import csv, sys
rows = list(csv.reader(open(sys.argv[1])))
h = rows[0]; i = [k for k, n in enumerate(h) if "ila_oe_or_ps" in n][0]
v = [int(r[i], 16) for r in rows[2:] if len(r) > i]
falls = [t for t in range(1, len(v)) if not v[t] >> 3 & 1 and v[t - 1] >> 2 & 1 and not v[t] >> 2 & 1]
d = [b - a for a, b in zip(falls, falls[1:])][:39]
print("SCK_FALLS %d in the first CS-low window; intervals (clocks): %s" % (len(falls[:40]), " ".join(map(str, d))))
print("SCK_INTERVALS min %s max %s (information only)" % (min(d) if d else "-", max(d) if d else "-"))
EOF
tail -1 $O/03_logs/sck_intervals.txt | tee -a $RES
boot_check after_wiring

# ---- 8. stage 1: host sweep at fixed offsets, both rates
for br in $BRS; do
  ZT=7200 mm python3 ps_board.py sweep $(basename $IMG_WIRE) pel_sweep_g474 $br $HZ6 $HZ7 sweep$br $OFFS > $O/03_logs/board_sweep$br.txt 2>&1
  rsync -a "$Z:$RD/sweep$br/" $O/run_sweep$br/ && ssh -o BatchMode=yes $Z "rm -rf ~/$RD/sweep$br"
  boot_check after_sweep$br
done
mkdir -p $O/run_sweep; for br in $BRS; do cp $O/run_sweep$br/br${br}_off_*.txt $O/run_sweep/; done
grep -l "HOST_GAP" $O/run_sweep/*.txt 2>/dev/null | sed 's/^/HOST_GAP in /' | tee -a $RES
python3 $K/sweep_judge_k3b.py $O/run_sweep > $O/run_sweep/judge.txt 2>&1; grep -v '^OFF ' $O/run_sweep/judge.txt | grep -v "R4\|G6\|SWEEP_K3B" | tee -a $RES
if [ $FALLBACK = 0 ]; then (cd $K && python3 make_prediction.py $O/run_sweep $O/prediction_ps.json) | tee -a $RES
else python3 $P/make_prediction_one.py $O/run_sweep $O/prediction_ps.json | tee -a $RES; fi
[ -f $O/prediction_ps.json ] || stop "stage 1 refused (PREDICTION_REFUSED): no stage 2 (registration 7.4)"
sha256sum $O/prediction_ps.json | tee -a $RES

# ---- 9. stage 2: the chip's own search, then the verdict (registration 8)
ZT=3600 mm python3 ps_board.py run $(basename $IMG_MAIN) pel_auto2 - $HZ6 $HZ7 main $CMDS > $O/03_logs/board_main.txt 2>&1
scp -q "$Z:$RD/main*.txt" $O/03_logs/ && ssh -o BatchMode=yes $Z "rm -f ~/$RD/main*.txt"
python3 $JUDGE $O/03_logs/main.txt $O/prediction_ps.json > $O/judge_main.txt 2>&1; tail -8 $O/judge_main.txt | tee -a $RES
boot_check after_main

# ---- 10. controls (registration 9): C2 the G474 window, C3 preset 0
python3 $JUDGE $O/03_logs/main.txt $G474PRED > $O/judge_c2_g474pred.txt 2>&1; echo "C2 $(grep -oE 'AUTO2_JUDGE \w+' $O/judge_c2_g474pred.txt | tail -1) (expected DIFFERS)" | tee -a $RES
mm env PS_PRESET=0 python3 ps_board.py run $(basename $IMG_WIRE) pel_sweep_g474 0 $HZ6 $HZ7 c3 $WBR > $O/03_logs/board_c3.txt 2>&1
scp -q "$Z:$RD/c3*.txt" $O/03_logs/ && ssh -o BatchMode=yes $Z "rm -f ~/$RD/c3*.txt"
sed "s/AUTO2 BR$WBR /AUTO2 BR6 /" $O/03_logs/c3.txt > $O/03_logs/c3_for_judge.txt
echo "C3 $(python3 $K/wiring_judge_r3.py $O/03_logs/c3_for_judge.txt) (expected WIRING FAIL)" | tee -a $RES

# ---- 11. information: 50 more searches per rate (registration 7.6a)
for br in $BRS; do
  ZT=7200 mm python3 ps_board.py spread $(basename $IMG_MAIN) pel_auto2 $br $HZ6 $HZ7 50 spread$br > $O/03_logs/board_spread$br.txt 2>&1
  scp -q "$Z:$RD/spread$br*.txt" $O/03_logs/ && ssh -o BatchMode=yes $Z "rm -f ~/$RD/spread$br*.txt"
done
python3 - $(for br in $BRS; do echo $O/03_logs/spread$br.txt; done) > $O/03_logs/spread.txt <<'EOF'
import collections, re, sys
s8 = lambda v: v - 256 if v > 127 else v
for f in sys.argv[1:]:
    res = [[int(x, 16) for x in m.group(2).split()] for m in re.finditer(r"AUTO2 BR(\d) RESULT: ((?:[0-9a-f]{2} ?){10})", open(f).read())]
    for name, i in (("lo", 7), ("hi", 8), ("offset", 9)):
        c = collections.Counter(s8(r[i]) for r in res)
        print("SPREAD %s n=%d %s %s" % (f.split("/")[-1], len(res), name, " ".join("%+d:%d" % kv for kv in sorted(c.items()))))
EOF
cat $O/03_logs/spread.txt | tee -a $RES
boot_check end

# ---- 12. clean-up: overlay off, reset bit back, idle bit, owner file off; then the pin gate (as run_cmp.sh 129)
trap - EXIT; cleanup
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after ps_spi" || echo "PIN_GATE_AFTER changed: see gate.log" | tee -a $RES
echo "PS_SPI_DONE $O $(grep -oE 'AUTO2_JUDGE \w+' $O/judge_main.txt | tail -1)" | tee -a $RES
