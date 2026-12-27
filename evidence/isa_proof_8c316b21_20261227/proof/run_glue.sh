#!/bin/bash
# 칩 전체를 읽어 증명 틀의 연결식 사본(isa_world.vh)이 project.v 와 같은지 증명하는 스크립트
# Usage: run_glue.sh OUTDIR     SRC: folder of the circuit; TOP: another project.v (a planted mistake)
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../.." && pwd)"
rel() { realpath -m --relative-to="$ROOT" "$1"; }
SRC=$(rel "${SRC:-$ROOT/src}"); TOP=$(rel "${TOP:-$ROOT/$SRC/project.v}"); mkdir -p "$1"; OUT=$(rel "$1"); PROOF=$(rel "$HERE")
cd "$ROOT"
CHIP=$(sed -n 's/^module \([A-Za-z0-9_]*\).*/\1/p' "$TOP" | head -1)
FILES=$(ls "$SRC"/pe_*.v "$SRC"/RM_*.v)
{
  echo "read_verilog $(echo $FILES)"
  echo "read_verilog $TOP"
  echo "read_verilog -formal -sv -I $PROOF -D CHIP=$CHIP $PROOF/glue_proof.sv"
  echo "hierarchy -check -top glue_proof"
  echo "select -assert-count 2 t:pe_core"                      # both cores are the same module with the same parameter
  echo "proc"
  echo "flatten"
  echo "cutpoint -blackbox"                                    # what an SRAM macro gives is free
  echo "cd glue_proof"
  sed -n 's|.*// probe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' "$PROOF/glue_proof.sv"
  echo "cd .."
  echo "async2sync"
  echo "opt -full -keepdc"
  echo "memory_map"
  echo "dffunmap"
  echo "opt_clean -purge"
  echo "stat"
  echo "write_smt2 -wires $OUT/glue.smt2"
} > "$OUT/glue.ys"
yosys -l "$OUT/glue.yosys.log" "$OUT/glue.ys" > /dev/null
yosys-smtbmc -s bitwuzla --noprogress --presat --keep-going -t 1 "$OUT/glue.smt2" > "$OUT/glue.log" 2>&1 || true
failed=$(grep -o "Assert failed in glue_proof: [A-Za-z0-9_]*" "$OUT/glue.log" | sed 's/.*: //' | sort -u | tr '\n' ' ')
if grep -q "Status: PASSED" "$OUT/glue.log"; then echo "GLUE PASS (18 comparisons, both cores)"; else echo "GLUE FAIL $failed"; exit 1; fi
