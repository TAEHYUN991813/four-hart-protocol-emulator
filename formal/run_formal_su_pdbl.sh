#!/bin/bash
# shift 장치(pe_pblock)의 lane 쌍 이중 변화 표지(pdbl)를 k-induction, BMC, cover 로 확인하고 심은 버그가 반례를 내는지 보는 스크립트
# Usage: run_formal_su_pdbl.sh [bmc_depth] [timeout_s]   (logs: ${FORMAL_LOGS:-logs}/su_pdbl_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-16}; TMO=${2:-3600}
L=${FORMAL_LOGS:-logs}/su_pdbl_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_pdbl_props.sv run_formal_su_pdbl.sh mutant_lib.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .sup.XXXX)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_su_pdbl_props.sv; prep -top pe_su_pdbl_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SUP_KIND $r (k-induction depth 4)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUP_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# reachability: the flag must be settable (a vacuous pass otherwise)
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$DEPTH" "$M/main.smt2" > "$L/main.cover.log" 2>&1
r=$(status "$L/main.cover.log"); echo "SUP_COVER $r (pdbl reached within $DEPTH)"; [ "$r" = PASS ] || fail=1
# planted bugs (bmc). The event itself (p_dbl) is the reference of the first property, so a
# change of its definition is not a bug here: test_su_pair_double_flag checks it (both lanes
# in one clock 1; one lane, then the other 1 or 2 clocks later 0).
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#    else if (p_dbl) pdbl <= 1'b1;#    else if (1'b0) pdbl <= 1'b1;
bmc#    else if (slnk_we \&\& wdata\[4\]) pdbl <= 1'b0;#    else if (slnk_we) pdbl <= 1'b0;
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUP_ALL PASS" || { echo "SUP_ALL FAIL"; exit 1; }
