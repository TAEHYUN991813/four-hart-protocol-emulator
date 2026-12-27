#!/bin/bash
# 변이를 모두 넣은 칩을 cocotb 벤치에 그대로 넣고 실행할 때 +MUT=<번호> 로 하나를 켜는 시뮬레이터를 짓는 스크립트 (0 = 원본)
# usage: mk_real.sh <cores> <repo copy> <schemata src> <work dir> [rtl|ethpb|wand ...]     env: VENV, OSS
set -eu
C=$1 R=$(realpath "$2") X=$(realpath "$3") W=$(realpath -m "$4"); shift 4
export VERILATOR_ROOT="$OSS/share/verilator" PATH="$VENV:$OSS/bin:$PATH"
rm -rf "$W/repo"; mkdir -p "$W/repo"; cp -r "$R/test" "$W/repo/test"
for x in "$R"/*; do case ${x##*/} in test|src) ;; *) ln -sfn "$x" "$W/repo/";; esac; done; ln -sfn "$X" "$W/repo/src"
python3 - "$W/repo/test/tb.v" <<'PY'
import sys
p = sys.argv[1]; t = open(p, encoding="utf-8").read()
i = t.rindex("endmodule")
t = t[:i] + '''  // open252: the number of the mutant that is on
  reg [8:0] mut_sel;
  initial if (!$value$plusargs("MUT=%d", mut_sel)) mut_sel = 9'd0;
''' + t[i:]
open(p, "w", encoding="utf-8").write(t)
PY
cd "$W/repo/test"
for b in "${@:-rtl}"; do
  case $b in rtl) a="";; ethpb) a="ETH_PB=1";; wand) a="WAND=1";; esac
  taskset -c "$C" nice -n 19 make -j2 SIM=verilator FST= NODUMP=1 $a COCOTB_TEST_MODULES=test COCOTB_TEST_FILTER=test_none \
    EXTRA_ARGS="--timing -O3 --x-initial unique -Wno-fatal -Wno-lint -Wno-style -DMUT_SEL=tb.mut_sel" "sim_build/$b/Vtop" > "$W/build_$b.log" 2>&1 || { tail -5 "$W/build_$b.log"; exit 1; }
  ls -la "sim_build/$b/Vtop"
done
