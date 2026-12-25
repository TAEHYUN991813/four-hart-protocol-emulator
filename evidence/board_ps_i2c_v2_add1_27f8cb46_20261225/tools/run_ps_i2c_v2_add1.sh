#!/bin/bash
# PS I2C v2 을 자료 생성기를 고친 판으로 다시 하는 보드 실행기(등록 PREREG_ps_i2c_v2_ADD1, run_ps_i2c_v2.sh 의 새 이름 사본): 순서와 기준은 v2 와 같고, 칩 배열과 쓰기 자료는 i2c_pattern.fill, PRECHECK 와 판정기에 자료 검사, 보드 쪽 시간 제한이 PC 쪽보다 짧음. 클럭 쓰기 없음 (지휘만 실행)
# usage: PRECHECK_ONLY=1 bash run_ps_i2c_v2_add1.sh   |   PS_GO=1 bash run_ps_i2c_v2_add1.sh
set -u
TEST=i2c_v2_add1; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/PREREG_ps_i2c_v2_ADD1.md
FILES="$HERE/run_ps_i2c_v2_add1.sh $HERE/ps_common.sh $HERE/judge_i2c_v2_add1.py $HERE/board/ps_i2c_board_v2_add1.py $HERE/board/i2c_pattern.py $HERE/board/ps_i2c_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/images_i2c_can.json $HERE/bm/build/ps_iic_bm $HERE/bm/ps_iic_bm.c $HERE/bm/ps_bm_io.c $HERE/bm/ps_bm_io.h $HERE/bm/shim/xil_io.h $HERE/bm/shim/xil_types.h $HERE/bm/shim/xil_assert.h $HERE/bm/shim/xstatus.h $HERE/bm/shim/xil_clocking.h $HERE/bm/shim/sleep.h $HERE/bm/shim/xplatform_info.h $HERE/zcu104_demo_ps/rtl/zcu104_demo_top.v $HERE/zcu104_demo_ps/rtl/ps_emio_glue.v"
BOARD_FILES="$HERE/board/ps_i2c_board_v2_add1.py $HERE/board/i2c_pattern.py $HERE/board/ps_i2c_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/images_i2c_can.json $HERE/bm/build/ps_iic_bm"
CLEAN_EXTRA="timeout -k 10 120 python3 ps_i2c_board_v2_add1.py down"     # preset 0, chip stopped; board-side limit 120 s
source $HERE/ps_common.sh
ZT=300     # PC-side limit; every board command runs under timeout -k 10 120, so none outlives its ssh and keeps the lock
python3 $P/judge_i2c_v2_add1.py --selftest > /dev/null || stop "judge self-test"
# pattern check on every seed of this run (>= 100 distinct, address bit stuck 0/1, inverted, one-page shift all differ)
python3 $P/judge_i2c_v2_add1.py --pattern || stop "pattern check: the data cannot tell address errors apart"
( cd $P/board && python3 i2c_pattern.py > /dev/null ) || stop "pattern self-test (the old generator must fail)"
ps_checks
# SCL check from this board's i2c0_ref (0745 evidence): XIicPs_SetSClk/GetSClk (same C code, x86 model build) must give 90 to 101 % of the request
EV=<work>/40_BOARD_EVIDENCE_20261119/ps_can_20261225_0745/03_logs/clk_before_ps_can0.txt
EREF=$(grep -E "^ *i2c0_ref " $EV | awk '{print $5}'); [ -n "$EREF" ] || stop "i2c0_ref not in $EV"
for scl in 100000 400000; do l=$(printf 'quit\n' | $HERE/bm/build/ps_iic_bm_fake $EREF $scl 2>/dev/null | head -1); g=$(echo "$l" | awk '{print $NF}')
  echo "SCL_CHECK i2c0_ref $EREF asked $scl: $l"; [ -n "$g" ] && [ $(( g * 100 >= scl * 90 && g * 100 <= scl * 101 )) = 1 ] || stop "SCL for $scl not within 90-101 % at i2c0_ref $EREF"; done
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS run_ps_i2c_v2_add1 (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
ssh -o BatchMode=yes $Z "chmod +x ~/$RD/ps_iic_bm" || stop "chmod ps_iic_bm" 4
mm cat /proc/device-tree/amba/i2c@ff020000/status > $O/03_logs/dt_i2c0.txt 2>&1
grep -q "disabled" $O/03_logs/dt_i2c0.txt || stop "i2c@ff020000 is not 'disabled' in the device tree (Linux could own I2C0)" 7
clk_snap start
REF=$(grep -E "^ *i2c0_ref " $O/03_logs/clk_start.txt | awk '{print $5}')
[ -n "$REF" ] && [ "$REF" -gt 0 ] 2>/dev/null || stop "i2c0_ref rate not read (clk_start.txt)"
grep "I2C0_REF_CTRL" $O/03_logs/regs_start.txt | tee -a $RES; echo "CLK i2c0_ref $REF Hz" | tee -a $RES
grep "I2C0_REF_CTRL" $O/03_logs/regs_start.txt | grep -q "clkact 1" || stop "I2C0_REF_CTRL clkact is 0: not run (no clock write in this test)"
reset_release i2c0 0x200
boot_check after_reset
run() { mm timeout -k 10 120 python3 ps_i2c_board_v2_add1.py "$@"; }
run2() { mm timeout -k 10 120 python3 ps_i2c_board_v2_add1.py "$@"; }
get() { scp -q "$Z:$RD/$1*.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/$1*.txt"; }
chk() { grep -q "PS_I2C_V2_STOP" $O/03_logs/$1 && stop "ps_iic_bm did not start: $(grep PS_I2C_V2_STOP $O/03_logs/$1)"; true; }
# 100 kHz, then control C2 (SDA held low) at 100 kHz
run up images_i2c_can.json 1 > $O/03_logs/up_100k.txt 2>&1 || stop "chip up (100k)"
run2 test $REF 100000 1 i2c_100k > $O/03_logs/board_100k.txt 2>&1; chk board_100k.txt; get i2c_100k; grep "^I2C_" $O/03_logs/i2c_100k.txt | grep -v "^I2C_PATTERN" | sed 's/^/100k: /' | tee -a $RES
run2 hold $REF 100000 c2 > $O/03_logs/board_c2.txt 2>&1; get c2; cat $O/03_logs/c2.txt | tee -a $RES
boot_check after_100k
# control C1: a 16-byte page write (the device has 8)
run up images_i2c_can.json 3 > $O/03_logs/up_c1.txt 2>&1 || stop "chip up (C1)"
run2 pg16 $REF 100000 3 c1 > $O/03_logs/board_c1.txt 2>&1; chk board_c1.txt; get c1; cat $O/03_logs/c1.txt | tee -a $RES
boot_check after_c1
# 400 kHz
run up images_i2c_can.json 2 > $O/03_logs/up_400k.txt 2>&1 || stop "chip up (400k)"
run2 test $REF 400000 2 i2c_400k > $O/03_logs/board_400k.txt 2>&1; chk board_400k.txt; get i2c_400k; grep "^I2C_" $O/03_logs/i2c_400k.txt | grep -v "^I2C_PATTERN" | sed 's/^/400k: /' | tee -a $RES
boot_check end
python3 $HERE/judge_i2c_v2_add1.py $O/03_logs | tee -a $RES $O/judge.txt
clk_snap end; echo "CLK start -> end: $(clk_cmp start end NO_CLOCK_EXEMPT)" | tee -a $RES
trap - EXIT; ps_cleanup
echo "PS_I2C_V2_ADD1_DONE $O $(grep -o 'I2C_ADD1_JUDGE [A-Z]*' $O/judge.txt | tail -1)" | tee -a $RES
