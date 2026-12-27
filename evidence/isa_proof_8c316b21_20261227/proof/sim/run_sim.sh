#!/bin/bash
# 회로를 그대로 시뮬레이션해, tfn 이 누산기를 k 가 아니라 0 에서 시작하는 경우를 보이는 스크립트
# Usage: run_sim.sh OUTDIR      The one place where the manual had said something else than the circuit does (M09 in readings.tsv)
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../../.." && pwd)"
mkdir -p "$1"; OUT=$(realpath -m --relative-to="$ROOT" "$1"); SIM=$(realpath -m --relative-to="$ROOT" "$HERE"); cd "$ROOT"
iverilog -g2012 -s tb_tfn_start -o "$OUT/tb.vvp" $SIM/tb_tfn_start.v src/pe_core.v src/pe_hart_regs.v src/pe_rf.v src/pe_tickgen.v src/pe_pad.v
for p in m_after_the_start k_and_m_first; do
  python3 tools/peasm.py $SIM/$p.pe -o "$OUT/$p.hex" > "$OUT/$p.asm.txt" 2>&1
  (cd "$OUT" && vvp tb.vvp +hex=$p.hex) > "$OUT/$p.log"
  echo "$p: $(grep DONE "$OUT/$p.log")"
done
if grep -q "DONE: 6 of 10" "$OUT/m_after_the_start.log" && grep -q "DONE: 0 of 10" "$OUT/k_and_m_first.log"; then echo "SIM PASS (only with M written after the start: 6 of 10 ticks one clock early)"; else echo "SIM FAIL"; exit 1; fi
