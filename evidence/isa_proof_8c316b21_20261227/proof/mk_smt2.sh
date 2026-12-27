#!/bin/bash
# 회로와 모델과 증명 틀을 읽어 풀이기에 줄 SMT2 파일 하나를 만드는 스크립트
# Usage: mk_smt2.sh OUT.smt2 HART OPS RUNS [-D macro ...]
#   SRC    folder of the circuit (default: src/ of this repository); CORE: another pe_core.v (a planted mistake)
#   MODEL  the model (default: model/isa_step.v as its author wrote it; run_all.sh gives the copy with the readings)
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../.." && pwd)"
OUT=$1 HART=$2 OPS=$3 RUNS=$4; shift 4
# all names relative to the root of the repository: Yosys runs there and looks for an include file first in that folder
rel() { realpath -m --relative-to="$ROOT" "$1"; }
SRC=$(rel "${SRC:-$ROOT/src}"); CORE=$(rel "${CORE:-$ROOT/$SRC/pe_core.v}")
MODEL=$(rel "${MODEL:-$HERE/../model/isa_step.v}"); OUT=$(rel "$OUT"); PROOF=$(rel "$HERE")
cd "$ROOT"
YS="${OUT%.smt2}.ys"
{
  # the circuit is read as it is for synthesis: without -formal, so its observation ports for older proofs are off
  echo "read_verilog $SRC/pe_rf.v $SRC/pe_hart_regs.v $SRC/pe_tickgen.v $SRC/pe_pad.v $CORE"
  echo "read_verilog $MODEL"
  echo "read_verilog -formal -sv -I $PROOF -D P_HART=$HART -D P_OPS=$OPS -D P_RUNS=$RUNS $* $PROOF/isa_proof.sv"
  echo "hierarchy -check -top isa_proof"
  echo "proc"
  echo "flatten"
  echo "cd isa_proof"
  sed -n 's|.*// probe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' "$PROOF/isa_state.vh"
  echo "cd .."
  echo "check"
  echo "async2sync"
  echo "opt -full -keepdc"
  echo "memory_map"
  echo "dffunmap"
  echo "opt_clean"
  echo "stat"
  echo "write_smt2 -wires $OUT"
} > "$YS"
yosys -l "${OUT%.smt2}.yosys.log" "$YS" > /dev/null
