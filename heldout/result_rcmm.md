# Result, blind-3 task 8: rcmm (Philips RC-MM sender and receiver)

Firmware `firmware/rcmm.pe` (hart 0 only), test `test/test_rcmm.py` with the model `test/rcmm_model.py`
(SB-Projects RC-MM). Evidence: `evidence/blind3_rcmm_20261214/`. Note: the prereg list named
docs/su.md; it was renamed docs/pblock.md before the freeze and was read under that name.

| Column | Value |
|---|---|
| Started | 2026-12-13T16:20:19Z |
| first passing test | 2026-12-13T17:02:59Z: all 5 tests, run 2 (`run2.log` / `run2_results.xml` written at that time). Before the test correction, run 1 (ended 16:30:11Z, `run1.log`) already passed `test_rcmm_model` and the firmware test `test_rcmm_tx_args`; its other 3 tests failed with the test's own OverflowError (failure table row 1) |
| ended | 2026-12-13T17:41:37Z |
| Time taken | 1 h 23 min (of the 8 h box); 2 full runs, no firmware change after the first version |
| Firmware words | 172 (prereg estimate about 120, range 60 to 180) |
| Setting bytes | 0 (no Protocol Block, no setting register) |
| External judge | none (libirmp missing). `ir_irmp` of libsigrokdecode 71f4514 is listed by sigrok-cli 0.7.2 but its decode raises LibraryError `libirmp.so: cannot open shared object file` on the clean control (VCD of P0 from the passing `test_rcmm_tx` run, `judge_clean_p0.vcd`, command and output in `judge_clean_irmp.txt`). Per the rules the condition (the library decodes RC-MM in the installed version) is not met; the library was not built |
| Negative control of the judge | not reached: the clean control already fails, so controls 2 and 3 cannot give a meaningful answer |
| Tests / firmware controls | 5 / 5 pass (`test_rcmm_model`, `test_rcmm_tx`, `test_rcmm_tx_args`, `test_rcmm_rx`, `test_rcmm_rx_boundary`), no late flag. Sender measured: carrier 27.760 us every period (-0.06 %), duty 25.1 %, gaps 3504 / 3492 us. Controls in `test/fw_controls/`: `rcmm_bug_40khz.pe` fails `test_rcmm_tx` (carrier 25.000 us); `rcmm_bug_swap.pe` (01 and 10 swapped both ways) fails `test_rcmm_tx` and `test_rcmm_rx`; `rcmm_bug_nogap.pe` (no rejection between space windows) fails `test_rcmm_rx_boundary` (reports the 01+85 us sequence). The clean firmware passes the same tests (run 2) |
| What the chip could not do | nothing the tests ask. Limits of this firmware (not of the RTL): one hart does both directions, so the receiver is blind while a message is sent and for the 3.5 ms free time after it, and a host request waits while a message is received; space windows are centre +- 60 us (model +- 55 us) and mark windows 92..264 / 310..520 us (model 100..250 / 330..500), i.e. slightly more tolerant than the model |
| Outcome | pass by the tests and controls; external judge none (libirmp missing, allowed by the condition of the rules) |

Test correction: `test_rcmm.py` request()/report() byte count (`nbits // 8` -> `(nbits + 7) // 8`), commit 988e087d of the model session cherry-picked alone as 858a0ace; heldout/failures_rcmm.md row 1. Run 1 (before) and run 2 (after) are kept side by side.
