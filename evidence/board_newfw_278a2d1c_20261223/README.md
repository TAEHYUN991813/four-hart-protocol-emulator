# board_newfw_278a2d1c_20261223

Board replay of the new firmware of c1050123 (spi_device_mode, can_gen with the intermission fix, modbus256, modbus_master256, dmx512_tx, dmx512_rx) on the v2 replayer bit 278a2d1c (ZCU104, clock regions Y0 to Y3), registered in `registration/PREREG_board_newfw.md` before the first run. FPGA emulation of the v2 RTL, not a chip: the bit was built from the src tree 6e63a908 (commit 886ffd37), which differs from the v2 src a3aca5e2, from whose simulation the expected outputs come, in one line of `config.json` (`GRT_LAYER_ADJUSTMENTS`, a routing setting of the ASIC flow that the FPGA build does not read). In an FPGA emulation silicon timing, supply and temperature are not seen, and the partner devices are cocotb models whose inputs the replayer plays at their simulated times.

## Result

| Attempt | Evidence (40_BOARD_EVIDENCE_20261119/) | Rule for the input controls | Result |
|---|---|---|---|
| 1, 07:07 | board_newfw_278a2d1c_20261223_0707 | registered: first mismatch within 4 clocks of one fixed prediction | NOT_PASS: run 1 INCOMPLETE; run 2 not run |
| 2, 07:57 | board_newfw_278a2d1c_20261223_0757 | ADD1 (stamped before attempt 2): the prediction at the capture's heartbeat phase, 4 clocks | PASS 2 of 2 runs, max VCCINT 4,625 mA (170 samples, 4,125 to 4,625) |

Attempt 2, both runs (`attempt2_0757/run1`, `run2`): the 8 rows of the new firmware BOARD_OWN_JUDGE:PASS with 0 mismatches (for example nf_mb_slave256 1586/1586 states, 16,650 and 16,651 samples; nf_dmx_univ 10128/10128, 75,414); the controls 055_jtag_idcode and 000_abz PASS; the 8 expected-value controls (one value changed) FAIL; the 4 input controls CONTROL_OK; no retry was needed (no retry.log).

| Input control | Attempt 1 (phase: first mismatch, board / prediction) | Attempt 2 run 1 | Attempt 2 run 2 |
|---|---|---|---|
| nf_mb_slave256__in | 2750: 551,614 / 552,796, CONTROL_BAD | 6314: 555,364 / 555,364 | 5790: 554,654 / 554,654 |
| nf_spi_mode__in (registered rule in both attempts) | 5917: 241,804 / 241,804 | 7535: 241,804 / 241,804 | 4458: 241,804 / 241,804 |
| nf_can_gap125__in | 1805: 133,248 / 133,248 | 4127: 133,248 / 133,248 | 4299: 133,248 / 133,248 |
| nf_dmx_univ__in | NOTRUN (Labtoolstcl 44-199 before arming) | 6074: 280,454 / 280,454 | 4696: 280,454 / 280,454 |

nf_mb_slave256__in matched the table at three different heartbeat phases (2750 by the rejudge of attempt 1, 6314 and 5790 in attempt 2), so the phase rule holds at phases other than the one it was found at.

## Why the rule changed (after attempt 1, ADD1)

- Attempt 1: nf_mb_slave256__in CONTROL_BAD (first mismatch 551,614 against the prediction 552,796) and nf_dmx_univ__in NOTRUN (`ERROR: [Labtoolstcl 44-199] No matching targets found` before the ILA was armed; the retry covered connect_hw_server failures only). The rule was changed after these results were seen.
- Cause, recomputed by `r2_tools/phase_scan.py` (the simulation, storage rule and judge of the mock capture, for each of the 8192 phases of the heartbeat sample, ila_ts bit 12 rising): the changed firmware stops answering after clock 549,256, so the first mismatch is set by the next heartbeat sample, whose phase differs from capture to capture. nf_mb_slave256__in: 549,257 to 555,364 by phase (5,609 values); phase 3932 of the mock gives the registered 552,796, phase 2750 of the board 551,614. nf_can_gap125__in 133,248 and nf_dmx_univ__in 280,454 at every phase. nf_spi_mode__in (computed after the stamp): 241,804 at 8,163 phases, 241,775 to 241,803 at 29, so the registered rule rejects 25 of 8192 (`registration/NOTE_ADD1_spi_scan.md`). The four tables were computed on two PCs (linux-mini and fpga-work) and are equal in every value.
- New rule (`r2_tools/first_mismatch_r2.py`): read the phase from the samples that repeat the sample before them, in the 65,536 clocks up to the first mismatch (all equal and at least 3), and compare with the table at that phase within 4 clocks; the judge must still say FAIL. A row without a table keeps the registered rule (nf_spi_mode__in in attempt 2).
- Negative tests of the new rule on the captures of attempt 1 (no board run): the right phase gives CONTROL_OK; a forced wrong phase (3932) CONTROL_BAD; the captures of the unchanged firmware (nf_mb_slave256, nf_can_gap125) CONTROL_BAD (their judge says PASS); the nf_mb_slave256__in capture against another row's table CONTROL_BAD.
- Rejudged with the new rule, attempt 1 gives CONTROL_OK for three input controls and NOTRUN for one: still INCOMPLETE, and not counted as a PASS.
- Labtoolstcl 44-199 joined the retry before arming (at most 3 tries, 5 s apart, retry.log); after ARMED there is no retry.

## What was changed in the copied files

To keep private strings out of the repository, absolute paths were replaced in 11 copied text files (listed in `_subs.txt` as CHANGED):

| Replaced | Placeholder | Times |
|---|---|---|
| the absolute folder of the board evidence on the work machine | `<board evidence>/` | 74 |
| other absolute folders of the work machine | `<work>/`, `<work>` | 8 |
| the home folder on the work machine | `<work home>/` | 2 |
| the home folder on the board | `<board home>/` | 1 |

Nothing else was changed. `original_files.sha256` lists the SHA-256 of these files before the replacement, so a changed copy does not match its line there, nor, for the registered files, its line in the registration's hash list. A file with an OpenTimestamps proof is kept unchanged. One such file, `registration/SHA256SUMS_board_newfw.txt`, was left out at first (`LEFT_OUT` in `_subs.txt`), because it holds absolute paths. It was added on 2026-12-25, byte for byte, so that its proof `SHA256SUMS_board_newfw.txt.ots` can be checked here.

## Files

- `registration/`: the PREREG, ADD1 and the hash lists with their OTS stamps; `NOTE_ADD1_spi_scan.md.txt` (written after the stamp, not used by the verdict). The three Markdown files are byte copies renamed to `.md.txt`: they name paths of GATE/v2_20261220/board_newfw, not of this repository, and an OTS proof checks the bytes, not the name (`ots verify -f PREREG_board_newfw_ADD1.md.txt PREREG_board_newfw_ADD1.md.ots`).
- `r2_tools/`: the runners of attempt 2 (copies of the registered ones with only the ADD1 changes), the new input-control tool, the phase scan and NEWFW_R2_GO.
- `phase_tables/`: the four tables (`*.phase.json`, the first mismatch for each phase) and the registered fixed predictions (`*.predict`).
- `attempt1_0707/`, `attempt2_0757/`: verdicts, RESULT_lines, steps and the judge outputs of the input controls; attempt 2 also the VCCINT summary. The ILA captures stay in 40_BOARD_EVIDENCE_20261119.
