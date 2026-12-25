# test_tmp102 full module on fw/midread-20261224 355c3ec1, three runs (registered 2026-12-24 01:21:07 KST)

Purpose: the whole test_tmp102 module on the tmp102 fix (355c3ec1, src/ 8c316b21, v4), before the fix branch can go into the integration branch (that still waits for r3_full PASS).

Trees: three copies of `git archive 355c3ec1` (src macro test tools firmware info.yaml spec) in tree_A, tree_B, tree_C; nothing in them is edited.

Split by COCOTB_TESTCASE (checked before the start: the three lists are disjoint and their union is exactly the 9 @cocotb.test functions of test/test_tmp102.py at 355c3ec1; all_tests.txt, shard_A/B/C.txt):
- A: test_tmp102_realtime_conversion_and_rates (12,040 s in the v4 regression)
- B: test_tmp102_realtime_linux_driver (8,122 s)
- C: the other 7, with the new test_tmp102_read_across_conversion_end (about 8,650 s)

Command in each tree_X/test: `taskset -c 0-9 nice -n 10 make -B NODUMP=1 COCOTB_TEST_MODULES=test_tmp102 COCOTB_TESTCASE=<list of shard_X.txt, comma separated>`, Icarus Verilog, cocotb 2.0.1, on fpga-work.

Start: when r3_full's test_tmp102 has ended and fpga-work has at most 6 vvp running (9 with these three) and load at most 40.

Judgement, from each tree_X/test/results.xml only:
- PASS: every run has results.xml, the testcase names in it are exactly its list (A 1, B 1, C 7; 9 in all), and none has a failure, error or skipped element.
- Anything else (missing results.xml, fewer or other testcases, a skip, a timeout, a failure) is not PASS and is reported as it is; no rerun is counted instead of the first run without a new registration.
Expected: PASS (the 8 old tests do not read the temperature across a conversion end except by chance; the new test passed alone on window-mini).
