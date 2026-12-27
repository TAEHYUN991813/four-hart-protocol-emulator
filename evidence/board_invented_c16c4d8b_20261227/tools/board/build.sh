#!/bin/bash
# 보드의 ARM 프로세서에서 돌 pump 를 정적으로 빌드하는 스크립트(같은 소스는 늘 같은 파일이 됨)
# usage: bash board/build.sh [output file, default board/build/pump]        last line PUMP_BUILD_PASS <sha256> or PUMP_BUILD_FAIL
set -u
cd "$(dirname "$0")"; OUT=${1:-build/pump}; mkdir -p "$(dirname "$OUT")"
A=${AARCH64_GCC:-/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux/bin/aarch64-linux-gnu-gcc}
taskset -c 4,8,9 nice -n 19 "$A" -std=gnu11 -O2 -static -Wall -Wextra -Werror -Wl,--build-id=none -s -o "$OUT" pump.c || { echo PUMP_BUILD_FAIL; exit 1; }
file "$OUT" | command grep -q "ARM aarch64.*statically linked" || { echo "PUMP_BUILD_FAIL not a static ARM64 program"; exit 1; }
echo "PUMP_BUILD_PASS $(sha256sum < "$OUT" | cut -c1-64)"
