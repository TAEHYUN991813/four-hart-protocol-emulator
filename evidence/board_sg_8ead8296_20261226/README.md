# board_sg_8ead8296_20261226

First attempt incomplete by a tool fault, then, by the registered rule, the whole set run once more: it passed. In the second attempt the 20 new firmware gave the outputs of their simulation in both runs (35 windows a run, 11 input controls); both attempts are in this folder (section First attempt).

Board replay of the new firmware of the sigrok list (`heldout/sigrok_list/`, commit f2c7d505) on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip), by the same rule as the replays of the other firmware ([third set](../board_rest3_8ead8296_20261226)). Registered before the run: `registration/PREREG_board_sg.md.txt` (in Korean), its file list `registration/SHA256SUMS_board_sg.txt` with its OpenTimestamps proof.

## Rows and result

20 rows, one per firmware of the list whose sigrok judgement passed (`iec` is a copy of a firmware in `firmware/` and `lpc` differs from sigrok, so neither is here): `sg_aud`, `sg_flexray`, `sg_maple_bus`, `sg_ac97`, `sg_signature`, `sg_avr_pdi`, `sg_dcf77`, `sg_seven_segment`, `sg_st7735`, `sg_miller`, `sg_sda2506`, `sg_tdm_audio`, `sg_tlc5620`, `sg_stepper_motor`, `sg_swim`, `sg_em4305`, `sg_am230x`, `sg_dsi`, `sg_t55xx`, `sg_em4100`. Each has one test, so one replay table. All were ready when the list was closed (`registration/sg_table_at_registration.tsv`): the simulation passed, the RTL replay of the table matches the simulation, no clock has the chip and the test side driving one pin at once with different values, and every table fits the replayer. 11 input controls, of the one-bit kind only. Both runs must pass (own rows with no mismatch and 98 % of the states seen, expected-value controls FAIL, input controls within 4 clocks of their prediction, the fixed controls `055_jtag_idcode` and `000_abz` PASS).

Board end line: `PASS 2 of 2 runs max_vccint_mA 5125 <board evidence>/board_sg_v4_8ead8296_20261226_0556`; VCCINT at most 5125 mA.

| Run | Verdict |
|---|---|
| run 1 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 20 of 20 |
| run 2 | NEWFW_RUN PASS fail [] incomplete [] invalid []; own rows PASS 20 of 20 |

## First attempt

The runs above are the second attempt. The first attempt (`attempt1/`, same registration, same runner) ended `NOT_PASS run 2: NEWFW_RUN INCOMPLETE fail [] incomplete ['sg_dsi'] invalid []`, VCCINT at most 5125 mA. The board rule followed by this registration (that of the first replay of new firmware, line 89 of its registration) runs the whole set once more when a run is incomplete by a tool fault (logic analyzer arming, cable, cs_server) and stops if the second is incomplete too; the operator's note is `attempt1/NOTE_attempt1_incomplete.md` (Korean). What happened:

In run 2 the one window of `sg_dsi` was not judged; every other row of run 2, and every row of run 1, passed. The cause is in the runner, not in a mismatch:

1. The first start of Vivado for that window failed before arming: `connect_hw_server` gave `Error during cs_server initialization` (`attempt1/run2` log `sg_dsi_w0.ila.try1.log`), and the runner retried, as registered, at 05:46:36.
2. The runner then checks the window's log for `ARMED` or for a connect failure. The new Vivado writes that log through a redirect of a background subshell, and the check ran before the redirect had emptied it: it first saw the failure line of the first try, then, on the next read, the emptied log, and so left the retry loop with no `ARMED` line. It wrote `NOTRUN ... reason=ILA not armed window 0 ()` and stopped the window at 05:46:36 (the time of the window's go file).
3. The second Vivado went on by itself: it armed at 05:46:58 and triggered at 05:47:03 without the player being started, so its capture (`sg_dsi_w0.csv`) is not a replay and was not judged.

So the first attempt was NOT_PASS (incomplete), which the rule repeats once. The input control of the same row (`sg_dsi__in`) ran later in run 2 and gave its prediction (first mismatch at clock 11090, as in run 1). A fix for later runs is to empty the window's log before each try; it is not applied to this run.

This shows that these firmware give, on the FPGA emulation of the chip, the outputs of their simulation; whether sigrok reads those outputs is judged in `heldout/sigrok_list/`.

## Files

- `registration/`: the registration (Korean), its file list and proof, the bit md5, the row table and summary, the table of all rows at the close, the runner differences.
- `runs/`: the runner's step log and monitor; per run the verdict, the result lines and the judge outputs; the run folder packed without the raw captures (`*.tar.xz`, with the files not packed listed by SHA-256).
- `evidence/board_sg_8ead8296_20261226/tools/`: the tools that simulated the rows, prepared the tables, closed the list and wrote the registration, and the overlap check.
- `_subs.txt`, `original_files.sha256`: as in the other board folders.
