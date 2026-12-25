# ps_hosts I2C·CAN 실행기가 source 하는 공통 부분: SPI 실행기(run_ps_spi.sh)와 같은 안전 조건(파일 대조, 소유 표시, 3.3 V 전류, 재부팅 시 손대지 않음, 핀 관문, zcu_exec 단일 경로)과 비트 적재·리셋 해제·클럭 대조
# usage (from run_ps_i2c.sh / run_ps_can.sh): TEST=i2c|can; PREREG=...; FILES="..."; source ps_common.sh; ps_checks; ps_board_start; ...
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
P=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh; ZE=$Y03/zcu_exec_y03.sh
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
B=$P/build; BITF=zcu104_demo_strip.bit; LTXF=zcu104_demo.ltx
Z=${ZCU_HOST:-<board>}; RD=ps_hosts
stop() { echo "PS_STOP $1" | tee -a ${RES:-/dev/null}; [ "${2:-2}" = 50 ] && NOCLEAN=1; exit ${2:-2}; }
mm() { ZCU_HOST=$Z ZE_TIMEOUT=${ZT:-900} bash $ZE mmio $RD "$@"; }

ps_checks() {   # without the board: bit gates, equivalence, stamp, sha of every file against the registration
  [ -f $B/$BITF ] || stop "no bit $B/$BITF"
  grep -q '^OK: design stays out of the damaged area' $B/strip.out || stop "strip_bit not OK"
  grep -q '^CONTENTION_CHECK PASS: 0 violations' $B/contention.txt || stop "contention not 0"
  grep -q '^BANK67 0 BANK68 0' $B/bank_ports.txt || stop "bank 67/68 ports not 0"
  grep -q 'UNUSEDPIN Pullnone' $B/bitgen_props.txt || stop "UNUSEDPIN not Pullnone"
  grep -q '^EMIO_ROWS_GE240 0' $B/emio_rows.txt || stop "EMIO routing reaches INT row 240 or above"
  grep -q '^EQUIV preset<7 SUCCESS' $P/equiv/equiv_result.txt || stop "equivalence (presets 0-6) not proven"
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  for f in $FILES $B/$BITF $B/$LTXF; do
    grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG) (changed after the hash table)"
  done; }

