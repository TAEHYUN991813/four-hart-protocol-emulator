# Eight hours on the board, v4 replayer bit (ZCU104), 2026-12-23 to 24: PASS on the first start

An FPGA emulation of the RTL in `src/` (v4, src tree 8c316b21, RTL_REV 0x10), not a chip, on the ZCU104 rebuilt to place only in the undamaged clock regions Y0 to Y3: the replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc) of [board_v4_8ead8296_20261223](../board_v4_8ead8296_20261223). The rules are those of the v2 run [board_soak_v2_8h_20261222](../board_soak_v2_8h_20261222) (PREREG_SOAK_V2 and ADD1 to ADD4); `prereg/PREREG_soak_v4.md` lists only what differs, and `prereg/DIFF_from_v2r4.md` / `.txt` give the script differences line by line.

**What a cycle does.** The C2 pin-flag test (C2 PADS) and then five rows of the replay (`055_jtag_idcode`, `000_abz`, and the v4 rows `v4_pel_host`, `v4_pel_rate`, `v4_dummy`), both on the replayer bit, which is loaded again for each step; the board's VCCINT current and temperatures are watched all the time. No v4 demo bit was built, so C2 PADS runs on the replayer bit (v2 used the demo bit b9921653 for it). Because the bit is loaded again at each step, this is not one chip powered without a break for eight hours. No SWD, CAN or Ethernet peer takes part (no STM32F446, no KD240, no network card), so this covers less than the v1 eight-hour run `board_soak_45bdd3f5_20261208`.

**Registration.** `prereg/PREREG_soak_v4.md` before the start, with its file hashes `SHA256SUMS_soak_v4.txt` and their OpenTimestamps proof (`SHA256SUMS_soak_v4.txt.ots`); `PREREG_soak_v4_ADD1.md` (with its proof, stamped 17:19 before the start) changed only start condition 1, the order of board use (the soak started before the blind board replay instead of after it); bits, rows, cycle, judgement, stop rules and predictions were not changed. `RESULT_soak_v4.md` is the director's result note (Korean, no proof). After the run all 689 registered hashes still matched (`RESULT_soak_v4.md`; checked again with `sha256sum -c` on 2026-12-24 when this folder was built, 0 mismatches).

## Starts

| Start | Began | Ended | Cycles passed | Result |
|---|---|---|---|---|
| precheck `c2pads_8ead8296_20261223_1708` | 12-23 17:08 | 17:10 | not a cycle | `C2_PADS PASS`, RTL_REV 0x10 (start condition 5: the first run of C2 PADS on this bit; not counted as a cycle) |
| `soak_v4_20261223_1720` | 17:20 | 12-24 01:28 | 52 | `SOAK_END PASS 8h cycles_ok 52 infra_retry 2 pl_reread 1 elapsed_min 488 max_vccint_mA 4875`, exit code 0 |

There was one start of the eight-hour run; no earlier start failed or was stopped. The output of the registered `PRECHECK_ONLY=1` step (start condition 4) was not kept as a file in the work folder and is not here.

## The run (from `attempts/soak_v4_20261223_1720_eval.txt`, the steps log and the archive)

