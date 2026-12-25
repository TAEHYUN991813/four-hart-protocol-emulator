# board_usb_reenum2_29a6e79a_20261225

The submitted RTL (v4, `src/` `8c316b21`) as an FPGA emulation, not a chip, meets a real PC's USB host for the second time ([first time](../board_usb_reenum_c16c4d8b_20261225/summary.md)). **The verdict is NOT_PASS again: the PC noticed the chip as a new device and could not read it.** This time the chip's answer was recorded. It started in time, but one of the two USB pins of our FPGA board, D-, follows the chip 20 to 40 ns late when it rises, where one bit of full-speed USB lasts 83 ns. The bits that set the drive strength of that pin lie in the part of this FPGA that is damaged.

- The chip: `firmware/usb_fs_pb_reenum.pe`, as in the first run. Bit md5 `29a6e79a`: the bit of the first run with two routes changed, those of D-, which now pass no damaged row.
- The other side: the author's Linux PC (xHCI host, a hub between).
- New in this run: before the USB firmware starts, the chip drives D- alone high for 0.34 us, and the pin has to read 1 from the fourth sample on (item M).

Registered in [`registration/PREREG_usb_reenum2.md`](registration/PREREG_usb_reenum2.md) (Korean, OpenTimestamps proof of 2026-12-25 19:29:39). It was run once, from 21:11:32 to 21:16:24.

## Result

`USB_REENUM_JUDGE NOT_PASS M=ok C=ok R1=NOT R2=NOT R3=NOT W=NOT S=NOT E=NOT D=NOT P=ok` (`run/judge.txt`, the same when the judge runs again on this copy: `rerun/judge.txt`)

| Step | Predicted | Seen |
|---|---|---|
| M: the chip drives D- alone | the pin reads 1 from the fourth sample on, the PC sees nothing | so it was |
| Control: `usb_fs_pb.pe`, which does not touch the wires, 15 s | the PC sees nothing | no kernel line about the port |
| Run 1: the chip drives both wires low and releases them | the PC finds a new full-speed device in one attempt and reads it | "new full-speed USB device" three times (numbers 21, 22, 23), with "Device not responding to setup address", "error -71" and "error -32" (`run/03_logs/run_1.kernel.txt`) |
| The chip's first answer, captured inside the FPGA | it starts 4.24 to 6.12 bit times after the PC's packet and reads right on the pins | it starts after 4.32 bit times (the standard asks 2 to 6.5); on the pins the three answers in the capture read wrong |
| Runs 2 and 3, the two other waveforms | as run 1 | not made: the registration stops at the first error line |

The runner stopped at the first error line, before it had read the capture, so item W of the judge has no number. The registered reader, run on the capture afterwards, gives the numbers of the table (`cause/first_answer_read.txt`, `ILA_USBFS DIFFERS`). The PC's 15 other USB devices were the same before and after.

## Why the PC could not read the answer

**Measured in this capture and in seven earlier ones** ([`cause/usb_pins.py`](cause/usb_pins.py), output `cause/usb_pins.txt`). One sample is 20 ns.

| How many samples after the chip's edge the pin follows | D+ rises | D+ falls | D- rises | D- falls |
|---|---|---|---|---|
| Seven captures of 2026-11-27 and 2026-12-10, earlier RTL, the same two pins, wiring and drive settings | 0 in all 56 | 0 in all 55 | 0 in all 56 | 0 in all 56 |
| This run | 0 in 3, 1 in 15 | 0 in 9, 1 in 6 | **1 in 5, 2 in 13** | 0 in 16, 1 in 2 |

On D- the rise comes later than the fall of the same pin in the same bit, so a longer route does not explain it. Between the two states of the line both wires are then low for a sample or two, which a receiver can take for the end of the packet. The PC's own packets show the same side: 30 of its 112 changes that raise D- pass through a sample with both wires low, 6 of 112 in the other direction, and none of 94 in the earlier captures.

**The settings of the pin.** On 2026-12-22 this FPGA was loaded with a bit that has nothing in it, and its configuration was read back three times. In the frames that hold the pin settings of the two PMOD connectors, 12 words in a row read as all ones although zeros had been written ([`cause/pin_config.py`](cause/pin_config.py), output `cause/pin_config.txt`).

- D- (J55-6): the 15 bits that set the drive strength and the slew rate lie in two of these words, 69 and 70. All 15 read 1, also the five that are 0 for the setting we use (`DRIVE 8`, `SLEW SLOW`).
- D+ (J87-6): its 15 bits lie in words 33 and 34, which read back right.

Which bits these are came from nine small test bits that differ only in the drive strength or the slew rate of one of the two pins (`cause/drive/run.tcl`, `cause/drive/drive_bits.tsv`). The two pins show the same pattern, 36 words apart.

**What this does not show.** That these bits make the pin slow is our inference. It had not been tested on its own when this page was written; [a later test](../board_pin_late_29a6e79a_20261226/summary.md) looked at another pin of the damaged part (NOT_LATE). The connector was also unplugged and plugged in again on 2026-12-22, between the runs that passed and this one. A run with D- on a pin whose settings read back right would decide it; it needs one wire moved and a new bit.

## What this run lacked

Item M asked only whether D- reaches 1, and it left out the first three samples. A pin that is late passes it. The static test of 2026-12-22, in which J55-6 followed, had the same gap.

## What it means for the design

The chip's part, noticing the packet and answering in time, was seen on the board with the submitted RTL. A complete USB transfer was not: that has been shown only with earlier RTL (v1, 3 of 3 runs, [evidence](../board_submitted_45bdd3f5_20261208)). In simulation the submitted RTL passes the USB tests of the full regression.

## Files

- `run/`: the runner's output, the captures, the chip's log lines, the kernel lines about this port, the judge. In `usb_before.txt`, `usb_last.txt` and `usb_after.txt` the ids of the PC's other devices are replaced by labels, one per id; `<pc>` is the PC's name (`redactions.tsv`).
- `tools/`: the registered scripts and the chip images.
- `cause/`: the measurements above; `cause/drive/` has the small test design whose bits differ only in the drive strength or slew rate of one pin, and the words read back; `cause/sim/` the simulation of item M.
- The bit is not copied (`bitstream.sha256`).
