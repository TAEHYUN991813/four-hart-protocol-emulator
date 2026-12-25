#!/bin/bash
# shift 장치(pe_pblock)의 rbstop + pair_tx 불변식을 k-induction, BMC, cover 로 확인하고 경로별 가드를 뺀 변이가 반례를 내는지 보는 스크립트
# Usage: run_formal_su_rbp.sh [bmc_depth] [timeout_s]   (logs: ${FORMAL_LOGS:-logs}/su_rbp_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-12}; TMO=${2:-3600}
L=${FORMAL_LOGS:-logs}/su_rbp_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_rbp_props.sv run_formal_su_rbp.sh mutant_lib.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .rbp.XXXX)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_su_rbp_props.sv; prep -top pe_su_rbp_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main "" || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
smt "$M/pe_pblock.v" cov "-DCOVERS" || { echo YOSYS_ERR; cat "$L/cov.yosys.log"; exit 1; }
# unbounded: k-induction of !(rbstop && pair_tx)
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SURB_KIND $r (k-induction depth 4)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SURB_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# reachability: each refusal and each setting alone (against a vacuous pass)
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$DEPTH" "$M/cov.smt2" > "$L/cov.cover.log" 2>&1
r=$(status "$L/cov.cover.log"); echo "SURB_COVER $r (refusals by CLKC, SLNK, CTRL and rbstop, pair_tx reached within $DEPTH)"; [ "$r" = PASS ] || fail=1
# planted bugs, one guard each: without it that path reaches the forbidden pair (bmc)
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i" ""
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#  wire rbp_clk  = wr_ok \&\& (sel == R_CLK) \&\& wdata\[2\] \&\& pair_tx;#  wire rbp_clk  = 1'b0;
bmc#  wire rbp_slnk = wr_ok \&\& pg2 \&\& (sel == 5'd27) \&\& wdata\[2\] \&\& tbl \&\& rbstop;#  wire rbp_slnk = 1'b0;
bmc#  wire rbp_ctrl = wr_ok \&\& (sel == R_CTRL) \&\& (wdata\[6:5\] == M_TBL) \&\& !tbl \&\& slnk\[2\] \&\& rbstop;#  wire rbp_ctrl = 1'b0;
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SURB_ALL PASS" || { echo "SURB_ALL FAIL"; exit 1; }
