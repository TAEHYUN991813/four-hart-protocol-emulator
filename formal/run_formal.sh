#!/bin/bash
# pe_fifo 속성을 Yosys 내장 SAT로 24 Clock 한정 증명하고, 일부러 틀린 도달 주장이 반례를 내는지 확인하는 스크립트
# Usage: run_formal.sh [yosys]   (default: $YOSYS, else yowasp-yosys on PATH)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
python3 src_stamp.py ../src pe_fifo_props.sv run_formal.sh  # what this run reads (src tree, md5), first lines of the output
Y=${1:-${YOSYS:-yowasp-yosys}}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$Y"  # Yosys 0.55 of the logged runs
DEPTH=24
check() {
  "$Y" -p "read_verilog -formal $1 ${2:-../src/pe_fifo.v} pe_fifo_props.sv; prep -top pe_fifo_props; flatten; async2sync; dffunmap; opt_clean; sat -tempinduct -prove-asserts -set-assumes -set-init-undef -set-def-inputs -seq 1 -maxsteps $DEPTH" 2>&1
}
P=$(check "")
if echo "$P" | grep -q "model found for base case"; then echo "FIFO_BMC FAIL"; exit 1; fi
# -tempinduct stops before DEPTH when an induction step holds: that proof has no depth bound
# (since the area reduction of pe_fifo it holds at step 7).
if echo "$P" | grep -q "Induction step proven: SUCCESS"; then
  k=$(echo "$P" | grep -o "induction step [0-9]*" | tail -1 | grep -o "[0-9]*$")
  echo "FIFO_PROOF PASS (induction step proven at step $k: all asserts hold from reset, no depth bound)"
elif echo "$P" | grep -q "Base case for induction length $DEPTH proven"; then
  echo "FIFO_BMC PASS depth=$DEPTH (all asserts hold for $DEPTH clocks from reset)"
else
  echo "FIFO_BMC ERROR"; exit 2
fi
R=$(check "-D REACH")
echo "$R" | grep -q "model found for base case" || { echo "FIFO_REACH FAIL (no fill-then-drain trace: proof may be vacuous)"; exit 1; }
echo "FIFO_REACH PASS (fill-then-drain trace found, as intended)"
# Mutants: each planted bug must make the proof fail.
M=$(mktemp -d -p . .mut.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
i=0; bad=0
while IFS='|' read -r from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_fifo.v "$M/m$i.v" "s/$from/$to/" || { bad=1; continue; }
  if check "" "$M/m$i.v" | grep -q "model found for base case"; then echo "MUTANT $i caught"; else echo "MUTANT $i SURVIVED"; bad=1; fi
done <<'LIST'
assign full  = full_q;|assign full  = (count == 3'd3);
if (do_pop) rptr <= rptr + 2'd1;|if (do_pop) rptr <= rptr + 2'd2;
wire do_push = push \&\& !full;|wire do_push = push;
2'd1: mem1 <= din;|2'd1: mem2 <= din;
LIST
rm -r "$M"
[ $bad -eq 0 ] && echo "FIFO_MUTANTS PASS ($i caught)" || { echo "FIFO_MUTANTS FAIL"; exit 1; }
