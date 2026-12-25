#!/bin/bash
# 분수 tick 생성기(pe_tickgen)의 성질을 k-induction 과 BMC 로 증명하고, 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_tickgen.sh [bmc_depth] [timeout_s]   (logs: formal/logs/tickgen_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-1800}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/tickgen_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_tickgen_props.sv run_formal_tickgen.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .tg.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_tickgen source, $2 tag, $3 extra defines
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_tickgen_props.sv; prep -top pe_tickgen_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_tickgen.v "$M/pe_tickgen.v"
# 1. k-induction: unbounded proof of properties 1 to 4 (base case in 2).
smt "$M/pe_tickgen.v" main "" || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "TG_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. BMC from reset, properties 1 to 4.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "TG_BMC $r depth=$DEPTH (properties 1 to 4)"; [ "$r" = PASS ] || fail=1
# 3. BMC from reset with property 5 (N <= 3, k and M <= 5): M periods = M N + k clocks.
smt "$M/pe_tickgen.v" bres "-DBRES_PROPS"
timeout "$TMO" "$SMTBMC" -s z3 --presat -t 30 "$M/bres.smt2" > "$L/bres.bmc.log" 2>&1
r=$(status "$L/bres.bmc.log"); echo "TG_BMC_BRES $r depth=30 (property 5)"; [ "$r" = PASS ] || fail=1
# 4. Planted bugs: each must give a counterexample from reset (BMC) or break the induction.
i=0
while IFS='@' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_tickgen.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  case $mode in
    kind) smt "$M/m$i.v" "m$i" ""; timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/m$i.smt2" > "$L/m$i.log" 2>&1 ;;
    bmc)  smt "$M/m$i.v" "m$i" ""; timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1 ;;
    bres) smt "$M/m$i.v" "m$i" "-DBRES_PROPS"; timeout "$TMO" "$SMTBMC" -s z3 --presat -t 30 "$M/m$i.smt2" > "$L/m$i.log" 2>&1 ;;
  esac
  r=$(status "$L/m$i.log"); at=$(grep -o "Assert failed in [^ ]*: [^ ]*" "$L/m$i.log" | head -1)
  st=$( [ "$mode" = kind ] && echo "induction" || grep -o "Checking assertions in step [0-9]*" "$L/m$i.log" | tail -1)
  [ "$r" = FAIL ] && echo "MUTANT $i caught ($mode, $st; $at): $from" || { echo "MUTANT $i SURVIVED ($r): $from"; fail=1; }
done <<'LIST'
bmc@cnt  <= n;@cnt  <= n - 16'd1;
bmc@last <= (cnt == 16'd2);@last <= (cnt == 16'd3);
bmc@assign tick  = on \&\& run \&\& last \&\& !xc;@assign tick  = on \&\& last \&\& !xc;
bmc@if (run \&\& on) begin@if (on) begin
bmc@if (pend) late <= 1'b1;@if (1'b0) late <= 1'b1;
bmc@^        pend <= 1'b0;$@        pend <= pend;
bmc@pend <= tick;@pend <= 1'b0;
bmc@assign ready = pend || !on;@assign ready = pend;
bmc@if (fon) acc <= f_c ? f_sub\[11:0\] : f_add\[11:0\];@if (fon) acc <= f_add[11:0];
bres@xc   <= f_c;@xc   <= 1'b0;
bres@acc  <= fon ? k : 12'd0;@acc  <= 12'd0;
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "TG_ALL PASS" || { echo "TG_ALL FAIL"; exit 1; }
