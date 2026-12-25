#!/bin/bash
# run_formal_pel.sh 에서 만든 파생 스크립트: 주 증명은 건너뛰고, MUTS 에 든 심은 버그만 리셋부터 smtbmc BMC(BD step) 와 ABC bmc3(RD frame, -T TMO)로 반례를 찾음 (같은 front end, props, 변이 목록)
# Usage: run_formal_pel.sh [bmc_depth] [timeout_s]   (logs: formal/logs/pel_<timestamp>/)
set -u
ABC=${ABC:-yosys-abc}; BD=${BD:-40}; RD=${RD:-200}; MUTS=" ${MUTS:?MUTS='<numbers>'} "
cd "$(dirname "$(realpath "$0")")"
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-900}
L=logs/pel_ctl_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_pel_props.sv run_formal_pel_ctl.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pel.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
READ="read_verilog -formal -DFORMAL"
smt() {  # $1 pe_pel source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "$READ $1 pe_pel_props.sv; prep -top pe_pel_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
aigx() {  # $1 pe_pel source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "$READ $1 pe_pel_props.sv; prep -top pe_pel_props; flatten; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit $M/$2.aig" > "$L/$2.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
i=0
while IFS='|' read -r from to; do
  i=$((i+1))
  case "$MUTS" in *" $i "*) ;; *) continue;; esac; t0=$SECONDS
  sed "s/$from/$to/" ../src/pe_pel.v > "$M/m$i.v"
  cmp -s ../src/pe_pel.v "$M/m$i.v" && { echo "MUTANT $i not applied"; fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  aigx "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$BD" "$M/m$i.smt2" > "$L/m$i.bmcdeep.log" 2>&1
  r=$(status "$L/m$i.bmcdeep.log")
  if [ "$r" = FAIL ]; then echo "MUTANT $i reset trace (smtbmc BMC, $(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.bmcdeep.log" | tail -1), $((SECONDS - t0)) s)"; continue; fi
  echo "MUTANT $i smtbmc BMC to $BD: $r ($((SECONDS - t0)) s)"; t0=$SECONDS
  timeout $((TMO + 600)) "$ABC" -c "read_aiger $M/m$i.aig; fold; strash; print_stats; bmc3 -F $RD -T $TMO -v" > "$L/m$i.bmc3.log" 2>&1
  f=$(sed -n 's/^Output [0-9]* of miter .* was asserted in frame \([0-9]*\).*/\1/p' "$L/m$i.bmc3.log" | head -1)
  [ -n "$f" ] && echo "MUTANT $i reset trace (ABC bmc3, $f clocks, $((SECONDS - t0)) s)" \
    || echo "MUTANT $i no reset trace ($(grep -oE 'No output asserted in [0-9]+ frames' "$L/m$i.bmc3.log" | tail -1); $(grep -oE 'Reached timeout[^.]*|Resource limit[^.]*' "$L/m$i.bmc3.log" | tail -1); $((SECONDS - t0)) s)"
done <<'LIST'
wire arm_acc = arm \&\& !pend \&\& locked \&\& !cancel;|wire arm_acc = arm \&\& !pend \&\& !cancel;
wire hit  = pend \&\& !cancel \&\& (rem == REM_HIT);|wire hit  = pend \&\& !cancel \&\& (rem == REM_HIT - 17'sd1);
(tsl\[15:1\] >= per\[22:8\]);|(tsl[15:2] >= per[22:8]);
fire    <= hit;|fire    <= hit || past;
fire_hart <= arm_hart;|fire_hart <= {1'b0, arm_hart[0]};
wire signed \[12:0\] err_per    = .*;|wire signed [11:0] err_12 = $signed({d[3:0], 8'd0}) - $signed({4'd0, per[7:0]}); wire signed [12:0] err_per = {err_12[11], err_12};
wire signed \[15:0\] dph_x      =|wire signed [13:0] dph_x      =
(d\[15:3\] == 13'd0)|(d[15:2] == 14'd0)
wire arm_acc = arm \&\& !pend \&\& locked \&\& !cancel;|wire arm_acc = arm \&\& !pend \&\& locked \&\& !cancel; 
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "PEL_ALL PASS" || { echo "PEL_ALL FAIL"; exit 1; }
