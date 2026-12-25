# x64: the 64 blind-round task tests on the v2 and the v4 chip

Jobs without a result when this folder was made (2026-12-24 08:46:11 KST): none.

Registered in registration/PREREG_x64.md (2026-12-23 21:44:11 KST) before any job ran, with ADD1, ADD2, ADD2a and ADD3 (the last three jobs run once more on taehyun, for speed only; both results count); each SHA256SUMS file has an OpenTimestamps proof. Each job runs one test with COCOTB_TESTCASE on a tree of the v4 RTL (src 8c316b21) or the v2 RTL (src a3aca5e2), make arguments as in jobs_result.tsv.

## Registered verdict: FAIL (4 of 128 jobs not as expected; 0 without a result)

- test_ds1302_edge_count_1000 (v2, v4) failed. The test is marked skip unless DS1302_SCALED is set, and a run that names a test with COCOTB_TESTCASE runs it anyway (cocotb 2.0 ignores the skip mark of a named test). It also runs on firmware/ds1302_tick10us.pe, chosen with DS1302_FW, and the registered command did not give it: the run loaded firmware/ds1302.pe (second = 1,000 ms), so the second had not changed 10 ms after the write.
- test_cbm_iec_edge_debug (v2, v4) failed with KeyError 'CBM_IEC_CASE', predicted in ADD2 before these two jobs ran: the test is marked skip unless CBM_IEC_CASE is set, and naming it ran it.
- The other jobs ran as registered and gave the expected result.



## ADD3: the last three jobs once more on taehyun

- For speed only (linux-mini ran them more than twice as slowly); same trees, same make arguments, the linux-mini runs left to finish; both results count and a job fails if either result differs from the expectation (column second_result(ADD3)).
- The ADD3 text was written before the first of these runs started; its OpenTimestamps stamp finished about 1 s after the first run started (05:47:36.9 against 05:47:37.85 KST, with taehyun's clock 0.92 s behind), an hour before any result.

## ADD2 and ADD2a: PASS (add2/)

- count_1000 with DS1302_SCALED=1 DS1302_FW=../firmware/ds1302_tick10us.pe: pass on v2 and v4; on v4 the log loads firmware/ds1302_tick10us.pe, sha256 b43bb6e08a37b56d (the v2 tree logs no FWLOAD line; the environment is in add2/note.txt).
- The default condition, without naming the tests: a module that only imports the two tests, run with COCOTB_TEST_MODULES, gives TESTS=2 SKIP=2 FAIL=0 on v2 and v4.

## Files

- jobs_result.tsv: one row per job: tree, host, the make arguments, expected, the state of the picked test, counts, make status, wall time, verdict, FWLOAD lines.
- results_xml_v4/v2.tar.xz, logs_v4/v2.tar.xz: the results.xml and log of every job with a result.
- registration/: the four registration texts, their SHA256SUMS and .ots, expected.tsv, jobs.tsv.

## Limits

- The command lines of the task sessions (their out/ folders) were not found, so jobs.tsv could not be compared with them. The environment variables the seven modules and their helpers read, and the docstrings, were read instead; count_1000 was the only test that asks for a value.
- A run split by test name ignores skip marks; expected values taken from a whole-module run do not hold for such a run.
