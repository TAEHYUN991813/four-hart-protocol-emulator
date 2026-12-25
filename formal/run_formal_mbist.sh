#!/bin/bash
# MBIST(pe_mbist 제어기 + collar pe_mbist_col 5개)의 성질(끝나면 반드시 done, BIST_EN 전환 규칙, 쉬면 핀 0, 주소 범위, 결과 일관성, collar 핀 = 제어기 순서, syndrome)을 k-induction 과 BMC 로 증명하고, 제어기, collar, 양쪽에 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_mbist.sh [bmc_depth] [timeout_s]   (logs: formal/logs/mbist_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-20}; TMO=${2:-1800}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/mbist_$(date +%Y%m%d_%H%M%S); mkdir -p "${FORMAL_LOGS:-logs}"; mkdir "$L" || exit 2
python3 src_stamp.py ../src pe_mbist_props.sv run_formal_mbist.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .mb.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
# The collar of this tree drives its pins from a falling-edge stage, which this model of one
# step per clock cannot time. The system is proved with the collar of 2a8ba839 (the same
# sequencer and compare, pins decoded from the rising-edge state), and
# run_formal_mbist_col2.sh proves that the collar of this tree gives the same pins at every
# rising edge and the same syndrome in every step.
# (76334603 의 게시판, 같은 blob ec0046e2: 2a8ba839 is the published form of 76334603, which is in no published branch; src/pe_mbist_col.v is the same blob ec0046e2 in both)
COL=$M/col_2a8ba839.v
# ref/pe_mbist_col_2a8ba839.v is 2a8ba839:src/pe_mbist_col.v, unchanged (ref/README.md)
cp ref/pe_mbist_col_2a8ba839.v "$COL" && grep -q "^module pe_mbist_col #(" "$COL" || { echo "COLLAR_2a8ba839_MISSING"; exit 1; }
echo "collar: 2a8ba839:src/pe_mbist_col.v md5 $(md5sum < "$COL" | cut -c1-8)" | tee "$L/collar.txt"
# The collars' sequencer state is internal: pe_mbist_props.sv names the nets it needs in
# "mprobe NAME NET" comments, connected to its wires after flatten.
probes() { sed -n 's|^ *// mprobe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' pe_mbist_props.sv; }
smt() {  # $1 pe_mbist source, $2 pe_mbist_col source, $3 tag
  { echo "read_verilog -formal -DFORMAL $1 $2 pe_mbist_props.sv"
    echo "hierarchy -check -top pe_mbist_props"; echo "proc"; echo "flatten"
    echo "cd pe_mbist_props"; probes; echo "cd .."
    echo "prep -top pe_mbist_props"; echo "check -assert"
    echo "async2sync"; echo "dffunmap"; echo "opt_clean"; echo "write_smt2 -wires $M/$3.smt2"; } > "$M/$3.ys"
  "$YOSYS" -q "$M/$3.ys" > "$L/$3.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
np=$(probes | wc -l); [ "$np" -eq 32 ] || { echo "PROBES $np, expected 32"; exit 1; }
# 1. k-induction: unbounded proof of properties 1 to 8 with the invariants (base case in 2).
smt ../src/pe_mbist.v "$COL" main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "MBIST_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. BMC from reset.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "MBIST_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# 3. Planted bugs in the controller (m), the collar (c) or the same line of both (b, a fault
#    of the shared sequencer): bmc = a counterexample from reset within DEPTH; kind = the
#    k-induction fails (the bug needs a run of 512 clocks or more to show from reset).
i=0
while IFS='@' read -r mode where from to; do
  i=$((i+1))
  cp ../src/pe_mbist.v "$M/m$i.v"; cp "$COL" "$M/c$i.v"
  ok=1
  case $where in m) files="m" ;; c) files="c" ;; *) files="m c" ;; esac
  for f in $files; do
    src=../src/pe_mbist.v; [ "$f" = c ] && src=$COL
    mut_apply "$i$f" "$src" "$M/$f$i.v" "s/$from/$to/" || ok=0
  done
  [ $ok = 1 ] || { fail=1; continue; }
  smt "$M/m$i.v" "$M/c$i.v" "m$i"
  if [ "$mode" = kind ]; then
    timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  else
    timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  fi
  r=$(status "$L/m$i.log"); at=$(grep -o "Assert failed in [^ ]*: [^ ]*" "$L/m$i.log" | head -1)
  st=$( [ "$mode" = kind ] && echo "induction" || grep -o "Checking assertions in step [0-9]*" "$L/m$i.log" | tail -1)
  [ "$r" = FAIL ] && echo "MUTANT $i caught ($where, $mode, $st; $at): $from" || { echo "MUTANT $i SURVIVED ($where, $r): $from"; fail=1; }
done <<'LIST'
bmc@m@func_hold\[cfg\[2:0\]\] <= 1'b1;@func_hold[cfg[2:0]] <= 1'b0;
bmc@m@st <= S_ENTER;@st <= S_RUN;
bmc@b@addr <= down ? addr - 10'd1 : addr + 10'd1;@addr <= addr;
bmc@m@big <= BIG\[cfg\[2:0\]\];@big <= 1'b1;
bmc@m@bist_en\[mac\] <= 1'b1;@bist_en <= 5'b11111;
kind@m@fail <= 1'b1; f_syn <= syn;@fail <= 1'b0; f_syn <= syn;
kind@m@if (!fail) begin@if (1'b1) begin
kind@b@wire       lastbg = !allbg || (bg == 3'd4);@wire       lastbg = !allbg || (bg == 3'd5);
kind@b@if (!lastbg) bg <= bg + 3'd1;@if (!lastbg) bg <= bg;
kind@m@else st <= S_LEAVE;@else st <= S_EXIT;
bmc@c@assign bist_men  = act;@assign bist_men  = run;
bmc@c@if (!en) begin@if (1'b0) begin
bmc@c@c_rd <= act \&\& !w_now;@c_rd <= act;
kind@c@(dout ^ pattern(c_bg) ^ {16{c_x}})@(dout ^ pattern(c_bg))
kind@c@assign syn_out = syn_in | @assign syn_out =
kind@c@c_bg <= bg;@c_bg <= 3'd0;
kind@c@assign bist_din  = pattern(bg) ^ {16{x_now}};@assign bist_din  = pattern(bg);
kind@c@addr <= down ? addr - 10'd1 : addr + 10'd1;@addr <= addr + 10'd1;
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "MBIST_ALL PASS" || { echo "MBIST_ALL FAIL"; exit 1; }
