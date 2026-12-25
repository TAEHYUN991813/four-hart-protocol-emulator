# claims B on the merged commit c277596b

- Proves: the 23 rows of docs/claims.md other than the eight long ones (batch B) give their expected last lines and exit codes on a single-commit copy of c277596b (v4/merge-r4-20261224 = the merge of v4/r4-bundle-sub2 042dc351 into v4/next-sub3-20261224; src/ 8c316b21, tree 84b87b7e).
- Registration: registration/PREREG_claims_B2_v4.md, stamped 12:25:24 (SHA256SUMS_claims_B2_v4.txt.ots) before the start at 12:26:19. One exception the registration states itself: doc_controls expects "DOC_CONTROLS PASS (28 of 28 planted errors caught; 2 need the development history, not run)" instead of the claims.md line, because a single-commit copy has no history (judge_claims_B2_sub2.py, REG).
- Input fingerprint: CLAIMS_FP SAME (24 items, 0 differ) against fp_A_ADD5 (registration/fp_compare_B_c277596b.txt).
- Run: linux-mini, taskset -c 14,15, nice 10, rows one after another, 12:26:19 to 12:32:20 (progress: started on linux-mini cores 14,15 nice 10 jane_claims_v4/runB_c277596b).
- Result: judge.txt, CLAIMS_B PASS: 23 rows, 0 not as expected.
- runs.tsv: the header line is added here (as in claims_B_8c316b21_20261224); the run wrote rows only.
