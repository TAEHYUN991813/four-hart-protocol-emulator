# board_pin_late_29a6e79a_20261226

Why was one of the two USB pins late when a PC met the chip ([second USB run](../board_usb_reenum2_29a6e79a_20261225/summary.md))? The settings of that pin, D- (J55-6), lie in the part of our FPGA that is damaged and read back as all ones. J55-8 is another pin of the same board with the same damage, and it has nothing to do with USB. Here the submitted RTL (v4, `src/` `8c316b21`), as an FPGA emulation, drives J55-8 and two pins with good settings, one at a time, with the same program. The FPGA records the chip's output and the pin every 20 ns.

**Result.** The pin with the damaged settings rose as a healthy pin with a route of the same length did; the prediction was that it would be late. The judge's output is [`run/judge.txt`](run/judge.txt).

| Pin | Its settings, read back | When it rises after the chip (one sample is 20 ns) | When it falls |
|---|---|---|---|
| J55-8 | all ones, though zeros were written | all 69 one sample later | all 72 in the same sample |
| J87-4 | as written | all 69 one sample later | all 72 in the same sample |
| J87-2 | as written | all 69 in the same sample | all 72 in the same sample |

Three rounds, 9 captures, 2026-12-26 01:56:49 to 01:59:53 (KST), run once. The registration and its OpenTimestamps proof were made at 23:42:59 on 2026-12-25: [`registration/PREREG_pin_late.md`](registration/PREREG_pin_late.md) (Korean).

**What it means.** Damaged settings alone do not make a pin late: J55-8 and J87-4, a healthy pin with a route of the same length, followed the chip alike in every edge. So the inference made after [the second USB run](../board_usb_reenum2_29a6e79a_20261225/summary.md), that the damaged settings make the D- pin slow, is not supported here. It is not ruled out either: J55-8 drives 220 ohms and two microcontroller pins, D- drives a USB cable.

**Looked at afterwards, not registered.** In the second USB run the edges that the PC drives reach the FPGA on D- hardly later than on D+: 2.6 ns for the rises and 1.5 ns for the falls, averaged over 110 edges or more of each kind ([`pc_edges/pc_edges.py`](pc_edges/pc_edges.py), output `pc_edges/pc_edges.txt`). So the wire, the connector and the input of the pin pass edges in time, and only the rises that the FPGA itself drives into the cable are 20 to 40 ns late. A driver too weak for a cable would look like this. We have not tested that.

## How it was done

- The program ([`pin_edges.pe`](tools/pin_edges.pe)) drives one pin to 1 for 320 ns and to 0 for 280 ns, eight times, then to 1 and 0 for 80 ns each, sixteen times. One bit of full-speed USB lasts 83 ns. The first rise comes with the output enable and is not counted.
- The three pins have the same settings in the bit (LVCMOS33, `DRIVE 8`, `SLEW SLOW`, pull-up). The routes inside the FPGA take at most 11.81 ns (J55-8), 11.68 ns (J87-4) and 10.58 ns (J87-2) from the chip's register to the pin (`delay/delay.txt`), so a longer route cannot make a difference of one sample.
- Before the damage J55-8 was in time: in six captures of 2026-11-26 and 27, with earlier RTL, it followed the chip within the same sample in all 24 rises and all 23 falls, and so did J87-4 in 44 rises and 43 falls (`before_the_damage/`). The registration says five captures; the counts are the same, one folder holds two.
- In this pin layout the chip does not drive the two USB pins.

## What it does not show

- J55-8 and D- do not carry the same load: 220 ohms and two microcontroller pins here, 33 ohms and a USB cable there. The delays of the two pins need not be equal.
- Differences below 20 ns are not seen. A rise that comes one sample later is not a fault by itself: J87-4, whose settings are good, shows it here too, and both pins rose within the same sample in the older captures, made with other bits.
- Nothing about the chip itself: these are pins of our FPGA board.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its OpenTimestamps proof |
| `run/04_capture_data/` | the nine captures, 16,384 samples each |
| `run/judge.txt`, `rerun/judge.txt` | the judge's output, and the same judge run again on this copy |
| `run/RESULT_lines.txt`, `run/03_logs/` | the runner's lines and what the board and the capture tool printed |
| `tools/` | the runner, the program, the judge (`--selftest`: 12 cases) and the script that built this folder |
| `sim/`, `delay/` | the program in simulation, the delays inside the FPGA |
| `before_the_damage/` | the six older captures and the script that counts J55-8 and J87-4 in them |
| `pc_edges/` | the edges of the PC in the second USB run, measured afterwards |
| `registration_check.txt` | every file of the registration against what ran (10 of 10 the same) |
| `redactions.tsv`, `original_files.sha256` | the board's address and home folder and the serial numbers of the cables were replaced; SHA-256 of every file before that |

Run the judge again: `python3 tools/pin_late.py run`. The bit is not copied (`bitstream.sha256`).
