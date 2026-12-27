#!/bin/bash
# 칩 회로를 Verilator 로 컴파일하고 수신기 모형이 든 시뮬레이션 프로그램 um_vl 을 만드는 스크립트
# usage: bash sim/build.sh [chip]     without "chip" only um_vl is compiled again (some seconds), with it the circuit too (some minutes)
# REPO=<repository of the chip>, CORES=<cpu list>
set -eu
cd "$(dirname "$0")"
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
REPO=${REPO:-$J/07_WT/c_director_20261227}; CORES=${CORES:-9}
OSS=/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; VR=$OSS/share/verilator
T=/dev/shm/jane_tmp/um/chip_build; P="taskset -c $CORES nice -n 19"
mkdir -p build
if [ "${1:-}" = chip ] || [ ! -f build/chip/libVchip.a ]; then
  rm -rf "$T"; mkdir -p "$T"
  M=$REPO/macro
  SRC=$(python3 -I -c '
import re, sys
t = open(sys.argv[1]).read().split("source_files:")[1]
print(" ".join(sys.argv[2] + "/" + f for f in re.findall(r"^\s*-\s*\"?([^\"\s#]+)\"?", t, re.M) if not f.startswith("RM_")))' "$REPO/info.yaml" "$REPO/src")
  VERILATOR_ROOT=$VR PATH=$OSS/bin:$PATH $P verilator --cc --build -j 1 --no-timing -O3 --x-assign 0 --x-initial 0 -DFUNCTIONAL -DNODUMP \
    -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY --timescale 1ns/1ps --top-module tt_um_taehyun9999_protocol_emulator --prefix Vchip \
    -I"$REPO/src" -CFLAGS "-O3 -march=native -std=c++17" --Mdir "$T/obj" $SRC \
    $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
    $M/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v > "$T/verilator.log" 2>&1 || { tail -20 "$T/verilator.log"; exit 1; }
  rm -rf build/chip.new; mkdir build/chip.new; cp "$T"/obj/*.h build/chip.new/; cp "$T/obj/Vchip__ALL.a" build/chip.new/libVchip.a; cp "$T/obj/libverilated.a" build/chip.new/
  (cd "$REPO" && git rev-parse HEAD:src; cd src && sha256sum *.v) > build/chip.new/SOURCES
  rm -rf build/chip; mv build/chip.new build/chip
  echo "CHIP_BUILT src tree $(head -1 build/chip/SOURCES) $(date '+%F %T')"
fi
[ "${1:-}" = chiponly ] && exit 0
$P g++ -std=c++17 -O2 -march=native -Wall -Wextra -isystem build/chip -isystem $VR/include -isystem $VR/include/vltstd -o build/um_vl.new um_vl.cpp build/chip/libVchip.a build/chip/libverilated.a -pthread -latomic
mv build/um_vl.new build/um_vl
echo "SIM_BUILD_PASS $(date '+%F %T')"
