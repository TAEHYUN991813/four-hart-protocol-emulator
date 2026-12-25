#!/bin/bash
# 두 번째 Protocol Block 판(pe_pblock.v 를 ADV = 0 파라미터로)에 su, su_hm, su_pins 의 성질과 심은 버그를 그대로 돌려 성질 판정과 변이 판정을 나눠 내는 스크립트
# Usage: run_formal_su_adv0.sh [unused] [timeout_s]   (each script's logs: formal/logs/<name>_<timestamp>/)
# The three scripts read ../src/pe_pblock.v as they do for core 0's block (ADV 1); here SU_YS puts
# 'chparam -set ADV 0 pe_pblock;' before their prep, so the properties and the planted bugs run on
# the unit the chip instantiates as u_pblock1. These three are the ones whose properties hold for
# ADV 0 (G4: FIFOs, pins, pad rule, unit lengths, half-clock units, stuffing); the other su
# scripts check page 1, 2 or 3 functions (edge, line, pdbl, rxn, rbp, fast, rxgate) that ADV 0
# does not have.
# Output: ADV0_PROP lines (each script's property verdicts), ADV0_MUTANT lines (each planted bug:
# caught, or LIVES_ADV1_ONLY when it is in the list below of bugs in logic that ADV 0 removes,
# or SURVIVED), then SU_ADV0_ALL PASS when every property passes and no planted bug survives
# outside that list.
set -u
cd "$(dirname "$(realpath "$0")")"
TMO=${2:-14400}
# planted bugs (script:number) whose logic ADV 0 removes; empty: every bug must be caught
ADV1_ONLY=""
fail=0
for n in su su_hm su_pins; do
  out=$(SU_YS="chparam -set ADV 0 pe_pblock; " bash "./run_formal_$n.sh" "" "$TMO" 2>&1); rc=$?
  echo "$out" | grep -E '^logs:|^md5|^src' | sed "s/^/ADV0_INFO $n: /"
  while IFS= read -r l; do
    case "$l" in
      MUTANT\ *)
        i=$(echo "$l" | awk '{print $2}')
        if echo "$l" | grep -q " caught "; then echo "ADV0_MUTANT $n $l"
        elif echo "$l" | grep -q " SURVIVED " && echo " $ADV1_ONLY " | grep -q " $n:$i "; then
          echo "ADV0_MUTANT $n ${l/SURVIVED/LIVES_ADV1_ONLY}"
        else echo "ADV0_MUTANT $n $l"; fail=1; fi;;
      *_ALL\ PASS*|*_ALL\ FAIL*) ;;
      *\ PASS*|*\ FAIL*|*\ ERROR*|TOOL_MISSING*|YOSYS*)
        echo "ADV0_PROP $n $l"; echo "$l" | grep -q ' PASS' || fail=1;;
    esac
  done <<< "$out"
  echo "$out" | grep -qE '_ALL (PASS|FAIL)' || { echo "ADV0_PROP $n ERROR (no verdict line, rc $rc)"; fail=1; }
done
[ $fail -eq 0 ] && echo "SU_ADV0_ALL PASS" || echo "SU_ADV0_ALL FAIL"
