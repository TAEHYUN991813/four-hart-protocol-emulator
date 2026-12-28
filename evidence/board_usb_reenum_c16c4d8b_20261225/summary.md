# board_usb_reenum_c16c4d8b_20261225

The submitted RTL (v4, `src/` `8c316b21`) as an FPGA emulation, not a chip, meets a real PC's USB host for the first time. **The PC noticed the chip as a new device, and the chip did not answer it.** The judge's output is [`run/judge.txt`](run/judge.txt). The run of record for USB with the submitted RTL is on another board: [`board_usb_kd240_f5010159_20261228`](../board_usb_kd240_f5010159_20261228/summary.md).

- The chip: `firmware/usb_fs_pb_reenum.pe`, the USB full-speed device firmware that first drives both USB wires low for 10 ms by itself, so that a host that has given up on the port sees the device unplugged and plugged in again. Bit md5 `c16c4d8b` on the ZCU104.
- The other side: the author's Linux PC (xHCI host, a hub between). It had tried this port four times on 2026-12-24 at 14:08, written "unable to enumerate USB device", and not looked again since.
- The board's 1.5 kOhm pull-up on D+ is fixed to 3.3 V, so loading the chip again shows the PC nothing.

Registered in [`registration/PREREG_usb_reenum.md`](registration/PREREG_usb_reenum.md) (Korean, OpenTimestamps proof of 2026-12-25 18:58:54): a control, three runs, three waveforms, the judge and the conditions for stopping. It was run once, from 18:59:17 to 19:04:24.

## Result

Of the judge's nine items two came out as registered (C and P). The judge run again on this copy gives the same output (`rerun/judge.txt`).

| Step | Predicted | Seen |
|---|---|---|
| Control: `usb_fs_pb.pe`, which does not touch the wires, 15 s | the PC sees nothing | no kernel line about the port, the chip not configured |
| Run 1: the chip drives both wires low and releases them | the PC finds a new full-speed device in one attempt | "new full-speed USB device number 6" at 19:01:24.610, then "Device not responding to setup address" at 19:01:24.642 |
| The chip's first answer, captured inside the FPGA | 4.24 to 6.12 bit times after the PC's packet | the capture never triggered: the chip drove no answer at all |
| Runs 2 and 3, the two other waveforms | as run 1, after a disconnect | not made: the registration stops at the first error line |

About two seconds after the first error line the runner held both wires low and ended the run. The PC's 15 other USB devices on the same two buses were the same before and after, and its controller wrote no error (item P). When the idle bit was loaded at the end, the PC saw the fixed pull-up, tried four times and gave up, as after every earlier run (`run/03_logs/after.kernel.txt`).

So a program in the chip made a host that had given up look at the port again. It did not talk to that host.

## The D- routes of this bit

Part of this ZCU104 reads back a wrong configuration, and a route of D- in this bit passes that part. That this is why the chip did not answer is likely, not proved. In the [second run](../board_usb_reenum2_29a6e79a_20261225/summary.md), with only the two D- routes moved, the chip answered.

1. **Simulation of the same RTL and firmware** under the board's conditions (pull-up fixed, 10 ms of both wires low, 102 ms before the PC's reset, resets of 12 and 60 ms): the chip acknowledges the PC's first request at the first attempt (`cause/sim/sim_long12.txt`, `sim_long60.txt`, `sim_rst12.txt`, `sim_short.txt`).
2. **The same simulation with the chip's D- input held at 0**: three requests, no answer, as on the board (`cause/sim/sim_dmdead.txt`, `sim_dmdead_plain.txt`).
3. **The routes of this bit.** Since 2026-12-22 part of this ZCU104 reads back a wrong configuration: the INT rows 272, 286 to 292, 295 to 304, 334 and 335. In bit `c16c4d8b` the input of D- (J55-6) passes row 288 and its output row 286. D+ (J87-6) passes none (`cause/ports_c16c4d8b.txt`).
4. **The rule was checked on an earlier measurement.** On 2026-12-22 a test bit drove each of the 16 pins to 0 and to 1 and read it back. Eight pins did not follow, and they are exactly the eight whose routes pass a damaged row in that bit; J55-6, whose route there passes none, followed (`PINS_VS_ROWS 16 of 16`, `cause/pins_vs_rows.txt`, from `cause/check_pins.py`).

## Files

- `run/`: the runner's output, the chip's log lines, the kernel lines about this port, the judge. In `usb_before.txt`, `usb_last.txt` and `usb_after.txt` the ids of the PC's other devices are replaced by labels, one per id; `<pc>` is the PC's name (`redactions.tsv`).
- `tools/`: the registered scripts and the chip images; `cause/`: the four steps above.
- The bit is not copied (`bitstream.sha256`).
