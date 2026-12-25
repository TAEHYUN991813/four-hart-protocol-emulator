#!/bin/bash
# I2C 창 등록 시험의 실행기: 비트 27f8cb46 을 싣고, PS I2C0(하드 제어기 + 업체 드라이버)을 호스트로 분주값 72 개에서 호스트의 훑기와 칩 스스로의 탐색을 하고, 대조군 둘과 칩 자신의 캡처를 남긴 뒤 판정함(등록 PREREG_i2c_window.md)
# usage: PRECHECK_ONLY=1 bash run_i2c_window.sh   |   PS_GO=1 bash run_i2c_window.sh   |   REHEARSAL=1 PS_GO=1 bash run_i2c_window.sh (the four dividers measured before; not a result)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); P2=<work>/GATE/v3v4_20261222/board_ps_hosts_sub2; PREREG=$HERE/PREREG_i2c_window.md
if [ -n "${REHEARSAL:-}" ]; then TEST=i2c_window_rehearsal PLAN=plan_rehearsal.tsv N=20 N1=5 N2=5 CD=45 CHUNK=2; else TEST=i2c_window PLAN=plan.tsv N=100 N1=100 N2=20 CD=60 CHUNK=12; fi
FILES="$HERE/run_i2c_window.sh $HERE/i2c_window_board.py $HERE/judge_i2c_window.py $HERE/make_plan.py $HERE/plan.tsv $HERE/i2c_target_pel_auto.pe $HERE/make_images.py $HERE/images_i2c_window.json $P2/ps_common.sh $P2/bm/build/ps_iic_bm $P2/bm/ps_iic_bm.c $P2/board/ps_regs_i2c_can.py"
BOARD_FILES="$HERE/i2c_window_board.py $HERE/images_i2c_window.json $P2/bm/build/ps_iic_bm $P2/board/ps_regs_i2c_can.py"
source $P2/ps_common.sh
python3 -B $HERE/judge_i2c_window.py --selftest || stop "judge self-test"
python3 -I $HERE/make_plan.py 299999997 | cmp -s - $HERE/plan.tsv || stop "plan.tsv is not what make_plan.py writes"
if [ -z "${REHEARSAL:-}" ]; then ps_checks; else echo "REHEARSAL: no registration, not a result"; fi
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS $TEST (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start; cp $HERE/$PLAN $O/05_scripts/
ssh -o BatchMode=yes $Z "chmod +x ~/$RD/ps_iic_bm; rm -f ~/$RD/i2cw_*.txt" || stop "chmod ps_iic_bm" 4
mm cat /proc/device-tree/amba/i2c@ff020000/status > $O/03_logs/dt_i2c0.txt 2>&1
/usr/bin/grep -q "disabled" $O/03_logs/dt_i2c0.txt || stop "i2c@ff020000 is not 'disabled' in the device tree (Linux could own I2C0)" 7
clk_snap start
REF=$(/usr/bin/grep -E "^ *i2c0_ref " $O/03_logs/clk_start.txt | awk '{print $5}'); echo "CLK i2c0_ref ${REF:-unread} Hz" | tee -a $RES
[ "${REF:-0}" = 299999997 ] || stop "i2c0_ref is not the 299999997 Hz of the plan"
/usr/bin/grep "I2C0_REF_CTRL" $O/03_logs/regs_start.txt | /usr/bin/grep -q "clkact 1" || stop "I2C0_REF_CTRL clkact is 0: not run (no clock write in this test)"
reset_release i2c0 0x200
boot_check after_reset
ZT=700       # PC-side limit; every board command runs under timeout -k 10 600, so none outlives its ssh and keeps the lock
part() { local f=$1; shift; mm timeout -k 10 600 python3 i2c_window_board.py "$@" > $O/03_logs/$f.stdout 2>&1; scp -q "$Z:$RD/$f.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/$f.txt"; echo "PART $f $(date '+%F %T') lines $(wc -l < $O/03_logs/$f.txt 2>/dev/null)" | tee -a $RES; boot_check $f; }
mapfile -t ARGS < <(/usr/bin/grep -v '^#' $HERE/$PLAN | awk -F'\t' '{print $2 ":" $3}'); k=0
for ((i = 0; i < ${#ARGS[@]}; i += CHUNK)); do part i2cw_run$k run images_i2c_window.json $REF i2cw_run$k.txt $N "${ARGS[@]:i:CHUNK}"; k=$((k+1)); done
CHZ=$(python3 -I -c "print(round($REF / (22 * $CD)))")
part i2cw_c1 tamper images_i2c_window.json $REF i2cw_c1.txt $N1 $CD:$CHZ
part i2cw_c2 ordinary images_i2c_window.json $REF i2cw_c2.txt $N2 $CD:$CHZ
for off in -24 0 40; do part i2cw_cap$off capture images_i2c_window.json $REF i2cw_cap$off.txt $off $CD:$CHZ; done
python3 -B $HERE/judge_i2c_window.py $HERE/$PLAN $N $N1 $N2 $(ls $O/03_logs/i2cw_run*.txt | sort -V) $O/03_logs/i2cw_c1.txt $O/03_logs/i2cw_c2.txt | tee -a $RES $O/judge.txt
clk_snap end; echo "CLK start -> end: $(clk_cmp start end NO_CLOCK_EXEMPT)" | tee -a $RES
trap - EXIT; ps_cleanup
echo "I2C_WINDOW_RUN_DONE $TEST $O $(/usr/bin/grep -o 'I2C_WINDOW_JUDGE [A-Z]*' $O/judge.txt | tail -1)" | tee -a $RES
