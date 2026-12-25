#!/bin/bash
# run_formal_su.sh 에서 만든 파생 스크립트: 주 증명은 건너뛰고 MUTS 에 든 심은 버그만 리셋부터 smtbmc BMC(BD step)와 ABC bmc3(RD frame)로 반례를 찾음
# Usage: run_formal_su.sh [bmc_depth] [timeout_s]   (logs: formal/logs/su_<timestamp>/)
set -u
ABC=${ABC:-yosys-abc}; BD=${BD:-40}; RD=${RD:-200}; MUTS=" ${MUTS:?MUTS=<numbers>} "
cd "$(dirname "$(realpath "$0")")"
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-20}; TMO=${2:-3600}
L=logs/su_ctl_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_props.sv run_formal_su_ctl.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .su.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_su source, $2 tag, $3 extra defines
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_su_props.sv; prep -top pe_su_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
aigx() {  # same front end, AIG back end
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_su_props.sv; prep -top pe_su_props; flatten; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit $M/$2.aig" > "$L/$2.aig.yosys.log" 2>&1
}
fail=0
i=0
while IFS='|' read -r mode from to; do
  i=$((i+1))
  case "$MUTS" in *" $i "*) ;; *) continue;; esac; t0=$SECONDS
  sed "s/$from/$to/" ../src/pe_su.v > "$M/m$i.v"
  cmp -s ../src/pe_su.v "$M/m$i.v" && { echo "MUTANT $i not applied"; continue; }
  d=""; [ "$mode" = bmc ] && d="-DSTUFF_PROPS"
  smt "$M/m$i.v" "m$i" "$d"; aigx "$M/m$i.v" "m$i" "$d"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$BD" "$M/m$i.smt2" > "$L/m$i.bmcdeep.log" 2>&1
  r=$(status "$L/m$i.bmcdeep.log")
  if [ "$r" = FAIL ]; then echo "MUTANT $i reset trace (smtbmc BMC, $(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.bmcdeep.log" | tail -1), $((SECONDS - t0)) s)"; continue; fi
  echo "MUTANT $i smtbmc BMC to $BD: $r ($((SECONDS - t0)) s)"; t0=$SECONDS
  timeout $((TMO + 600)) "$ABC" -c "read_aiger $M/m$i.aig; fold; strash; print_stats; bmc3 -F $RD -T $TMO -v" > "$L/m$i.bmc3.log" 2>&1
  fr=$(grep -oE 'was asserted in frame [0-9]+' "$L/m$i.bmc3.log" | grep -oE '[0-9]+$' | head -1)
  if [ -n "$fr" ]; then echo "MUTANT $i reset trace (ABC bmc3, $fr clocks, $((SECONDS - t0)) s)"
  else echo "MUTANT $i no reset trace ($(grep -oE 'No output asserted in [0-9]+ frames' "$L/m$i.bmc3.log" | tail -1); $(grep -oE 'Resource limit reached[^.]*' "$L/m$i.bmc3.log" | tail -1); $((SECONDS - t0)) s)"; fi
done <<'LIST'
kind|wire \[7:0\] up_first   = ~pin_oe|wire [7:0] up_first   = 8'd0 \& ~pin_oe
kind|wire \[7:0\] down_first =  pin_oe|wire [7:0] down_first = 8'd0 \&  pin_oe
kind|wire on  = en \&\& (mode != M_OFF) \&\& !clear;|wire on  = en \&\& !clear;
kind|if (tpop) trp <= trp + 1'b1;|if (tpop) trp <= trp;
kind|wire        rspace = !rfull|wire        rspace = 1'b1
kind|if (rp_v \&\& !rspace) over <= 1'b1;|if (1'b0) over <= 1'b1;
kind|ucnt  <= ucnt - 9'd1;|ucnt  <= ucnt - 9'd2;
kind|xc    <= f_c;|xc    <= 1'b0;
bmc|wire       need_st = st_on \&\& (run_a == stn);|wire       need_st = st_on \&\& (run_a == stn + 4'd1);
kind|if (tpop) trp <= trp + 1'b1;|if (tpop) trp <= trp + 1'b1; 
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "SU_ALL PASS" || { echo "SU_ALL FAIL"; exit 1; }
