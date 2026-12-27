#!/bin/bash
# 변이를 모두 넣은 그림자 칩의 라이브러리와, 그것을 붙인 cocotb 벤치(tb.v 사본)를 Verilator 로 짓는 스크립트
# usage: mk_shadow3.sh <cores> <repo copy> <schemata src> <work dir>     env: VENV, OSS, BENCHES="rtl ethpb wand"
set -eu
C=$1 R=$(realpath "$2") X=$(realpath "$3") W=$(realpath -m "$4") H=$(cd "$(dirname "$0")" && pwd)
export VERILATOR_ROOT="$OSS/share/verilator" PATH="$VENV:$OSS/bin:$PATH"
mkdir -p "$W"; M=$R/macro
V="$M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v $M/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v $M/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
for f in $(sed -n 's/^PROJECT_SOURCES = //p' "$R/test/Makefile"); do V="$V $X/$f"; done
W_="-Wno-fatal -Wno-lint -Wno-style"
[ -f "$W/obj_sh/Vsh__ALL.a" ] || taskset -c "$C" nice -n 19 verilator --cc --build -j 2 -O3 --x-assign fast --x-initial unique --noassert --no-timing $W_ -DFUNCTIONAL -DMUT_SEL=chip_sh.mut_sel \
  --prefix Vsh --top-module chip_sh -Mdir "$W/obj_sh" -CFLAGS "-O3" $V "$H/chip_sh.v" > "$W/sh.log" 2>&1 || { tail -20 "$W/sh.log"; exit 1; }
rm -rf "$W/repo"; mkdir -p "$W/repo"; cp -r "$R/test" "$W/repo/test"; for x in "$R"/*; do [ "$(basename "$x")" = test ] || ln -sfn "$x" "$W/repo/"; done
python3 - "$W/repo/test/tb.v" <<'PY'
import sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read()
i = t.rindex("endmodule")
t = t[:i] + '''  // open252: the shadow copies see the inputs of every edge
  import "DPI-C" context function void sh_step(input bit clk, input bit rst_n, input bit ena, input int ui, input int uio,
                                               input int uo, input int uioo, input int uioe, input longint t);
  always @(clk or rst_n) sh_step(clk, rst_n, ena, {24'd0, ui_in}, {24'd0, uio_in}, {24'd0, uo_out}, {24'd0, uio_out}, {24'd0, uio_oe}, $time);
''' + t[i:]
open(p, "w", encoding="utf-8").write(t)
PY

cd "$W/repo/test"
for b in ${BENCHES:-rtl}; do
  case $b in rtl) a="";; ethpb) a="ETH_PB=1";; wand) a="WAND=1";; esac
  taskset -c "$C" nice -n 19 make -j2 SIM=verilator FST= NODUMP=1 $a COCOTB_TEST_MODULES=test COCOTB_TEST_FILTER=test_none \
    EXTRA_ARGS="--timing -O3 -Wno-fatal -Wno-lint -Wno-style -CFLAGS -I$W/obj_sh $H/bank3.cpp $W/obj_sh/Vsh__ALL.a" "sim_build/$b/Vtop" > "$W/build_$b.log" 2>&1 || { tail -5 "$W/build_$b.log"; exit 1; }
  ls -la "sim_build/$b/Vtop"
done
