#!/bin/bash
# shift 장치(pe_pblock)의 RXN 소비(반복 수 반환 + 칸 소비 + SNAP)를 k-induction, BMC, cover 로 확인하고 심은 버그가 반례를 내는지 보는 스크립트
# Usage: run_formal_su_rxn.sh [bmc_depth] [timeout_s]   (logs: ${FORMAL_LOGS:-logs}/su_rxn_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-16}; TMO=${2:-3600}
L=${FORMAL_LOGS:-logs}/su_rxn_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_rxn_props.sv run_formal_su_rxn.sh mutant_lib.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .sux.XXXX)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_su_rxn_props.sv; prep -top pe_su_rxn_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SUX_KIND $r (k-induction depth 4)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUX_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# reachability: the flag must be settable (a vacuous pass otherwise)
CDEPTH=${SUX_COVER_DEPTH:-40}   # 28 before B6; a full FIFO of eight entries with a push needs more
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$CDEPTH" "$M/main.smt2" > "$L/main.cover.log" 2>&1
r=$(status "$L/main.cover.log"); echo "SUX_COVER $r (RXN with a merge, RXN of an entry with repeats, a push into a full FIFO with a pop, reached within $CDEPTH)"; [ "$r" = PASS ] || fail=1
# planted bugs (bmc), each independent: RXN takes one copy only; a merge allowed into the
# entry an RXN takes; SNAP set from the entry after the head.
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#  wire        rpop_e = (rpop \&\& (rr_h == 4'd0)) || rxn_pop;#  wire        rpop_e = (rpop \&\& (rr_h == 4'd0)) || (rxn_pop \&\& rr_h == 4'd0);
bmc#(rr_t != 4'd15) \&\& !(rpop_e \&\& rqc == 1);#(rr_t != 4'd15) \&\& !(rpop \&\& (rr_h == 4'd0) \&\& rqc == 1);
bmc#else if (rxn_pop) begin snap <= {rhead_h, rhead}; snap_v <= 1'b1; end#else if (rxn_pop) begin snap <= {rqhv[2*rrp_n +: 2], rqv[8*rrp_n +: 8]}; snap_v <= 1'b1; end
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUX_ALL PASS" || { echo "SUX_ALL FAIL"; exit 1; }
