#!/bin/bash
# 래퍼(비트에 들어가는 최상위 그대로), 칩 회로, 직렬 변환기 모형을 Verilator 로 한 프로그램 websim 으로 만드는 스크립트(한 번 돌려 본 기록으로 다시 최적화)
# usage: bash sim/build.sh <repository> <wrapper rtl folder> <build folder>
# environment: CORES=<cpu list>, OSS=<folder of an oss-cad-suite with Verilator 5>, WARM=<python program that uses the first build for some seconds>
set -eu
S=$(cd "$(dirname "$0")" && pwd); N=$1; RTL=$2; B=$3; P="taskset -c ${CORES:-7} nice -n 19"; M=$N/macro; mkdir -p "$B"
OSS=${OSS:-/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite}; export VERILATOR_ROOT=$OSS/share/verilator
rm -rf "$B/obj"
PATH=$OSS/bin:$PATH $P verilator --cc --exe --no-timing -O3 --x-assign fast --x-initial fast --noassert -Wno-fatal -Wno-lint -Wno-style -Wno-UNOPTFLAT -Wno-MULTIDRIVEN -DSYNTHESIS -DFUNCTIONAL \
  --top-module tb_web -I"$N/src" --Mdir "$B/obj" -CFLAGS "-O3 -march=native -std=c++17" \
  $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
  $M/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v $(ls "$N"/src/*.v | grep -v RM_IHPSG13) "$RTL"/*.v "$S/stubs.v" "$S/tb_web.v" "$S/websim.cpp" > "$B/vl.log" 2>&1 || { tail -20 "$B/vl.log"; exit 2; }
mk() { $P make -C "$B/obj" -f Vtb_web.mk OPT_FAST="-O3 -march=native $1" OPT_SLOW="-O1 $1" OPT_GLOBAL="-O2 $1" LDFLAGS="$1" Vtb_web > "$B/make.log" 2>&1 || { grep -m10 -i error "$B/make.log"; exit 3; }; cp "$B/obj/Vtb_web" "$B/websim"; }
if [ -n "${WARM:-}" ]; then
  mk "-fprofile-generate -fprofile-update=single"; $P python3 "$WARM" "$B/websim"; rm -f "$B"/obj/*.o "$B"/obj/*.a "$B/obj/Vtb_web"; mk "-fprofile-use -fprofile-correction -Wno-missing-profile"
else mk ""; fi
(cd "$N/src" && sha256sum *.v; cd "$RTL" && sha256sum *.v; cd "$S" && sha256sum tb_web.v stubs.v websim.cpp) > "$B/SOURCES"
echo "BUILD_WEBSIM PASS $B/websim $(date '+%F %T')"
