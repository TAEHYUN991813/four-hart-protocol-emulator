# board_newfw_278a2d1c_20261223

Board replay of the new firmware of c1050123 (spi_device_mode, can_gen with the intermission fix, modbus256, modbus_master256, dmx512_tx, dmx512_rx) on the v2 replayer bit 278a2d1c (ZCU104, clock regions Y0 to Y3), registered in `registration/PREREG_board_newfw.md` before the first run. FPGA emulation of the v2 RTL, not a chip: the bit was built from the src tree 6e63a908 (commit 886ffd37), which differs from the v2 src a3aca5e2, from whose simulation the expected outputs come, in one line of `config.json` (`GRT_LAYER_ADJUSTMENTS`, a routing setting of the ASIC flow that the FPGA build does not read). In an FPGA emulation silicon timing, supply and temperature are not seen, and the partner devices are cocotb models whose inputs the replayer plays at their simulated times.

## Result

| Started | Evidence (40_BOARD_EVIDENCE_20261119/) | Rule for the input controls | Result |
|---|---|---|---|
| 07:57 | board_newfw_278a2d1c_20261223_0757 | ADD1 (stamped before this start): the prediction at the capture's heartbeat phase, 4 clocks | PASS 2 of 2 runs, max VCCINT 4,625 mA (170 samples, 4,125 to 4,625) |

Both runs (`attempt2_0757/run1`, `run2`): the 8 rows of the new firmware BOARD_OWN_JUDGE:PASS with 0 mismatches (for example nf_mb_slave256 1586/1586 states, 16,650 and 16,651 samples; nf_dmx_univ 10128/10128, 75,414); the controls 055_jtag_idcode and 000_abz PASS; the 8 expected-value controls (one value changed) FAIL; the 4 input controls CONTROL_OK; no retry was needed (no retry.log).

| Input control | Run 1 (phase: first mismatch, board / prediction) | Run 2 |
|---|---|---|
| nf_mb_slave256__in | 6314: 555,364 / 555,364 | 5790: 554,654 / 554,654 |
| nf_spi_mode__in (fixed prediction) | 7535: 241,804 / 241,804 | 4458: 241,804 / 241,804 |
| nf_can_gap125__in | 4127: 133,248 / 133,248 | 4299: 133,248 / 133,248 |
| nf_dmx_univ__in | 6074: 280,454 / 280,454 | 4696: 280,454 / 280,454 |

nf_mb_slave256__in matched the table at two heartbeat phases (6314 and 5790) other than the one at which the phase rule was found (2750).

## The rule for the input controls (ADD1)

- The first registration asked for a first mismatch within 4 clocks of one fixed prediction. ADD1 changed this after captures of the board had been seen, tells what they showed, and was stamped before the runs above.
- Why one fixed number is not enough, computed by `r2_tools/phase_scan.py` (the simulation, storage rule and judge of the mock capture, for each of the 8192 phases of the heartbeat sample, ila_ts bit 12 rising): the changed firmware stops answering after clock 549,256, so the first mismatch is set by the next heartbeat sample, whose phase differs from capture to capture. nf_mb_slave256__in: 549,257 to 555,364 by phase (5,609 values); phase 3932 of the mock gives the registered 552,796, phase 2750 of the board 551,614. nf_can_gap125__in 133,248 and nf_dmx_univ__in 280,454 at every phase. nf_spi_mode__in (computed after the stamp): 241,804 at 8,163 phases, 241,775 to 241,803 at 29, so the registered rule rejects 25 of 8192 (`registration/NOTE_ADD1_spi_scan.md`). The four tables were computed on two PCs (linux-mini and fpga-work) and are equal in every value.
- The rule (`r2_tools/first_mismatch_r2.py`): read the phase from the samples that repeat the sample before them, in the 65,536 clocks up to the first mismatch (all equal and at least 3), and compare with the table at that phase within 4 clocks; the judge must still say FAIL. A row without a table keeps the fixed prediction (nf_spi_mode__in).
- Negative tests of the rule on earlier captures (no board run): the right phase gives CONTROL_OK; a forced wrong phase (3932) CONTROL_BAD; the captures of the unchanged firmware (nf_mb_slave256, nf_can_gap125) CONTROL_BAD (their judge says PASS); the nf_mb_slave256__in capture against another row's table CONTROL_BAD.
- Before the ILA is armed the runner tries again when the JTAG target is not found (at most 3 tries, 5 s apart, retry.log); after ARMED there is no retry.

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
- `r2_tools/`: the runners of the runs above (copies of the registered ones with only the ADD1 changes), the new input-control tool, the phase scan and NEWFW_R2_GO.
- `phase_tables/`: the four tables (`*.phase.json`, the first mismatch for each phase) and the registered fixed predictions (`*.predict`).
- `attempt2_0757/`: verdicts, RESULT_lines, steps, the judge outputs of the input controls and the VCCINT summary of the runs above. `attempt1_0707/`: the start before ADD1, not counted. The ILA captures stay in 40_BOARD_EVIDENCE_20261119.
