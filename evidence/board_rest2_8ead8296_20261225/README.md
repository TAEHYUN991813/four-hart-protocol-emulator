# board_rest2_8ead8296_20261225

Board replay, second set, of firmware rows on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip), after the first set ([board_rest1_8ead8296_20261225](../board_rest1_8ead8296_20261225)). Registered before the run: `registration/PREREG_board_rest2.md.txt` (in Korean), its file list `registration/SHA256SUMS_board_rest2.txt` with its OpenTimestamps proof.

This set is counted on its own. In run 1 of the first set five rows were outside their prediction; that verdict stays.

## Main rows (the verdict)

35 own rows: the 32 rows that passed in the first set's run 1 and three new rows (`028_eth_pb`, `051_j1708`, `053_joybus`) whose simulations have no stretch where the chip and the test side drive one pin at once with different values. 30 input controls: the 29 that were within their prediction in the first set, and the one-bit control of `053_joybus`. The rule is the first set's: both runs must pass (own rows with no mismatch and 98 % of the states seen, expected-value controls FAIL, input controls within 4 clocks of their prediction, the fixed controls `055_jtag_idcode` and `000_abz` PASS).

Board end line: `PASS 2 of 2 runs max_vccint_mA 5250 <board evidence>/board_rest2_v4_8ead8296_20261225_2238`; VCCINT at most 5250 mA.

| Run | Verdict of the main rows | Diagnostic step (not in the verdict) |
|---|---|---|
| run 1 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 35 of 35 | DIAG_END MASKED PASS 4 of 4, controls failing as required 8 of 8 |
| run 2 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 35 of 35 | DIAG_END MASKED PASS 4 of 4, controls failing as required 8 of 8 |

## Diagnostic step (not in the verdict, counted apart)

Made after the first set's result, so not added to any PASS count:

- Four rows in which the chip and the test side drive one pin at once in some stretches (`093_rffe`, `129_usb_dev`, `131_usb_ls`, `132_usb_ls_h`), judged with a masked judge (`evidence/board_rest2_8ead8296_20261225/tools/judge_masked.py`): the chip's output enables in every stored sample, the pin values outside the stretches where both sides drive one pin; the stretches come from the simulation only (`registration/masked/`, `registration/masked_counts.tsv`). Each row has two controls that must FAIL: one bit of a chip-only stretch moved 3 clocks, and the enables moved 2 clocks. `095_sbw` is left out: its dedicated output also differs inside such a stretch.
- Three input controls (`018_dmx__in`, `083_ps2_device__in`, `new_hdq_device__in`) are not among the main rows: their first mismatch moves from run to run by more than the 4 clocks of the rule. They were replayed twice in each run, without a verdict (`runs/run<n>_diag/offline_inputs.txt`). Why it moves is not known.

## Files

- `registration/`: the registration (Korean), its file list and proofs, the bit md5, the two row tables, the row summary, the masks and their controls, the table of all candidates at registration, the runner differences.
- `runs/`: the runner's step log and monitor; per run and per diagnostic step the verdict, the result lines and the judge outputs; the captures of the four masked rows (xz); the run folder packed without the other raw captures (`*.tar.xz`, with the files not packed listed by SHA-256).
- `evidence/board_rest2_8ead8296_20261225/tools/`: the masked judge, the diagnostic judge, and the tools that made the masks, the controls and the overlap check.
- `_subs.txt`, `original_files.sha256`: as in the other board folders.
