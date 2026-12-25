#!/bin/bash
# 코어 소스 하나에 대해 두 hart 의 비간섭을 양쪽 방향으로 증명하거나, 심은 버그의 반례를 찾는 스크립트
# usage: run_harts.sh <RTL folder> <log folder>                 both directions
#        run_harts.sh <RTL folder> <log folder> trace <hart>    a control: find a broken claim of that hart
#        run_harts.sh <RTL folder> <log folder> undef           only the check of the undefined bits
#   YOSYS, ABC: the tools. STUB: sram_free_stub.v. TL: seconds for ABC on the undefined bits and on a search (default 300).
set -u
H=$(cd "$(dirname "$(realpath "$0")")" && pwd); R=$1; O=$2; TRACE=${3:-}; ABC=${ABC:-yosys-abc}; TL=${TL:-300}; mkdir -p "$O"; rm -f "$O"/core.* "$O"/undef.* "$O"/hart[01].*
NAMES=$(cat "$H"/claims_hart[01].txt | sed 's/#.*//' | awk '$1=="claim"{i=2} $1=="claim_if"||$1=="zero_if"{i=3} $1=="claim_when"{i=4} $1=="claim"||$1=="claim_if"||$1=="claim_when"||$1=="zero_if"{for(;i<=NF;i++) print $i}' | sed 's/\[.*//' | sort -u | grep -vx slot)
line() { head -c 60 "$1" | head -1; }
broken() {  # $1 log, $2 names file: the claim that ABC found broken, and in which clock
  s=$(grep -aoE 'Output +[0-9]+ .*asserted in frame +[0-9]+' "$1" | head -n 1); [ -n "$s" ] || return 1
  n=$(echo "$s" | grep -oE '[0-9]+' | head -n 1); echo "claim '$(sed -n "$((n + 1))p" "$2")' broken in clock $(echo "$s" | grep -oE '[0-9]+$') from the reset"; }
TOP=pe_core bash "$H/export_chip.sh" "$R" "$STUB" "$O/core" evf -- $NAMES slot || { echo "EXPORT_ERROR $(grep -m1 ERROR "$O/core.out")"; exit 2; }
echo "EXPORT pe_core: $(line "$O/core.aig" | awk '{print $4}') registers, all with an asynchronous reset; $(line "$O/core.aig")"
if [ "$TRACE" = trace ]; then
  h=$4; python3 -I "$H/hart_iso.py" "$O/core.aig" "$O/core.map" "$H/claims_hart$h.txt" - "$O/hart$h.pair.aig" > "$O/hart$h.log" 2>&1 || { echo "MODEL ERROR $(tail -n 1 "$O/hart$h.log")"; exit 2; }
  timeout $((TL + 60)) "$ABC" -c "read_aiger $O/hart$h.pair.aig; bmc3 -F 60 -T $TL" > "$O/hart$h.trace.log" 2>&1
  w=$(broken "$O/hart$h.trace.log" "$O/hart$h.pair.aig.names") && echo "TRACE $w" || echo "TRACE NONE ($(tail -n 1 "$O/hart$h.trace.log" | cut -c1-100))"
  exit 0
fi
t=$SECONDS; : > "$O/none.txt"; python3 -I "$H/core_iso.py" undef "$O/core.aig" "$O/core.map" "$O/none.txt" "$O/undef.aig" || { echo "UNDEF ERROR"; exit 2; }
timeout $((TL + 60)) "$ABC" -c "read_aiger $O/undef.aig; iprove" > "$O/undef.log" 2>&1
grep -q "^UNSATISFIABLE" "$O/undef.log" && echo "UNDEF PASS no undefined bit can change a register or a named net of a core, in any state ($((SECONDS - t)) s)" || echo "UNDEF FAIL ($(tail -n 1 "$O/undef.log"))"
[ "$TRACE" != undef ] || exit 0
for h in 0 1; do
  t=$SECONDS; python3 -I "$H/hart_iso.py" "$O/core.aig" "$O/core.map" "$H/claims_hart$h.txt" "$O/hart$h.step.aig" "$O/hart$h.pair.aig" > "$O/hart$h.log" 2>&1
  echo "hart $h whatever hart $((1 - h)) does: $(grep -E '^HART_ISO|FAIL|ERROR|Error' "$O/hart$h.log" | tail -n 1) ($((SECONDS - t)) s)"
  t=$SECONDS; timeout 900 "$ABC" -c "read_aiger $O/hart$h.step.aig; iprove" > "$O/hart$h.step.log" 2>&1
  grep -q "^UNSATISFIABLE" "$O/hart$h.step.log" && r=PASS || r="NOT PROVED: $(tail -n 1 "$O/hart$h.step.log" | cut -c1-80)"
  echo "HART_STEP $r the same sets of registers, one clock at a time, by a SAT solver ($((SECONDS - t)) s)"
  sed "s/^claim slot .*/claim u_hart$((1 - h)).pc/; /^claim_/d; /^claim out/d; /^claim u_rf/d; /^claim g_tg/d; /^zero_if /d" "$H/claims_hart$h.txt" > "$O/hart$h.reach.txt"
  python3 -I "$H/hart_iso.py" "$O/core.aig" "$O/core.map" "$O/hart$h.reach.txt" - "$O/hart$h.reach.aig" > /dev/null 2>&1
  timeout 300 "$ABC" -c "read_aiger $O/hart$h.reach.aig; bmc3 -F 60 -T 240" > "$O/hart$h.reach.log" 2>&1
  w=$(broken "$O/hart$h.reach.log" "$O/hart$h.reach.aig.names") && echo "HART_REACH PASS hart $((1 - h)) does go another way in the two copies: $w" || echo "HART_REACH FAIL ($(tail -n 1 "$O/hart$h.reach.log" | cut -c1-80))"
done
