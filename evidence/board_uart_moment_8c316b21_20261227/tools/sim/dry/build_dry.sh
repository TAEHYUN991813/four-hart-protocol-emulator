#!/bin/bash
# 마른 시험의 시뮬레이터 둘(벤치 비트 + G474 프로그램, 변환기 비트 + FT4232H 모형)을 Verilator 와 g++ 로 만드는 스크립트
# usage: bash sim/dry/build_dry.sh          results build/dry_g474 and build/dry_conv     CORES=<cpu list>, REPO=<repository of the chip>, FAST=1: the circuit is not compiled again
set -eu
cd "$(dirname "$0")"
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
REPO=${REPO:-$J/07_WT/c_director_20261227}; CORES=${CORES:-9}; M=$REPO/macro
OSS=/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite; VR=$OSS/share/verilator
T=/dev/shm/jane_tmp/um/dry_build; P="taskset -c $CORES nice -n 19"; mkdir -p build "$T"
[ "$(cd "$REPO" && git rev-parse HEAD:src | cut -c1-8)" = 8c316b21 ] || { echo "DRY_BUILD_FAIL src is not 8c316b21"; exit 1; }
# the microcontroller's program for the PC: every register access goes to the model. Nothing else is changed
native() { sed -e 's/(\*(volatile uint32_t \*)(\(.*\)))/(Reg(\1))/' -e 's/(void)\([A-Z][A-Z0-9_]*\);/(void)(uint32_t)\1;/g' -e 's/^int main(void)/static int fw_main(void)/' "$1" > "$T/native/$2"; }
mkdir -p "$T/native"; for f in console.h console_g474.h console_text.h; do native ../../g474/$f $f; done; native ../../g474/uart_echo_moment.c uart_echo_native.inc
n=$(cat "$T"/native/* | /usr/bin/grep -c 'Reg(' || true); [ "$n" = 2 ] && ! /usr/bin/grep -q 'volatile' "$T"/native/* || { echo "DRY_BUILD_FAIL $n register macros changed, 2 expected"; exit 1; }
one() {   # one <g474|conv> <top> <wrapper folder> <shell> <define>
  [ -n "${FAST:-}" ] && [ -f "$T/$1/obj/Vdut__ALL.a" ] || { rm -rf "$T/$1"; mkdir -p "$T/$1"
  VERILATOR_ROOT=$VR PATH=$OSS/bin:$PATH $P verilator --cc --build -j 1 --no-timing -O3 --x-assign fast --x-initial fast --noassert -DSYNTHESIS -DFUNCTIONAL -DNODUMP -Wno-fatal -Wno-lint -Wno-style -Wno-UNOPTFLAT -Wno-MULTIDRIVEN -Wno-STMTDLY \
    --timescale 1ns/1ps --top-module "$2" --prefix Vdut -I"$REPO/src" -CFLAGS "-O3 -march=native -std=c++17" --Mdir "$T/$1/obj" \
    $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
    $M/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $(ls "$REPO"/src/*.v | /usr/bin/grep -v RM_IHPSG13) "$3"/*.v stubs.v "$4" > "$T/$1/verilator.log" 2>&1 || { tail -20 "$T/$1/verilator.log"; exit 1; }; }
  $P g++ -std=c++17 -O2 -march=native -Wall -Wextra $5 -isystem "$T/$1/obj" -isystem "$VR/include" -isystem "$VR/include/vltstd" -I. -I"$T/native" -o build/dry_$1.new um_dry.cpp "$T/$1/obj/Vdut__ALL.a" "$T/$1/obj/libverilated.a" -pthread -latomic
  mv build/dry_$1.new build/dry_$1; echo "DRY_BUILT $1 $(date '+%F %T')"
}
W=$J/02_FPGA_BUILD
case ${1:-all} in g474|all) one g474 tb_bench $W/zcu104_demo_v4k3b_8c316b21_y03/source_scratch/zcu104_demo/rtl tb_bench.v -DBENCH;; esac
case ${1:-all} in conv|all) one conv tb_uart $W/zcu104_demo_v4parts_8c316b21_y03_20261227/uart/source_scratch/zcu104_demo/rtl tb_uart.v "";; esac
echo DRY_BUILD_PASS
