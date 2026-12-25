#!/bin/bash
# shift 장치(pe_pblock) 핀의 rising/falling 부분이 같은 edge 에 함께 바뀌지 않음을 clk2fflogic 양쪽 edge 모델의 BMC 로 확인하고, 그 성질을 깨는 심은 버그가 잡히는지 보는 스크립트
# Usage: run_formal_su_pins.sh [bmc_steps] [timeout_s]   (logs: formal/logs/su_pins_<timestamp>/)
# SU_YS (environment): Yosys commands put before prep, as run_formal_su_adv0.sh does with
# 'chparam -set ADV 0 pe_pblock;' to check the second Protocol Block; unset: pe_pblock as written (ADV 1).
# One step is half a clock. Prints SUP_BMC and one MUTANT line per planted bug, then SUP_ALL.
cd "$(dirname "$0")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yosys}; SMTBMC=${SMTBMC:-yosys-smtbmc}; DEPTH=${1:-60}; TMO=${2:-3600}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/su_pins_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_pin_props.sv run_formal_su_pins.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .sup.XXXX)
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_su_pin_props.sv; ${SU_YS:-}prep -top pe_su_pin_props; flatten; clk2fflogic; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
smt "$M/pe_pblock.v" main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUP_BMC $r steps=$DEPTH"; [ "$r" = PASS ] || fail=1
# planted bugs: each must give a counterexample within DEPTH steps. Bugs of P1, P2, P6 and P7
# (which edge changes what); a wrong pin value is caught by test_half_clock_units and its controls.
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#  always @(negedge clk or negedge rst_n)#  always @(posedge clk or negedge rst_n)
bmc#    else pin_x <= pin_x ^ xpend;#    else pin_x <= pin_x ^ {xpend[6:0], xpend[7]};
bmc#  wire        h_fall = hme \&\& hodd;#  wire        h_fall = hodd;
bmc#  wire \[7:0\] up_first   = ~pin_oe#  wire [7:0] up_first   = 8'd0 \& ~pin_oe
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUP_ALL PASS" || { echo "SUP_ALL FAIL"; exit 1; }
