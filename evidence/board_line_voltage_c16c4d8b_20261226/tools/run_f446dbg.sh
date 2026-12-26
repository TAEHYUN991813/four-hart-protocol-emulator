#!/bin/bash
# 칩(제출판 비트 c16c4d8b)을 디버그 포트의 host 로 써서 남의 STM32F446 을 JTAG 와 SWD 로 읽고 쓰는 시험의 보드 실행기: 검사 → 핀 관문 → 적재 → 시험 목록 → 두 가지 집계 → 원상 복구 (G474 는 원래 펌웨어 그대로 두고 직렬 명령 H, J1, Jz 만 씀, 굽기 없음)
# usage: PRECHECK_ONLY=1 [F446_DEV=1] [PLAN=<tsv>] bash run_f446dbg.sh    (files only: no board, no JTAG, no serial port)
#        PRINT_HASHES=1 bash run_f446dbg.sh                               (the table of file hashes for the registration)
#        F446_DEV=1 PLAN=<tsv> bash run_f446dbg.sh                        (development, no verdict)
#        F446_GO=1 bash run_f446dbg.sh                                    (the registered run, plan_main.tsv)
# last two lines: F446_STATE <how the F446 was left>  and  F446DBG_DONE <folder> <verdict>   or   F446DBG_STOP <why>
# The run leaves the F446 in JTAG mode with nTRST low, also after a stop: TDO is released and PA13 is the input TMS, so the F446 drives no line.
set -u
unset -f grep 2>/dev/null
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
KR=$(cd "$(dirname "$0")" && pwd); DEV=${F446_DEV:-}; PLAN=$(realpath "${PLAN:-$KR/plan_main.tsv}")
B=$R/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03; BITF=zcu104_demo_e3_strip.bit
Y03=$R/GATE/v2_20261220/zcu104_g_y03; source $Y03/allow.sh
ZE=$Y03/zcu_exec_y03.sh; RG=$R/REGRESS_b1pb_20261126
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; V=$R/07_WT/v4_pelper_20261222
VCP=/dev/serial/by-id/usb-STMicroelectronics_STLINK-V3_<ST-LINK serial>-if02
Z=${ZCU_HOST:-<board>}; PREREG=$KR/PREREG_f446dbg.md; IMG=$KR/images_f446dbg.json; D=pe_f446dbg; PARK=$KR/plan_park.tsv
OWNER=/tmp/jane_zcu104.owner; SOAK=/tmp/jane_zcu104_soak.lock
WHY=; FST="as it was found (the chip was not loaded)"
stop() { WHY="F446DBG_STOP $1"; echo "$WHY"; exit "${2:-2}"; }

# ---- 1. checks without the board
[ -s "$PLAN" ] || stop "no plan $PLAN"
[ "$(md5sum < $B/$BITF | cut -c1-32)" = c16c4d8b098dc1e285909fd7fddefe12 ] || stop "the bit is not c16c4d8b"
/usr/bin/grep -q '^OK: design stays out of the damaged area' "$B/strip_e3.out" || stop "strip not OK ($B/strip_e3.out)"
/usr/bin/grep -q '^OE_CHECK PASS' "$B/oe_check_e3.txt" || stop "OE check not PASS"
for p in j87_rd j87_4 'j55_io\[7\]'; do /usr/bin/grep -qE "^$p .* LIVE " "$B/oe_check_e3.txt" || stop "$p is not LIVE in the OE check"; done      # S0, S3, S2 of preset 6
CONT=$(python3 -B $B/contention_check_k3b.py --fw f446_hold --bits map1c,k3b,health_input,idle) || stop "contention check (G474 in HOLD, preset 6)" 10
/usr/bin/grep -q '^FUNCTION' <<< "$CONT" && stop "contention check: the G474 would drive S0 to S3" 10
for p in "$PLAN" "$PARK"; do python3 -I "$KR/check_plan.py" "$p" "$IMG" || stop "plan $p or images"; done
FILES="$PLAN $PARK $KR/run_f446dbg.sh $KR/check_plan.py $KR/vcp_cmd.py $KR/board/f446dbg_board.py $IMG $KR/judge_f446dbg.py $KR/count2_f446dbg.pl $KR/make_images.py $KR/make_plan_main.py $(ls $KR/chip/*.pe | tr '\n' ' ') $B/$BITF"
for f in $FILES; do [ -s "$f" ] || { [ -n "$DEV" ] && [ "$f" = "$KR/make_plan_main.py" ]; } || stop "missing $f"; done
if [ -n "${PRINT_HASHES:-}" ]; then for f in $FILES; do echo "$(sha256sum < "$f" | cut -c1-64)  $(basename "$f")"; done; exit 0; fi
if [ -z "$DEV" ]; then
  [ -s "$PREREG" ] || stop "no $(basename "$PREREG")"
  [ -f "$PREREG.ots" ] || { [ -n "${PRECHECK_ONLY:-}" ] && echo "NOTE: $(basename "$PREREG") not stamped yet"; } || stop "$(basename "$PREREG") not stamped"
  for f in $FILES; do /usr/bin/grep -q "$(sha256sum < "$f" | cut -c1-64)" "$PREREG" || stop "$(basename "$f") differs from $(basename "$PREREG")"; done
