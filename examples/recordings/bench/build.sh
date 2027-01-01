#!/bin/bash
# 변화를 세는 도구와, 제출 회로(src/)에 녹음을 트는 시험대를 실행 파일로 만드는 스크립트
# SPDX-License-Identifier: Apache-2.0
# usage: examples/recordings/bench/build.sh [output folder]     needs Verilator 5 and a C++ compiler
set -eu
B=$(cd "$(dirname "$0")" && pwd); R=$(cd "$B/../../.." && pwd); O=${1:-$B/build}; mkdir -p "$O"
g++ -O2 -std=c++17 -o "$O/changes" "$B/changes.cpp"
M=$R/macro/RM_IHPSG13_1P
S=$(sed -n '/source_files:/,/^[^ ]/s/^ *- *"\([^"]*\.v\)".*/\1/p' "$R/info.yaml" | grep -v '^RM_')   # the memories of src/ are empty shells; macro/ has their models
[ -n "$S" ] || { echo "no source files in info.yaml"; exit 2; }
cd "$O"
verilator --cc --exe --no-timing -O3 --output-split 0 --x-assign 0 --x-initial 0 -DFUNCTIONAL -Wno-fatal -Wno-lint -Wno-style -Wno-STMTDLY \
  --timescale 1ns/1ps --top-module top -CFLAGS "-O2 -march=native -std=c++17" --Mdir obj -o play "$R/examples/by_ear/bench/top.v" $(for s in $S; do echo "$R/src/$s"; done) \
  "${M}_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v" \
  "${M}_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v" "${M}_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v" "$B/main.cpp" > verilate.log 2>&1 || { tail -20 verilate.log; exit 1; }
make -C obj -f Vtop.mk -j "${JOBS:-2}" OPT_FAST="-O2 -march=native" play > make.log 2>&1 || { tail -20 make.log; exit 1; }
cp obj/play . && echo "built $O/play"
