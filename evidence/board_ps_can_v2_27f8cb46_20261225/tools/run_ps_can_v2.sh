#!/bin/bash
# PS CAN0 를 embeddedsw canps 드라이버(수정 없음, ps_can_bm)로 모는 상대로 v4 칩의 can_gen.pe 와 125·250 kbit/s 양방향 프레임을 주고받는 보드 실행기 v2(등록 PREREG_ps_can_v2): 리셋 해제, 대조군 둘, 정리. overlay·리눅스 드라이버 없음, 클럭 쓰기 없음 (지휘만 실행)
# usage: PRECHECK_ONLY=1 bash run_ps_can_v2.sh   |   PS_GO=1 bash run_ps_can_v2.sh
set -u
TEST=can_v2; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/PREREG_ps_can_v2.md; N=20
FILES="$HERE/run_ps_can_v2.sh $HERE/ps_common.sh $HERE/judge_can_v2.py $HERE/board/ps_can_board_v2.py $HERE/board/ps_can_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/images_i2c_can.json $HERE/bm/build/ps_can_bm $HERE/bm/ps_can_bm.c $HERE/bm/ps_bm_io.c $HERE/bm/ps_bm_io.h $HERE/bm/shim/xil_io.h $HERE/bm/shim/xil_types.h $HERE/bm/shim/xil_assert.h $HERE/bm/shim/xstatus.h $HERE/zcu104_demo_ps/rtl/zcu104_demo_top.v $HERE/zcu104_demo_ps/rtl/ps_emio_glue.v"
BOARD_FILES="$HERE/board/ps_can_board_v2.py $HERE/board/ps_can_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/images_i2c_can.json $HERE/bm/build/ps_can_bm"
CLEAN_EXTRA="python3 ps_can_board_v2.py down"     # preset 0, chip stopped (each ps_can_bm run already left CAN0 in configuration mode)
source $HERE/ps_common.sh
python3 $P/judge_can_v2.py --selftest > /dev/null || stop "judge self-test"
ps_checks
# timing check from this board's can0_ref (0745 evidence): both rates must get a bit timing within 0.5 % (same C code, x86 model build),
# so a reference assumed by mistake (100 MHz) cannot pass
EV=<work>/40_BOARD_EVIDENCE_20261119/ps_can_20261225_0745/03_logs/clk_before_ps_can0.txt
EREF=$(grep -E "^ *can0_ref " $EV | awk '{print $5}'); [ -n "$EREF" ] || stop "can0_ref not in $EV"
for kb in 125 250; do l=$(printf 'quit\n' | $HERE/bm/build/ps_can_bm_fake $EREF $kb 2>/dev/null | head -1); echo "TIMING_CHECK can0_ref $EREF $kb kbit/s: $l"; case "$l" in "BM_INIT OK"*) ;; *) stop "no bit timing within 0.5 % for $kb kbit/s at can0_ref $EREF";; esac; done
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS run_ps_can_v2 (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
ssh -o BatchMode=yes $Z "chmod +x ~/$RD/ps_can_bm" || stop "chmod ps_can_bm" 4
mm cat /proc/device-tree/amba/can@ff060000/status > $O/03_logs/dt_can0.txt 2>&1
grep -q "disabled" $O/03_logs/dt_can0.txt || stop "can@ff060000 is not 'disabled' in the device tree (Linux could own CAN0)" 7
clk_snap start
REF=$(grep -E "^ *can0_ref " $O/03_logs/clk_start.txt | awk '{print $5}')
[ -n "$REF" ] && [ "$REF" -gt 0 ] 2>/dev/null || stop "can0_ref rate not read (clk_start.txt)"
grep "CAN0_REF_CTRL" $O/03_logs/regs_start.txt | tee -a $RES; echo "CLK can0_ref $REF Hz" | tee -a $RES
grep -q "clkact 1" <(grep "CAN0_REF_CTRL" $O/03_logs/regs_start.txt) || stop "CAN0_REF_CTRL clkact is 0: not run (no clock write in this test)"
reset_release can0 0x80
boot_check after_reset
run() { mm python3 ps_can_board.py "$@"; }
run2() { mm python3 ps_can_board_v2.py "$@"; }
get() { scp -q "$Z:$RD/$1*.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/$1*.txt"; }
for kb in 125 250; do
  run up images_i2c_can.json $kb > $O/03_logs/up_$kb.txt 2>&1 || stop "chip up ($kb)"
  run2 test $REF $kb $N can_$kb > $O/03_logs/board_$kb.txt 2>&1; get can_$kb
  grep -q "PS_CAN_V2_STOP" $O/03_logs/board_$kb.txt && stop "ps_can_bm did not start at $kb kbit/s: $(grep PS_CAN_V2_STOP $O/03_logs/board_$kb.txt)"
  grep "CAN_BM\|CAN_SUMMARY" $O/03_logs/can_$kb.txt | sed "s/^/$kb: /" | tee -a $RES
  boot_check after_$kb
done
# control C1: chip bit timing 125 kbit/s, PS 250 kbit/s
run up images_i2c_can.json 125 > $O/03_logs/up_c1.txt 2>&1 || stop "chip up (C1)"
run2 test $REF 250 4 c1 > $O/03_logs/board_c1.txt 2>&1; get c1; grep "CAN_SUMMARY" $O/03_logs/c1.txt | sed "s/^/C1: /" | tee -a $RES
# control C2: chip loaded but stopped (nobody ACKs); a new ps_can_bm run starts with counters 0
run up images_i2c_can.json 250 stopped > $O/03_logs/up_c2.txt 2>&1 || stop "chip up (C2)"
run2 send1 $REF 250 c2 > $O/03_logs/board_c2.txt 2>&1; get c2; cat $O/03_logs/c2.txt | tee -a $RES
boot_check end
python3 $HERE/judge_can_v2.py $O/03_logs $N | tee -a $RES $O/judge.txt
clk_snap end; echo "CLK start -> end: $(clk_cmp start end NO_CLOCK_EXEMPT)" | tee -a $RES
trap - EXIT; ps_cleanup
echo "PS_CAN_V2_DONE $O $(grep -o 'CAN_JUDGE [A-Z]*' $O/judge.txt | tail -1)" | tee -a $RES
