# board_rest1_8ead8296_20261225

Board replay, first set, of the firmware that the earlier replay of the v4 bit had not covered: 37 firmware rows on the v4 replayer bit `8ead8296` (md5 8ead829630165cd6dbc4a3b185615acc; an FPGA emulation of `src/` `8c316b21` on the ZCU104, not the chip). The expected outputs come from RTL simulations of the tree of `e2efae78` (the same `src/`) with `-DSYNTHESIS`, as the bit has wire taps; each row has an expected-value control (one change moved 3 clocks) and an input control (the replayed table with the first program load changed), judged as in the earlier replay. Registered before the run: `registration/PREREG_board_rest1.md.txt` (in Korean), its file list `registration/SHA256SUMS_board_rest1.txt` with its OpenTimestamps proof.

## Result

One run: 32 of the 37 rows have no mismatch, and 5 have mismatches. The registration makes no second run after such a result. The judge's output is `run1/steps.log` and `run1/run1.verdict`. The run of record for the rows without a mismatch is [`board_rest2_8ead8296_20261225`](../board_rest2_8ead8296_20261225/README.md), which counts them again.

Run 1 went from 21:18:36 to 22:31:58; VCCINT stayed at or below 5,000 mA (`run1/mon.txt`).

- Rows with mismatches: `093_rffe`, `095_sbw`, `129_usb_dev`, `131_usb_ls`, `132_usb_ls_h`.
- Expected-value controls: 37 of 37 FAIL, as required.
- Input controls: 34 of 37 `CONTROL_OK` (the first mismatch within 4 clocks of the simulation's); three not: `018_dmx__in` (board 104,417, simulation 110,428), `083_ps2_device__in`, `new_hdq_device__in` (board 317,925, simulation 315,228).
- The two fixed controls `055_jtag_idcode` and `000_abz` PASS.

## The five rows with mismatches

This replayer does not reproduce a wired AND where the chip and the test side drive one pin at once. Measured after the run (`diagnosis/`; the simulations were run again on the same tree with the same tests, and compared with the stored captures of the five rows, `diagnosis/captures/`):

- The chip's own output enables (`uio_oe`) are the same as in the simulation in all 65,536 stored samples of each of the five rows, within one clock (`diagnosis/<row>.diag.txt`, `evidence/board_rest1_8ead8296_20261225/tools/diag_shared_pin.py`).
- In the simulation of each of the five, the chip and the test side enable the same pin at once with different values: 6,194 clocks for rffe, 10,921 for sbw, 8,068 for usb_dev, 5,802 for usb_ls, 11,607 for usb_ls_h (`evidence/board_rest1_8ead8296_20261225/tools/overlap_check.py`). The simulation resolves this as a wired AND.
- The pin mismatches the judge counted lie in those stretches only: rffe bit 1, 1,050 samples; sbw bit 0, 56,829 samples; usb_ls and usb_ls_h bit 0, 682 and 1,367 samples; for usb_dev the 253 mismatches are within one clock.
- The capture of this bit has no `uio_out` (the chip's output values), so what the chip drove in those stretches cannot be seen here. For sbw, the chip's dedicated output `uo_out[0]` also differs inside such a stretch; the firmware appears to send out what it read on the shared pin.

The second set (`board_rest2`) judges four of these rows again with a judge made after this result, which compares `uio_oe` in every sample and the pin values outside the stretches computed from the simulation; its results are counted apart. sbw is left out there.

## The three input controls

The cause is not known from this set. `018_dmx__in` and `083_ps2_device__in` invert the first four instruction words of the program; `new_hdq_device__in` inverts one bit of the first word. For `018_dmx__in` the RTL replay of the changed table gives the same first mismatch with and without `-DSYNTHESIS` (110,428), so the model of the delay lines is not the cause (`diagnosis/SUMMARY_run1.txt`). One hypothesis, that the changed program reaches memory the table does not set, which on the board holds what the row before left there, is tested in the second set by replaying each of the three after two different rows.

## Files

- `registration/`: the registration (Korean), its file list and proofs, the bit md5, the row table, the summary of the rows, the table of all candidates at registration, and the two runner differences.
- `run1/`: the runner's step log, the verdict, the per-row result lines, the judge outputs (`judge/`), the board monitor, and the run folder packed without the raw captures (`*.tar.xz`, with the files not packed listed by SHA-256).
- `diagnosis/`: the comparison of each row with mismatches with its simulation, the summary, the five captures (xz), and the copy of the replay check with `-DSYNTHESIS`.
- `tools/`: the tools of the work folder that made the rows and the diagnosis.
- `_subs.txt`: the placeholders put in place of local paths and addresses; `original_files.sha256`: the SHA-256 of every original before that.
