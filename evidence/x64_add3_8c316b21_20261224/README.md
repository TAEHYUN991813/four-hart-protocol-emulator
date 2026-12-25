# x64 ADD3: the last three x64 jobs, the registered run and a second run on taehyun

Made 2026-12-24 08:47:33 KST. Registered in registration/PREREG_x64_ADD3.md (OpenTimestamps proof in registration/). The text was written before the first second run started; its stamp finished about 1 s after that start (05:47:36.9 against 05:47:37.85 KST, with taehyun's clock 0.92 s behind), an hour before any result.

## Verdict: PASS (the registered judge, rejudge_x64_sub2.py: every job as expected in both runs)

| job | registered run (PREREG_x64), linux-mini | second run (ADD3), taehyun | simulated end (both) |
|---|---|---|---|
| test_mbus_edge_longest_answer@v4 | pass, 21,497 s | pass, 4,662 s | 312,619,260 ns |
| test_mbus_edge_every_fault@v2 | pass, 13,837 s | pass, 2,847 s | 193,184,380 ns |
| test_mbus_edge_600@v2 | pass, 10,139 s | pass, 2,279 s | 153,234,120 ns |

- Why a second run: speed only. The three jobs ran more than twice as slowly on linux-mini; the linux-mini runs were left to finish. Both results count; a job fails if either differs from the expectation (pass). Each run: TESTS=13 PASS=1 SKIP=12 FAIL=0, make 0 (the twelve skips are the tests not named by COCOTB_TESTCASE).
- Same trees (v4: eb4ff994, src 8c316b21; v2: bb5418bd, src a3aca5e2) and the same make arguments (jobs_result.tsv) in both runs.
- Files: results/<job>.xml is the registered run, results/<job>.add3.xml the second run; logs/ likewise (xz); jobs_result.tsv has one row per run; registration/.
- The registered runs are also in evidence/x64_8c316b21_a3aca5e2_20261224 (its jobs_result.tsv names the second run in the column second_result(ADD3)).
