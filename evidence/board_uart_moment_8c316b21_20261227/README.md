# board_uart_moment_8c316b21_20261227

**The question.** A UART receiver looks at its line by its own clock. When does it read each bit, and how often does it look? Can the chip find this out from outside?

**The answer.**

- **STM32G474, whose manual says when it looks: PASS.** 640 of the 640 zone ends that the chip found in 8 settings lie within 2 steps of 20 ns of the place that the manual gives. A control with a bit time that is 2 % wrong was noticed in 5 of its runs.
- **FT4232H, whose data sheet does not say when it reads a bit: the measurement is good (PASS).** Place: the earliest read of data bit j is 1.3998 +- 0.0002 + j bits after the start edge (40.0 % of the bit). Late edge: a low pulse is -0 +- 0 ns longer at the converter than the chip sent it. Looks: 10 in a bit (the zones say 9.97, between 9.96 and 9.99). Which look: look 5 of 10 decides (5.00 +- 0.00).

The chip is the submitted design in an FPGA, not silicon.

## The method in five sentences

The chip sends one low pulse, and the receiver takes its falling edge as a start bit. Every data bit that is read inside the pulse is a zero, so the character that comes back tells how many reads the pulse covered. The chip changes the pulse in steps of 20 ns; the length at which that character has one more zero is the moment of that read, for each of the eight data bits. A receiver that looks N times in a bit notices the start edge up to 1/N bit late, so there is a gray zone of 1/N bit instead of a sharp length, and its width tells N. The eight zones lie on a straight line, whose slope is the bit time of the receiver.

Another entry finds the sample point of a UART device in simulation, by changing its own bit rate. Here one kind of low pulse, made longer step by step, gives all eight reads and the number of samples in a bit, on hardware.

## The microcontroller

| Setting | Runs | Steps by which an end lies inside (+) or outside (-) the manual's zone | Read this far into the bit (manual: 0.500) | Width of the zone, bit | Manual | Bit time against the set one, ppm | Characters |
|---|---:|---|---:|---:|---:|---:|---:|
| `57600_x16` | 5 | -1 to +1 | 0.500 | 1/16.0 | 1/16 | -23 | 411,000 |
| `115200_x16` | 5 | -1 to +0 | 0.500 | 1/15.9 | 1/16 | +31 | 291,500 |
| `115200_x16_one` | 5 | -1 to +0 | 0.500 | 1/16.0 | 1/16 | +28 | 292,100 |
| `115200_x8` | 5 | -1 to +0 | 0.500 | 1/8.0 | 1/8 | +19 | 403,300 |
| `230400_x16` | 5 | -1 to +0 | 0.500 | 1/15.9 | 1/16 | -100 | 231,500 |
| `460800_x16` | 5 | -1 to +0 | 0.498 | 1/15.6 | 1/16 | -68 | 203,800 |
| `921600_x16` | 5 | -2 to +0 | 0.496 | 1/14.5 | 1/16 | -36 | 184,200 |
| `921600_x8` | 5 | -2 to +0 | 0.496 | 1/7.7 | 1/8 | -94 | 201,400 |
| `ctl_slow_2pct` | 5 | -1 to +1 | 0.499 | 1/15.9 | 1/16 | +16 | 297,100 |

`ctl_slow_2pct` is the control; its numbers are against the bit time that the receiver really had. On this bench a rising edge arrives late, so a pulse is 33.4 ns longer at the pin than the chip sent it. A timer of the microcontroller measured this on the same pin, and the manual's zones were moved by it. Nothing was fitted to the zones.

## The converter

