# board_i2c_window_27f8cb46_20261225

The chip as an I2C device finds by itself when the host reads SDA. The host is the hard I2C controller of the Zynq device around the FPGA (PS I2C0), run by the vendor's unmodified driver (embeddedsw `iicps_v3_17`); the chip is the submitted RTL (v4, `src/` `8c316b21`, bit md5 `27f8cb46`), an FPGA emulation on the ZCU104, not a chip; the bus stays inside the device (EMIO), without a wire, a pull-up or a second part.

- What the host does: it reads eight registers and writes back what it read, 48 times. It is not told what this is for.
- What the chip does ([`i2c_target_pel_auto.pe`](tools/i2c_target_pel_auto.pe), 295 instruction words): it sends the first four bytes of a read like any I2C device, learns the length of an SCL period, and sends the next four with every SDA edge at the predicted fall of SCL plus an offset. Each round uses another offset. An offset is right if the pattern comes back. The firmware holds no number for the controller's read time or for its speed; that four ordinary bytes are enough to learn the period we found with this driver (below).
- The answer: the smallest offset that still works tells when the controller reads SDA, because a bit that changes earlier overwrites the one the controller is about to read.

Registered in [`registration/PREREG_i2c_window.md`](registration/PREREG_i2c_window.md) (Korean, OpenTimestamps proof of 2026-12-25 15:54:56): the 72 SCL rates that the driver can set besides the four measured before, the predicted ends at each, the order, the judge and two controls. The bit was loaded for the run at 2026-12-25 15:56:18, and the judge gave its verdict at 2026-12-25 16:07:50.

## Result

The verdict is **PASS**. The judge's text (`run/judge.txt`, the same when the judge runs again: `rerun/judge.txt`):

- `dividers 72, chip searches 7200, transfers 816552, not acknowledged 0`
- `host's sweep against the prediction: largest difference 0.83 clocks; chip against the host's sweep: largest difference 1, more than 1 clock in 0 of 7200 searches, lo differences {-1: 1095, 0: 6011, 1: 94}`
- `J1 ok  J2 ok  J3 ok  J4 ok  C1 ok  C2 ok`
- `I2C_WINDOW_JUDGE PASS`

J1: the host's own sweep against the prediction. J2: the chip's answers against the host's sweep. J3: the chip's record of the rounds against the host's. J4: transfers, repeated reads, completeness. C1: the host spoils some answers on purpose, and the chip's upper end follows them. C2: the same firmware without the launcher, an ordinary I2C device, sees no end at all.

