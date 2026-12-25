#!/bin/bash
# 커밋 전에 문서와 증거 검사(DOCLINKS, README_NUMBERS, LEDGER_CHECK, EVIDENCE_CHECK, FORMAL_STAMPS, PRIVATE_HISTORY_MAP, TMO_LINT, SIM_GAP, CI_SHARDS)와 docs.yaml 의 빠른 검사 둘(mutrun list, ASM_COMPAT)을 돌려 하나라도 PASS 가 아니면 1 로 끝나는 검사
# usage: tools/precommit.sh   (from anywhere in the tree; tools/githooks/pre-commit calls it)
# The checks read the working tree, not only what is staged, so a file another session left
# unstaged and broken stops the commit too. Every check of .github/workflows/docs.yaml is here but
# doc_controls.py (about 10 minutes in one process, and two of its controls need the development history), so a
# commit that passes here does not stop the docs workflow at its start.
# Run once before a push (not on every commit): python3 tools/doc_controls.py --jobs 4 (2 minutes;
# in a clone with the full history all its controls run).
cd "$(git rev-parse --show-toplevel)" || exit 1
fail=0
for c in "doclinks.py|DOCLINKS PASS" "readme_numbers.py check|README_NUMBERS PASS" "ledger_check.py check|LEDGER_CHECK PASS" \
         "evidence_check.py check|EVIDENCE_CHECK PASS" "evidence_check.py formal|FORMAL_STAMPS PASS" \
         "private_history_map.py check|PRIVATE_HISTORY_MAP PASS" \
         "tmo_lint.py --allow tools/tmo_lint_allow.txt firmware/*.pe|TMO_LINT files=" "sim_gap_check.py|SIM_GAP PASS" \
         "ci_shards.py check|CI_SHARDS PASS"; do
  out=$(python3 tools/${c%%|*} 2>&1); rc=$?; last=$(echo "$out" | tail -1)
  # the exit status counts too: the TMO_LINT summary line starts the same way when a warning is open
  if [[ $rc == 0 && $last == "${c#*|}"* ]]; then echo "precommit: $last"
  else echo "precommit: FAIL tools/${c%%|*}: $last"; echo "$out" | grep -v "^NOTE\|^ok " | tail -5 | sed 's/^/  /'; fail=1; fi
done
# the other fast steps of docs.yaml, judged by their exit status (mutrun list prints no PASS line)
for c in "python3 tools/mutation/mutrun.py list|MUTRUN_LIST" "python3 test/check_asm_compat.py|ASM_COMPAT"; do
  out=$(eval "${c%%|*}" 2>&1); rc=$?; last=$(echo "$out" | tail -1)
  if [ $rc = 0 ]; then echo "precommit: ${c#*|} rc 0: $last"
  else echo "precommit: FAIL ${c%%|*} (rc $rc): $last"; echo "$out" | tail -5 | sed 's/^/  /'; fail=1; fi
done
[ $fail = 0 ] && echo "PRECOMMIT PASS (11 checks)" || echo "PRECOMMIT FAIL: commit stopped"
exit $fail
