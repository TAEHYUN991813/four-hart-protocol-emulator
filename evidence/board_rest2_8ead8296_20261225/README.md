# board_rest2_8ead8296_20261225

Board replay, second set, of firmware rows on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip), after the first set ([board_rest1_8ead8296_20261225](../board_rest1_8ead8296_20261225), NOT_PASS in its run 1). Registered before the run: `registration/PREREG_board_rest2.md.txt` (in Korean), its file list `registration/SHA256SUMS_board_rest2.txt` with its OpenTimestamps proof.

The first set's NOT_PASS and its causes stay as they are; this set is counted on its own.

## Main rows (the verdict)

35 own rows: the 32 rows that passed in the first set's run 1 and three new rows (`028_eth_pb`, `051_j1708`, `053_joybus`) whose simulations have no stretch where the chip and the test side drive one pin at once with different values. 30 input controls: the 29 that were within their prediction in the first set, and the one-bit control of `053_joybus`. The rule is the first set's: both runs must pass (own rows with no mismatch and 98 % of the states seen, expected-value controls FAIL, input controls within 4 clocks of their prediction, the fixed controls `055_jtag_idcode` and `000_abz` PASS).

Board end line: `PASS 2 of 2 runs max_vccint_mA 5250 <board evidence>/board_rest2_v4_8ead8296_20261225_2238`; VCCINT at most 5250 mA.

| Run | Verdict of the main rows | Diagnostic step (not in the verdict) |
|---|---|---|
| run 1 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 35 of 35 | DIAG_END MASKED PASS 4 of 4, controls failing as required 8 of 8 |
| run 2 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 35 of 35 | DIAG_END MASKED PASS 4 of 4, controls failing as required 8 of 8 |

## Diagnostic step (not in the verdict, counted apart)

Made after the first set's result, so not added to any PASS count:

- Four of the first set's five FAIL rows (`093_rffe`, `129_usb_dev`, `131_usb_ls`, `132_usb_ls_h`) judged with a masked judge (`evidence/board_rest2_8ead8296_20261225/tools/judge_masked.py`): the chip's output enables in every stored sample, the pin values outside the stretches where both sides drive one pin; the stretches come from the simulation only (`registration/masked/`, `registration/masked_counts.tsv`). Each row has two controls that must FAIL: one bit of a chip-only stretch moved 3 clocks, and the enables moved 2 clocks. `095_sbw` is left out: its dedicated output also differs inside such a stretch.
- The three input controls that missed their prediction in the first set, each replayed twice, once after `140_ws2812` and once after `117_ssi`, to test whether memory left by the row before changes them (no verdict; the lines as the runner wrote them):

The runner marked these 12 rows NOTRUN (`ADD9G_INVALID ... STITCH <name> OK`): the plans of the copied rows kept the job name of the original row, and the runner looks for the copy's name. The replay and the capture of every row ran to the end, and the same captures were read afterwards with the runner's tools (`evidence/board_rest2_8ead8296_20261225/tools/offline_diag_inputs.py`, `runs/run<n>_diag/offline_inputs.txt`); the six rows before the controls all pass there.

| Run | Input control (`_a` after ws2812, `_b` after ssi) | First mismatch on the board | Prediction | Within 4 clocks |
|---|---|---|---|---|
| run 1 | `018_dmx__in_a` | 110539 | 110428 | CONTROL_BAD |
| run 1 | `018_dmx__in_b` | 111145 | 110428 | CONTROL_BAD |
| run 1 | `083_ps2_device__in_a` | 36222 | 36700 | CONTROL_BAD |
| run 1 | `083_ps2_device__in_b` | 34784 | 36700 | CONTROL_BAD |
| run 1 | `new_hdq_device__in_a` | 314125 | 315228 | CONTROL_BAD |
| run 1 | `new_hdq_device__in_b` | 304320 | 315228 | CONTROL_BAD |
| run 2 | `018_dmx__in_a` | 110341 | 110428 | CONTROL_BAD |
| run 2 | `018_dmx__in_b` | 104966 | 110428 | CONTROL_BAD |
| run 2 | `083_ps2_device__in_a` | 34172 | 36700 | CONTROL_BAD |
| run 2 | `083_ps2_device__in_b` | 32720 | 36700 | CONTROL_BAD |
| run 2 | `new_hdq_device__in_a` | 317076 | 315228 | CONTROL_BAD |
| run 2 | `new_hdq_device__in_b` | 330089 | 315228 | CONTROL_BAD |

The first mismatch moves from run to run even after the same row, and differs from the first set's: what changes it is not the memory left by the row before. The cause is not determined.

## Files

- `registration/`: the registration (Korean), its file list and proofs, the bit md5, the two row tables, the row summary, the masks and their controls, the table of all candidates at registration, the runner differences.
- `runs/`: the runner's step log and monitor; per run and per diagnostic step the verdict, the result lines and the judge outputs; the captures of the four masked rows (xz); the run folder packed without the other raw captures (`*.tar.xz`, with the files not packed listed by SHA-256).
- `evidence/board_rest2_8ead8296_20261225/tools/`: the masked judge, the diagnostic judge, and the tools that made the masks, the controls and the overlap check.
- `_subs.txt`, `original_files.sha256`: as in the other board folders.
