#!/bin/bash
# pelper 읽기열이 어긋난 값을 주지 않음(pe_pel)과 코어가 잇단 pelper 를 두 clock 마다 실행함(pe_core)을 k-induction 과 BMC 로 증명하고, 대조 3개와 심은 버그 3개가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_pelper.sh [bmc_depth=24] [timeout_s=600]   (logs: formal/logs/pelper_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-600}
# FORMAL_LOGS: another folder for the logs (as in run_formal_pel.sh)
L=${FORMAL_LOGS:-logs}/pelper_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_pelper_props.sv run_formal_pelper.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pelper.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
CORE="../src/pe_rf.v ../src/pe_hart_regs.v ../src/pe_tickgen.v ../src/pe_pad.v"
smt() {  # $1 top, $2 pe_pel or pe_core with its other sources, $3 tag, $4 defines  -> $M/$3.smt2
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $4 $2; read_verilog -formal -sv $4 pe_pelper_props.sv; prep -top $1; flatten; async2sync; dffunmap; memory_map; opt_clean; write_smt2 -wires $M/$3.smt2" > "$L/$3.yosys.log" 2>&1
}
kind() { timeout "$TMO" "$SMTBMC" -s z3 -i -t 14 "$M/$1.smt2" > "$L/$1.kind.log" 2>&1; }
bmc() { timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$2" "$M/$1.smt2" > "$L/$1.bmc.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
# 1. The two proofs: k-induction (unbounded) and BMC from reset (base case, larger bound; 14
#    clocks for the core, whose deeper steps take minutes).
for t in "per ../src/pe_pel.v" "core $CORE ../src/pe_core.v"; do
  n=${t%% *}
  smt "pe_pelper_${n}_props" "${t#* }" "$n" "" || { echo "YOSYS_ERR $n"; cat "$L/$n.yosys.log"; exit 1; }
  kind "$n"; r=$(status "$L/$n.kind.log"); echo "PELPER_KIND $n $r ($(grep -o 'induction in step [0-9]*' "$L/$n.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
  d=$DEPTH; [ "$n" = core ] && d=14
  bmc "$n" "$d"; r=$(status "$L/$n.bmc.log"); echo "PELPER_BMC $n $r depth=$d"; [ "$r" = PASS ] || fail=1
done
# 2. Controls from reset: the claim must fail without the comparison of the integers, with
#    reads six clocks apart, and with reference edges closer than 8 clocks.
for c in "nocmp -DNO_COMPARE" "step6 -DSTEP=6" "anyedge -DANY_EDGE"; do
  n=${c%% *}
  smt pe_pelper_per_props ../src/pe_pel.v "$n" "${c#* }"; bmc "$n" 40
  r=$(status "$L/$n.bmc.log"); [ "$r" = FAIL ] && echo "CONTROL $n PASS (counterexample, as intended)" || { echo "CONTROL $n FAIL ($r)"; fail=1; }
done
# ... and the three pelper words of the core proof must be reachable.
smt pe_pelper_core_props "$CORE ../src/pe_core.v" reach -DREACH; bmc reach "$DEPTH"
r=$(status "$L/reach.bmc.log"); [ "$r" = FAIL ] && echo "CONTROL reach PASS (the words are executed)" || { echo "CONTROL reach FAIL ($r)"; fail=1; }
# 3. Planted bugs, by k-induction: the estimate changes outside a reference edge; a pelper
#    waits while a launch is pending; the byte select of the read comes from rd.
mut() {  # $1 number, $2 per or core, $3 file, $4 other sources, $5 sed script, $6 description
  mut_apply "$1" "../src/$3" "$M/m$1.v" "$5" || return 1
  smt "pe_pelper_${2}_props" "$4 $M/m$1.v" "m$1" ""; kind "m$1"
  mut_verdict "$1" "$M/m$1.smt2" "$L/m$1.kind.log" k-induction "$6"
}
mut 1 per pe_pel.v "" 's/^      if (edge_hit) begin$/      if (edge_hit || arm) begin/' "the estimate also changes at an arm" || fail=1
mut 2 core pe_core.v "$CORE" 's/rf_wdata = dly_rdata;/rf_wdata = dly_rdata; if (pel_busy) pc_d = pc_q;/' "pelper waits for the launcher" || fail=1
mut 3 core pe_core.v "$CORE" 's/assign dly_sel  = ins\[2:0\];/assign dly_sel  = ins[10:8];/' "byte select from rd" || fail=1
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "PELPER_ALL PASS" || { echo "PELPER_ALL FAIL"; exit 1; }