ps_board_start() {   # owner file, current log, clean-up trap (registration 6a), copy, pin gate, the bit, chip guard
  [ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
  allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
  O=$R/40_BOARD_EVIDENCE_20261119/ps_${TEST}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/05_scripts
  RES=$O/RESULT_lines.txt; : > $RES
  source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
  echo "JANE $(date '+%F %T') ps_$TEST pid $$ (stop: touch $O/STOP)" > /tmp/jane_zcu104.owner
  CHIP_ON=0; OVL=""; V0=""; NOCLEAN=0; LOGPID=; BOOT0=""
  CUR=$O/03_logs/current.tsv
  trap ps_cleanup EXIT
  cur_log & LOGPID=$!
  cp $0 $P/ps_common.sh $FILES $PREREG* $O/05_scripts/ 2>/dev/null
  ssh -o BatchMode=yes $Z "mkdir -p ~/$RD/pehost" && scp -q $HP/pe_demo.py $BOARD_FILES $Z:$RD/ && scp -q $V/host/pehost/*.py $Z:$RD/pehost/ || stop "copy to board" 4
  bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before ps_$TEST" || stop "pin gate before" 9
  cur_line before_load
  BITMD5=$(md5sum < $B/$BITF | cut -c1-8)
  { scp -q $B/$BITF $Z:$RD/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$RD/zcu104_demo.bit chip ps_hosts_$BITMD5 && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
  grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
  CHIP_ON=1; cur_line after_load
  source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; chip_guard $Z $RD $BITMD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
  boot_check after_load; }

cur_sample() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null; }
cur_log() { local hi=0 l v; while :; do
    l=$(cur_sample); echo "$l" | sed "s/^/$(date +%s)\t$(date '+%F %T')\t/" >> $CUR
    v=$(echo "$l" | awk '{print $2}'); if [ -n "$v" ] && [ "$v" -gt 1100 ] 2>/dev/null; then hi=$((hi + 1)); else hi=0; fi
    [ $hi -ge 2 ] && touch $O/CUR_STOP; sleep 60; done; }
cur_line() { echo "CURRENT $1: VCCINT/3.3V/PLtemp/regtemp $(cur_sample | tr '\t' ' ') (mA, mA, raw, mC)" | tee -a $RES; }
cur_check() { [ -e $O/CUR_STOP ] && stop "3.3 V current above 1100 mA twice in a row (current.tsv): stop"; [ -e $O/STOP ] && stop "STOP file"; }

boot_check() {   # a changed boot (panic reboot -> FSBL turns VADJ on) stops everything and touches nothing
  local o b; o=$(mm cat /proc/sys/kernel/random/boot_id 2>&1)
  if echo "$o" | grep -q "another boot\|no state (fresh boot"; then stop "BOOT CHANGED ($1): the board rebooted, VADJ may be on (FSBL). Stop, report to the director, touch nothing" 50; fi
  b=$(echo "$o" | grep -oE '^[0-9a-f-]{36}$' | tail -1)
  [ -z "$BOOT0" ] && BOOT0=$b
  [ -n "$b" ] && [ "$b" = "$BOOT0" ] || stop "BOOT CHANGED or unreadable ($1): '$b' vs '$BOOT0'. Stop, report to the director" 50
  echo "BOOT_OK $1 $b" >> $O/03_logs/boot.txt; cur_check; }

clk_snap() { mm python3 ps_regs_i2c_can.py read > $O/03_logs/regs_$1.txt 2>&1; mm cat /sys/kernel/debug/clk/clk_summary > $O/03_logs/clk_$1.txt 2>&1; }
clk_cmp() {   # every clock line whose name lacks $3 keeps its rate
  python3 - $O/03_logs/clk_$1.txt $O/03_logs/clk_$2.txt "$3" <<'PY'
import sys
def rates(f):
    d = {}
    for line in open(f, errors="replace"):
        w = line.split()
        if len(w) >= 5 and w[1].isdigit() and w[4].isdigit():
            d[w[0]] = int(w[4])
    return d
a, b, key = rates(sys.argv[1]), rates(sys.argv[2]), sys.argv[3]
ch = sorted(n for n in set(a) | set(b) if key not in n and a.get(n) != b.get(n))
own = " ".join("%s %s->%s" % (n, a.get(n), b.get(n)) for n in sorted(set(a) | set(b)) if key in n)
print(("CLK_SAME" if not ch else "CLK_CHANGED " + " ".join("%s:%s->%s" % (n, a.get(n), b.get(n)) for n in ch)) + " | %s: %s | lines %d %d" % (key, own, len(a), len(b)))
PY
}

reset_release() {   # $1 = can0 | i2c0, $2 = bit mask: only if held (registration)
  mm python3 ps_regs_i2c_can.py read > $O/03_logs/reset.txt 2>&1
  local v; v=$(grep -oE "RST_LPD_IOU2 0xFF5E0238 = 0x[0-9A-F]{8}" $O/03_logs/reset.txt | awk '{print $4}')
  [ -n "$v" ] || stop "RST_LPD_IOU2 not read"
  if [ $(( v & $2 )) != 0 ]; then
    V0=$v; mm python3 ps_regs_i2c_can.py release-$1 >> $O/03_logs/reset.txt 2>&1 || stop "release-$1 failed (reset.txt)"
    echo "RESET ${1^^} released: RST_LPD_IOU2 $V0 -> $(printf 0x%08X $(( V0 & ~$2 )))" | tee -a $RES
  else echo "RESET ${1^^} already released ($v), nothing written" | tee -a $RES; fi; }

ovl_on() {   # $1 overlay name, $2 clock key that may change
  clk_snap before_$1
  mm bash ps_overlay_i2c_can.sh apply $1 > $O/03_logs/overlay_$1.txt 2>&1; OVL=$1
  grep -qi "mode fault\|probe.*fail" $O/03_logs/overlay_$1.txt && stop "driver error after overlay $1 (overlay_$1.txt)"
  clk_snap after_$1
  local c; c=$(clk_cmp before_$1 after_$1 $2); echo "CLK overlay $1: $c" | tee -a $RES
  case "$c" in CLK_SAME*) ;; *) stop "a clock other than $2 changed with overlay $1";; esac
  boot_check after_$1; }
ovl_off() { [ -n "$OVL" ] && { mm bash ps_overlay_i2c_can.sh remove $OVL >> $O/03_logs/overlay_$OVL.txt 2>&1; echo "OVERLAY removed $OVL" >> $RES; OVL=""; }; }

ps_cleanup() {
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  if [ "$NOCLEAN" = 1 ]; then echo "CLEANUP SKIPPED: board rebooted, nothing touched, owner file kept" | tee -a $RES; return; fi
  [ -n "${CLEAN_EXTRA:-}" ] && [ "$CHIP_ON" = 1 ] && mm $CLEAN_EXTRA >> $O/03_logs/cleanup.txt 2>&1
  ovl_off
  [ -n "$V0" ] && { mm python3 ps_regs_i2c_can.py restore $V0 >> $O/03_logs/reset.txt 2>&1; tail -1 $O/03_logs/reset.txt >> $RES; V0=""; }
  [ "$CHIP_ON" = 1 ] && { bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; CHIP_ON=0; }
  rm -f /tmp/jane_zcu104.owner
  bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after ps_$TEST" || echo "PIN_GATE_AFTER changed: see gate.log" | tee -a $RES; }
