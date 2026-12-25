# board_i2c_g474_c16c4d8b_20261226

The chip, as an I2C device, finds by itself the two ends of the time in which its answer may switch, this time over wires. The host is the I2C controller (I2C2) of an STM32G474 microcontroller on a NUCLEO board, run by our own program. SCL and SDA are two lines of a breadboard with 1.5 kOhm pull-ups. The chip is the submitted RTL (v4, `src/` `8c316b21`, bit md5 `c16c4d8b`), an FPGA emulation on the ZCU104, not a chip. An [earlier run](../board_i2c_window_27f8cb46_20261225/summary.md) did the same against the I2C controller of the Zynq device around the FPGA; there no wire left the device.

**Result: `I2C_WINDOW_JUDGE PASS`.**

- 72 settings of the host's clock, 115 to 355 kHz as measured by the chip, and 2,880 searches of the chip.
- The early end: the chip's answer minus the end of the host's own sweep is 11 times -2, 963 times -1, 1,700 times 0, 206 times +1 (in clocks of 20 ns).
- The late end is within the chip's reach at 36 settings; there the difference is 60 times -1, 923 times 0, 451 times +1, 6 times +2. At the others the chip reported the end as out of reach in 1,440 of 1,440 searches.
- **This host is stricter than the first one.** The controller of the Zynq reads SDA once while SCL is high, so there the early end marks that moment and moves with the high time of SCL. This one takes no change of SDA while SCL is high: it reports a bus error and returns wrong bits later in the byte. So its early end lies 260 to 280 ns before the fall of SCL whether SCL is high for 611 or 2167 ns, and its late end lies at the rise of SCL. The same firmware found that out.
- 376,992 transfers, none left unacknowledged (the judge's number has those of the controls as well).
- Controls: when the host spoiled some of the bytes it wrote back, the upper end moved to -4 in 20 of 20 searches; with the launcher left unused the chip is an ordinary I2C device, and all 48 rounds were right in 10 of 10 searches, so it finds no end.

The judge's text (`run/judge.txt`, the same when it runs again on this copy, `rerun/judge.txt`):

- `dividers 72, chip searches 2880, transfers 379962, not acknowledged 0`
- `host's sweep against the prediction: largest difference 0.93 clocks; chip against the host's sweep: largest difference 2, more than 1 clock in 17 of 2880 searches, lo differences {-2: 11, -1: 963, 0: 1700, 1: 206}`
- `J1 ok  J2 ok  J3 ok  J4 ok  C1 ok  C2 ok`
- `I2C_WINDOW_JUDGE PASS`

Counted again by a script that shares no code with the judge ([`recount_i2c_g474.py`](tools/recount_i2c_g474.py), output in `recount/`). Its last line uses the registered rule: every search within 2 clocks, and at most 1 of 100 beyond 1. The first version of this script, written before the run, asked for 1 clock in every search; the run does not meet that, 17 searches are 2 clocks off.

- settings 72 of 72 planned, SCL measured by the chip 115.2 to 354.7 kHz; searches of the chip 2880 ([40] a setting)
- host's sweep: 255 offsets a setting; early end, sweep minus prediction -0.75 to +0.25 clocks; late end, where the prediction is inside the sweep, -0.72 to +0.93
- early end, chip minus sweep, clocks: {-2: 11, -1: 963, 0: 1700, 1: 206}; answers at one setting spread over 2 at most
- late end inside the reach at 36 settings (208.4 to 354.7 kHz), chip minus sweep: {-1: 60, 0: 923, 1: 451, 2: 6}; outside it at the others, and the chip says so in 1440 of 1440
- the early end lies 260 to 280 ns before the fall of SCL, with the high time of SCL set to 611 to 2167 ns; the late end minus the low time that is set: -7 to +26 ns
- offsets outside the window at which all four reads were right as well: 0
- chip's bitmap and the host's record differ in 0 searches; result read twice different in 0, ID bytes wrong in 0; period measured by the chip against the prediction -0.081 to +0.048 clocks
- transfers 376992, not acknowledged 0; BAD lines 0
- control 1 (the host spoils some answers): 20 searches, upper end {-4: 20}, lower end minus the sweep's {0: 18, 1: 2}; control 2 (launcher unused): 10 searches, all 48 rounds right in 10
- searches with an end more than 1 clock from the host's sweep: 17 of 2880, largest difference 2 (the registered rule: at most 2, and more than 1 in at most 1 of 100)
- RECOUNT OK

## How it was done

- What the host does: it reads eight registers and writes back what it read, 48 times. What the chip does is described [there](../board_i2c_window_27f8cb46_20261225/summary.md). Its firmware is the same but for the two pin numbers ([`i2c_target_g474.pe`](tools/i2c_target_g474.pe)).
- The settings: the script [`make_plan_i2c_g474.py`](tools/make_plan_i2c_g474.py) drew 72 values of the controller's timing register with the hash of the chip's firmware as the seed.
- The prediction, in clocks of 20 ns: the early end at -13.25, counted from the fall of SCL; the late end one low time of SCL after the fall, plus 0.36; the period as set in the register, plus 15.97. The three numbers come from twelve other settings measured before the registration (`development/`).
- What went wrong before the registration: a first attempt gave no value, because our program on the host took the bus errors for failures. In the next measurement the prediction taken over from the Zynq (the early end one high time of SCL before the fall) was wrong for this host. It was replaced by the one above and measured again at eight new settings. The judge's rules and the chip's firmware stayed as they were.
- The registration (Korean) and its OpenTimestamps proof were made at 03:13:12 on 2026-12-26: the settings, the predicted ends, the judge, the controls. The bit was loaded at 03:14 and the judge spoke at 03:41 on 2026-12-26 (KST). Run once.
- The chip searched before the host swept, so it was never given an offset before it answered.

## What it does not show

- No silicon, no I2C above 400 kHz, no Linux driver, no clock stretching. The program on the host is ours.
- The lines are short (a breadboard), and other pins that do not drive hang on them.
- The three numbers of the prediction belong to this host and this wiring. The chip does not use them; they only say beforehand where the host's own sweep should end.
- At this host the early end does not tell when the bit is read, only from when on a change is no longer seen as one during SCL high.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 13 of 13 files of its table are the ones that ran |
| `run/` | the run: every raw line of the host (`run_main/`), the runner's lines, what the board and the debugger printed |
| `development/` | what was measured before the registration, and the three constants; not used for any claim |
| `rerun/`, `recount/` | the judge run again here; the second count and its table |
| `tools/` | the registered files, the host's program and the scripts behind this folder |
| `sim/` | the chip's firmware in simulation with a model of the host |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again: `python3 tools/recount_i2c_g474.py .` The bit is not copied (`bitstream.sha256`).
