# r3_full: every run of the integration tree on the v4 RTL (2026-12-24)

The third-round plan (GATE PLAN_R3_20261223 item 9) ran every cocotb run of the tree again on one commit of the integration branch, 1eecfff2 (src/ 8c316b21, the v4 RTL), after the third-round changes to the checks (the FWLOAD line of tools/peasm.py, the zero-pass rule, four assertion batches), together with the new firmware runs and the 73 tests of the fourth blind round. The registration and its addenda are in `registration/` (PREREG_r3_full.md and ADD1 to ADD8, with stamps); the judgement is the director's, by the four criteria of its section 判定.

Counts gathered by `run/build_r3_evidence.py` from the results.xml of each run (build_report.txt):

- expected runs 208; gathered 208; missing 0
- tests 1296, pass 1258, fail 0, skipped 38 (over the gathered runs)
- runs with make status not 0: 0
- runs with fwload 1 in expected_runs.tsv and no FWLOAD line: 7
- blind: 73 result files, 99 log files, 8 files of interrupted runs (not judged, ADD7; 4 empty results files stored as .xml.empty)

Judgement (the director's, `verdict/VERDICT_r3.txt`): criteria 1, 3 and 4 as registered. Criterion 1: 208 of 208 runs, with the 38 skips expected. Criterion 3: 73 of 73 tests of the fourth blind round, seeds as registered. Criterion 4: `tools/sim_gap_check.py` finds 0 gaps. Criterion 2, a FWLOAD line for each firmware file, is not as registered in 17 runs; criterion 2', written after results had been seen, replaced it. These runs are on 1eecfff2 only. The run of record of the whole tree is [regression_r6_8c316b21_20261225](../regression_r6_8c316b21_20261225).

Files: `summary.tsv` (one row per run: host, make status, wall time, counts, FWLOAD lines, the expected counts, the hashes of the log and results.xml), `results_xml.tar.xz`, `logs.tar.xz`; `blind/`: the 73 blind tests (results, logs, `judge_r3_blind.py`, job lists) and `interrupted.tar.xz`, the partial logs of four runs that were stopped on purpose and are not judged (ADD7); `run/`: the scripts and the queue summary.

Of the 17 runs under criterion 2, 7 have no FWLOAD line (test_host_bringup, test_host_partial, test_miso_margin, test_reset_x, test_rmii, test_su_fast, test_su_flush) and 10 load firmware files joined with test text, so their FWLOAD names are not file names. The expected column was made from the file names in the test sources, docstrings included (registration ADD2). How the program reaches the chip in each run without the line is in `verdict/RULE2B_words.tsv`.

Four results files of interrupted blind runs were empty; they are stored as `.xml.empty` in `blind/interrupted.tar.xz`, since an empty file is no results file. The blind results are named after the test; `blind/make_args.json` gives the make arguments of each, which the receipt carries for tools/sim_gap_check.py.

The logs were written on the machines that ran them and name their home folders; they are kept as written.
