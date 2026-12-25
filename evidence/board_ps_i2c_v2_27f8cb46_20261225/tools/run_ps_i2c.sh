#!/bin/bash
# PS I2C0(at24, i2cdetect) 호스트로 v4 칩의 eeprom24.pe(현재 가지 끝)를 읽고 쓰는 보드 실행기(등록 PREREG_ps_i2c): 리셋 해제, 칩을 먼저 올린 뒤 overlay, 100·400 kHz, 대조군 둘, 정리 (지휘만 실행)
# usage: PRECHECK_ONLY=1 bash run_ps_i2c.sh   |   PS_GO=1 bash run_ps_i2c.sh   (the SPI run's stage 0 answered R1-R5; the board needs no other read first)
set -u
TEST=i2c; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/PREREG_ps_i2c.md
FILES="$HERE/run_ps_i2c.sh $HERE/ps_common.sh $HERE/judge_i2c.py $HERE/board/ps_i2c_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/ps_overlay_i2c_can.sh $HERE/board/images_i2c_can.json $HERE/overlay/ps_i2c0.dtbo $HERE/overlay/ps_i2c0_400k.dtbo $HERE/overlay/ps_i2c0_pg16.dtbo $HERE/zcu104_demo_ps/rtl/zcu104_demo_top.v $HERE/zcu104_demo_ps/rtl/ps_emio_glue.v"
BOARD_FILES="$HERE/board/ps_i2c_board.py $HERE/board/ps_regs_i2c_can.py $HERE/board/ps_overlay_i2c_can.sh $HERE/board/images_i2c_can.json $HERE/overlay/ps_i2c0.dtbo $HERE/overlay/ps_i2c0_400k.dtbo $HERE/overlay/ps_i2c0_pg16.dtbo"
source $HERE/ps_common.sh
python3 $P/judge_i2c.py --selftest > /dev/null || stop "judge self-test"
ps_checks
[ -n "${PRECHECK_ONLY:-}" ] && { echo "PRECHECK_PASS run_ps_i2c (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
reset_release i2c0 0x200
boot_check after_reset
run() { mm python3 ps_i2c_board.py "$@"; }
get() { scp -q "$Z:$RD/$1*.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/$1*.txt"; }
# 100 kHz: the chip first (at24 probes the device when the overlay binds it), then the overlay
run up images_i2c_can.json 1 > $O/03_logs/up_100k.txt 2>&1 || stop "chip up (100k)"
ovl_on ps_i2c0 i2c0
run test 1 i2c_100k > $O/03_logs/board_100k.txt 2>&1; get i2c_100k; cat $O/03_logs/i2c_100k.txt | tee -a $RES
run hold c2 > $O/03_logs/board_c2.txt 2>&1; get c2; cat $O/03_logs/c2.txt | tee -a $RES
ovl_off; boot_check after_100k
# control C1: at24 told pagesize 16 (the device has 8)
run up images_i2c_can.json 3 > $O/03_logs/up_c1.txt 2>&1 || stop "chip up (C1)"
ovl_on ps_i2c0_pg16 i2c0
run pg16 3 c1 > $O/03_logs/board_c1.txt 2>&1; get c1; cat $O/03_logs/c1.txt | tee -a $RES
ovl_off; boot_check after_c1
# 400 kHz
run up images_i2c_can.json 2 > $O/03_logs/up_400k.txt 2>&1 || stop "chip up (400k)"
ovl_on ps_i2c0_400k i2c0
run test 2 i2c_400k > $O/03_logs/board_400k.txt 2>&1; get i2c_400k; cat $O/03_logs/i2c_400k.txt | tee -a $RES
ovl_off; boot_check end
python3 $HERE/judge_i2c.py $O/03_logs | tee -a $RES $O/judge.txt
trap - EXIT; ps_cleanup
echo "PS_I2C_DONE $O $(grep -o 'I2C_JUDGE [A-Z]*' $O/judge.txt | tail -1)" | tee -a $RES