- 52 cycles in 487 minutes from the first start to the last end (488 by the runner); a cycle took 9.4 minutes on average, 8.0 at least and 14.6 at most. C2 PADS 52 of 52 with RTL_REV 0x10 in all 52; `055_jtag_idcode`, `000_abz`, `v4_pel_host`, `v4_pel_rate` and `v4_dummy` each 52 of 52 PASS; the expected-value controls of the three v4 rows 156 of 156 as registered (FAIL).
- INFRA_RETRY 2: in cycles 11 and 33 the `v4_dummy` row was NOTRUN because the ILA was not armed (`ERROR: [Labtoolstcl 44-199] No matching targets found on connected servers` in the ILA log, window 0 in cycle 11 and window 1 in cycle 33), and the replay of that cycle was run once more as registered (`cycles/c11/replay_r1`, `cycles/c33/replay_r1`, both PASS). No replay mismatch was repeated.
- GATE_RETRY 4 lines in three cycles: cycle 8 (after C2 PADS, `Error during cs_server initialization`), cycle 18 (before C2 PADS, two lines, `No matching targets found`) and cycle 46 (before the replay); each pin read was made again 15 s later as registered; no chip judgement was repeated.
- PL_REREAD 1 (23:03:37): the monitor read the PL state `write` while a bit was loading and read it again 6 s later (`operating`), as registered (a loading state is read again every 5 s, at most 6 times).
- VCCINT 4,125 to 4,875 mA in 933 readings (stop limit 8,000 mA), PS up to 46.3 C, PL up to 49.0 C, no reading with an alarm, largest gap between readings 32 s (`mon.txt`).
- Clean-up after the verdicts: `STOPPED` in all 52 replay `restore.txt` files (the quoting error of the v2 runner's chip-stop command does not appear in this runner); one cs_server error in the clean-up of cycle 16 (`cycles/c16/replay/03_logs/restore.txt`).

## Judgement against the registration

| Prediction | Registered | Result |
|---|---|---|
| P1 | PASS | PASS |
| P2 | VCCINT max below 5,500 mA | 4,875 mA, held |
| P3 | PL max below 70 C | 49.0 C, held |
| P4 | every cycle: C2 PADS as v2, RTL_REV 0x10, the five replay rows PASS | held, 52 of 52 |
| P5 | 35 to 50 cycles; INFRA_RETRY 0 to 3 | 52 cycles: wrong (more cycles than predicted); INFRA_RETRY 2: held |

## What was changed in the copied files

Private strings were replaced in the copied text files with the placeholders and rules of the packaging script of `board_v4_8ead8296_20261223` (`build_excerpt_v4.py`): the absolute folder of the board evidence (`<board evidence>/`), other work folders (`<work>/`, `<work>`), the home folder on the board (`<board home>`), the JTAG cable serials (`xilinx_tcf/Xilinx/<cable serial>`) and the board's LAN address (`<board address>`). `_subs.txt` gives the count of each and every changed file (`CHANGED`), including the files inside the archives (`<archive>!<member>`). `original_files.sha256` gives the SHA-256 before the change of every file kept outside an archive and of every changed archive member, so a changed copy does not match its line there. A file with an OpenTimestamps proof is kept unchanged; one such file, `prereg/SHA256SUMS_soak_v4.txt`, was left out at first (`LEFT_OUT` in `_subs.txt`), because it holds absolute paths, and was added on 2026-12-25, byte for byte, so that its proof `SHA256SUMS_soak_v4.txt.ots` can be checked here. The v2 soak archive kept the board address and the cable serials unchanged; here they are replaced.

## Files

- `prereg/`: the PREREG, ADD1 with its proof, the hash list with its proof, `DIFF_from_v2r4.md` and `.txt`, `RESULT_soak_v4.md`. `PREREG_soak_v4.md` has no proof beside it (it is covered by the hash list's proof), so its paths were replaced like any other text file.
- `attempts/soak_v4_20261223_1720.tar.xz`: the run folder from the board evidence store without the raw captures (`04_capture_data`) and without the copy of the scripts each step keeps (`cycles/*/*/05_scripts`), 3,553 files; `attempts/soak_v4_20261223_1720_not_packed.sha256.xz` lists the 16,236 files not packed with their SHA-256, so they can be checked against the store (2.8 GB).
- `attempts/soak_v4_20261223_1720_steps.log` (also in the archive), `_night_soak_v4.out` (the runner's output), `_eval.txt` (the evaluation by the result script).
- `attempts/c2pads_8ead8296_20261223_1708.tar.xz` and `_not_packed.sha256.xz`: the registered precheck without its `05_scripts`; `attempts/c2pads_8ead8296_20261223_1708.out`: its output.
