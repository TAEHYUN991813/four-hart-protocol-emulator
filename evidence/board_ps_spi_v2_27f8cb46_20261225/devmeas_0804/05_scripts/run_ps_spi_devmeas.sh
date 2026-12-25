#!/bin/bash
# SPI v2 개발 측정(도장 전, 창 측정·판정 없음)을 한 줄로 돌리는 실행기: 소유 표시·전류·boot_id·핀 관문 앞뒤·zcu_exec 만(ps_common.sh), 비트 적재 뒤 ps_spi_devmeas.py 를 mmio 로 한 번 (지휘만 실행)
# usage: PS_GO=1 bash run_ps_spi_devmeas.sh        (PRECHECK_ONLY=1: board untouched)
set -u
TEST=spi_devmeas; HERE=$(cd "$(dirname "$0")" && pwd); PREREG=$HERE/NO_REGISTRATION_development_measurement
IMG_WIRE=<work>/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_sweep/images_pel_sweep.json
FILES="$HERE/run_ps_spi_devmeas.sh $HERE/board/ps_spi_devmeas.py $HERE/bm/build/libps_spi_bm.so $HERE/bm/ps_spi_bm.c $HERE/bm/ps_bm_io.c"
BOARD_FILES="$HERE/board/ps_spi_devmeas.py $HERE/bm/build/libps_spi_bm.so $HERE/board/ps_regs.py $IMG_WIRE"
source $HERE/ps_common.sh
# bit gates (the same as the registrations); no registration here, so no hash table check
[ -f $B/$BITF ] || stop "no bit"; grep -q '^OK: design stays out of the damaged area' $B/strip.out || stop "strip_bit not OK"
grep -q '^CONTENTION_CHECK PASS: 0 violations' $B/contention.txt || stop "contention not 0"
grep -q '^BANK67 0 BANK68 0' $B/bank_ports.txt || stop "bank 67/68"; grep -q 'UNUSEDPIN Pullnone' $B/bitgen_props.txt || stop "UNUSEDPIN"
grep -q '^EMIO_ROWS_GE240 0' $B/emio_rows.txt || stop "EMIO rows"
[ -n "${PRECHECK_ONLY:-}" ] && { sha256sum $FILES | sed 's#'$HERE'/##'; echo "PRECHECK_PASS run_ps_spi_devmeas (board untouched)"; exit 0; }
[ -n "${PS_GO:-}" ] || stop "PS_GO not set: the director starts the board run"
ps_board_start
mm python3 ps_regs.py read > $O/03_logs/regs_before.txt 2>&1; grep "RST_LPD_IOU2\|SPI0_REF" $O/03_logs/regs_before.txt | tee -a $RES
grep -q "spi0_reset 0" $O/03_logs/regs_before.txt || stop "SPI0 reset is held (bit 3 = 1): not released here, measurement not run"
mm cat /sys/kernel/debug/clk/clk_summary > $O/03_logs/clk_before.txt 2>&1; grep -E "^ *spi0_ref " $O/03_logs/clk_before.txt | sed 's/^/CLK /' | tee -a $RES
ZT=1200 mm python3 ps_spi_devmeas.py $(basename $IMG_WIRE) devmeas.txt > $O/03_logs/board_devmeas.txt 2>&1
scp -q "$Z:$RD/devmeas.txt" $O/03_logs/ 2>/dev/null; ssh -o BatchMode=yes $Z "rm -f ~/$RD/devmeas.txt"
grep -E "^DEVMEAS (first|pre|_STOP)|^DEVMEAS_" $O/03_logs/devmeas.txt | tee -a $RES
mm cat /sys/kernel/debug/clk/clk_summary > $O/03_logs/clk_after.txt 2>&1
diff <(awk 'NF>=5 && $2 ~ /^[0-9]+$/ {print $1, $5}' $O/03_logs/clk_before.txt) <(awk 'NF>=5 && $2 ~ /^[0-9]+$/ {print $1, $5}' $O/03_logs/clk_after.txt) > /dev/null && echo "CLK_SAME before -> after" | tee -a $RES || echo "CLK_CHANGED (see clk_before/after)" | tee -a $RES
boot_check end
trap - EXIT; ps_cleanup
echo "PS_SPI_DEVMEAS_DONE $O" | tee -a $RES
