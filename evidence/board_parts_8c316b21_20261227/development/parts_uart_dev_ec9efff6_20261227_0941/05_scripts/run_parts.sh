#!/bin/bash
# 칩이 보드에 이미 달린 완제품 부품(FT4232H, 24C08, TCA6416A, INA226, TCA9548A)과 통신하는 시험의 보드 실행기: PART 하나마다 비트 하나를 올리고 재고 판정한 뒤 보드를 쉼 상태로 돌려놓음
# usage: PART=i2c|uart PRECHECK_ONLY=1 bash run_parts.sh     every check that needs no board (the board is not touched)
#        PART=i2c|uart PARTS_DEV=1 bash run_parts.sh         short development run, no verdict
#        PART=i2c|uart PARTS_GO=1 bash run_parts.sh          the registered run
#        HASHES=1 bash run_parts.sh                          the table of files for PREREG_parts.md
set -u
R=<work>
K=$(cd "$(dirname "$0")" && pwd); DEV=${PARTS_DEV:-}; PREREG=$K/PREREG_parts.md; OB=$R/02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
Z=${ZCU_HOST:-<board>}; PORT=/dev/serial/by-id/usb-Xilinx_JTAG+3Serial_<board number>-if03-port0
BIT_I2C=$OB/i2c/zcu104_demo_p1_strip.bit; MD5_I2C=62e0e83f; BIT_UART=$OB/uart/zcu104_demo_p1_strip.bit; MD5_UART=ec9efff6
stop() { echo "PARTS_STOP $*"; exit ${2:-2}; }
FILES="$K/run_parts.sh $K/judge_parts.py $K/images_parts.json $(ls $K/board/*.py $K/pc/*.py $K/chip/*.pe $K/sim/*.py $K/sim/*.v $K/sim/*.cpp) $BIT_I2C $BIT_UART"
if [ -n "${HASHES:-}" ]; then echo "| File | SHA-256 |"; echo "|---|---|"; for f in $FILES; do echo "| $(echo $f | sed "s#^$K/##; s#^$R/##") | $(sha256sum < $f | cut -c1-64) |"; done; exit 0; fi
case ${PART:-} in
  i2c)  BIT=$BIT_I2C; MD5=$MD5_I2C; D=p1; SUB=i2c;  WIN=20; [ -n "$DEV" ] && WIN=2 ;;
  uart) BIT=$BIT_UART; MD5=$MD5_UART; D=p1; SUB=uart ;;
  *) stop "PART is i2c or uart" ;;
esac

