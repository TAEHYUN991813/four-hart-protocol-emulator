#!/bin/bash
# 칩 소스 하나에 대해 한 코어의 비간섭을 증명하고(두 방법), 다른 코어가 정말 달라지는지 보이는 스크립트
# usage: run_chip.sh <RTL folder> <claims.txt> <log folder>
#        run_chip.sh <RTL folder> <claims.txt> <log folder> trace [net to leave out]    a control: find a broken claim
#        run_chip.sh <RTL folder> <claims.txt> <log folder> undef      only the check of the undefined bits
#   YOSYS, ABC: the tools. STUB: sram_free_stub.v. TL: seconds for ABC on each model (default 300).
set -u
H=$(cd "$(dirname "$(realpath "$0")")" && pwd); R=$1; CL=$2; O=$3; TRACE=${4:-}; NOT=${5:-}; ABC=${ABC:-yosys-abc}; TL=${TL:-300}; mkdir -p "$O"
rm -f "$O"/chip.* "$O"/undef.* "$O"/small.* "$O"/pair.* "$O"/started.* "$O"/reach.*
if [ -n "$NOT" ]; then sed -E "/^event $NOT[=[]/d; /^(channels|event) /s/ $NOT( |\$)/ /" "$CL" > "$O/claims.txt"; CL=$O/claims.txt; fi   # the net is no longer cut: each copy has its own
words() { sed 's/#.*//' "$CL" | awk -v k="$1" '$1==k{for(i=2;i<=NF;i++) print $i}'; }
CUT=$( (words channels; words lemma; sed 's/#.*//' "$CL" | awk '$1=="event"{n=split($2,c,","); for(i=1;i<=n;i++){sub(/[[=].*/,"",c[i]); print c[i]} for(i=3;i<=NF;i++) print $i}') | sort -u)
OTHER=$(words other)                                                       # a net of the other core, to show that it does differ
NAMES=$( (sed 's/#.*//' "$CL" | awk '$1=="claim" && $2!="regs"{i=3; if($2=="lands"){print $3; print $4; i=6} for(;i<=NF;i++) print $i}' | tr ',' '\n'; echo rst_s; echo "$OTHER"; echo u_prog.u_sram.A_ADDR) | sort -u)
line() { head -c 60 "$1" | head -1; }
broken() {  # $1 log, $2 names file: the claim that ABC found broken, and after how many clocks
  s=$(grep -aoE 'Output +[0-9]+ .*asserted in frame +[0-9]+' "$1" | head -n 1); [ -n "$s" ] || return 1
  n=$(echo "$s" | grep -oE '[0-9]+' | head -n 1); echo "claim '$(sed -n "$((n + 1))p" "$2")' broken $(echo "$s" | grep -oE '[0-9]+$') clocks after the start of the search"; }
t=$SECONDS; bash "$H/export_chip.sh" "$R" "$STUB" "$O/chip" $CUT -- $NAMES || { echo "EXPORT_ERROR $(grep -m1 ERROR "$O/chip.out")"; exit 2; }
echo "EXPORT the chip: $(line "$O/chip.aig" | awk "{print \$4}") registers, all with an asynchronous reset; $(line "$O/chip.aig"); $((SECONDS - t)) s"
if [ "$TRACE" = trace ]; then
  t=$SECONDS
  python3 -I "$H/core_iso.py" started "$O/chip.aig" "$O/chip.map" "$CL" "$O/started.aig" || { echo "STARTED ERROR"; exit 2; }
  timeout $((TL + 60)) "$ABC" -c "read_aiger $O/started.aig; bmc3 -F 100 -T $TL" > "$O/started.log" 2>&1
  w=$(broken "$O/started.log" "$O/started.aig.names") && echo "TRACE $w ($((SECONDS - t)) s)" || echo "TRACE NONE ($(grep -aE 'No output|frames' "$O/started.log" | tail -n 1 | cut -c1-120), $((SECONDS - t)) s)"
  exit 0
fi
t=$SECONDS; python3 -I "$H/core_iso.py" undef "$O/chip.aig" "$O/chip.map" "$CL" "$O/undef.aig" || { echo "UNDEF ERROR"; exit 2; }
timeout $((TL + 60)) "$ABC" -c "read_aiger $O/undef.aig; iprove" > "$O/undef.log" 2>&1
grep -q "^UNSATISFIABLE" "$O/undef.log" && echo "UNDEF PASS no undefined bit can change a register or a named net, in any state ($((SECONDS - t)) s)" || echo "UNDEF FAIL ($(tail -n 1 "$O/undef.log"))"
[ "$TRACE" != undef ] || exit 0
verdict() {  # $1 log, $2 label
  s=$(grep "Properties:" "$1" | tail -n 1); n=$(echo "$s" | grep -oE 'All = [0-9]+' | tr -dc 0-9); p=$(echo "$s" | grep -oE 'Proved = [0-9]+' | head -1 | tr -dc 0-9)
  [ -n "$n" ] && [ "$n" = "$p" ] && echo "$2 PASS $p of $n" || echo "$2 NOT PROVED: ${s:-no summary line}"; }
t=$SECONDS; python3 -I "$H/core_iso.py" struct "$O/chip.aig" "$O/chip.map" "$CL" "$O/small.aig" > "$O/struct.log" 2>&1 || { echo "STRUCT ERROR $(tail -n 1 "$O/struct.log")"; exit 2; }
grep '^STRUCT' "$O/struct.log"
if grep -q ' 0 left: none' "$O/struct.log"; then echo "STRUCT_REST PASS no claim is left ($((SECONDS - t)) s)"; else
  timeout $((TL + 60)) "$ABC" -c "read_aiger $O/small.aig; strash; scleanup; print_stats; pdr -a -T $TL" > "$O/small.log" 2>&1
  echo "$(verdict "$O/small.log" "STRUCT_REST") of the claims left, no depth bound ($((SECONDS - t)) s)"; fi
t=$SECONDS; python3 -I "$H/core_iso.py" pair "$O/chip.aig" "$O/chip.map" "$CL" "$O/pair.aig" || { echo "PAIR ERROR"; exit 2; }
timeout $((2 * TL + 60)) "$ABC" -c "read_aiger $O/pair.aig; strash; scleanup; print_stats; lcorr; scleanup; print_stats; pdr -a -T $TL" > "$O/pair.log" 2>&1
echo "$(verdict "$O/pair.log" "PAIR") claims, no depth bound ($((SECONDS - t)) s)"
t=$SECONDS; { grep -vE '^claim ' "$CL"; echo "claim same $OTHER"; } > "$O/reach.txt"; python3 -I "$H/core_iso.py" started "$O/chip.aig" "$O/chip.map" "$O/reach.txt" "$O/reach.aig" > /dev/null || { echo "REACH ERROR"; exit 2; }
timeout $((TL + 60)) "$ABC" -c "read_aiger $O/reach.aig; bmc3 -F 100 -T $TL" > "$O/reach.log" 2>&1
w=$(broken "$O/reach.log" "$O/reach.aig.names") && echo "REACH PASS the other core does go another way in the two copies: $w ($((SECONDS - t)) s)" || echo "REACH FAIL ($(tail -n 1 "$O/reach.log" | cut -c1-80))"
