# claims B on the regression evidence commit be162494

- Proves: 30 of the 31 rows of docs/claims.md (the A fingerprint differed, so the eight long rows ran too) give their expected last lines and exit codes on a single-commit copy of be162494; doc_controls does not (see the last line) (v4/e-r7-sub3; src/ 8c316b21, tree 2d9125aa).
- Registration: registration/PREREG_claims_B3_v4.md, stamped 15:48:25 (SHA256SUMS_claims_B3_v4.txt.ots) before the start at 15:49:21. No exception: every row is judged against the claims.md of the commit (judge_claims_B3.py).
- Input fingerprint: DIFF firmware 9d416ab410a9 -> 956d066c3a54 against fp_A_ADD6 (registration/fp_compare_B3_be162494.txt).
- Run: linux-mini, taskset -c 14,15, nice 10, rows one after another, 15:49:21 to 17:41:37 (progress: started on linux-mini cores 14,15 nice 10 jane_claims_v4/runB3_be162494).
- Result: judge.txt, CLAIMS_B FAIL: 31 rows (want 31), 1 not as expected.
- runs.tsv: the header line is added here (as in claims_B_8c316b21_20261224); the run wrote rows only.
- Run on be162494; the folder is committed on ab117667, which differs from be162494 in two documents only (docs/submission_details.md, docs/numbers/first_screen.md). doc_controls failed on be162494: one planted error was not applied, because its anchor in docs/submission_details.md did not occur exactly once, the sentence that ab117667 corrects.
