#!/bin/bash
# 비간섭 증명 전부: 두 코어 사이 양쪽 방향, 한 코어의 두 hart 사이 양쪽 방향, 그리고 대조군
# usage: run_all.sh <RTL folder> <log folder>
#   The proofs run on a copy of the RTL whose falling-edge registers are written with rising edges (half_clock.py); half_clock_proof.py proves that the copy is the chip.
#   JOBS: searches of the controls at the same time (default 1). YOSYS and ABC name the tools (Yosys 0.69+156 and its yosys-abc in the logged run), STUB is formal/sram_free_stub.v, MACRO the folder macro/.
set -u
H=$(cd "$(dirname "$(realpath "$0")")" && pwd); R=$1; O=$2; mkdir -p "$O"; fail=0
echo "SRC $(cat "$R"/*.v | sha256sum | cut -c1-16) (all .v files of the folder, in name order) and STUB $(sha256sum < "$STUB" | cut -c1-16); $("$YOSYS" -V | cut -c1-60)"
python3 -I "$H/half_clock.py" "$R" "$O/rtl" || exit 1; for f in project.v pe_pad.v pe_pblock.v; do diff "$R/$f" "$O/rtl/$f"; done > "$O/half_clock.diff"
python3 -I "$H/rules_test.py" "$H" || fail=1
echo "== the copy is the chip"; bash "$H/run_half_clock_proof.sh" "$R" "$O/rtl" "$O/half" | tee "$O/half.txt"; grep -q '^HALF_CLOCK_ALL PASS' "$O/half.txt" || fail=1
echo "== the state from which the searches between the cores start"; bash "$H/run_start_state.sh" "$R" "$O/rtl" "$O/start" | tee "$O/start.txt"; grep -q '^START_STATE PASS' "$O/start.txt" || fail=1; R=$(realpath "$O/rtl")
for c in 0 1; do
  echo "== core $c, whatever core $((1 - c)) does"; bash "$H/run_chip.sh" "$R" "$H/claims_core$c.txt" "$O/core$c" | tee "$O/core$c.txt"
  [ "$(grep -cE '^(UNDEF|STRUCT_REST|PAIR|REACH) PASS' "$O/core$c.txt")" = 4 ] || fail=1; rm -f "$O/core$c"/*.map "$O/core$c"/*.aig
done
echo "== the two harts of a core"; bash "$H/run_harts.sh" "$R" "$O/harts" | tee "$O/harts.txt"
[ "$(grep -cE '^UNDEF PASS|HART_ISO PASS|^HART_STEP PASS|^HART_REACH PASS' "$O/harts.txt")" = 7 ] || fail=1; rm -f "$O/harts"/*.map "$O/harts"/*.aig
echo "PROOFS $([ $fail = 0 ] && echo PASS || echo FAIL)"
echo "== the search of the controls on the RTL as it is: it must find nothing"
none() {  # $1 name, $2 label, then the command
  local k=$1 l=$2; shift 2; "$@" | grep '^TRACE' | sed "s/^/$l: /" > "$O/$k.txt"; rm -f "$O/$k"/*.map "$O/$k"/*.aig; }
wait_for() { while [ "$(jobs -rp | wc -l)" -ge "${JOBS:-1}" ]; do wait -n; done; }
T1=${TL:-600}; export TL=300
for c in 0 1; do wait_for; none none$c "core $c" bash "$H/run_chip.sh" "$R" "$H/claims_core$c.txt" "$O/none$c" trace & done
for h in 0 1; do wait_for; none nonehart$h "hart $h" bash "$H/run_harts.sh" "$R" "$O/nonehart$h" trace $h & done; wait
cat "$O"/none[01].txt "$O"/nonehart[01].txt; [ "$(cat "$O"/none[01].txt "$O"/nonehart[01].txt | grep -c 'TRACE NONE')" = 4 ] || fail=1
export TL=$T1; echo "== controls"; bash "$H/run_controls.sh" "$R" "$O/controls" | tee "$O/controls.txt"; tail -n 1 "$O/controls.txt" | grep -q '^CONTROLS PASS' || fail=1
echo "NONINTERFERENCE_ALL $([ $fail = 0 ] && echo PASS || echo FAIL)"
