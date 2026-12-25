# test_tmp102, the whole module on the tmp102 fix (2026-12-24)

The fix of the tmp102 firmware (fw/midread-20261224 355c3ec1, firmware/tmp102.pe and test/test_tmp102.py; the same blobs in the later commits of that branch) changed the two files of this module, so the module was run again in full on the v4 RTL (src/ 8c316b21), in three parts run at the same time on fpga-work (Icarus Verilog, cocotb 2.0.1), each in its own copy of `git archive 355c3ec1`:

| part | tests (COCOTB_TESTCASE) | wall | result (`judge_add1.out`) |
|---|---|---|---|
| A | test_tmp102_realtime_conversion_and_rates | 5,605 s | 1 of 1 pass |
| B | test_tmp102_realtime_linux_driver | 4,032 s | 1 of 1 pass |
| C | the other 7, with the new test_tmp102_read_across_conversion_end | 6,498 s | 7 of 7 pass |

Verdict: `MIDREAD_FULL_ADD1 PASS`: each of the 9 tests of the module ran in exactly one part and passed, and every test not picked in a part is marked skipped there. Started 02:27:42, ended 04:16:00 (`start.txt`, `done.txt`).

Registration (`registration/`, all stamped): PREREG_midread_tmp102_full.md (01:21:07, the split and its check, the command, the start condition) and ADD1 (03:1x, before any results.xml existed). ADD1 changed the judging rule: cocotb 2.0.1 writes every test of the module into results.xml when COCOTB_TESTCASE picks some and marks the others skipped, so the first rule ("none skipped") would have called every part NOT PASS whatever happened. `run3.log` keeps what the runner printed under the first rule (`MIDREAD_FULL NOT_PASS total 27`); by ADD1 that line is not the verdict, `judge_add1.py` is. The judge script was checked on made-up results files before use (all pass gives PASS; a planted failure and a missing file give NOT_PASS).

Files: `results_A.xml`, `results_B.xml`, `results_C.xml` (cocotb), `run_A.log.xz` and the two others (make output), `run3.log` (the runner), `judge_add1.out`.
