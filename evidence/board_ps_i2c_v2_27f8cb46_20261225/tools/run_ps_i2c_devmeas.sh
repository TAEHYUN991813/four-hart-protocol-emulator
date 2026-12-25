#!/bin/bash
# I2C v2 개발 측정(도장 전, 판정 없음)을 한 줄로 돌리는 실행기: 칩을 멈춘 채(응답 장치 없음) ps_iic_bm 첫 접근, 0x50 NACK, 칩 capture 로 100·400 kHz 실제 SCL 주기, 끝난 뒤 SDA·SCL 1 확인, 리셋 해제·복원 포함, 클럭 쓰기 없음, 안전 조건은 ps_common.sh (지휘만 실행)
# usage: PS_GO=1 bash run_ps_i2c_devmeas.sh        (PRECHECK_ONLY=1: board untouched)
set -u
TEST=i2c_devmeas; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/NO_REGISTRATION_development_measurement
EV=<work>/40_BOARD_EVIDENCE_20261119/ps_can_20261225_0745/03_logs/clk_before_ps_can0.txt
FILES="$HERE/run_ps_i2c_devmeas.sh $HERE/board/ps_i2c_devmeas.py $HERE/bm/build/ps_iic_bm $HERE/bm/ps_iic_bm.c $HERE/bm/ps_bm_io.c"
BOARD_FILES="$HERE/board/ps_i2c_devmeas.py $HERE/bm/build/ps_iic_bm $HERE/board/ps_regs_i2c_can.py"
source $HERE/ps_common.sh
[ -f $B/$BITF ] || stop "no bit"; grep -q '^OK: design stays out of the damaged area' $B/strip.out || stop "strip_bit not OK"
grep -q '^CONTENTION_CHECK PASS: 0 violations' $B/contention.txt || stop "contention not 0"
grep -q '^BANK67 0 BANK68 0' $B/bank_ports.txt || stop "bank 67/68"; grep -q 'UNUSEDPIN Pullnone' $B/bitgen_props.txt || stop "UNUSEDPIN"
grep -q '^EMIO_ROWS_GE240 0' $B/emio_rows.txt || stop "EMIO rows"
# SCL check from this board's i2c0_ref (0745 evidence): XIicPs_SetSClk/GetSClk (same C code, x86 model build) within 90-101 % of the request
EREF=$(grep -E "^ *i2c0_ref " $EV | awk '{print $5}'); [ -n "$EREF" ] || stop "i2c0_ref not in $EV"
for scl in 100000 400000; do l=$(printf 'quit\n' | $HERE/bm/build/ps_iic_bm_fake $EREF $scl 2>/dev/null | head -1); g=$(echo "$l" | awk '{print $NF}')
  echo "SCL_CHECK i2c0_ref $EREF asked $scl: $l"; [ -n "$g" ] && [ $(( g * 100 >= scl * 90 && g * 100 <= scl * 101 )) = 1 ] || stop "SCL for $scl not within 90-101 % at i2c0_ref $EREF"; done
[ -n "${PRECHECK_ONLY:-}" ] && { sha256sum $FILES | sed 's#'$HERE'/##'; echo "PRECHECK_PASS run_ps_i2c_devmeas (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
ssh -o BatchMode=yes $Z "chmod +x ~/$RD/ps_iic_bm" || stop "chmod ps_iic_bm" 4
mm cat /proc/device-tree/amba/i2c@ff020000/status > $O/03_logs/dt_i2c0.txt 2>&1
grep -q "disabled" $O/03_logs/dt_i2c0.txt || stop "i2c@ff020000 is not 'disabled' in the device tree"
clk_snap start
REF=$(grep -E "^ *i2c0_ref " $O/03_logs/clk_start.txt | awk '{print $5}')
[ -n "$REF" ] && [ "$REF" -gt 0 ] 2>/dev/null || stop "i2c0_ref rate not read"
grep "I2C0_REF_CTRL\|RST_LPD_IOU2" $O/03_logs/regs_start.txt | tee -a $RES; echo "CLK i2c0_ref $REF Hz" | tee -a $RES
grep "I2C0_REF_CTRL" $O/03_logs/regs_start.txt | grep -q "clkact 1" || stop "I2C0_REF_CTRL clkact is 0: not run (no clock write)"
reset_release i2c0 0x200
boot_check after_reset
ZT=600 mm python3 ps_i2c_devmeas.py $REF i2cdev.txt > $O/03_logs/board_i2cdev.txt 2>&1
scp -q "$Z:$RD/i2cdev.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/i2cdev.txt"
grep -E "^DEVI2C" $O/03_logs/i2cdev.txt | cut -c1-500 | tee -a $RES
boot_check end
clk_snap end; echo "CLK start -> end: $(clk_cmp start end NO_CLOCK_EXEMPT)" | tee -a $RES
trap - EXIT; ps_cleanup
echo "PS_I2C_DEVMEAS_DONE $O" | tee -a $RES
