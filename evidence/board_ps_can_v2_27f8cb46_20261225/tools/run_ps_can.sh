#!/bin/bash
# PS CAN0(xilinx_can, python AF_CAN) 호스트로 v4 칩의 can_gen.pe(현재 가지 끝)와 두 노드 버스를 만들어 250·500 kbit/s 양방향 프레임을 주고받는 보드 실행기(등록 PREREG_ps_can): 리셋 해제, overlay, 대조군 둘, can0 down 과 정리 (지휘만 실행)
# usage: PRECHECK_ONLY=1 bash run_ps_can.sh   |   PS_GO=1 bash run_ps_can.sh
set -u
TEST=can; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/PREREG_ps_can.md; N=20
FILES="$HERE/run_ps_can.sh $HERE/ps_common.sh $HERE/judge_can.py $HERE/board/ps_can_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/ps_overlay_i2c_can.sh $HERE/board/images_i2c_can.json $HERE/overlay/ps_can0.dtbo $HERE/zcu104_demo_ps/rtl/zcu104_demo_top.v $HERE/zcu104_demo_ps/rtl/ps_emio_glue.v"
BOARD_FILES="$HERE/board/ps_can_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/ps_overlay_i2c_can.sh $HERE/board/images_i2c_can.json $HERE/overlay/ps_can0.dtbo"
CLEAN_EXTRA="python3 ps_can_board.py down"     # ip link set can0 down, preset 0, chip stopped (before the overlay comes off)
source $HERE/ps_common.sh
python3 $P/judge_can.py --selftest > /dev/null || stop "judge self-test"
python3 $P/board/ps_can_board.py selftest > /dev/null || stop "ps_can_board parse self-test (real ip-link sample)"
ps_checks
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS run_ps_can (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
reset_release can0 0x80
boot_check after_reset
run() { mm python3 ps_can_board.py "$@"; }
get() { scp -q "$Z:$RD/$1*.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/$1*.txt"; }
run up images_i2c_can.json 250 > $O/03_logs/up_250.txt 2>&1 || stop "chip up (250)"
ovl_on ps_can0 can0
for kb in 250 500; do
  run up images_i2c_can.json $kb > $O/03_logs/up_$kb.txt 2>&1 || stop "chip up ($kb)"
  run link $kb > $O/03_logs/link_$kb.txt 2>&1
  grep "^PS_CAN_LINK" $O/03_logs/link_$kb.txt | tee -a $RES
  grep -q "^PS_CAN_LINK OK" $O/03_logs/link_$kb.txt || stop "can0 not ERROR-ACTIVE at $kb kbit/s +-0.5 % (link_$kb.txt)"
  run test $N can_$kb > $O/03_logs/board_$kb.txt 2>&1; get can_$kb; grep "CAN_SUMMARY" $O/03_logs/can_$kb.txt | sed "s/^/$kb: /" | tee -a $RES
  boot_check after_$kb
done
# control C1: chip bit timing 125 kbit/s, PS 250 kbit/s
run up images_i2c_can.json 125 > $O/03_logs/up_c1.txt 2>&1 || stop "chip up (C1)"
run link 250 > $O/03_logs/link_c1.txt 2>&1; grep "^PS_CAN_LINK" $O/03_logs/link_c1.txt | sed "s/^/C1 /" | tee -a $RES
run test 4 c1 > $O/03_logs/board_c1.txt 2>&1; get c1; grep "CAN_SUMMARY" $O/03_logs/c1.txt | sed "s/^/C1: /" | tee -a $RES
# control C2: chip stopped (nobody ACKs), counters fresh (link down/up)
run up images_i2c_can.json 250 stopped > $O/03_logs/up_c2.txt 2>&1 || stop "chip up (C2)"
run link 250 > $O/03_logs/link_c2.txt 2>&1; grep "^PS_CAN_LINK" $O/03_logs/link_c2.txt | sed "s/^/C2 /" | tee -a $RES
run send1 c2 > $O/03_logs/board_c2.txt 2>&1; get c2; cat $O/03_logs/c2.txt | tee -a $RES
boot_check end
python3 $HERE/judge_can.py $O/03_logs $N | tee -a $RES $O/judge.txt
trap - EXIT; ps_cleanup
echo "PS_CAN_DONE $O $(grep -o 'CAN_JUDGE [A-Z]*' $O/judge.txt | tail -1)" | tee -a $RES
