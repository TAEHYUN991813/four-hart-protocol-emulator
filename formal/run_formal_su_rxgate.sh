#!/bin/bash
# shift 장치(pe_pblock)의 수신 문(rx_on)과 frame rule drop 성질을 k-induction, BMC, cover 로 확인하고 심은 버그가 반례를 내는지 보는 스크립트
# Usage: run_formal_su_rxgate.sh [bmc_depth] [timeout_s]   (logs: ${FORMAL_LOGS:-logs}/su_rxgate_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-16}; TMO=${2:-3600}
L=${FORMAL_LOGS:-logs}/su_rxgate_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_rxgate_props.sv run_formal_su_rxgate.sh mutant_lib.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .sur.XXXX)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_su_rxgate_props.sv; prep -top pe_su_rxgate_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SUR_KIND $r (k-induction depth 4)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUR_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# reachability: a word must reach the closed gate and the drop (a vacuous pass otherwise)
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$DEPTH" "$M/main.smt2" > "$L/main.cover.log" 2>&1
r=$(status "$L/main.cover.log"); echo "SUR_COVER $r (gated words reached within $DEPTH)"; [ "$r" = PASS ] || fail=1
# planted bugs (bmc)
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#  wire        r_byte   = fb_rx \&\& rx_on \&\& rp_v \&\& !fr_drop;#  wire        r_byte   = fb_rx \&\& rp_v \&\& !fr_drop;
bmc#  wire        r_byte   = fb_rx \&\& rx_on \&\& rp_v \&\& !fr_drop;#  wire        r_byte   = fb_rx \&\& rx_on \&\& rp_v;
bmc#  wire rpush_ok = rp_v \&\& rspace \&\& !fb_rx \&\& !fr_drop \&\& !rmerge;#  wire rpush_ok = rp_v \&\& rspace \&\& !fb_rx \&\& !rmerge;
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUR_ALL PASS" || { echo "SUR_ALL FAIL"; exit 1; }