# ---- 1. checks without the board
[ -f $BIT ] && [ "$(md5sum < $BIT | cut -c1-8)" = $MD5 ] || stop "the bit $BIT is not $MD5"
grep -q '^OK: design stays out of the damaged area' $OB/$SUB/strip_$D.out || stop "strip not OK"
grep -q '^OE_CHECK PASS' $OB/$SUB/oe_check_$D.txt || stop "OE check not PASS"
grep -q '^PORT_ROWS PASS' $OB/$SUB/check_$D.out && grep -q '^CHECK_PINS PASS' $OB/$SUB/check_pins_$D.txt || stop "pin rows or pins not PASS"
for f in $K/board/*.py; do python3 -I -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), feature_version=(3, 6))" $f || stop "$(basename $f) is not Python 3.6"; done
python3 -B $K/judge_parts.py selftest | tail -1 | grep -q PASS || stop "the judge fails its own test"
python3 -I -c "import json, hashlib, sys; w = json.load(open(sys.argv[1])); n = dict(x.split() for x in open(sys.argv[2])); sys.exit(0 if all(hashlib.sha256(json.dumps(w[k], sort_keys=True).encode()).hexdigest() == n[k] for k in w) else 1)" $K/images_parts.json $K/sim/results/programs.sha256 || stop "images_parts.json is not the one that was simulated"
if [ $PART = i2c ]; then
  python3 -B $K/sim/t_linux.py | tail -1 | grep -q '^LINUX_DRY_TEST PASS' || stop "the Linux reader fails its dry test"
  [ "$(sha256sum < $K/board/i2c1_board.py | cut -c1-64) $(sha256sum < $K/board/i2c1_rules.py | cut -c1-64)" = "$(cat $K/sim/results/i2c_scripts.sha256)" ] || stop "the board script or the rules changed after the simulation"
  python3 -B $K/sim/check_transfers.py $K/sim/results/100k.bus $K/sim/results/400k.bus || stop "a transfer of the simulation is off the list"
  for f in planted_power planted_ch2 planted_write; do python3 -B $K/sim/check_transfers.py $K/sim/results/$f.bus | grep -q "^CHECK_TRANSFERS FAIL $f.bus" || stop "the transfer check missed $f"; done
  grep -q '^SIM_I2C PASS' $K/sim/results/sim_i2c.txt || stop "the I2C simulation did not pass"
  t=$(tail -1 $R/ZCU_GUARD_20261127/telemetry.csv 2>/dev/null | cut -d, -f1); m=$(( ($(date +%s) - $(stat -c %Y $R/ZCU_GUARD_20261127/telemetry.csv 2>/dev/null || echo 0)) / 60 ))
  [ $m -gt 10 ] || stop "zcu_guard wrote telemetry $m min ago ($t): it reads the same I2C bus, stop it first"
else
  [ "$(sha256sum < $K/board/uart2_board.py | cut -c1-64) $(sha256sum < $K/pc/uart2_pc.py | cut -c1-64)" = "$(cat $K/sim/results/uart_scripts.sha256)" ] || stop "the UART scripts changed after the simulation"
  grep -q '^SIM_UART PASS' $K/sim/results/sim_uart.txt || stop "the UART simulation did not pass"
  [ -e $PORT ] || stop "no $PORT"
  fuser -s $(readlink -f $PORT) 2>/dev/null && stop "$PORT is in use"
fi
if [ -z "$DEV" ]; then
  [ -f $PREREG.ots ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename $PREREG) not stamped yet" || stop "$(basename $PREREG) not stamped"; }
  if [ -f $PREREG.ots ]; then for f in $FILES; do grep -q "$(sha256sum < $f | cut -c1-64)" $PREREG || stop "$(basename $f) differs from $(basename $PREREG)"; done; fi
fi
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_parts $PART, bit $MD5 (board and serial port untouched)"; exit 0; fi
allow_local $BIT || stop "bit not in allow_md5.txt (the director registers it)" 11
[ ! -e /tmp/jane_zcu104.owner ] && flock -n /tmp/jane_zcu104_soak.lock true || stop "the board has an owner or the soak lock is held"
[ -n "${PARTS_GO:-}$DEV" ] || stop "PARTS_GO not set: the director starts the board run"

# ---- 2. board
MAP=v4parts_${PART}_8c316b21_y03; W=pe_parts; umask 077
O=$R/40_BOARD_EVIDENCE_20261119/parts_${PART}${DEV:+_dev}_${MD5}_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/04_capture_data $O/05_scripts $O/run_main
for f in $FILES; do case $f in *.bit) ;; *) cp $f $O/05_scripts/ ;; esac; done
[ -f $PREREG.ots ] && cp $PREREG $PREREG.ots $O/
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
CHIP_ON=0; LOGPID=; CUR=$O/03_logs/current.tsv; : > $CUR
echo "JANE $(date '+%F %T') parts_$PART pid $$" > /tmp/jane_zcu104.owner
mmio() { ZCU_HOST=$Z ZE_TIMEOUT=$1 bash $ZE mmio $W "${@:2}"; }
# the current logger uses the I2C1 bus (switch channel 2): only in the UART part. In the I2C part the board script reads the currents between two windows
cur1() { ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)	/" >> $CUR; }
cur_log() { while :; do cur1; sleep 10; done; }
# mA, too high twice in a row: VCCINT (the earlier bit c16c4d8b gave 4,375 to 4,875; the supply cuts off at 25,000 and stays off) or the 3.3 V supply
cur_ok() { [ "$(tail -2 $CUR | awk '$2 > 6000 || $3 > 1100' | wc -l)" -lt 2 ]; }
restore() {
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  if [ $CHIP_ON = 1 ]; then
    ssh -o BatchMode=yes $Z "touch ~/$W/K3B_END" 2>/dev/null; sleep 2
    if [ $PART = i2c ]; then { mmio 60 python3 -B i2c1_board.py images_parts.json release; mmio 60 python3 -B i2c1_linux.py; } 2>&1 | grep -E "RELEASED|LINUX_PARTS|REFUSE|Error" | sed 's/^/AFTER /' | tee -a $RES
    else mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.hard_reset(50); c.p.preset(0); c.stop(); print('STOPPED')" 2>&1 | tail -1; fi
  fi
  CHIP_ON=0; bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; rm -f /tmp/jane_zcu104.owner; }
trap restore EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before parts_$PART $MD5" || stop "pin gate before" 9
ssh -o BatchMode=yes $Z "mkdir -p ~/$W/pehost && chmod 700 ~/$W" && scp -q $HP/pe_demo.py $K/board/*.py $K/images_parts.json $Z:$W/ && scp -q $V/host/pehost/*.py $Z:$W/pehost/ || stop "copy to the board" 4
{ scp -q $BIT $Z:$W/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$W/zcu104_demo.bit chip $MAP && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
cur1; sleep 2; cur1; echo "CURRENT after the load, mA: $(awk '{printf "%sVCCINT %s 3V3 %s", (NR > 1 ? ", " : ""), $2, $3}' $CUR)" | tee -a $RES
[ "$(awk 'NF == 3' $CUR | wc -l)" = 2 ] && cur_ok || stop "current after the load too high or not read"
chip_guard $Z $W $MD5 >> $O/chip_guard.log 2>&1 || stop "chip guard"
mmio 60 python3 -B -c "from pe_demo import open_chip; c = open_chip(); print('RTL_REV 0x%02x' % (c.status().rtl_rev or 0)); c.stop()" > $O/03_logs/rtl_rev.txt 2>&1; grep "^RTL_REV" $O/03_logs/rtl_rev.txt | tee -a $RES
grep -q "^RTL_REV 0x10" $O/03_logs/rtl_rev.txt || stop "RTL_REV is not 0x10"

# ---- 3. measurement
if [ $PART = i2c ]; then
  mmio 60 python3 -B i2c1_linux.py > $O/03_logs/linux_before.txt 2>&1; tail -1 $O/03_logs/linux_before.txt | cut -c1-300 | tee -a $RES
  grep -q "^LINUX_PARTS OK" $O/03_logs/linux_before.txt || stop "Linux cannot read every part (nothing was sent by the chip)"
  mmio 600 python3 -B i2c1_board.py images_parts.json raw.jsonl $WIN 100 400 > $O/03_logs/board_i2c.txt 2>&1; echo "BOARD i2c rc $? $(grep -cE ' WIN .*: ok,' $O/03_logs/board_i2c.txt) windows without an error, $(tail -1 $O/03_logs/board_i2c.txt | cut -c1-200)" | tee -a $RES
  scp -q $Z:$W/raw.jsonl $O/04_capture_data/raw.jsonl || stop "no raw data" 4
  ssh -o BatchMode=yes $Z "sudo rm -f ~/$W/raw.jsonl"          # the EEPROM image stays only in the evidence folder
  JUDGE="python3 -B $K/judge_parts.py i2c $O/04_capture_data/raw.jsonl $WIN"
else
  cur_log & LOGPID=$!; BPID=
  board_up() {   # board_up <name> <key> <seconds> <setting>: the board script in the background until K3B_READY names key and setting
    ssh -o BatchMode=yes $Z "rm -f ~/$W/K3B_READY ~/$W/K3B_END; test ! -e ~/$W/K3B_READY" || return 1
    mmio $(( $3 + 120 )) python3 -B uart2_board.py images_parts.json $2 $3 $4 > $O/03_logs/board_$1.txt 2>&1 & BPID=$!
    for i in $(seq 60); do ssh -o BatchMode=yes $Z "grep -q ' $2 $4' ~/$W/K3B_READY" 2>/dev/null && return 0; kill -0 $BPID 2>/dev/null || return 1; sleep 1; done; return 1; }
  board_down() { ssh -o BatchMode=yes $Z "touch ~/$W/K3B_END"; for i in $(seq 60); do kill -0 $BPID 2>/dev/null || break; sleep 1; done; }
  python3 -B $K/pc/uart2_rows.py ${DEV:+short} > $O/plan.tsv; mapfile -t ROWS < $O/plan.tsv
  for r in "${ROWS[@]}"; do IFS=$'\t' read -r name key sec set baud fmt n <<< "$r"
    cur_ok || stop "VCCINT above 6000 mA or 3.3 V above 1100 mA twice"
    board_up $name $key $sec $set || { board_down; sleep 5; board_up $name $key $sec $set; } || stop "board not ready twice ($name)"
    echo "WARM $name $(timeout 20 python3 -B $K/pc/uart2_warm.py $PORT $baud $fmt parts-uart/$name 2>&1 | tail -1 | cut -c1-160)" | tee -a $RES
    timeout $sec python3 -B $K/pc/uart2_pc.py $PORT $O/run_main/$name.txt $baud $fmt $n parts-uart/$name > $O/run_main/$name.out 2>&1; echo "PART $name rc $? $(tail -1 $O/run_main/$name.txt 2>/dev/null | cut -c1-230)" | tee -a $RES
    board_down; grep -hE "COUNTS|LATE" $O/03_logs/board_$name.txt | cut -d' ' -f2- | sed "s/^/BOARD $name /" | tee -a $RES
  done
  JUDGE="python3 -B $K/judge_parts.py uart $O"
fi
[ -n "$DEV" ] || $JUDGE | tee $O/judge.txt | tee -a $RES

# ---- 4. idle
restore; trap - EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after parts_$PART $MD5" || echo "PIN_GATE_AFTER changed: see gate.log"
echo "PARTS_DONE $O $([ -n "$DEV" ] && echo development || grep -o 'PARTS_JUDGE [a-z0-9]* [A-Z]*' $RES | tail -1)" | tee -a $RES
