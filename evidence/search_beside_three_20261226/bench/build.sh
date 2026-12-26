#!/bin/bash
# 저장소 커밋 de2a623b 의 src(트리 8c316b21)를 꺼내 sb_main.cpp 시험대를 Verilator 로 한 코어에서 빌드하는 스크립트
# usage: build.sh <repo with commit de2a623b> <work dir> <core>
set -eu
F=$(cd "$(dirname "$0")" && pwd); R=$1; M=$2; C=$3
[ "$(git -C $R rev-parse de2a623b^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "src is not 8c316b21"; exit 2; }
mkdir -p $M/repo; git -C $R archive de2a623b src macro tools test firmware fpga/zcu104_demo/pel_auto | tar x -C $M/repo
SRC="project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v"
mkdir -p $M/rtl; for s in $SRC; do cp $M/repo/src/$s $M/rtl/; done
cp $M/repo/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/repo/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $M/repo/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $M/rtl/
cp $F/nl_top.v $F/sb_main.cpp $M/
OSS=/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; export VERILATOR_ROOT=$OSS/share/verilator PATH=$OSS/bin:$PATH
cd $M; echo "BUILD_START $(date '+%F %T')"
taskset -c $C nice -n 19 verilator --cc --exe --build -j 1 --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY \
  --timescale 1ns/1ps --top-module nl_top -CFLAGS "-O2 -std=c++17" --Mdir obj -o sb_sim nl_top.v $(for s in $SRC; do echo rtl/$s; done) rtl/RM_*.v sb_main.cpp > build.log 2>&1 || { tail -30 build.log; exit 1; }
echo "BUILD_END $(date '+%F %T')"; ls -la obj/sb_sim
