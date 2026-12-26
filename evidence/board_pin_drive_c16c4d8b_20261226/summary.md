# board_pin_drive_c16c4d8b_20261226

How well do the pins of our FPGA board drive a line? We asked because the chip, running as SPI controller, could not clock a microcontroller: every reply came back wrong. This is a diagnosis, not a registered test.

**Result: the pins that we measured pull a line down properly, but raise it to about 1.4 V only.** The rest of the way up is left to a pull-up resistor.

![The voltage at the microcontroller after the chip's output turns to 1. The line with a 1.5 kOhm pull-up reaches 3.3 V within half a microsecond. The line with only the weak pull-up of the FPGA jumps to 1.4 V and creeps to 2.3 V in about 6 microseconds. The third line stays at 1.3 V.](pin_drive.png)

| Pin of the FPGA board | What helps it up | After the chip's output turns to 1 | After it turns to 0 | Does the microcontroller see the edges? |
|---|---|---|---|---|
| J87-2 | a 1.5 kOhm resistor to 3.3 V | 3.3 V within 0.5 us | 0.5 V | yes (its serial port reads this line in our other runs) |
| J55-8 | only the weak pull-up inside the FPGA | 1.4 V at once, 2.3 V after about 6 us | 0 V | every edge at 50 kHz and below; none at 500 kHz and above |
| J87-4 | the same | 1.3 to 1.4 V, and it stays there | 0 V | none, at any speed |

An STM32G474 surely reads a 1 from 2.31 V on (0.7 times its 3.3 V supply, datasheet DS12288).

**What follows from it**

- On this board the chip cannot send a clock over J55-8 or J87-4. So the chip as SPI controller could not be tried against the microcontroller. That is the board, not the chip: in simulation the same program runs at 3.125 MHz.
- J55-8 did carry a 12.5 MHz clock for 24 hours in November ([record](../board_su_spi_weekend_f6e7c3de_20261120)), with earlier RTL. The FPGA was damaged on 2026-12-22 or before, so the pin has probably become weak since. We do not know what is broken inside.
- The settings of J87-2 and J87-4 read back as written ([test](../board_pin_late_29a6e79a_20261226/summary.md)). So wrong settings alone do not explain it.
- In [that test](../board_pin_late_29a6e79a_20261226/summary.md) J55-8 rose no later than J87-4, and we took J87-4 for a healthy pin. Now we know that both are weak, so that test does not show that J55-8 is in order.
- **USB:** the chip's answers to a PC failed because the D- pin rose 20 to 40 ns late. D- has no pull-up, and D+ has one. A pin as weak as these would look like that. We have not measured the two USB pins, so this is an inference.

**The other runs of this day are not affected.** Where the microcontroller's hardware judges the chip, the chip drives only the two lines with a 1.5 kOhm pull-up (J87-2 and J87-8), and reads the others.

## How it was done

- The chip's program ([`toggle3.pe`](tools/toggle3.pe)) turns three pins at the same moment, over and over: every 100, 10, 1 or 0.4 us. The bit is an FPGA emulation of the submitted RTL (v4, `src/` `8c316b21`).
- The microcontroller drives none of the lines. For each line its converter takes 1,024 samples, one every 528 ns, and holds the line for 180 ns each time, so faster changes look that wide. A timer counts the rising edges of J55-8 and J87-4 for 100 ms ([`g474_lines_unit.c`](tools/g474_lines_unit.c)).
- [`pin_drive.py`](tools/pin_drive.py) puts the samples at their place in the period and draws the graph. Its numbers are in [`levels.txt`](levels.txt).
- Three lines pass a 220 ohm resistor on the way to the microcontroller. It explains the 0.5 V that is left on J87-2 (against 1.5 kOhm), not the 1.4 V: the inputs of the microcontroller take no current.
- 2026-12-26, 08:38 to 08:40 (KST), four settings, once each.

## Files

| File | What |
|---|---|
| `raw/lines_*.txt` | what the microcontroller printed: the edge counts and the first 512 samples of each line, as hexadecimal numbers of three digits (FFF is 3.3 V) |
| `raw/board_lines_*.txt` | what the board printed |
| `levels.txt`, `pin_drive.png` | made from `raw/` by `python3 tools/pin_drive.py raw . --png` |
| `tools/` | the chip's program, the microcontroller's program, the scripts and the list of the four settings |
| `bitstream.sha256` | the bit, which is not copied |
