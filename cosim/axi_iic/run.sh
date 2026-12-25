#!/bin/bash
# AXI IIC + 칩 V2 공동 시뮬레이션을 xvlog/xelab/xsim 으로 컴파일하고 plusarg(N, PHASE_PS, PPM, REPS)로 한 번 실행하는 스크립트
# Usage: run.sh build            -> xvlog + xelab (snapshot tb_v2 in ./xsim.dir)
#        run.sh sim <tag> [+N=.. +PHASE_PS=.. +PPM=.. +REPS=..]  -> xsim, log to sim_<tag>.log
set -u
cd "$(dirname "$(realpath "$0")")"
source /tools/Xilinx/Vivado/2023.1/settings64.sh > /dev/null
SRC=$(realpath ../../src)
FPGA=$(realpath ../../fpga)
# RTL files and SRAM models as test/Makefile (PROJECT_SOURCES, MACRO_MODELS, -DFUNCTIONAL)
PROJECT_SOURCES=$(sed -n "s/^PROJECT_SOURCES *= *//p" $(realpath ../../test/Makefile))
MD=$(realpath ../../macro)
MACRO_MODELS="$MD/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $MD/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $MD/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
LIBS="-L axi_iic_v2_1_4 -L axi_lite_ipif_v3_0_4 -L lib_cdc_v1_0_2 -L interrupt_control_v3_1_4 -L lib_pkg_v1_0_2 -L unisims_ver -L unisim"
case "${1:-}" in
  build)
    xvlog -d FUNCTIONAL $MACRO_MODELS $(for f in $PROJECT_SOURCES; do echo $SRC/$f; done) \
          $FPGA/common/pe_fpga_host.v tb_v2.v > xvlog.log 2>&1 \
      || { echo XVLOG_ERR; /usr/bin/grep -n "ERROR" xvlog.log | head; exit 2; }
    xelab --timescale 1ns/1ps $LIBS -debug off tb_v2 -s tb_v2 > xelab.log 2>&1 \
      || { echo XELAB_ERR; /usr/bin/grep -n "ERROR" xelab.log | head; exit 2; }
    echo BUILD_OK
    ;;
  sim)
    tag=$2; shift 2
    args=()
    for a in "$@"; do args+=(-testplusarg "${a#+}"); done
    timeout 900 xsim tb_v2 -runall "${args[@]}" > "sim_$tag.log" 2>&1; rc=$?
    /usr/bin/grep -E "RESULT|DONE|TIMEOUT|LOAD_" "sim_$tag.log"
    exit $rc
    ;;
  *) echo "usage: run.sh build | run.sh sim <tag> [+N=..] [+PHASE_PS=..] [+PPM=..] [+REPS=..]"; exit 1 ;;
esac