fi
mapfile -t ROWS < <(/usr/bin/grep -v '^#' "$PLAN" | /usr/bin/grep -v '^[[:space:]]*$')
if [ -n "${PRECHECK_ONLY:-}" ]; then echo "PRECHECK_PASS run_f446dbg ${#ROWS[@]} rows of $(basename "$PLAN"), bit c16c4d8b, $(tail -1 <<< "$CONT" | cut -c1-70) (board, G474 and serial port untouched)"; exit 0; fi
allow_local $B/$BITF || stop "bit not in allow_md5.txt (the director registers it)" 11
[ -n "${F446_GO:-}$DEV" ] || stop "F446_GO not set: the director starts the board run"
{ [ ! -e $OWNER ] && flock -n $SOAK true; } || stop "the board has an owner or the soak lock is held" 3

# ---- 2. board: everything from here on ends in restore(), whatever happens
( set -C; echo "JANE $(date '+%F %T') f446dbg pid $$" > $OWNER ) 2>/dev/null || stop "another runner took the board just now" 3
trap 'rm -f $OWNER' EXIT
O=$R/40_BOARD_EVIDENCE_20261119/f446dbg${DEV:+_dev}_c16c4d8b_$(date +%Y%m%d_%H%M); mkdir -p $O/03_logs $O/05_scripts $O/run_main || stop "no evidence folder"
for f in $FILES; do case $f in *.bit) ;; *) [ -s "$f" ] && cp "$f" $O/05_scripts/ ;; esac; done
RES=$O/RESULT_lines.txt; : > $RES
source $R/BOARD_STAGE_PIPELINE/chip_guard.sh; source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
vcp() {   # vcp <command> <answer>: one serial command to the G474; true when the answer came
  local a; a=$(python3 -B "$KR/vcp_cmd.py" $VCP "$1" "$2" 2>&1); echo "$(date +%T) $1: $a" >> $O/03_logs/vcp.txt; [[ $a == *"$2"* ]]; }
CHIP_ON=0; LOGPID=
cur_log() { while :; do ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'a=/sys/bus/iio/devices/iio:device0; echo "$(cat /sys/class/hwmon/hwmon0/curr2_input)	$(cat /sys/class/hwmon/hwmon1/curr2_input)	$(cat $a/in_temp2_pl_temp_raw 2>/dev/null)	$(cat /sys/class/hwmon/hwmon0/temp1_input)"' < /dev/null 2>/dev/null | sed "s/^/$(date +%s)\t/" >> $O/03_logs/current.tsv; sleep 5; done; }
board() {   # board <output file> <plan on the board> <row ids>: the chip runs these rows, the raw record comes back
  local f=$1 p=$2; shift 2
  ZCU_HOST=$Z ZE_TIMEOUT=${LIMIT:-1700} bash $ZE mmio $D env PE_PRESET=6 PYTHONDONTWRITEBYTECODE=1 python3 -B f446dbg_board.py "$(basename $IMG)" $p "$@" > $f 2>&1 < /dev/null; }
