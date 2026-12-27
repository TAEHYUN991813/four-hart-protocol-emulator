#!/bin/bash
# 제출 RTL(src 8c316b21)과 시험대로 시뮬레이터 둘(st_sim: 빠른 시험대, st_g474: 진짜 호스트 프로그램 원본)을 코어 1 에서 만드는 스크립트
# usage: build_sim.sh main     compile only the bench (st_main.cpp), with the objects that are there already
#        build_sim.sh host     compile the source of the real host program for the PC, with the register model st_g474.cpp
#        build_sim.sh all      everything from the submitted Verilog: Verilator, every C++ file, both programs (about 5 minutes)
# results: /dev/shm/jane_tmp/spi_phase/st_sim and st_g474. One compiler at a time, nice 19, at most 6 GB.
set -eu; ulimit -v 6000000
W=$(cd "$(dirname "$0")" && pwd); J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; V=$J/07_WT/c_director_20261227; M=/dev/shm/jane_tmp/spi_phase; mkdir -p $M/obj
OSS=$J/../61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; VI=$OSS/share/verilator/include; RUN="taskset -c 1 nice -n 19"
FL="-std=c++17 -I$M/obj -I$VI -I$VI/vltstd -DVERILATOR=1 -DVM_COVERAGE=0 -DVM_SC=0 -DVM_TIMING=0 -DVM_TRACE=0 -DVM_TRACE_FST=0 -DVM_TRACE_VCD=0 -DVM_TRACE_SAIF=0 -faligned-new -fcf-protection=none -Wno-bool-operation"
link() { $RUN g++ -static $2 -o $M/$1.new $3 $M/obj/Vst_top*.o $M/obj/verilated.o $M/obj/verilated_threads.o -Wl,--whole-archive -lpthread -Wl,--no-whole-archive; mv -f $M/$1.new $M/$1; ls -la $M/$1; }
main() { $RUN g++ -O2 $FL -c -o $M/st_main.o $W/st_main.cpp; link st_sim "" $M/st_main.o; }
host() {   # three lines of the host program are replaced, all by sed: a register access becomes a call of mock_reg, the ARM instruction dsb goes away
  sed -e 's|^#define REG(a) .*|volatile uint32_t *mock_reg(uint32_t a);\n#define REG(a) (*mock_reg(a))|' -e 's|__asm volatile("dsb" ::: "memory")|__asm volatile("" ::: "memory")|' $W/../g474/main_phase.c > $M/host_fw.c
  [ "$(diff $W/../g474/main_phase.c $M/host_fw.c | grep -c '^<')" = 3 ] || { echo "BUILD_FAIL: the replacements did not hit exactly three lines"; exit 1; }
  $RUN gcc -O2 -fno-pie -fno-strict-aliasing -Dmain=fw_main -Wno-pointer-to-int-cast -Wno-int-to-pointer-cast -c -o $M/host_fw.o $M/host_fw.c
  $RUN g++ -O2 -fno-pie $FL -Wno-unused-function -I$W -c -o $M/st_g474.o $W/st_g474.cpp; link st_g474 -no-pie "$M/st_g474.o $M/host_fw.o"; }
all() {
  [ "$(git --no-optional-locks -C $V rev-parse HEAD^{tree}:src)" = 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e ] || { echo "BUILD_FAIL: src is not 8c316b21"; exit 2; }
  [ -z "$(git --no-optional-locks -C $V status --short -- src macro)" ] || { echo "BUILD_FAIL: src has local changes"; exit 2; }
  local s SRC="project.v pe_core.v pe_pad.v pe_tickgen.v pe_hart_regs.v pe_ffmem.v pe_rf.v pe_shm.v pe_progmem.v pe_progmem1k.v pe_fifo.v pe_capture.v pe_hostif.v pe_pel.v pe_dly.v pe_dbg.v pe_mbist.v pe_mbist_col.v pe_pblock.v pe_pulse.v pe_frule.v pe_sym.v"
  local P=$V/macro/RM_IHPSG13_1P_512x16_c2_bm_bist L=$V/macro/RM_IHPSG13_1P_1024x16_c2_bm_bist
  rm -rf $M/obj; ( cd $V/src; export VERILATOR_ROOT=$OSS/share/verilator PATH=$OSS/bin:$PATH
    $RUN verilator --cc --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY --timescale 1ns/1ps --top-module st_top --Mdir $M/obj \
      $W/st_top.v $SRC $P/RM_IHPSG13_1P_core_behavioral_bm_bist.v $P/RM_IHPSG13_1P_512x16_c2_bm_bist.v $L/RM_IHPSG13_1P_1024x16_c2_bm_bist.v ) > $M/verilator.log 2>&1 || { tail -20 $M/verilator.log; exit 1; }
  for s in $M/obj/Vst_top*.cpp $VI/verilated.cpp $VI/verilated_threads.cpp; do case $s in *vm_classes*) continue ;; *Slow*) o=-O1 ;; *) o=-O2 ;; esac
    $RUN g++ $o $FL -c -o $M/obj/$(basename ${s%.cpp}).o $s; done; main; host; }
date "+%F %T build $1"; $1; date "+%F %T build $1 done"
