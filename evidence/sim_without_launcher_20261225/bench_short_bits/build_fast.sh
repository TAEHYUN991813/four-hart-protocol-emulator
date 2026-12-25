#!/bin/bash
# 짧은 비트 시험의 빠른 시험대(nl_top.v, nl_main.cpp)를 저장소의 RTL 로 /dev/shm/jane_fastbits/fast 에 빌드하는 스크립트 (코어 7 하나, git 을 부르지 않음)
# usage: build_fast.sh [name of the binary, nl_sim]
set -eu
F=$(cd "$(dirname "$0")" && pwd); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; V=$J/07_WT/v4_demo_readme_director_20261225
M=/dev/shm/jane_fastbits/fast; mkdir -p $M/rtl
SRC="project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v"
for s in $SRC; do cp $V/src/$s $M/rtl/; done
cp $V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $V/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $M/rtl/
cat $(for s in $SRC; do echo $M/rtl/$s; done) | sha256sum | cut -c1-16 | sed 's/^/RTL_SHA /'
cp $F/nl_top.v $F/nl_main.cpp $M/
OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; export VERILATOR_ROOT=$OSS/share/verilator PATH=$OSS/bin:$PATH
cd $M; echo "BUILD_START $(date '+%F %T')"
taskset -c 7 nice -n 10 verilator --cc --exe --build -j 1 --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY \
  --timescale 1ns/1ps --top-module nl_top -CFLAGS "-O2 -std=c++17" --Mdir obj -o nl_sim nl_top.v $(for s in $SRC; do echo rtl/$s; done) rtl/RM_*.v nl_main.cpp > build.log 2>&1 || { tail -30 build.log; exit 1; }
mv -f obj/nl_sim /dev/shm/jane_fastbits/nl_sim.new && mv -f /dev/shm/jane_fastbits/nl_sim.new /dev/shm/jane_fastbits/${1:-nl_sim}
echo "BUILD_END $(date '+%F %T')"; ls -la /dev/shm/jane_fastbits/${1:-nl_sim}