| Speed, baud | Runs | Bit time, steps (set by the driver) | Zone of bit 0 starts at, steps | in bits | Width, steps | in bits | Characters |
|---|---:|---:|---:|---:|---:|---:|---:|
| 57,600 | 5 | 868.212 (868.229) | 1215.37 +- 0.23 | 1.3998 | 87.00 +- 0.16 | 1/9.98 | 540,500 |
| 115,200 | 5 | 433.852 (433.854) | 607.30 +- 0.07 | 1.3998 | 43.43 +- 0.07 | 1/9.99 | 358,400 |
| 230,400 | 5 | 217.189 (217.188) | 304.04 +- 0.06 | 1.3999 | 21.74 +- 0.07 | 1/9.99 | 269,700 |
| 460,800 | 5 | 108.323 (108.333) | 151.67 +- 0.02 | 1.4000 | 10.82 +- 0.11 | 1/10.01 | 217,300 |
| 921,600 | 5 | 54.165 (54.167) | 75.84 +- 0.06 | 1.4001 | 5.38 +- 0.07 | 1/10.08 | 192,800 |
| 2,000,000 | 5 | 25.002 (25.000) | 34.98 +- 0.03 | 1.3992 | 2.49 +- 0.07 | 1/10.03 | 178,400 |
| 3,000,000 | 5 | 16.669 (16.667) | 23.34 +- 0.04 | 1.4002 | 1.59 +- 0.08 | 1/10.47 | 175,500 |
| `ctl_slow_2pct` | 5 | 442.698 (442.708) | 619.76 +- 0.06 | 1.3999 | 44.32 +- 0.13 | 1/9.99 | 364,100 |

`ctl_slow_2pct` is the control: the chip was told a bit time that is 2 % too short. The +- are 95 % intervals from the spread between the runs and the misfit of the speeds. The start in bits still holds the late edge; the straight line through all speeds takes it out:

- Place: the earliest read of data bit j is 1.3998 +- 0.0002 + j bits after the start edge (40.0 % of the bit)
- Late edge: a low pulse is -0 +- 0 ns longer at the converter than the chip sent it
- Looks: 10 in a bit (the zones say 9.97, between 9.96 and 9.99)
- Which look: look 5 of 10 decides (5.00 +- 0.00)

## What it does not show

- An FPGA is not the chip.
- One microcontroller and one converter, one bench, one day.
- One pulse has one rising edge. So two of three looks and a single middle look give the same zones. The noise flag of the microcontroller was set 1,972,720 times with three looks and 0 times with one, as the manual says it should be: often, and never.
- The FT4232H is measured with the driver of Linux and one echo program. A fixed delay that only its start edge has would look the same as a late edge.
- The late edge of the converter takes up a part of the jitter of the edges, and its interval does not show this. In a model with 3 ns of jitter it came out 1 ns too long, with 7 ns of jitter 7.5 ns. The place of the read moved by less than 0.001 bit.

## How it was done

- The settings, the number of runs, the rules and the conditions for "no answer" were fixed before the runs: [STM32G474](registration/PREREG_uart_moment.md), stamped 2026-12-27 10:07, run 2026-12-27 10:23; [FT4232H](registration/PREREG_uart_moment.md), stamped 2026-12-27 10:07, run 2026-12-27 10:34 (KST).
- STM32G474: 49 of the 49 files that ran are the registered ones; FT4232H: 40 of the 40 files that ran are the registered ones.
- The judge run again on this copy prints the same lines ([rerun/](rerun)).

## How to run it

On this copy: `python3 tools/judge/judge_um.py g474 g474` and `python3 tools/judge/judge_um.py conv conv`. The board run itself: `UM_GO=1 bash run_um_g474.sh` and `UM_GO=1 bash run_um_conv.sh`, with the bench that the registration describes. The simulation of the chip's program with models of receivers: `python3 tools/sim/sim_um.py`; its results are in [sim_um.txt](tools/sim/results/sim_um.txt).

## Files

| File | What |
|---|---|
| `zones.csv` | receiver, setting, bit, length of the pulse in steps of 20 ns, characters, how many had one more zero; all runs of a setting added up (4,619 lines) |
| `g474/` | the run with the STM32G474: plan, every record of the chip and of the receiver's side (`run_main/`), logs, judge |
| `conv/` | the run with the FT4232H: plan, every record of the chip and of the receiver's side (`run_main/`), logs, judge |
| `registration*/` | the registration and its time stamp; `registration_check_*.txt` compares its table with the files that ran |
| `rerun/` | the judge run again on this copy |
| `tools*/` | the programs of the chip and the microcontroller, the board scripts, the plan, the judge, the simulation |
| `development/` | runs before the registration, with their judge; no claim rests on them |
| `redactions.tsv`, `original_files.sha256` | names, addresses and numbers of single devices were replaced; SHA-256 of every file before that |

The bits are not copied (`bitstream.sha256`).
