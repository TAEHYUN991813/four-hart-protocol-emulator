# Eight hours on the board, v2 bits (ZCU104), 2026-12-22 to 23: PASS on the fifth start

An FPGA emulation of the RTL in `src/` (v2), not a chip, on the ZCU104 rebuilt to place only in the undamaged clock regions Y0 to Y3: the demo bit `b9921653` and the replayer bit `278a2d1c` of [board_v2_b9921653_20261222](../board_v2_b9921653_20261222).

**What a cycle does.** The C2 pin-flag test on the demo bit, then two rows of the replay (`055_jtag_idcode`, `000_abz`) on the replayer bit, the board's VCCINT current and temperatures watched all the time. Each cycle loads both bits again, so this is not one chip powered without a break for eight hours. No SWD, CAN or Ethernet peer takes part (no STM32F446, no KD240, no network card), so this run covers less than the v1 eight-hour run of `board_soak_45bdd3f5_20261208`, which failed and stays as it was; this run does not replace it.

**Registration.** `prereg/PREREG_SOAK_V2.md` before the first start, and `PREREG_SOAK_V2_ADD1.md` to `ADD4.md` between starts, each with its file hashes (`SHA256SUMS_soak_v2*.txt`) and OpenTimestamps proofs (`*.ots`). Rules were changed only between starts and only for the judge, the cable-server retry and the monitor; the pass criterion was not changed. `RESULT_soak_v2.md` is the director's result note (with its proof).

## Starts (from each `attempts/<start>_steps.log`)

| Start | Began | Ended | Cycles passed | Why it ended |
|---|---|---|---|---|
| r1 | 12-22 19:20 | 19:23 | 0 | the soak's own judge read `C2_PADS PASS` as FAIL (judge defect) |
| r2, first | 19:26 | 20:30 | 8 | cycle 9: the pin read before the replay got no value (`GATE_ERROR ... no read`; Vivado could not use the local cs_server, Labtools 27-2220 and 27-3733, as ADD3 records), so row `055_jtag_idcode` had no ALLPROTO line |
| r2, second | 20:37 | 21:00 | 2 | cycle 3, the same |
| r3 | 21:15 | 22:52 | 11 | the monitor stopped the run on the PL state `write`, which is the state while a bit loads (monitor rule error) |
| r4 | 22:55 | 12-23 07:03 | 55 | eight hours: PASS |

In none of the five starts did a chip output differ from its expectation.

## r4

- 55 cycles in 488 minutes; C2 pin-flag test 55 of 55, `055_jtag_idcode` 55 of 55, `000_abz` 55 of 55 (`cycles/c*/replay/RESULT_lines.txt` in the r4 archive). The stop rules never fired; INFRA_RETRY 0, PL_REREAD 0.
- GATE_RETRY 4 times (cycles 7, 15, 18 and 22): the pin gate's read of the pins failed with "Error during cs_server initialization" (the JTAG cable server did not come up) and was read again 15 s later, the first of the up to two reads again that ADD3 registered after r2; no chip judgement was repeated. The lines are in `cycles/c7/c2.out`, `c15/c2.out`, `c18/c2.out` and `c22/replay.out`.
- VCCINT 4,125 to 4,750 mA (stop limit 8,000 mA), PS up to 48.3 C, PL up to 51.2 C (`mon.txt`, 930 lines).
- Two things in the clean-up after a cycle, which runs after the cycle's verdict: in cycle 11 the step that puts the second board (y03) back to idle failed once with the same cable-server error (`cycles/c11/c2/03_logs/restore.txt`); and in every cycle the replay's clean-up command that stops the chip did not run, because of a quoting error in `run_replay_v2_y03.sh` (`SyntaxError: EOL while scanning string literal` in all 55 `cycles/c*/replay/03_logs/restore.txt`; also in r2 and r3). The next cycle loads the bits again, which resets the chip.

## Files

- `attempts/<start>.tar.xz`: each start's folder from the board evidence store, without the raw captures (`04_capture_data`) and without the copy of the scripts each cycle keeps (`cycles/*/*/05_scripts`); `attempts/<start>_not_packed.sha256.xz` lists those files with their SHA-256 (r4: 13,695 files), so they can be checked against the store.
- `attempts/<start>_steps.log`: the step log of each start, also inside its archive.
- The registered file hashes of r1 to r4 match the files; in the hashes of the first registration, `../zcu104_g_y03/allow_md5.txt` (an allow list shared with later runs) no longer matches.
