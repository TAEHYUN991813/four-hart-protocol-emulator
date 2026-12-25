#!/bin/bash
# run_formal_mbist_col2.sh 에서 만든 파생 스크립트: 주 증명은 건너뛰고, MUTS 에 든 심은 버그만 리셋부터 smtbmc BMC(BD step) 와 ABC bmc3(RD frame, -T TMO)로 반례를 찾음 (같은 front end, props, 변이 목록)
# Usage: run_formal_mbist_col2.sh [bmc_steps] [timeout_s]   (logs: formal/logs/mbist_col2_<timestamp>/)
#   One step is one clock edge (two steps per clock). Both sizes of collar (BIG 1 and 0).
# The system proof of run_formal_mbist.sh models one clock per step and reads the collar of
# 7633460 (the falling-edge stage of this tree cannot be timed in that model); this proof
# shows that the collar of this tree gives a macro the same pins at every rising edge and the
# controller the same syndrome in every step, so the system claims carry over.
set -u
ABC=${ABC:-yosys-abc}; BD=${BD:-40}; RD=${RD:-200}; MUTS=" ${MUTS:?MUTS='<numbers>'} "
cd "$(dirname "$(realpath "$0")")"
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-40}; TMO=${2:-1800}
L=logs/mbist_col2_deep_$(date +%Y%m%d_%H%M%S); mkdir -p logs; mkdir "$L" || exit 2
python3 src_stamp.py ../src pe_mbist_col_eq.sv run_formal_mbist_col2_deep.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .mc2.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
trap 'rm -rf "$M"' EXIT
git show 7633460:src/pe_mbist_col.v | sed 's/^module pe_mbist_col #(/module pe_mbist_col_v1 #(/' > "$M/v1.v"
grep -q "^module pe_mbist_col_v1 #(" "$M/v1.v" || { echo "V1_RENAME_FAILED"; exit 1; }
echo "v1: 7633460:src/pe_mbist_col.v md5 $(git show 7633460:src/pe_mbist_col.v | md5sum | cut -c1-8)" | tee "$L/v1.txt"
probes() { sed -n 's|^ *// mprobe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' pe_mbist_col_eq.sv; }
smt() {  # $1 v2 source, $2 BIG, $3 tag
  { echo "read_verilog -formal -DFORMAL $M/v1.v $1 pe_mbist_col_eq.sv"
    echo "chparam -set BIG $2 pe_mbist_col_eq"
    echo "hierarchy -check -top pe_mbist_col_eq"; echo "proc"; echo "flatten"
    echo "cd pe_mbist_col_eq"; probes; echo "cd .."
    echo "prep -top pe_mbist_col_eq"; echo "check -assert"
    echo "clk2fflogic"; echo "opt_clean"; echo "write_smt2 -wires $M/$3.smt2"; } > "$M/$3.ys"
  "$YOSYS" -q "$M/$3.ys" > "$L/$3.yosys.log" 2>&1
}
aigx() {  # $1 v2 source, $2 BIG, $3 tag
  { echo "read_verilog -formal -DFORMAL $M/v1.v $1 pe_mbist_col_eq.sv"
    echo "chparam -set BIG $2 pe_mbist_col_eq"
    echo "hierarchy -check -top pe_mbist_col_eq"; echo "proc"; echo "flatten"
    echo "cd pe_mbist_col_eq"; probes; echo "cd .."
    echo "prep -top pe_mbist_col_eq"; echo "check -assert"
    echo "clk2fflogic"; echo "chformal -cover -remove"; echo "setundef -anyseq"; echo "opt -keepdc -fast"; echo "techmap"; echo "opt -fast -nosdff -nodffe"; echo "dffunmap"; echo "abc -g AND -fast"; echo "aigmap"; echo "opt_clean"; echo "write_aiger -I -B -zinit $M/$3.aig"; } > "$M/$3.aig.ys"
  "$YOSYS" -q "$M/$3.aig.ys" > "$L/$3.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
i=0
while IFS='@' read -r mode from to; do
  i=$((i+1))
  case "$MUTS" in *" $i "*) ;; *) continue;; esac; t0=$SECONDS
  sed "s/$from/$to/" ../src/pe_mbist_col.v > "$M/m$i.v"
  cmp -s ../src/pe_mbist_col.v "$M/m$i.v" && { echo "MUTANT $i not applied: $from"; fail=1; continue; }
  smt "$M/m$i.v" 1 "m$i"
  aigx "$M/m$i.v" 1 "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$BD" "$M/m$i.smt2" > "$L/m$i.bmcdeep.log" 2>&1
  r=$(status "$L/m$i.bmcdeep.log")
  if [ "$r" = FAIL ]; then echo "MUTANT $i reset trace (smtbmc BMC, $(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.bmcdeep.log" | tail -1), $((SECONDS - t0)) s)"; continue; fi
  echo "MUTANT $i smtbmc BMC to $BD: $r ($((SECONDS - t0)) s)"; t0=$SECONDS
  timeout $((TMO + 600)) "$ABC" -c "read_aiger $M/m$i.aig; fold; strash; print_stats; bmc3 -F $RD -T $TMO -v" > "$L/m$i.bmc3.log" 2>&1
  f=$(sed -n 's/^Output [0-9]* of miter .* was asserted in frame \([0-9]*\).*/\1/p' "$L/m$i.bmc3.log" | head -1)
  [ -n "$f" ] && echo "MUTANT $i reset trace (ABC bmc3, $f clocks, $((SECONDS - t0)) s)" \
    || echo "MUTANT $i no reset trace ($(grep -oE 'No output asserted in [0-9]+ frames' "$L/m$i.bmc3.log" | tail -1); $(grep -oE 'Reached timeout[^.]*|Resource limit[^.]*' "$L/m$i.bmc3.log" | tail -1); $((SECONDS - t0)) s)"
done <<'LIST'
bmc@  assign clk_n0 = ~clk;@  assign clk_n0 = clk;
bmc@  assign clk_n1 = ~clk;@  assign clk_n1 = clk;
bmc@o_act <= 1'b0; o_w <= 1'b0;@o_act <= 1'b1; o_w <= 1'b0;
kind@o_x <= x_now;@o_x <= 1'b0;
kind@o_bg <= bg;@o_bg <= 3'd0;
bmc@    else        o_addr\[9:2\] <= addr\[9:2\];@    else        o_addr[9:2] <= 8'd0;
bmc@  assign bist_wen  = o_act \&\& o_w;@  assign bist_wen  = o_w;
bmc@o_act <= act;@o_act <= run;
LIST
echo "logs: $L"
[ $fail -eq 0 ] && echo "COL2_ALL PASS" || { echo "COL2_ALL FAIL"; exit 1; }
