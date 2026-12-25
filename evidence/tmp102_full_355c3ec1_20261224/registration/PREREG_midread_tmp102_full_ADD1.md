# ADD1 to PREREG_midread_tmp102_full.md: judging with the skipped entries of COCOTB_TESTCASE (registered 2026-12-24 03:14:05 KST, before any results.xml exists)

Why: cocotb 2.0.1 writes every test of the module into results.xml when COCOTB_TESTCASE picks some, and marks the ones not picked with a skipped element. Seen in a run of this session (window-mini, test_ds18b20 with one test picked: the picked test without a child, the six others each with <skipped/>), and reported by sub2 (r4/sub2_proposals.md R4, x64/PREREG_x64_ADD1.md). The rule of the registration ("testcase names exactly its list, none has a skipped element") would therefore call every run NOT PASS even when every picked test passes. At the time of this addendum the three runs had been running since 02:27:42 and none had written results.xml (checked: 0 files).

New rule (replaces the judgement paragraph; nothing else changes):
- For each run X: results.xml exists; every name of shard_X.txt is a testcase in it with no failure, error or skipped child; every other testcase in it is a test of test_tmp102.py at 355c3ec1 and has a skipped child.
- Over the three runs: each of the 9 tests of all_tests.txt is run (not skipped) in exactly one run.
- PASS only if all of the above hold. A missing results.xml, a picked test that is skipped or missing, a failure, an error, a timeout, or a test run in two runs or in none is not PASS.
- The last lines that run3.sh prints (written under the old rule) are not the verdict; the verdict is the output of judge_add1.py in this folder, run once after the three runs end.
