#!/bin/bash
# CAN v2 개발 측정(도장 전, 칩·버스 없음, 판정 없음)을 한 줄로 돌리는 실행기: CAN0 내부 loopback 으로 125·250 kbit/s 프레임 10 개씩, 리셋 해제·복원 포함, 클럭 쓰기 없음, 안전 조건은 ps_common.sh (지휘만 실행)
# usage: PS_GO=1 bash run_ps_can_devmeas.sh        (PRECHECK_ONLY=1: board untouched)
set -u
TEST=can_devmeas; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/NO_REGISTRATION_development_measurement
EV=<work>/40_BOARD_EVIDENCE_20261119/ps_can_20261225_0745/03_logs/clk_before_ps_can0.txt
FILES="$HERE/run_ps_can_devmeas.sh $HERE/board/ps_can_devmeas.py $HERE/bm/build/ps_can_bm $HERE/bm/ps_can_bm.c $HERE/bm/ps_bm_io.c"
BOARD_FILES="$HERE/board/ps_can_devmeas.py $HERE/board/ps_can_board.py $HERE/bm/build/ps_can_bm $HERE/board/ps_regs_i2c_can.py"
source $HERE/ps_common.sh
[ -f $B/$BITF ] || stop "no bit"; grep -q '^OK: design stays out of the damaged area' $B/strip.out || stop "strip_bit not OK"
grep -q '^CONTENTION_CHECK PASS: 0 violations' $B/contention.txt || stop "contention not 0"
grep -q '^BANK67 0 BANK68 0' $B/bank_ports.txt || stop "bank 67/68"; grep -q 'UNUSEDPIN Pullnone' $B/bitgen_props.txt || stop "UNUSEDPIN"
grep -q '^EMIO_ROWS_GE240 0' $B/emio_rows.txt || stop "EMIO rows"
# timing check from this board's can0_ref (0745 evidence): both rates must get a bit timing within 0.5 % (same C code, x86 model build)
EREF=$(grep -E "^ *can0_ref " $EV | awk '{print $5}'); [ -n "$EREF" ] || stop "can0_ref not in $EV"
for kb in 125 250; do l=$(printf 'quit\n' | $HERE/bm/build/ps_can_bm_fake $EREF $kb 2>/dev/null | head -1); echo "TIMING_CHECK can0_ref $EREF $kb kbit/s: $l"; case "$l" in "BM_INIT OK"*) ;; *) stop "no bit timing within 0.5 % for $kb kbit/s at can0_ref $EREF";; esac; done
[ -n "${PRECHECK_ONLY:-}" ] && { sha256sum $FILES | sed 's#'$HERE'/##'; echo "PRECHECK_PASS run_ps_can_devmeas (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
ssh -o BatchMode=yes $Z "chmod +x ~/$RD/ps_can_bm" || stop "chmod ps_can_bm" 4
mm cat /proc/device-tree/amba/can@ff060000/status > $O/03_logs/dt_can0.txt 2>&1
grep -q "disabled" $O/03_logs/dt_can0.txt || stop "can@ff060000 is not 'disabled' in the device tree"
clk_snap start
REF=$(grep -E "^ *can0_ref " $O/03_logs/clk_start.txt | awk '{print $5}')
[ -n "$REF" ] && [ "$REF" -gt 0 ] 2>/dev/null || stop "can0_ref rate not read"
grep "CAN0_REF_CTRL\|RST_LPD_IOU2" $O/03_logs/regs_start.txt | tee -a $RES; echo "CLK can0_ref $REF Hz" | tee -a $RES
grep "CAN0_REF_CTRL" $O/03_logs/regs_start.txt | grep -q "clkact 1" || stop "CAN0_REF_CTRL clkact is 0: not run (no clock write)"
reset_release can0 0x80
boot_check after_reset
ZT=600 mm python3 ps_can_devmeas.py $REF candev.txt > $O/03_logs/board_candev.txt 2>&1
scp -q "$Z:$RD/candev.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/candev.txt"
grep -E "^CANDEV (first|[0-9])|^CANDEV_" $O/03_logs/candev.txt | cut -c1-400 | tee -a $RES
boot_check end
clk_snap end; echo "CLK start -> end: $(clk_cmp start end NO_CLOCK_EXEMPT)" | tee -a $RES
trap - EXIT; ps_cleanup
echo "PS_CAN_DEVMEAS_DONE $O" | tee -a $RES
