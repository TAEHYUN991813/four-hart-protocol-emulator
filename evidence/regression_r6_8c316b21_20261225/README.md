# r6_full: every run of tools/ci_shards.py on commit e2efae78 (2026-12-25)

This is the full regression of the submitted design, run from the start after the test bench was fixed: `Bench.start()` of `test/test.py` started one more clock generator each time a test called it, so tests that called it more than once ran faster than 50 MHz (7db21906; e2efae78 raised the reference of `test_pdm_mic_external` and corrected docs/pdm.md and docs/test_gaps.md). Every run that `tools/ci_shards.py runs` lists at commit e2efae78 ran on it, together with the frozen tests of the fourth blind round that the blind rule sends back (`blind_decision_r5.tsv`). The registration is in `registration/` (PREREG_r7_full.md with its stamp; the copies of the two earlier registrations of this regression, r6_full on f171a0d3 and r6b_full on 69b0d820, are beside it); the judgement is the director's, by the criteria of its section 판정. Eight runs were cut off when the PC they ran on (window-mini) shut down; they were run again from the start under addendum ADD1 of the registration, and both attempts are kept: the first in `cut_off_first_attempts/` (logs, the rows the dispatcher wrote, the check that they were only cut off, and the registered judge run with and without those rows), the second in the tables of this folder. The cut off runs: `blind.test_mbus_300`, `test_amiga_kbd_edge`, `test_can_b500`, `test_ds1302_edge.rest`, `test_hdq_ext`, `test_mbus.rest`, `test_modbus_master`, `test_wiegand`.

Counts gathered by `run/build_r5_evidence.py` from the results.xml of each run (build_report.txt):

- expected runs 239; gathered 239; missing 0
- tests 1473, pass 1435, fail 0, skipped 38 (over the gathered runs); other_part 114 (tests of a split module that another of its runs ran; not in tests or skipped)
- runs with make status not 0: 0; runs with a failed test: 0
- blind: 73 tests listed, 73 gathered, tests 917, pass 73, fail 0, skipped 844
- wall time summed over the gathered rows: 714873 s (198.6 h); other_hosts files 0; attempt files 2
- copied: registration 13, verdict 4, run 19; second copies of split-module results (units_xml.tar.xz): 13
- cut off by a PC shutdown and run again from the start: 8 runs (blind.test_mbus_300, test_amiga_kbd_edge, test_can_b500, test_ds1302_edge.rest, test_hdq_ext, test_mbus.rest, test_modbus_master, test_wiegand) on window-mini; first attempts kept in cut_off_first_attempts/ (22 files)

Judgement:

    PASS under 1, 2', 3 and 4 by judge (b) of addendum ADD1, with the eight runs that a PC shutdown cut off run again from the start; judge (a), as registered with their first attempts, NOT_PASS on those eight; a second counter of the result files ALL EQUAL
    
    r7_full verdict, written 2026-12-25 15:31:48 KST by the director session; runs on e2efae78 (src/ 8c316b21), last run ended 2026-12-25 15:31:34
    judge (a), as registered, with the first attempts of the eight runs that were cut off: R5_FULL commit e2efae78: rule 1 NOT_PASS: ok 232 bad 7 no_result 0 missing 0 of 239; rule 2-prime PASS (0 problems, 0 pending); rule 3 NOT_PASS: 72 of 73 blind tests (bad 1, no result 0, logs with the r3 sim time 73)
    judge (b), PREREG_r7_full_ADD1, the eight runs made again from the start: R5_FULL commit e2efae78: rule 1 PASS: ok 239 bad 0 no_result 0 missing 0 of 239; rule 2-prime PASS (0 problems, 0 pending); rule 3 PASS: 73 of 73 blind tests (bad 0, no result 0, logs with the r3 sim time 73)
    second counter (director_count.py, reads only the result files): ALL EQUAL; 239 runs, 1587 tests in the table: {'pass': 1435, 'unpicked': 114, 'skipped': 38}
    cut off: at 2026-12-25 12:17:10 one PC (window-mini) shut its Linux down by itself while eight runs were going; they are listed as FAILED in (a) and in q/FAIL.txt, their logs are in add1_cutoff/first_attempts/, and each was run again from the start under a registration stamped before the second start
    4: read in the tree of the evidence commit (tools/sim_gap_check.py with the 15 'until' lines of the regression removed)

Files: `summary.tsv` (one row per run: host, make status, wall time, counts, FWLOAD lines, the expected counts, the hashes of the log and results.xml), `results_xml.tar.xz`, `logs.tar.xz`; `blind/` (the blind tests, named blind.<test>, with `make_args.json` for tools/sim_gap_check.py); `other_hosts.tar.xz` (a run that ran on two machines: the files not in its row; all are counted) and `attempts.tar.xz` (attempts put back by the dispatcher) where there were any; `run/`: the dispatcher, its settings and the queue records; `verdict/`: the judgement outputs.

The column `other_part` of `summary.tsv` counts the tests of a split module (make arguments with COCOTB_TESTCASE) that this run did not pick; cocotb writes them as skipped, but each of them ran in another run of the same module, which the registered judge checked (the expected value `unpicked` of the registration's expected tests). They are left out of `tests` and `skip` (tests = pass + fail + skip).

`units_xml.tar.xz` holds a second copy of the results file of each run that is one part of a split module (make arguments with COCOTB_TESTCASE), named unit.<run>.xml, with that run's make arguments in `unit_make_args.json` and the receipt; tools/sim_gap_check.py places such a copy on every part of the module, while a file named after a run counts for that run only. The copies are the same bytes; no test is counted twice (summary.tsv and the totals read results_xml.tar.xz only).

The tools that gather this folder and check it (run/build_r5_evidence.py, the second copies of the split runs above, and the log-line check of tools/evidence_check.py for runs that pick tests) were corrected after a rehearsal with made-up r5 results on 2026-12-24 at about 20:10, before the regression ended; the rehearsal found that a split run's results counted for that part only (43 gaps) and that its log line counts only the picked tests.

`cut_off_first_attempts/` holds the files of the addendum for the cut off runs: its registration and stamp, the dispatcher's rows of the first attempts (`first_rows_summary.tsv`, `FAIL_first.txt`), their logs (`first_attempts/`), the shutdown record of the PC, the check that each first attempt was only cut off (`check_cutoff.py`, `check_cutoff.out`), and the registered judge run twice (`judge_add1.sh`): `judge_a.out` on the queue table as the dispatcher wrote it (`q_summary_all_as_written.tsv` there, first attempts in, so it must not pass), `judge_b.out` on the same table without the rows of the first attempts (the judgement). `run/q_summary_all.tsv` and the tables of this folder are the second; `run/q_FAIL.txt` still lists the first attempts.

The logs were written on the machines that ran them and name their home folders; they are kept as written.
