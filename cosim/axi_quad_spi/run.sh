#!/bin/bash
# AXI Quad SPI(KD240 generic) + 칩 V2 공동 시뮬레이션을 xvhdl/xvlog/xelab/xsim 으로 컴파일하고 plusarg 로 한 번 실행하는 스크립트
# Usage: run.sh build | run.sh sim <tag> [+MODE=2 +N=.. +PHASE_PS=.. +REPS=.. ...]
set -u
cd "$(dirname "$(realpath "$0")")"
source /tools/Xilinx/Vivado/2023.1/settings64.sh > /dev/null
R=$(realpath ../..)
SRC=$R/src
FPGA=$R/fpga
# RTL files and SRAM models as test/Makefile (PROJECT_SOURCES, MACRO_MODELS, -DFUNCTIONAL)
PROJECT_SOURCES=$(sed -n "s/^PROJECT_SOURCES *= *//p" $(realpath ../../test/Makefile))
MD=$(realpath ../../macro)
MACRO_MODELS="$MD/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $MD/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $MD/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
LIBS="-L axi_quad_spi_v3_2_27 -L axi_lite_ipif_v3_0_4 -L interrupt_control_v3_1_4 -L lib_cdc_v1_0_2 -L lib_pkg_v1_0_2 -L lib_fifo_v1_0_17 -L lib_srl_fifo_v1_0_2 -L fifo_generator_v13_2_8 -L dist_mem_gen_v8_0_13 -L xpm -L unisims_ver -L unimacro_ver -L unisim -L secureip"
case "${1:-}" in
  build)
    for f in kd240_host_bd_axi_quad_spi_0_0.vhd glbl.v; do
      [ -f $f ] || { echo "$f missing: AMD file, not in the repository; make it with ./regen_amd.sh"; exit 2; }
    done
    xvhdl kd240_host_bd_axi_quad_spi_0_0.vhd > xvhdl.log 2>&1 || { echo XVHDL_ERR; grep -n ERROR xvhdl.log | head; exit 2; }
    xvlog -d FUNCTIONAL $MACRO_MODELS $(for f in $PROJECT_SOURCES; do echo $SRC/$f; done) \
          $FPGA/common/pe_fpga_host.v tb_qspi.v glbl.v > xvlog.log 2>&1 \
      || { echo XVLOG_ERR; grep -n ERROR xvlog.log | head; exit 2; }
    xelab --timescale 1ns/1ps $LIBS -debug typical tb_qspi glbl -s tb_qspi > xelab.log 2>&1 \
      || { echo XELAB_ERR; grep -n ERROR xelab.log | head; exit 2; }
    echo BUILD_OK
    ;;
  sim)
    tag=$2; shift 2
    args=()
    for a in "$@"; do args+=(-testplusarg "${a#+}"); done
    timeout 1800 xsim tb_qspi -runall "${args[@]}" > "sim_$tag.log" 2>&1; rc=$?
    grep -E "RESULT|DONE|TIMEOUT|LOAD_" "sim_$tag.log"
    exit $rc
    ;;
  *) echo "usage"; exit 1 ;;
esac
