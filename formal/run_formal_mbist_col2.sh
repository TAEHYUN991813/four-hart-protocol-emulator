#!/bin/bash
# MBIST collar v2(하강 edge 출력단)를 v1 collar(2a8ba839)와 clk2fflogic miter 로 비교해 매 상승 edge 직전 핀, 매 step syndrome, 리셋 중 핀 0 을 k-induction 과 BMC 로 증명하고 v2 에 심은 버그를 확인하는 스크립트
# Usage: run_formal_mbist_col2.sh [bmc_steps] [timeout_s]   (logs: formal/logs/mbist_col2_<timestamp>/)
#   One step is one clock edge (two steps per clock). Both sizes of collar (BIG 1 and 0).
# The system proof of run_formal_mbist.sh models one clock per step and reads the collar of
# 2a8ba839 (the falling-edge stage of this tree cannot be timed in that model); this proof
# (76334603 의 게시판, 같은 blob ec0046e2: 2a8ba839 is the published form of 76334603, which is in no published branch; src/pe_mbist_col.v is the same blob ec0046e2 in both)
# shows that the collar of this tree gives a macro the same pins at every rising edge and the
# controller the same syndrome in every step, so the system claims carry over.
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-40}; TMO=${2:-1800}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/mbist_col2_$(date +%Y%m%d_%H%M%S); mkdir -p "${FORMAL_LOGS:-logs}"; mkdir "$L" || exit 2
python3 src_stamp.py ../src pe_mbist_col_eq.sv run_formal_mbist_col2.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .mc2.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
trap 'rm -rf "$M"' EXIT
sed 's/^module pe_mbist_col #(/module pe_mbist_col_v1 #(/' ref/pe_mbist_col_2a8ba839.v > "$M/v1.v"  # 2a8ba839:src/pe_mbist_col.v (ref/README.md)
grep -q "^module pe_mbist_col_v1 #(" "$M/v1.v" || { echo "V1_RENAME_FAILED"; exit 1; }
echo "v1: 2a8ba839:src/pe_mbist_col.v md5 $(md5sum < ref/pe_mbist_col_2a8ba839.v | cut -c1-8)" | tee "$L/v1.txt"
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
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
np=$(probes | wc -l); [ "$np" -eq 14 ] || { echo "PROBES $np, expected 14"; exit 1; }
for big in 1 0; do
  smt ../src/pe_mbist_col.v $big main$big || { echo "YOSYS_ERR"; cat "$L/main$big.yosys.log"; exit 1; }
  timeout "$TMO" "$SMTBMC" -s z3 -i -t 8 "$M/main$big.smt2" > "$L/main$big.kind.log" 2>&1
  r=$(status "$L/main$big.kind.log"); echo "COL2_KIND BIG=$big $r (k-induction, 8 steps, $(grep -o 'induction in step [0-9]*' "$L/main$big.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main$big.smt2" > "$L/main$big.bmc.log" 2>&1
  r=$(status "$L/main$big.bmc.log"); echo "COL2_BMC BIG=$big $r ($DEPTH steps)"; [ "$r" = PASS ] || fail=1
done
# Planted bugs in the collar of this tree (BIG 1): bmc = a trace from reset within DEPTH
# steps; kind = the induction fails (the bug shows only after element 0, 1,024 clocks or more).
i=0
while IFS='@' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_mbist_col.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" 1 "m$i"
  if [ "$mode" = kind ]; then
    timeout "$TMO" "$SMTBMC" -s z3 -i -t 8 "$M/m$i.smt2" > "$L/m$i.log" 2>&1; st=induction
  else
    timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
    st=$(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.log" | tail -1)
  fi
  r=$(status "$L/m$i.log"); at=$(grep -o "Assert failed in [^ ]*: [^ ]*" "$L/m$i.log" | head -1)
  [ "$r" = FAIL ] && echo "MUTANT $i caught ($mode, $st; $at): $from" || { echo "MUTANT $i SURVIVED ($mode, $r): $from"; fail=1; }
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
