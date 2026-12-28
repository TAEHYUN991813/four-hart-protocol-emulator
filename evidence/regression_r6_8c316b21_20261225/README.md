# r6_full: every run of tools/ci_shards.py on commit e2efae78 (2026-12-25)

This is the full regression of the submitted design, run from the start with the test bench of commit 7db21906, which keeps a single clock generator running. Every run that `tools/ci_shards.py runs` lists at commit e2efae78 ran on it, together with the frozen tests of the fourth blind round that the blind rule sends back (`blind_decision_r5.tsv`). The registration is in `registration/` (PREREG_r7_full.md with its stamp; the copies of the two earlier registrations of this regression, r6_full on f171a0d3 and r6b_full on 69b0d820, are beside it); the judgement is the director's, by the criteria of its section 판정. Eight runs were interrupted when the PC they ran on (window-mini) shut down. Each was run again from the start under addendum ADD1 of the registration, stamped before the second start, and the judgement counts the second start. The records of the first start are in `cut_off_first_attempts/`. The eight runs: `blind.test_mbus_300`, `test_amiga_kbd_edge`, `test_can_b500`, `test_ds1302_edge.rest`, `test_hdq_ext`, `test_mbus.rest`, `test_modbus_master`, `test_wiegand`.

Counts gathered by `run/build_r5_evidence.py` from the results.xml of each run (build_report.txt):

- expected runs 239; gathered 239; missing 0
- tests 1473, pass 1435, fail 0, skipped 38 (over the gathered runs); other_part 114 (tests of a split module that another of its runs ran; not in tests or skipped)
- runs with make status not 0: 0; runs with a failed test: 0
- blind: 73 tests listed, 73 gathered, tests 917, pass 73, fail 0, skipped 844
- wall time summed over the gathered rows: 714873 s (198.6 h); other_hosts files 0; attempt files 2
- copied: registration 13, verdict 4, run 19; second copies of split-module results (units_xml.tar.xz): 13

Judgement: PASS under rules 1, 2', 3 and 4 by judge (b) of addendum ADD1, which counts the second start of the eight interrupted runs. Rule 1: 239 of 239 runs. Rule 2-prime: 0 problems. Rule 3: 73 of 73 blind tests. A second counter, which reads only the result files, gives the same counts (ALL EQUAL: 239 runs, 1587 tests in the table, of them 1435 pass, 114 unpicked and 38 skipped). ADD1 was written after the shutdown; `verdict/VERDICT_r7.txt` has the output of the judge with and without the interrupted starts.

Files: `summary.tsv` (one row per run: host, make status, wall time, counts, FWLOAD lines, the expected counts, the hashes of the log and results.xml), `results_xml.tar.xz`, `logs.tar.xz`; `blind/` (the blind tests, named blind.<test>, with `make_args.json` for tools/sim_gap_check.py); `other_hosts.tar.xz` (a run that ran on two machines: the files not in its row; all are counted) and `attempts.tar.xz` (attempts put back by the dispatcher) where there were any; `run/`: the dispatcher, its settings and the queue records; `verdict/`: the judgement outputs.

The column `other_part` of `summary.tsv` counts the tests of a split module (make arguments with COCOTB_TESTCASE) that this run did not pick; cocotb writes them as skipped, but each of them ran in another run of the same module, which the registered judge checked (the expected value `unpicked` of the registration's expected tests). They are left out of `tests` and `skip` (tests = pass + fail + skip).

`units_xml.tar.xz` holds a second copy of the results file of each run that is one part of a split module (make arguments with COCOTB_TESTCASE), named unit.<run>.xml, with that run's make arguments in `unit_make_args.json` and the receipt; tools/sim_gap_check.py places such a copy on every part of the module, while a file named after a run counts for that run only. The copies are the same bytes; no test is counted twice (summary.tsv and the totals read results_xml.tar.xz only).

`cut_off_first_attempts/` holds the files of the addendum for the interrupted runs: its registration and stamp, the dispatcher's rows of the first starts (`first_rows_summary.tsv`, `FAIL_first.txt`), their logs (`first_attempts/`), the shutdown record of the PC, the check that each of them was only interrupted (`check_cutoff.py`, `check_cutoff.out`), and the registered judge run twice (`judge_add1.sh`): `judge_a.out` on the queue table as the dispatcher wrote it (`q_summary_all_as_written.tsv` there, with the first starts), `judge_b.out` on the same table without them (the judgement). `run/q_summary_all.tsv` and the tables of this folder are the second; `run/q_FAIL.txt` still lists the first starts.

The logs were written on the machines that ran them and name their home folders; they are kept as written.
