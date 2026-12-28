# x64: the 64 blind-round task tests on the v2 and the v4 chip

Jobs without a result when this folder was made (2026-12-24 08:46:11 KST): none.

Registered in registration/PREREG_x64.md (2026-12-23 21:44:11 KST) before any job ran, with ADD1, ADD2, ADD2a and ADD3 (the last three jobs run once more on taehyun, for speed only; both results count); each SHA256SUMS file has an OpenTimestamps proof. Each job runs one test with COCOTB_TESTCASE on a tree of the v4 RTL (src 8c316b21) or the v2 RTL (src a3aca5e2), make arguments as in jobs_result.tsv.

## Results: 124 of 128 jobs as expected

None is without a result. The other 4 are two tests, on v2 and on v4. Each is marked skip unless a variable is set, and cocotb 2.0 runs a test that is named with COCOTB_TESTCASE even so.

- `test_ds1302_edge_count_1000`: it needs `DS1302_SCALED=1` and `DS1302_FW=../firmware/ds1302_tick10us.pe`. The registered command did not give the firmware, so the run loaded `firmware/ds1302.pe` (second = 1,000 ms) and the second had not changed 10 ms after the write. With both set it passes (ADD2 below).
- `test_cbm_iec_edge_debug`: it needs `CBM_IEC_CASE` and ends with KeyError without it, as ADD2 predicted before these two jobs ran.

## ADD3: the last three jobs once more on taehyun

- For speed only (linux-mini ran them more than twice as slowly); same trees, same make arguments, the linux-mini runs left to finish; both results count and a job fails if either result differs from the expectation (column second_result(ADD3)).
- The ADD3 text was written before the first of these runs started; its OpenTimestamps stamp finished about 1 s after the first run started (05:47:36.9 against 05:47:37.85 KST, with taehyun's clock 0.92 s behind), an hour before any result.

## ADD2 and ADD2a (add2/)

- count_1000 with DS1302_SCALED=1 DS1302_FW=../firmware/ds1302_tick10us.pe: pass on v2 and v4; on v4 the log loads firmware/ds1302_tick10us.pe, sha256 b43bb6e08a37b56d (the v2 tree logs no FWLOAD line; the environment is in add2/note.txt).
- The default condition, without naming the tests: a module that only imports the two tests, run with COCOTB_TEST_MODULES, gives TESTS=2 SKIP=2 FAIL=0 on v2 and v4.

## Files

- jobs_result.tsv: one row per job: tree, host, the make arguments, expected, the state of the picked test, counts, make status, wall time, verdict, FWLOAD lines.
- results_xml_v4/v2.tar.xz, logs_v4/v2.tar.xz: the results.xml and log of every job with a result.
- registration/: the four registration texts, their SHA256SUMS and .ots, expected.tsv, jobs.tsv.

## Limits

- The command lines of the task sessions (their out/ folders) were not found, so jobs.tsv could not be compared with them. The environment variables the seven modules and their helpers read, and the docstrings, were read instead; count_1000 was the only test that asks for a value.
- A run split by test name ignores skip marks; expected values taken from a whole-module run do not hold for such a run.
