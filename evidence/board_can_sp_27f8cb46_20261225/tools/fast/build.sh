#!/bin/bash
# CAN ACK 탐색의 빠른 시험대(can_main.cpp + nl_top.v)를 저장소의 RTL 로 빌드하는 스크립트
# usage: [OSS=<oss-cad-suite folder>] build.sh <repository> <build folder> [core]     (without OSS: the verilator of the PATH)
set -eu
F=$(cd "$(dirname "$0")" && pwd); V=$(cd "$1" && pwd); M=$2; CORE=${3:-9}; mkdir -p $M/rtl
SRC="project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v"
for s in $SRC; do cp $V/src/$s $M/rtl/; done
cp $V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $V/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $M/rtl/
cp $F/nl_top.v $F/can_main.cpp $M/
[ -z "${OSS:-}" ] || export VERILATOR_ROOT=$OSS/share/verilator PATH=$OSS/bin:$PATH
cd $M; echo "BUILD_START $(date '+%F %T')"
taskset -c $CORE nice -n 15 verilator --cc --exe --build -j 1 --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY \
  --timescale 1ns/1ps --top-module nl_top -CFLAGS "-O2 -std=c++17" --Mdir obj -o can_sim nl_top.v $(for s in $SRC; do echo rtl/$s; done) rtl/RM_*.v can_main.cpp > build.log 2>&1 || { tail -30 build.log; exit 1; }
echo "BUILD_END $(date '+%F %T')"; ls -la obj/can_sim
