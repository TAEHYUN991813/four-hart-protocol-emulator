# board_sg_8ead8296_20261226

The 20 new firmware gave the outputs of their simulation in both runs (35 windows a run, 11 input controls).

Board replay of the new firmware of the sigrok list (`heldout/sigrok_list/`, commit f2c7d505) on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip), by the same rule as the replays of the other firmware ([third set](../board_rest3_8ead8296_20261226)). Registered before the run: `registration/PREREG_board_sg.md.txt` (in Korean), its file list `registration/SHA256SUMS_board_sg.txt` with its OpenTimestamps proof.

## Rows and result

20 rows, one per firmware of the list whose sigrok judgement passed (`iec` is a copy of a firmware in `firmware/` and `lpc` differs from sigrok, so neither is here): `sg_aud`, `sg_flexray`, `sg_maple_bus`, `sg_ac97`, `sg_signature`, `sg_avr_pdi`, `sg_dcf77`, `sg_seven_segment`, `sg_st7735`, `sg_miller`, `sg_sda2506`, `sg_tdm_audio`, `sg_tlc5620`, `sg_stepper_motor`, `sg_swim`, `sg_em4305`, `sg_am230x`, `sg_dsi`, `sg_t55xx`, `sg_em4100`. Each has one test, so one replay table. All were ready when the list was closed (`registration/sg_table_at_registration.tsv`): the simulation passed, the RTL replay of the table matches the simulation, no clock has the chip and the test side driving one pin at once with different values, and every table fits the replayer. 11 input controls, of the one-bit kind only. Both runs must pass (own rows with no mismatch and 98 % of the states seen, expected-value controls FAIL, input controls within 4 clocks of their prediction, the fixed controls `055_jtag_idcode` and `000_abz` PASS).

Board end line: `PASS 2 of 2 runs max_vccint_mA 5125 <board evidence>/board_sg_v4_8ead8296_20261226_0556`; VCCINT at most 5125 mA.

| Run | Verdict |
|---|---|
| run 1 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 20 of 20 |
| run 2 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 20 of 20 |

This shows that these firmware give, on the FPGA emulation of the chip, the outputs of their simulation; whether sigrok reads those outputs is judged in `heldout/sigrok_list/`.

## Files

- `registration/`: the registration (Korean), its file list and proof, the bit md5, the row table and summary, the table of all rows at the close, the runner differences.
- `runs/`: the runner's step log and monitor; per run the verdict, the result lines and the judge outputs; the run folder packed without the raw captures (`*.tar.xz`, with the files not packed listed by SHA-256).
- `evidence/board_sg_8ead8296_20261226/tools/`: the tools that simulated the rows, prepared the tables, closed the list and wrote the registration, and the overlap check.
- `attempt1/`: an earlier start of the set, not counted: one window of its run 2 was not captured. Every other row came out as registered.
- `_subs.txt`, `original_files.sha256`: as in the other board folders.
