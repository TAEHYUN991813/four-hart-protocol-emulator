# board_can_sp_27f8cb46_20261225

The chip as a CAN receiver finds by itself when the transmitting controller reads the bus, how long its time quantum is and how far it resynchronises, by moving only the acknowledge bit that every receiver sends. The transmitter is the hard CAN controller of the Zynq device around the FPGA (PS CAN0), run by the vendor's unmodified driver (embeddedsw `canps_v3_6`); the chip is the submitted RTL (v4, `src/` `8c316b21`, bit md5 `27f8cb46`), an FPGA emulation on the ZCU104, not a chip; the bus stays inside the device (EMIO), without a transceiver, a wire or a third node.

- What the transmitter does ([`ps_can_flood.c`](tools/bm/ps_can_flood.c)): it sends random data frames without a pause and counts what its controller reports. It is not told what this is for. Its controller sends an error flag by itself when the acknowledge is not where it reads, and sends the frame again.
- What the chip is told: the bit time only (ten bytes of data memory, all computed from it; the judge computes them again).
- What the chip answers, in ticks of 40 ns: LO, the earliest end of an acknowledge that starts at the start of its slot and is still read; HI, the latest such end minus a bit time; SL, the latest start still read; JW, how far the read point moved with a late start (the resynchronisation jump); TQ, the latest start that does not yet move it (a little less than one quantum).

Registered in [`registration/PREREG_can_sp.md`](registration/PREREG_can_sp.md) (Korean, OpenTimestamps proof of 2026-12-25 17:24:00): 72 controller settings the chip had never met (103 to 335 kbit/s), the predictions from the controller's registers, the order, the judge and two controls. The bit was loaded for the run at 2026-12-25 17:25:30, and the judge gave its verdict at 2026-12-25 17:40:50.

## Result

The verdict is **PASS**. The judge's text (`run/judge.txt`, the same when the judge runs again: `rerun/judge.txt`):

- `J1 ok settings 72 searches 7200`
- `J2 ok LO largest 1.33 ticks, over 2.5 ticks 0, mean of a setting at most 0.49, rounded {-1: 990, 0: 4813, 1: 1397} | HI largest 1.40 ticks, over 2.5 ticks 0, mean of a setting at most 0.47, rounded {-1: 1065, 0: 4900, 1: 1235} | SL largest 1.33 ticks, over 2.5 ticks 0, mean of a setting at most 0.41, rounded {-1: 1018, 0: 4831, 1: 1351}`
- `J3 ok JW largest 2.20 ticks, over 2.5 ticks 0, mean of a setting at most 0.21, rounded {-2: 66, -1: 1533, 0: 3852, 1: 1692, 2: 57}`
- `J4 ok TQ largest 1.33 ticks, over 2.5 ticks 0, mean of a setting at most 0.45, rounded {-1: 935, 0: 4745, 1: 1520}`
- `J5 ok settings whose quanta a bit, ts1, ts2 and sjw follow from the means: 72 of 72; from a single search (not judged): 7062 of 7200`
- `C1 ok acknowledge 4 ticks later than the chip was told: 100 searches, all outside the limit of J2 and 4 lower`
- `C2 ok no search under way: 11918 frames, no error of any kind`
- `CAN_SP_JUDGE PASS J1=ok J2=ok J3=ok J4=ok J5=ok C1=ok C2=ok`

J1: every search ended, no error after ordinary acknowledges, the chip's ten bytes and the controller's registers as planned, no error passive or bus off, the frames the host put in equal to the frames the chip acknowledged. J2: LO, HI, SL against the prediction. J3: JW. J4: TQ. J5: the controller's quanta per bit, TS1, TS2 and SJW found again from the means. C1: the acknowledge goes out 4 ticks later than the chip takes it to, and LO follows. C2: no search, an ordinary receiver: no error at all.

Counted again from the raw lines by a script that shares no code with the judge ([`recount_can_sp.py`](tools/recount_can_sp.py), output and table per setting in `recount/`; the predictions from the registers the driver read back):