park() {   # the F446 must not stay in SWD mode, where it could drive SWDIO: select JTAG and read its IDCODE (nTRST high), then nTRST low and see that TDO is released
  local a b P=$O/03_logs/park; mkdir -p $P
  vcp J1 "PB5 1"; LIMIT=60 board $P/board_1.txt plan_park.tsv park_jtag
  vcp Jz "PB5 z"; LIMIT=60 board $P/board_2.txt plan_park.tsv park_low
  python3 -B $KR/judge_f446dbg.py $PARK $P > $P/judge.txt 2>&1
  a=$(sed -n 's/^TALLY park_jtag .* right=\([0-9]*\) .*/\1/p' $P/judge.txt); b=$(sed -n 's/^TALLY park_low .* right=\([0-9]*\) .*/\1/p' $P/judge.txt)
  FST="left in JTAG mode with nTRST low (nTRST high: ${a:-0} of 20 scans read its IDCODE; nTRST low: ${b:-0} of 20 read only ones, so TDO is released; PA13 is the input TMS)"
  [ "${a:-0}" -gt 0 ] && [ "${b:-0}" = 20 ] || FST="NOT SHOWN: ${a:-0} of 20 scans with nTRST high read its IDCODE, ${b:-0} of 20 with nTRST low read only ones"; }
restore() {   # F446 parked, logger off, chip stopped and its pins released, nTRST low again (H, Jz), idle bit, owner file away
  [ -n "$LOGPID" ] && kill $LOGPID 2>/dev/null; LOGPID=
  if [ $CHIP_ON = 1 ]; then CHIP_ON=0; park
    ZCU_HOST=$Z ZE_TIMEOUT=60 bash $ZE mmio $D env PE_PRESET=6 python3 -B -c "from pe_demo import open_chip; c = open_chip(); c.stop(); c.soft_reset(); print('STOPPED uio_oe 0x%02x' % (c.p.io.rd(0x08) >> 16 & 0xFF))" >> $O/03_logs/restore.txt 2>&1; fi
  bash $RG/g474_state.sh hold $O/03_logs/vcp.txt > /dev/null || echo "G474_HOLD FAIL (see vcp.txt)" | tee -a $RES
  bash $Y03/idle_board_y03.sh >> $O/03_logs/restore.txt 2>&1; tail -1 $O/03_logs/restore.txt; rm -f $OWNER; }
