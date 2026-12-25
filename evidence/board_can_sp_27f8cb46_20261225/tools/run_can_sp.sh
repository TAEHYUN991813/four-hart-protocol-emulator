#!/bin/bash
# CAN sample point 시험의 실행기: 비트 27f8cb46 을 싣고, PS CAN0(하드 제어기 + 업체 드라이버)이 평범한 프레임을 계속 보내는 동안 칩이 자기 ACK bit 를 옮겨 제어기가 읽는 순간을 찾게 한 뒤 판정함(등록 PREREG_can_sp.md)
# usage: PRECHECK_ONLY=1 bash run_can_sp.sh | PS_GO=1 bash run_can_sp.sh | REHEARSAL=1 (the eight settings of the development, 20 searches) or REHEARSAL=other (24 other settings, 100 searches) PS_GO=1 bash run_can_sp.sh: not a result
set -u
HERE=$(cd "$(dirname "$0")" && pwd); CS=$(cd "$HERE/.." && pwd); P2=<work>/GATE/v3v4_20261222/board_ps_hosts_sub2; PREREG=$HERE/PREREG_can_sp.md
if [ "${REHEARSAL:-}" = other ]; then TEST=can_sp_rehearsal PLAN=plan_other.tsv N=100 N1=20 CHUNK=8; elif [ -n "${REHEARSAL:-}" ]; then TEST=can_sp_rehearsal PLAN=plan_rehearsal.tsv N=20 N1=20 CHUNK=8; else TEST=can_sp PLAN=plan.tsv N=100 N1=100 CHUNK=8; fi
FILES="$HERE/run_can_sp.sh $HERE/can_sp_board.py $HERE/judge_can_sp.py $HERE/make_plan.py $HERE/plan.tsv $HERE/can_ack_auto.pe $HERE/make_images.py $HERE/images_can_sp.json $P2/ps_common.sh $CS/bm/build/ps_can_flood $CS/bm/ps_can_flood.c $CS/bm/ps_bm_io.c $P2/board/ps_regs_i2c_can.py"
BOARD_FILES="$HERE/can_sp_board.py $HERE/images_can_sp.json $CS/bm/build/ps_can_flood $P2/board/ps_regs_i2c_can.py"
source $P2/ps_common.sh
python3 -B $HERE/judge_can_sp.py --selftest || stop "judge self-test"
python3 -I $HERE/make_plan.py | cmp -s - $HERE/plan.tsv || stop "plan.tsv is not what make_plan.py writes"
if [ -z "${REHEARSAL:-}" ]; then ps_checks; else echo "REHEARSAL: no registration, not a result"; fi
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS $TEST (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start; cp $HERE/$PLAN $O/05_scripts/
ssh -o BatchMode=yes $Z "chmod +x ~/$RD/ps_can_flood; rm -f ~/$RD/cansp_*.txt" || stop "chmod ps_can_flood" 4
mm cat /proc/device-tree/amba/can@ff060000/status > $O/03_logs/dt_can0.txt 2>&1
/usr/bin/grep -q "disabled" $O/03_logs/dt_can0.txt || stop "can@ff060000 is not 'disabled' in the device tree (Linux could own CAN0)" 7
clk_snap start
REF=$(/usr/bin/grep -E "^ *can0_ref " $O/03_logs/clk_start.txt | awk '{print $5}'); echo "CLK can0_ref ${REF:-unread} Hz" | tee -a $RES
[ "${REF:-0}" = 46875000 ] || stop "can0_ref is not the 46875000 Hz of the plan"
/usr/bin/grep "CAN0_REF_CTRL" $O/03_logs/regs_start.txt | /usr/bin/grep -q "clkact 1" || stop "CAN0_REF_CTRL clkact is 0: not run (no clock write in this test)"
reset_release can0 0x80
boot_check after_reset
ZT=700       # PC-side limit; every board command runs under timeout -k 10 600, so none outlives its ssh and keeps the lock
part() { local f=$1; shift; mm timeout -k 10 600 python3 can_sp_board.py "$@" > $O/03_logs/$f.stdout 2>&1; scp -q "$Z:$RD/$f.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/$f.txt"; echo "PART $f $(date '+%F %T') lines $(wc -l < $O/03_logs/$f.txt 2>/dev/null)" | tee -a $RES; boot_check $f; }
mapfile -t ARGS < <(/usr/bin/grep -v '^#' $HERE/$PLAN | awk -F'\t' '{print $2 ":" $3 ":" $4 ":" $5}')
k=0; for ((i = 0; i < ${#ARGS[@]}; i += CHUNK)); do part cansp_run$k run images_can_sp.json $REF cansp_run$k.txt $N "${ARGS[@]:i:CHUNK}"; k=$((k+1)); done
part cansp_c1 tamper images_can_sp.json $REF cansp_c1.txt $N1 43:6:3:3
part cansp_c2 ordinary images_can_sp.json $REF cansp_c2.txt 2 15:6:3:2 25:7:8:4 43:6:3:3
python3 -B $HERE/judge_can_sp.py $HERE/$PLAN $N $O/03_logs/cansp_c1.txt $N1 $O/03_logs/cansp_c2.txt $(ls $O/03_logs/cansp_run*.txt | sort -V) | tee -a $RES $O/judge.txt
clk_snap end; echo "CLK start -> end: $(clk_cmp start end NO_CLOCK_EXEMPT)" | tee -a $RES
trap - EXIT; ps_cleanup
echo "CAN_SP_RUN_DONE $TEST $O $(/usr/bin/grep -o 'CAN_SP_JUDGE [A-Z]*' $O/judge.txt 2>/dev/null | tail -1)" | tee -a $RES