- FILES run cansp_run0.txt, cansp_run1.txt, cansp_run2.txt, cansp_run3.txt, cansp_run4.txt, cansp_run5.txt, cansp_run6.txt, cansp_run7.txt, cansp_run8.txt; C1 cansp_c1.txt; C2 cansp_c2.txt; searches 100, C1 100
- J1 ok settings 72 searches 7200
- J2 ok LO largest 1.33 ticks, over 2.5: 0, over 4: 0, largest setting mean 0.49, mean +0.06, rounded {-1: 990, 0: 4813, 1: 1397} | HI largest 1.40 ticks, over 2.5: 0, over 4: 0, largest setting mean 0.47, mean +0.05, rounded {-1: 1065, 0: 4900, 1: 1235} | SL largest 1.33 ticks, over 2.5: 0, over 4: 0, largest setting mean 0.41, mean +0.05, rounded {-1: 1018, 0: 4831, 1: 1351}
- J3 ok JW largest 2.20 ticks, over 2.5: 0, over 4: 0, largest setting mean 0.21, mean -0.01, rounded {-2: 66, -1: 1533, 0: 3852, 1: 1692, 2: 57}
- J4 ok TQ largest 1.33 ticks, over 2.5: 0, over 4: 0, largest setting mean 0.45, mean +0.05, rounded {-1: 935, 0: 4745, 1: 1520}
- J5 ok settings decoded from the means: 72 of 72 (needed 70); from a single search (not judged): 7087 of 7200
- FRAMES host queued = chip counted in 76 of 76 settings (run, C1, C2); frames 1215539; left in the host FIFO at stop (host's own count, not judged) 454
- C1 ok 100 searches, LO minus prediction mean -4.10, range -4.87 .. -2.87
- C2 ok settings 3, frames 11918
- TSV recount/rows.tsv: 72 rows
- RECOUNT_CAN_SP PASS J1=ok J2=ok J3=ok J4=ok J5=ok C1=ok C2=ok

The two counts of single searches differ, 7062 in the judge and 7087 in the recount, because the two decoders fit the five values in different ways: the judge counts the jump width and the quantum twice and tries 8 to 25 quanta a bit, and the recount counts all five values alike and tries 4 to 25. Neither count is judged; the judged decode from the means is 72 of 72 in both.

- `CURRENT before_load: VCCINT/3.3V/PLtemp/regtemp 4375 750 42065 46000 (mA, mA, raw, mC)`
- `CURRENT after_load: VCCINT/3.3V/PLtemp/regtemp 4625 750 42109 46000 (mA, mA, raw, mC)`
- `CLK can0_ref 46875000 Hz`
- `CLK start -> end: CLK_SAME | NO_CLOCK_EXEMPT:  | lines 197 197`
- Pin gate: `2026-12-25 17:24:05 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_can_sp`
- Pin gate: `2026-12-25 17:41:28 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_can_sp`

## Measured before, not used for any claim

Runs of the board before the registration (folders of the board record, not copied here; their judge lines; the settings of the rehearsals in `plan_rehearsal.tsv` and, for the last one, `plan_other.tsv` (both among the tools, in the folder named earlier)):

- `ps_can_sp_dev_20261225_1640`: `no judge line; last line: CAN_SP_RUN_DONE can_sp_dev ps_can_sp_dev_20261225_1640`
- `ps_can_sp_dev_20261225_1644`: `no judge line; last line: CAN_SP_RUN_DONE can_sp_dev ps_can_sp_dev_20261225_1644`
- `ps_can_sp_dev_20261225_1649`: `no judge line; last line: CAN_SP_RUN_DONE can_sp_dev ps_can_sp_dev_20261225_1649`
- `ps_can_sp_rehearsal_20261225_1655`: `CAN_SP_JUDGE NOT_PASS J1=NOT_OK J2=ok J3=ok J4=ok J5=ok C1=ok C2=NOT_OK`
- `ps_can_sp_rehearsal_20261225_1700`: `CAN_SP_JUDGE PASS J1=ok J2=ok J3=ok J4=ok J5=ok C1=ok C2=ok`
- `ps_can_sp_rehearsal_20261225_1706`: `CAN_SP_JUDGE PASS J1=ok J2=ok J3=ok J4=ok J5=ok C1=ok C2=ok`
- `ps_can_sp_rehearsal_20261225_1710`: `CAN_SP_JUDGE NOT_PASS J1=ok J2=NOT_OK J3=ok J4=ok J5=NOT_OK C1=ok C2=ok`

## Simulation

The 72 settings of the registered run were also simulated, on 2026-12-25 from 17:29, after the registration and beside the board run (not a part of the registered judgement). One program built with Verilator (among the tools, folder fast) holds the RTL of the whole chip (`src/` `8c316b21`) and a CAN controller written from the Bosch CAN 2.0 specification. Two searches at each setting, with the controller's clock slower than the chip's, equal and faster. The text of every search is in the folder sim/out.

| Controller's clock | Settings | Searches | LO | HI | SL | JW | TQ | Frames | Lost or doubled | Errors after ordinary acknowledges, frames received wrong, late flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 500 ppm slower | 72 | 144 | 1.60 | 2.71 | 1.71 | 1.94 | 1.68 | 24426 | 0 | 0 |
| equal | 72 | 144 | 2.00 | 2.00 | 1.67 | 1.80 | 2.00 | 24008 | 0 | 0 |
| 500 ppm faster | 72 | 144 | 2.15 | 2.12 | 2.19 | 1.69 | 2.20 | 24138 | 0 | 0 |

LO to TQ: the largest difference from the prediction of the registration, in ticks of 40 ns. The constants of that prediction were measured on the board, so the input delay of the model, which is not that of the real controller, is a part of these differences. Of the 2,160 numbers one is more than 2.5 ticks from the prediction, the limit of the board's judge: HI at the setting 27,7,8,3 (BRP,TS1,TS2,SJW) with the controller's clock 500 ppm slower, +2.71 ticks.

In 11 of the 216 runs (one setting at one clock, two searches) the chip had counted one frame more than the model had finished sending. A run stops as soon as its last search is over, while the last frame, which the chip has already acknowledged, is still on the bus.

## What this shows and what it does not

- Shown: from the receiver's place, with nothing but its own acknowledge bit, the chip finds the read point, the quantum and the resynchronisation jump of a controller and a driver that we did not make, from 103 to 335 kbit/s.
- Not shown: 500 kbit/s and above, a bus with transceivers and wires, a controller of another maker, three or more nodes, silicon. Ways to measure a CAN node's sample point from outside are known (registration, section 8); we do not claim the principle as new.

## Files

- `registration/`: the registration and its proof, byte for byte. `registration_check.txt`: its table of files against the files at build time.
- `run/`: the run folder with every raw line (`03_logs/cansp_*.txt`) and the scripts the runner copied (`05_scripts.tar.xz`, 14 files). `rerun/`: the judge run again here. `recount/`: the second count and its table.
- `tools/`: the registered files, the transmitter's program and the shim around the vendor's code (`bm/`), the test bench of the simulation (`fast/`), the wrapper RTL and the checks of the bit. `sim/out/`: the simulation output. `fig/`: the figures. `bitstream.sha256`: the bit (not copied).
- `original_files.sha256`: the hash of every file before private strings were replaced (`redactions.tsv`).
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