trap 'restore; echo "F446_STATE $FST" | tee -a $RES; echo "${WHY:-F446DBG_STOP interrupted}"' EXIT
# G474: its original program must answer; then H (every shared pin analog) and Jz (PB5 analog: nTRST low by its resistor)
bash $RG/fwid_check.sh $O/03_logs/fwid.txt || stop "the G474 does not run its original program" 6
bash $RG/g474_state.sh hold $O/03_logs/vcp.txt || stop "the G474 did not answer H and Jz" 6
cur_log & LOGPID=$!
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "before f446dbg c16c4d8b (G474 HOLD, PB5 z)" || stop "pin gate before" 9
{ ssh -o BatchMode=yes $Z "mkdir -p ~/$D/pehost" && scp -q $HP/pe_demo.py $KR/board/f446dbg_board.py $IMG $Z:$D/ && scp -q $V/host/pehost/*.py $Z:$D/pehost/ && scp -q "$PLAN" $Z:$D/plan.tsv && scp -q "$PARK" $Z:$D/plan_park.tsv; } || stop "copy to board" 4
{ scp -q $B/$BITF $Z:$D/zcu104_demo.bit && ZCU_HOST=$Z ZE_TIMEOUT=120 bash $ZE loadon <board home>/$D/zcu104_demo.bit chip "$(basename $B | sed 's/^zcu104_demo_//')" && echo BIT_LOADED; } > $O/03_logs/load.txt 2>&1
/usr/bin/grep -q BIT_LOADED $O/03_logs/load.txt || stop "bit not loaded" 4
CHIP_ON=1
chip_guard $Z $D c16c4d8b >> $O/03_logs/chip_guard.log 2>&1 || stop "chip guard"

# ---- 3. measurement: neighbouring rows with the same nTRST level run in one call of the board script
NG=0; IDS=()
group() {   # group <nTRST 0|1> <row ids>
  local nt=$1 f rc; shift; NG=$((NG + 1)); f=$O/run_main/board_$(printf %02d $NG).txt
  if [ "$nt" = 1 ]; then vcp J1 "PB5 1" || stop "the G474 did not answer J1" 6; else vcp Jz "PB5 z" || stop "the G474 did not answer Jz" 6; fi
  board $f plan.tsv "$@"; rc=$?
  echo "GROUP $NG nTRST $nt rc $rc, $(/usr/bin/grep -c '^END ' $f) of $# rows, $(/usr/bin/grep '^BOARD_READY' $f | cut -d' ' -f2) $(/usr/bin/grep '^CHIP_RELEASED' $f)" | tee -a $RES; }
flush() { [ ${#IDS[@]} -gt 0 ] && group "$1" "${IDS[@]}"; IDS=(); }
ANT=1
for r in "${ROWS[@]}"; do IFS=$'\t' read -r id _ _ _ _ _ _ _ nt role <<< "$r"; [ "$role" = alive ] && { IDS+=("$id"); ANT=$nt; }; done
flush $ANT
if [ $NG = 1 ]; then      # does the F446 answer at all? printed before the first row
  /usr/bin/grep '^U ' $O/run_main/board_01.txt | sed 's/^/ALIVE /' | tee -a $RES
  /usr/bin/grep -P '^#|\talive$' "$PLAN" > $O/03_logs/plan_alive.tsv
  python3 -B $KR/judge_f446dbg.py $O/03_logs/plan_alive.tsv $O/run_main > $O/03_logs/alive.txt; /usr/bin/grep '^ROW' $O/03_logs/alive.txt | sed 's/^ROW/F446_ANSWERS/' | tee -a $RES
  F=$(sed -n 's/^TALLY found_jtag .* right=\([0-9]*\) .*/\1/p' $O/03_logs/alive.txt)      # these scans came before any select sequence
  [ -z "$F" ] || echo "F446_FOUND $([ "$F" -gt 0 ] && echo "in JTAG mode" || echo "not in JTAG mode, or it does not answer"): $F of 5 scans before any select sequence read its IDCODE" | tee -a $RES
  /usr/bin/grep -q '^TALLY .* right=[1-9]' $O/03_logs/alive.txt || stop "the F446 gives no right answer, neither by JTAG nor by SWD" 7
fi
PREV=
for r in "${ROWS[@]}"; do IFS=$'\t' read -r id _ _ _ _ _ _ _ nt role <<< "$r"
  [ "$role" = alive ] && continue
  [ -n "$PREV" ] && [ "$PREV" != "$nt" ] && flush "$PREV"
  IDS+=("$id"); PREV=$nt; done
flush "${PREV:-1}"
vcp Jz "PB5 z" || echo "Jz not answered" | tee -a $RES

# ---- 4. two independent counts
python3 -B $KR/judge_f446dbg.py "$PLAN" $O/run_main > $O/judge.txt 2>&1; perl $KR/count2_f446dbg.pl "$PLAN" $O/run_main > $O/count2.txt 2>&1
/usr/bin/grep -v '^TALLY' $O/judge.txt | tee -a $RES
A=no; cmp -s <(/usr/bin/grep '^TALLY ' $O/judge.txt) <(/usr/bin/grep '^TALLY ' $O/count2.txt) && [ "$(/usr/bin/grep -c '^TALLY ' $O/count2.txt)" = ${#ROWS[@]} ] && A=yes
echo "COUNTS_AGREE $A (${#ROWS[@]} rows)" | tee -a $RES
BADREV=$(cat $O/run_main/board_*.txt | /usr/bin/grep '^BOARD_READY' | /usr/bin/grep -vc 'rtl_rev=0x10 ')
NOTREL=$(cat $O/run_main/board_*.txt | /usr/bin/grep '^CHIP_RELEASED' | /usr/bin/grep -vc ' OK$')
{ [ "$BADREV" = 0 ] && [ "$NOTREL" = 0 ]; } || echo "CHECK rtl_rev not 0x10 in $BADREV groups, pins not released in $NOTREL groups" | tee -a $RES
VERDICT=development
[ -n "$DEV" ] || { VERDICT=FAIL; /usr/bin/grep -q '^F446DBG_JUDGE PASS' $O/judge.txt && [ $A = yes ] && [ "$BADREV" = 0 ] && VERDICT=PASS; }

# ---- 5. idle
restore; trap - EXIT
bash $Y03/pin_gate_y03.sh gate $PIN_GATE_KEY "after f446dbg c16c4d8b (G474 HOLD, PB5 z)" || echo "PIN_GATE_AFTER changed: see gate.log" | tee -a $RES
echo "F446_STATE $FST" | tee -a $RES
echo "F446DBG_DONE $O $VERDICT" | tee -a $RES
