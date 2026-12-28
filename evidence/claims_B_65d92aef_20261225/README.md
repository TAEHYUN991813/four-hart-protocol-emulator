# claims B, the addendum ADD1: six rows on the coverage commit 65d92aef

- Proves: the six rows of docs/claims.md whose inputs changed after be162494 (evidence, ledger, readme_numbers, doclinks, doc_controls, phmap) give their expected last lines and exit codes on a single-commit copy of 65d92aef (v4/cov-sub2; src/ 8c316b21). doc_controls: 28 of 28 planted errors caught.
- Why: the inputs of these six rows changed between be162494 and 65d92aef. The addendum runs these rows again, and only those; the run on be162494 has its own folder ([claims_B_be162494_20261225](../claims_B_be162494_20261225)).
- Registration: registration/PREREG_claims_B3_ADD1.md, stamped 2026-12-25 18:19:42 (SHA256SUMS_claims_B3_ADD1.txt.ots) before the start at 18:20:09. Before the stamp, start_claims_B3_ADD1.sh checked that exactly these six B rows read a changed path (b_rows_inputs_be162494_65d92aef.txt) and that the files the eight A rows read are those of claims A ADD8 (fp_compare_ADD8_65d92aef.txt: CLAIMS_FP SAME, 25 items). The other 17 B rows read the same files as on be162494, so their B3 results stand.
- Judge: judge_claims_B3_ADD1.py, a copy of judge_claims_B3.py that counts exactly these six rows; every row is judged against the claims.md of 65d92aef, with no exception.
- Run: linux-mini, taskset -c 14,15, nice 10, rows one after another, 18:20:09 to 18:26:40.
- Result: judge.txt, CLAIMS_B PASS: 6 rows (want 6), 0 not as expected.
- runs.tsv: the header line is added here; the run wrote rows only. logs/: one log per row; env.txt and qrun.out as the runner wrote them.