Counted again from the raw lines by a script that shares no code with the judge ([`recount_i2c_window.py`](tools/recount_i2c_window.py), output in `recount/`; one clock is 20 ns, D is the controller's divider, an SCL period is 22·D/6 clocks):

- SCL rates 72, from 101.0 to 378.8 kHz; searches of the chip 7200 ([100] a rate)
- host's sweep: 255 offsets a rate, other stretches of right reads 0
- lower end, sweep minus rule -(4*D/6)-1.5: -0.50 to 0.83 clocks; upper end within the sweep at 7 rates: -0.50 to -0.50 clocks
- lower end, chip minus sweep, clocks: {-1: 1095, 0: 6011, 1: 94}; upper end: {0: 700}; upper end outside the sweep: the chip says so in 6500 of 6500
- different answers at one rate: at most 2 lower ends
- chip's bitmap and the host's record differ in 0 searches; result read twice and ID bytes wrong in 0
- period measured by the chip against 22*D/6: at most 0.020 clocks off
- transfers 816552, not acknowledged 0; BAD lines 0
- control 1 (the host spoils some answers): 100 searches, upper end {-4: 100}, lower end {-42: 100}; control 2 (launcher unused): 20 searches, all 48 rounds right in 20

- `CURRENT before_load: VCCINT/3.3V/PLtemp/regtemp 4375 750 42028 45000 (mA, mA, raw, mC)`
- `CURRENT after_load: VCCINT/3.3V/PLtemp/regtemp 4625 750 42052 46000 (mA, mA, raw, mC)`
- `CLK i2c0_ref 299999997 Hz`
- `CLK start -> end: CLK_SAME | NO_CLOCK_EXEMPT:  | lines 197 197`
- Pin gate: `2026-12-25 15:55:08 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: before ps_i2c_window`
- Pin gate: `2026-12-25 16:08:31 GATE_OK board1_usbfs_s1m9u pu=ff9f,ff9f,ff9f pd=db9f,db9f,db9f action: after ps_i2c_window`

## The rule

The controller builds an SCL period from 22 equal phases, 12 low and 10 high (seen in the chip's own capture, `run/03_logs/i2cw_cap*.txt`). From three speeds measured before, D = 35, 45 and 68, we wrote down: it reads SDA 4 phases before SCL falls, plus a fixed 30 ns. This is our measurement, not a statement of the vendor. The registered run tested it at 72 other speeds.

## What was measured before, and what went wrong

`earlier.tar.xz` holds all of it (219 files; not used for any claim):

- Two sweeps by the host in which the offset never changed (a running core does not take writes to its data memory), then the valid sweep at D = 35, 45 and 68.
- Two tries of the chip's own search that failed: a wrong comparison in our board program, and the first three bytes of every read, which the launcher sent before it had learned the period again (the driver holds SCL low for about 80 µs before a read). The firmware now sends the first four bytes like an ordinary device. Then 20 searches each at D = 35, 45, 68 and 136.
- Two rehearsals of the whole procedure at those four speeds. After them two things were changed, before the registration: the chip now searches before the host sweeps, so that it is never given an offset before it answers, and J2 allows 2 clocks in 1 of 100 searches (section 2 of the registration says why; both rehearsals also met the narrower limit).

## Simulation of the firmware

[`sim/test_i2c_pel_auto.py`](sim/test_i2c_pel_auto.py) (cocotb, Icarus, the whole chip): eight hosts that read SDA at different times, chosen by the test. The true ends are known there:

| Host: SCL Low, High, read after the rise (ns) | True first end | Found | True last end | Found | Limit of the test, 1.5 clocks |
|---|---:|---:|---:|---:|---|
| 1440, 1200, 720 | -24.0 | -25 | 108.0 | 106 | **outside** |
| 1443, 1197, 717 | -24.0 | -24 | 108.0 | 107 | inside |
| 1437, 1203, 723 | -24.0 | -24 | 108.0 | 107 | inside |
| 1400, 1167, 200 | -48.4 | -48 | 80.0 | 79 | inside |
| 1400, 1167, 1000 | -8.3 | -8 | 120.0 | 119 | inside |
| 1800, 1500, 860 | -32.0 | -33 | 133.0 | 127, the largest offset it tries | inside |
| 2720, 2267, 1180 | -54.4 | -54 | 195.0 | 127, the largest offset it tries | inside |
| 2720, 2267, 300 | -98.3 | -98 | 151.0 | 127, the largest offset it tries | inside |

The first host was marked wrong by the test (`sim/out/host0.log`): all its times are whole multiples of the chip's 20 ns clock, so its edges and its reads fall exactly on clock edges. The two hosts below it have the same speed and the same read point with times moved by 3 ns; they were added after that result.

## What this shows and what it does not

- Shown: the launcher search, shown before with SPI hosts only, works on a second bus, against a controller and a driver that we did not make, from 101 to 379 kHz.
- Not shown: an I2C host outside the device, a real bus with pull-ups and rise times, a Linux driver, Fast-mode Plus (1 MHz), silicon. The host has to write back what it reads.

## Files

- `registration/`: the registration and its proof, byte for byte. `registration_check.txt`: its table of 14 files against the files at build time.
- `run/`: the run folder with every raw line (`03_logs/i2cw_*.txt`), the runner's output, and the scripts the runner copied (`05_scripts.tar.xz`, 14 files). `rerun/`: the judge run again here. `recount/`: the second count and the table behind the figure.
- `tools/`: the registered files, the driver's program and the shim around the vendor's code, the wrapper RTL, the checks of the bit, the figure's generator. `bitstream.sha256`: the bit (not copied).
- Beside each archive, `<name>.tar.xz.sha256` lists its members. `original_files.sha256`: the hash of every file before private strings were replaced (`redactions.tsv`: paths of the work machine as `<work>` and `<home>`, private addresses, the serial of the JTAG cable).
- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.
