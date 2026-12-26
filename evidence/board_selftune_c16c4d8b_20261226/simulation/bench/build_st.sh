#!/bin/bash
# 자기 조정 SPI device 시험대(st_top.v, st_main.cpp)를 제출 RTL(src 8c316b21)로 Verilator 빌드하는 스크립트
# usage: build_st.sh            result: /dev/shm/jane_selftune/st_sim (static, so that it also runs on the PC for the sweeps)
set -eu
F=$(cd "$(dirname "$0")" && pwd); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; V=$J/07_WT/v4_demo_readme_director_20261225
[ "$(git --no-optional-locks -C $V rev-parse HEAD^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "src is not 8c316b21"; exit 2; }
[ -z "$(git --no-optional-locks -C $V status --short -- src)" ] || { echo "src has local changes"; exit 2; }
M=/dev/shm/jane_selftune/build; mkdir -p $M/rtl
SRC="project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v"
for s in $SRC; do cp $V/src/$s $M/rtl/; done
cp $V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $V/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $M/rtl/
cp $F/st_top.v $F/st_main.cpp $M/
OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; export VERILATOR_ROOT=$OSS/share/verilator PATH=$OSS/bin:$PATH
cd $M; echo "BUILD_START $(date "+%F %T")"
taskset -c 4 nice -n 19 verilator --cc --exe --build -j 1 --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY \
  --timescale 1ns/1ps --top-module st_top -CFLAGS "-O2 -std=c++17" -LDFLAGS "-static" --Mdir obj -o st_sim st_top.v $(for s in $SRC; do echo rtl/$s; done) rtl/RM_*.v st_main.cpp > build.log 2>&1 || { tail -30 build.log; exit 1; }
cp -f obj/st_sim /dev/shm/jane_selftune/st_sim.new && mv -f /dev/shm/jane_selftune/st_sim.new /dev/shm/jane_selftune/st_sim
echo "BUILD_END $(date "+%F %T")"; ls -la /dev/shm/jane_selftune/st_sim
