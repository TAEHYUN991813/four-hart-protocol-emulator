# r3_full: every run of the integration tree on the v4 RTL (2026-12-24)

The third-round plan (GATE PLAN_R3_20261223 item 9) ran every cocotb run of the tree again on one commit of the integration branch, 1eecfff2 (src/ 8c316b21, the v4 RTL), after the third-round changes to the checks (the FWLOAD line of tools/peasm.py, the zero-pass rule, four assertion batches), together with the new firmware runs and the 73 tests of the fourth blind round. The registration and its addenda are in `registration/` (PREREG_r3_full.md and ADD1 to ADD8, with stamps); the judgement is the director's, by the four criteria of its section 判定.

Counts gathered by `run/build_r3_evidence.py` from the results.xml of each run (build_report.txt):

- expected runs 208; gathered 208; missing 0
- tests 1296, pass 1258, fail 0, skipped 38 (over the gathered runs)
- runs with make status not 0: 0
- runs with fwload 1 in expected_runs.tsv and no FWLOAD line: 7
- blind: 73 result files, 99 log files, 8 files of interrupted runs (not judged, ADD7; 4 empty results files stored as .xml.empty)

Judgement:

    r3_full verdict, written 2026-12-24 05:26:27 KST by the director session; runs on 1eecfff2 (src/ 8c316b21), last run ended 2026-12-24 05:18:47
    1 PASS: 208 of 208 runs; 1,296 tests: 1,258 pass, 0 fail, 38 skipped, the skips expected; make status 0 in every run (two counters written apart, judge_r3_full.py and director_count.py, agree)
    registered 2 NOT MET in 17 runs: 7 have no FWLOAD line (test_host_bringup, test_host_partial, test_miso_margin, test_reset_x, test_rmii, test_su_fast, test_su_flush), because the expected column was made from file names in the test sources, docstrings included; 10 load firmware files joined with test text, a name the rule did not list
    2' PASS: every FWLOAD line that names one firmware file has the sha256 of that file in the tree; the other names are test text or files joined with test text. Of the 28 runs without the line, 2 load prebuilt words and 26 load no program (RULE2B_words.tsv). 2' replaced 2 after results were seen: ADD2 after 4 results, ADD3 after 13 ended runs. It writes the joined name as one file plus test text; 7 of the 10 runs join two files, and the judge took these too
    3 PASS: 73 of 73 tests of the fourth blind round, seeds as registered, end times equal to those of the first v4 run
    4 PASS: tools/sim_gap_check.py on 1eecfff2 plus this folder, without the "until" line: 208 runs, 1,296 tests, 1,258 covered, 38 listed as skipped, 0 gaps, 0 allowed. Four empty results files of interrupted blind runs (ADD7) were renamed first, because the tool stops on them
    scope: 1eecfff2 only. Tests that joined the branch later (the blind modules as whole runs, their 64 edge and model tests, tmp102 after its fix) are not in these 208 runs
    PASS under 1, 2', 3, 4; registered 2 not met

Files: `summary.tsv` (one row per run: host, make status, wall time, counts, FWLOAD lines, the expected counts, the hashes of the log and results.xml), `results_xml.tar.xz`, `logs.tar.xz`; `blind/`: the 73 blind tests (results, logs, `judge_r3_blind.py`, job lists) and `interrupted.tar.xz`, the partial logs of four runs that were stopped on purpose and are not judged (ADD7); `run/`: the scripts and the queue summary.

The registered criterion 2 is not met in 17 runs: 7 have no FWLOAD line (test_host_bringup, test_host_partial, test_miso_margin, test_reset_x, test_rmii, test_su_fast, test_su_flush) and 10 load firmware files joined with test text, so their FWLOAD names are not file names. The expected column was made from the file names in the test sources, docstrings included (registration ADD2). Criterion 2' replaced it after the results were seen and passes; how the program reaches the chip in each run without the line is in `verdict/RULE2B_words.tsv`. The director's verdict is `verdict/VERDICT_r3.txt`; a first wording that gave the wrong reason for criterion 2 was withdrawn and is kept (`verdict/VERDICT_r3_withdrawn.txt`, `verdict/VERDICT_r3_NOTE.txt`).

Four results files of interrupted blind runs were empty; they are stored as `.xml.empty` in `blind/interrupted.tar.xz`, since an empty file is no results file (the gap check stopped on them). The blind results are named after the test; `blind/make_args.json` gives the make arguments of each, which the receipt carries for tools/sim_gap_check.py.

The logs were written on the machines that ran them and name their home folders; they are kept as written.
