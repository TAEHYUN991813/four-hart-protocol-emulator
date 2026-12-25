#!/bin/bash
# core pad 단(pe_pad)의 반 clock 출력 성질(P1~P4)을 clk2fflogic 양쪽 edge 모델의 k-induction 과 BMC 로 증명하고, 심은 버그가 잡히는지 보는 스크립트
# Usage: run_formal_pad.sh [bmc_steps] [timeout_s]   (logs: formal/logs/pad_<timestamp>/)
# One step is half a clock. Prints PAD_KIND, PAD_BMC and one MUTANT line per planted bug, then PAD_ALL.
cd "$(dirname "$0")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yosys}; SMTBMC=${SMTBMC:-yosys-smtbmc}; DEPTH=${1:-24}; TMO=${2:-1800}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/pad_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_pad_props.sv run_formal_pad.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pad.XXXX)
cp ../src/pe_pad.v "$M/pe_pad.v"
smt() { "$YOSYS" -q -p "read_verilog -formal $1 pe_pad_props.sv; prep -top pe_pad_props; flatten; clk2fflogic; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
smt "$M/pe_pad.v" main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 12 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "PAD_KIND $r (k-induction depth 12 steps)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "PAD_BMC $r steps=$DEPTH"; [ "$r" = PASS ] || fail=1
# planted bugs: (a) flips a pin somebody pulls low, (d) flips a pin the pad rule stages,
# (b) pin_out without the pin_x correction, (c) pin_x on the rising edge; each must give a
# counterexample within DEPTH steps
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pad.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  a=$(grep -o "pe_pad_props.sv:[0-9]*" "$L/m$i.log" 2>/dev/null | head -1)
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode${a:+, $a}" "$from" || fail=1
done <<'LIST'
bmc#  wire \[7:0\] flip       = pb_oe \& pb_flip \& ~others_low \& ~(up_first | down_first);#  wire [7:0] flip       = pb_oe \& pb_flip \& ~(up_first | down_first);
bmc#  wire \[7:0\] flip       = pb_oe \& pb_flip \& ~others_low \& ~(up_first | down_first);#  wire [7:0] flip       = pb_oe \& pb_flip \& ~others_low;
bmc#      pin_out <= (want_out | down_first) ^ pin_x;#      pin_out <= want_out | down_first;
bmc#  always @(negedge clk or negedge rst_n)#  always @(posedge clk or negedge rst_n)
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "PAD_ALL PASS" || { echo "PAD_ALL FAIL"; exit 1; }
