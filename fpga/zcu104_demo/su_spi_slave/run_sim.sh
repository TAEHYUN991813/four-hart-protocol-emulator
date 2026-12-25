#!/bin/bash
# 칩 SPI device 시연 시험과 선 교란 모형 시험(cocotb, test/ 의 Makefile 과 tb.v), FPGA 래퍼 PADS bit 18 경로 시험(Icarus)을 test/ 밖 폴더에 산출물을 두고 돌리는 스크립트
# usage: run_sim.sh <out dir>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
export PYTHONDONTWRITEBYTECODE=1
# 1. the chip with su_spi_slave.pe against a G474-like master (9 and 18 MHz)
( cd "$REPO/test" && PYTHONPATH="$HERE:$PYTHONPATH" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_su_spi_slave COCOTB_RESULTS_FILE="$OUT/results.xml" ) > "$OUT/cocotb.log" 2>&1 || true
grep -E "SU SPI SLAVE|TESTS=|FAIL|PASS " "$OUT/cocotb.log" | grep -v "^ *$" | tail -12
# 2. the wrapper: PADS bit 18 brings pads 7 and 4 to P2 and P3 and keeps the chip off them
D=$REPO/fpga/zcu104_demo
SRC=$(grep -o 'PROJECT_SOURCES = .*' "$REPO/test/Makefile" | cut -d= -f2)
M=$REPO/macro
iverilog -g2012 -DFUNCTIONAL -I"$REPO/src" -o "$OUT/tb_pads.vvp" -s tb_pads_spi_slave \
    "$HERE/tb_pads_spi_slave.v" "$HERE/xilinx_stubs.v" "$D/rtl/zcu104_demo_top.v" "$D/rtl/pe_demo_axi.v" \
    $(for f in $SRC; do echo "$REPO/src/$f"; done) \
    "$M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v" \
    "$M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v" \
    "$M/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
vvp -n "$OUT/tb_pads.vvp" | tee "$OUT/tb_pads.log" | tail -12
# 3. the disturbed-line models (test_su_spi_slave_glitch.py), with the build of step 1
( cd "$REPO/test" && PYTHONPATH="$HERE:$PYTHONPATH" make -s SIM_BUILD="$OUT/sim_build" NODUMP=1 \
    COCOTB_TEST_MODULES=test_su_spi_slave_glitch COCOTB_RESULTS_FILE="$OUT/results_glitch.xml" ) > "$OUT/cocotb_glitch.log" 2>&1 || true
grep -E "GLITCH|TESTS=" "$OUT/cocotb_glitch.log" | tail -35
