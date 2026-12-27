#!/bin/bash
# 칩 회로를 Verilator 로 컴파일하고 함께 시뮬레이션의 공통 부분(iwsim.o)을 만들어 sim/build_lm 에(<second PC> 에서도 도는 명령어만 써서) 두는 스크립트(하네스 작성자가 씀)
# usage: bash sim/build_lm.sh [chip]     without "chip" only iwsim.o is compiled again (a few seconds), with it the chip too (about 1 minute)
# REPO=<repository of the chip>, CORES=<cpu list>
set -eu
cd "$(dirname "$0")"
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
REPO=${REPO:-$J/07_WT/c_director_20261227}; CORES=${CORES:-4,8,9}
OSS=/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; VR=$OSS/share/verilator
T=/dev/shm/jane_tmp/iw_lm_chip_build; P="taskset -c $CORES nice -n 19"
mkdir -p build_lm
if [ "${1:-}" = chip ] || [ ! -f build_lm/libVchip.a ]; then
  rm -rf "$T"; mkdir -p "$T"
  M=$REPO/macro
  SRC=$(python3 -I -c '
import re, sys
t = open(sys.argv[1]).read().split("source_files:")[1]
print(" ".join(sys.argv[2] + "/" + f for f in re.findall(r"^\s*-\s*\"?([^\"\s#]+)\"?", t, re.M) if not f.startswith("RM_")))' "$REPO/info.yaml" "$REPO/src")
  VERILATOR_ROOT=$VR PATH=$OSS/bin:$PATH $P verilator --cc --build -j 3 --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP \
    -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY --timescale 1ns/1ps --top-module tt_um_taehyun9999_protocol_emulator --prefix Vchip \
    -I"$REPO/src" -CFLAGS "-O3 -march=x86-64-v3 -std=c++17" --Mdir "$T/obj" $SRC \
    $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
    $M/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v > "$T/verilator.log" 2>&1 || { tail -20 "$T/verilator.log"; exit 1; }
  rm -rf build_lm/chip.new; mkdir build_lm/chip.new; cp "$T"/obj/*.h build_lm/chip.new/; cp "$T/obj/Vchip__ALL.a" build_lm/chip.new/libVchip.a; cp "$T/obj/libverilated.a" build_lm/chip.new/
  cp "$T/verilator.log" build_lm/verilator.log
  rm -rf build_lm/chip.old; [ ! -d build_lm/chip ] || mv build_lm/chip build_lm/chip.old; mv build_lm/chip.new build_lm/chip; rm -rf build_lm/chip.old
  (cd "$REPO" && git rev-parse HEAD 2>/dev/null; cd src && sha256sum *.v) > build_lm/chip/SOURCES
fi
$P g++ -std=c++17 -O2 -march=x86-64-v3 -Wall -Wextra -isystem build_lm/chip -isystem $VR/include -isystem $VR/include/vltstd -c -o build_lm/iwsim.o.new iwsim.cpp
mv build_lm/iwsim.o.new build_lm/iwsim.o
sha256sum iwsim.cpp arm.h arm2cpp.py ../board/pump_core.h > build_lm/HARNESS
echo "SIM_BUILD_PASS $(date '+%F %T')"
