#!/bin/bash
# G474 이미지의 기계어를 C++ 로 옮겨 칩 회로(Verilator)와 묶어 함께 시뮬레이션 프로그램 dapsim 을 만드는 스크립트
# usage: bash sim/build.sh [<output, default <tmp>/dap/s/dapsim>]       CHIP=<folder with Vchip.h, libVchip.a>, CORES=<cpu list>
set -eu
cd "$(dirname "$0")"
OUT=${1:-<tmp>/dap/s/dapsim}; CORES=${CORES:-8}; P="taskset -c $CORES nice -n 19"
CHIP=${CHIP:-$(cd ../../board_inv_wires_director_20261227/sim/build/chip && pwd)}
VR=${VR:?the folder share/verilator of the Verilator that built the chip}
T=$(dirname "$OUT"); mkdir -p "$T"
[ -f ../g474/build/dap_flash.elf ] || { echo "SIM_BUILD_FAIL no g474/build/dap_flash.elf"; exit 1; }
$P python3 -I arm2cpp.py ../g474/build/dap_flash.elf "$T/partner.cpp"
$P g++ -std=c++17 -O1 -w -I. -c -o "$T/partner.o" "$T/partner.cpp"
$P g++ -std=c++17 -O2 -march=native -Wall -Wextra -isystem "$CHIP" -isystem "$VR/include" -isystem "$VR/include/vltstd" -I. -c -o "$T/dapsim.o" dapsim.cpp
$P g++ -o "$OUT" "$T/partner.o" "$T/dapsim.o" "$CHIP/libVchip.a" "$CHIP/libverilated.a" -pthread -latomic
echo "SIM_BUILD_PASS $(date '+%F %T')"
