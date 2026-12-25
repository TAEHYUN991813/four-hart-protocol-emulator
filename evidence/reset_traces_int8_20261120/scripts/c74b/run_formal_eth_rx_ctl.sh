#!/bin/bash
# run_formal_eth_rx.sh 에서 만든 파생 스크립트: 주 증명은 건너뛰고, MUTS 에 든 심은 버그만 리셋부터 smtbmc BMC(BD step) 와 ABC bmc3(RD frame, -T TMO)로 반례를 찾음 (같은 front end, props, 변이 목록)
# Reachability (a real write from reset) is not covered here: it needs about 130 steps and z3
# reached step 51 in 25 minutes. Simulation shows it (verif_sv SVA: 1343 writes, 0 fails).
# Usage: run_formal_eth_rx.sh [timeout_s]   (logs: formal/logs/eth_rx_<timestamp>/)
set -u
ABC=${ABC:-yosys-abc}; BD=${BD:-40}; RD=${RD:-200}; MUTS=" ${MUTS:?MUTS='<numbers>'} "
cd "$(dirname "$(realpath "$0")")"
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
TMO=7200   # fixed in this derived script (the original takes it as $1)
L=logs/eth_rx_ctl_deep_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src run_formal_eth_rx_ctl.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .erx.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_eth_rx source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1; prep -top pe_eth_rx; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
aigx() {  # $1 pe_eth_rx source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1; prep -top pe_eth_rx; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit $M/$2.aig" > "$L/$2.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_eth_rx.v "$M/orig.v"
i=0
while IFS='@' read -r from to; do  # '@' separates: the patterns contain '|'
  i=$((i+1))
  case "$MUTS" in *" $i "*) ;; *) continue;; esac; t0=$SECONDS
  sed "s@$from@$to@" "$M/orig.v" > "$M/m$i.v"
  cmp -s "$M/orig.v" "$M/m$i.v" && { echo "MUTANT $i not applied"; fail=1; continue; }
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
if (len < 11'd128) begin@if (len < 11'd130) begin
if (len\[0\] \&\& len <= 11'd128) begin@if (len[0]) begin
if (clear || cancel) begin@if (clear) begin
assign own = (state != S_OFF) || we;@assign own = (state != S_OFF);
state  <= S_OFF;@state  <= S_HUNT;
              len   <= 11'd0;@              len   <= len;
if (len < 11'd128) begin@if (len < 11'd128) begin 
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "ERX_ALL PASS" || { echo "ERX_ALL FAIL"; exit 1; }
