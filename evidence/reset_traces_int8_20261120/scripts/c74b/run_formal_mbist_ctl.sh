#!/bin/bash
# run_formal_mbist.sh 에서 만든 파생 스크립트: 주 증명은 건너뛰고, MUTS 에 든 심은 버그만 리셋부터 smtbmc BMC(BD step) 와 ABC bmc3(RD frame, -T TMO)로 반례를 찾음 (같은 front end, props, 변이 목록)
# Usage: run_formal_mbist.sh [bmc_depth] [timeout_s]   (logs: formal/logs/mbist_<timestamp>/)
set -u
ABC=${ABC:-yosys-abc}; BD=${BD:-40}; RD=${RD:-200}; MUTS=" ${MUTS:?MUTS='<numbers>'} "
cd "$(dirname "$(realpath "$0")")"
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-20}; TMO=${2:-1800}
L=logs/mbist_ctl_$(date +%Y%m%d_%H%M%S); mkdir -p logs; mkdir "$L" || exit 2
python3 src_stamp.py ../src pe_mbist_props.sv run_formal_mbist_ctl.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .mb.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
# The collar of this tree drives its pins from a falling-edge stage, which this model of one
# step per clock cannot time. The system is proved with the collar of 7633460 (the same
# sequencer and compare, pins decoded from the rising-edge state), and
# run_formal_mbist_col2.sh proves that the collar of this tree gives the same pins at every
# rising edge and the same syndrome in every step.
COL=$M/col_7633460.v
git show 7633460:src/pe_mbist_col.v > "$COL" && grep -q "^module pe_mbist_col #(" "$COL" || { echo "COLLAR_7633460_MISSING"; exit 1; }
echo "collar: 7633460:src/pe_mbist_col.v md5 $(md5sum < "$COL" | cut -c1-8)" | tee "$L/collar.txt"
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
aigx() {  # $1 pe_mbist source, $2 pe_mbist_col source, $3 tag
  { echo "read_verilog -formal -DFORMAL $1 $2 pe_mbist_props.sv"
    echo "hierarchy -check -top pe_mbist_props"; echo "proc"; echo "flatten"
    echo "cd pe_mbist_props"; probes; echo "cd .."
    echo "prep -top pe_mbist_props"; echo "check -assert"
    echo "async2sync"; echo "chformal -cover -remove"; echo "setundef -anyseq"; echo "opt -keepdc -fast"; echo "techmap"; echo "opt -fast -nosdff -nodffe"; echo "dffunmap"; echo "abc -g AND -fast"; echo "aigmap"; echo "opt_clean"; echo "write_aiger -I -B -zinit $M/$3.aig"; } > "$M/$3.aig.ys"
  "$YOSYS" -q "$M/$3.aig.ys" > "$L/$3.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
i=0
while IFS='@' read -r mode where from to; do
  i=$((i+1))
  case "$MUTS" in *" $i "*) ;; *) continue;; esac; t0=$SECONDS
  cp ../src/pe_mbist.v "$M/m$i.v"; cp "$COL" "$M/c$i.v"
  ok=1
  case $where in m) files="m" ;; c) files="c" ;; *) files="m c" ;; esac
  for f in $files; do
    src=../src/pe_mbist.v; [ "$f" = c ] && src=$COL
    sed "s/$from/$to/" "$src" > "$M/$f$i.v"
    cmp -s "$src" "$M/$f$i.v" && ok=0
  done
  [ $ok = 1 ] || { echo "MUTANT $i not applied ($where)"; fail=1; continue; }
  smt "$M/m$i.v" "$M/c$i.v" "m$i"
  aigx "$M/m$i.v" "$M/c$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$BD" "$M/m$i.smt2" > "$L/m$i.bmcdeep.log" 2>&1
  r=$(status "$L/m$i.bmcdeep.log")
  if [ "$r" = FAIL ]; then echo "MUTANT $i reset trace (smtbmc BMC, $(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.bmcdeep.log" | tail -1), $((SECONDS - t0)) s)"; continue; fi
  echo "MUTANT $i smtbmc BMC to $BD: $r ($((SECONDS - t0)) s)"; t0=$SECONDS
  timeout $((TMO + 600)) "$ABC" -c "read_aiger $M/m$i.aig; fold; strash; print_stats; bmc3 -F $RD -T $TMO -v" > "$L/m$i.bmc3.log" 2>&1
  f=$(sed -n 's/^Output [0-9]* of miter .* was asserted in frame \([0-9]*\).*/\1/p' "$L/m$i.bmc3.log" | head -1)
  [ -n "$f" ] && echo "MUTANT $i reset trace (ABC bmc3, $f clocks, $((SECONDS - t0)) s)" \
    || echo "MUTANT $i no reset trace ($(grep -oE 'No output asserted in [0-9]+ frames' "$L/m$i.bmc3.log" | tail -1); $(grep -oE 'Reached timeout[^.]*|Resource limit[^.]*' "$L/m$i.bmc3.log" | tail -1); $((SECONDS - t0)) s)"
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
kind@m@func_hold\[cfg\[2:0\]\] <= 1'b1;@func_hold[cfg[2:0]] <= 1'b1; 
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "MBIST_ALL PASS" || { echo "MBIST_ALL FAIL"; exit 1; }
