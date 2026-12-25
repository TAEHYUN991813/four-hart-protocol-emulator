# formal 스크립트의 심은 버그 루프가 함께 쓰는 판정 함수(SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED, ERROR)
# Source it from a run_formal_*.sh. caught is the only verdict that returns 0; every other one
# prints its own word and returns 1, so the caller counts it as a failure (director 11-24).
# mut_apply <i> <original> <out> <sed script>: writes the planted bug; 1 when sed fails or
#   changes nothing.
mut_apply() {
  local i=$1 orig=$2 out=$3 script=$4 err
  if ! err=$(sed "$script" "$orig" 2>&1 > "$out"); then
    echo "MUTANT $i SED_ERROR: ${err%%$'\n'*}"; return 1; fi
  if cmp -s "$orig" "$out"; then echo "MUTANT $i NOT_APPLIED: $script"; return 1; fi
  return 0
}
# mut_verdict <i> <smt2 file> <solver log> <mode> <description>: no smt2 file = YOSYS_ERR;
#   a counterexample = caught; a proof = SURVIVED; no status (timeout, crash) = ERROR.
mut_verdict() {
  local i=$1 smt2=$2 log=$3 mode=$4 desc=$5
  if [ ! -s "$smt2" ]; then echo "MUTANT $i YOSYS_ERR ($mode): $desc"; return 1; fi
  if grep -q "Status: FAILED" "$log" 2>/dev/null; then echo "MUTANT $i caught ($mode): $desc"; return 0; fi
  if grep -q "Status: PASSED" "$log" 2>/dev/null; then echo "MUTANT $i SURVIVED ($mode): $desc"; return 1; fi
  echo "MUTANT $i ERROR ($mode, no solver status): $desc"; return 1
}
