# board_newfw_8ead8296_20261224

Board replay of the new firmware of c1050123 (spi_device_mode, can_gen with the intermission fix, modbus256, modbus_master256, dmx512_tx, dmx512_rx; eight rows) on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc, ZCU104, clock regions Y0 to Y3, chip source commit a637e2c4, src tree 8c316b21, RTL_REV 0x10), registered in `registration/PREREG_board_newfw_v4.md` (Korean) before the run. It repeats the test of [board_newfw_278a2d1c_20261223](../board_newfw_278a2d1c_20261223) with only the bit changed, and uses from the start the input-control rule of that test's ADD1 (the first mismatch read at the capture's heartbeat phase); `nf_spi_mode__in` keeps the fixed prediction 241,804 within 4 clocks, and the phase table added for it after the v2 PASS was not copied. FPGA emulation of the v4 RTL, not a chip. The expected outputs come from the simulation of the v2 RTL; why they hold for v4 is section 2 of the registration. In an FPGA emulation silicon timing, supply and temperature are not seen, and the partner devices are cocotb models whose inputs the replayer plays at their simulated times.

## Result

| Attempt | Evidence (40_BOARD_EVIDENCE_20261119/) | Result |
|---|---|---|
| precheck, 12-23 21:49 | none (no board access) | `BOARD_NEWFW_PRECHECK_PASS bit 8ead829630165cd6dbc4a3b185615acc`; the board was then held by the eight-hour soak |
| 1, 12-24 01:28:40 | none | not run: `BOARD_NEWFW_STOP the soak holds the board lock`, exit code 9, before any bit was loaded. The soak had ended at 01:28:39 and its lock was still held; the registered runner was not changed |
| 2, 01:29:11 (runs 01:29:47 to 01:57:12) | board_newfw_v4_8ead8296_20261224_0129 | `BOARD_NEWFW_END PASS 2 of 2 runs max_vccint_mA 4875` |

Attempt 2 was started by a copy of the chain script that first waits for both board locks to be free (`attempt2_0129/chain2.log`: "locks free after 0 s").

Attempt 2, both runs (`attempt2_0129/run1`, `run2`, each `NEWFW_RUN PASS fail [] incomplete [] invalid []`):

- the 8 rows of the new firmware BOARD_OWN_JUDGE:PASS with 0 mismatches; states seen: nf_spi_mode 13060/13061, nf_can_gap125 4534/4534, nf_mb_slave256 1586/1586, nf_dmx_univ 10128/10128, nf_mb_master256 4236/4236, nf_mb_slave14700 68/68, nf_dmx_tx250 69/69, nf_dmx_rx250 380/380 (same in both runs; judged samples differ by at most 3 between the runs);
- the controls `055_jtag_idcode` and `000_abz` PASS;
- the 8 expected-value controls (one value changed) FAIL, as registered;
- the 4 input controls CONTROL_OK, the first mismatch equal to the simulation:

| Input control | Run 1 (phase: board / table) | Run 2 |
|---|---|---|
| nf_spi_mode__in (fixed prediction) | 241,804 / 241,804 | 241,804 / 241,804 |
| nf_can_gap125__in | 5519: 133,248 / 133,248 | 2382: 133,248 / 133,248 |
| nf_mb_slave256__in | 7041: 555,364 / 555,364 | 4781: 553,645 / 553,645 |
| nf_dmx_univ__in | 3336: 280,454 / 280,454 | 4665: 280,454 / 280,454 |

- no `*_INVALID` line, no retry.log (no retry was needed);
- board readings (`mon.txt`, 146 lines): VCCINT 4,250 to 4,875 mA, PS up to 47.2 C, PL up to 50.3 C, no reading with an alarm.

nf_mb_slave256__in matched its phase table at two more heartbeat phases (7041, 4781) than the three of the v2 test.

## Judgement against the registration

| Registered | Result |
|---|---|
| PASS of a run: 055 and 000 PASS, 8 rows PASS (0 mismatches, at least 98 % of the simulated states seen), 8 expected-value controls FAIL, 4 input controls CONTROL_OK, 0 `*_INVALID` lines | both runs |
| overall PASS: two consecutive runs PASS | PASS 2 of 2 |
| prediction: both runs PASS | held |
| prediction: first mismatch of the input controls as in section 4 | held, 8 of 8 |
| prediction: VCCINT at most 5,000 mA (earlier maximum of this bit) | 4,875 mA, held |

`registration/RESULT_board_newfw_v4.md.txt` (the director's result note, Korean) also records that the registered judge, run again on the captures, gives PASS for both runs with byte-equal judge files, and that the 147 registered SHA-256 all matched after the run (checked again with `sha256sum -c` on 2026-12-24 when this folder was built, 0 mismatches).

Clean-up after the verdicts: in both runs the replay's clean-up command that stops the chip failed with `SyntaxError: EOL while scanning string literal` (`run1/03_logs/restore.txt` and `run2/03_logs/restore.txt` in the archive), the known quoting defect of the v2 runner that the registration names (section 1.1) and that this copy kept; it runs after the verdict, and the idle bit was loaded at the end (`idle bit at end rc 0`).

## What was changed in the copied files

Private strings were replaced in the copied text files with the placeholders and rules of the packaging script of `board_v4_8ead8296_20261223` (`build_excerpt_v4.py`): the absolute folder of the board evidence (`<board evidence>/`), other work folders (`<work>/`, `<work>`), the home folder on the board (`<board home>`), the JTAG cable serial (`xilinx_tcf/Xilinx/<cable serial>`) and the board's LAN address (`<board address>`). `_subs.txt` gives the count of each and every changed file (`CHANGED`), including the members of the archive (`<archive>!<member>`). `original_files.sha256` gives the SHA-256 before the change of every file kept outside the archive and of every changed archive member, so a changed copy does not match its line there, nor, for a registered file, its line in the registration's hash list.

A file with an OpenTimestamps proof is kept unchanged. Two such files hold absolute paths and were left out at first (`LEFT_OUT` in `_subs.txt`): `registration/PREREG_board_newfw_v4.md.txt` (proof `PREREG_board_newfw_v4.md.ots`) and `registration/SHA256SUMS_board_newfw_v4.txt` (proof `SHA256SUMS_board_newfw_v4.txt.ots`). They were added on 2026-12-25, byte for byte, so that their proofs can be checked here. The runner's own copy of the PREREG in the archive (`board_newfw_v4_8ead8296_20261224_0129/PREREG_board_newfw_v4.md`) still has the paths replaced.

## Files

- `registration/`: the PREREG and the hash list with their proofs, `BIT_MD5`, `RESULT_board_newfw_v4.md.txt`. Markdown files are renamed to `.md.txt` as in the v2 folder (they name paths of the work folder, not of this repository).
- `precheck_2149/`, `attempt1_0128/`: the chain log and the runner output of the precheck and of the attempt that did not run.
- `attempt2_0129/`: the chain log and runner output, the steps log, `END`, the idle-bit reads, `mon.txt`; for each run the verdict, the runner output, `RESULT_lines.txt`, `chip_guard.log` and `judge/` (the judge outputs of all rows and of the expected-value controls, `*.judge.txt` and `*.neg.txt`).
- `attempt2_0129/board_newfw_v4_8ead8296_20261224_0129.tar.xz`: the run folder without the ILA captures (`04_capture_data`) and without the copy of the scripts each run keeps (`run*/05_scripts`), 286 files; `_not_packed.sha256.xz` lists the 695 files not packed (694 captures and script copies, and the stamped hash list left out) with their SHA-256, so they can be checked against the store (291 MB).
