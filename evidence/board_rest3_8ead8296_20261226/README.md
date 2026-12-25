# board_rest3_8ead8296_20261226

Board replay, third set, of firmware rows on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip), after the first set ([board_rest1_8ead8296_20261225](../board_rest1_8ead8296_20261225), NOT_PASS) and the second ([board_rest2_8ead8296_20261225](../board_rest2_8ead8296_20261225), PASS 2 of 2). Registered before the run: `registration/PREREG_board_rest3.md.txt` (in Korean), its file list `registration/SHA256SUMS_board_rest3.txt` with its OpenTimestamps proof. The list of rows was closed at the time the registration names (read by `date`), and the rows that were not ready then, or cannot be replayed, are listed there with the reason; there is no fourth set.

## Rows and result

10 own rows that were in neither earlier set, whose pipeline had finished, whose mock judgement passed and whose simulations have no stretch where the chip and the test side drive one pin at once with different values: `002_apa102`, `003_arinc429`, `006_biss`, `012_dali_gear`, `060_knx`, `068_morse`, `069_nec_rx`, `new_ds1302_tick10us`, `new_mbus`, `104_sirc_rx`. 5 input controls, of the one-bit kind only. The rule is that of the earlier sets: both runs must pass (own rows with no mismatch and 98 % of the states seen, expected-value controls FAIL, input controls within 4 clocks of their prediction, the fixed controls `055_jtag_idcode` and `000_abz` PASS).

Board end line: `PASS 2 of 2 runs max_vccint_mA 5125 <board evidence>/board_rest3_v4_8ead8296_20261226_0213`; VCCINT at most 5125 mA.

| Run | Verdict |
|---|---|
| run 1 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 10 of 10 |
| run 2 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 10 of 10 |

## Files

- `registration/`: the registration (Korean), its file list and proofs, the bit md5, the row table and summary, the table of all candidates at the close, the runner differences.
- `runs/`: the runner's step log and monitor; per run the verdict, the result lines and the judge outputs; the run folder packed without the raw captures (`*.tar.xz`, with the files not packed listed by SHA-256).
- `evidence/board_rest3_8ead8296_20261226/tools/`: the tools that closed the list and wrote the registration, and the overlap check.
- `_subs.txt`, `original_files.sha256`: as in the other board folders.
