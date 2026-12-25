# The chip as an I2C device finds when its host reads

`i2c_target_pel_auto.pe` (295 instruction words, one hart) takes the place of an I2C device with eight registers at address 0x42, SCL on P6 and SDA on P7. It moves its own SDA edges and learns from the host's write-backs when the host reads SDA. What came out on the board, with a figure: [docs/board/README.md](../../../docs/board/README.md#the-same-search-on-i2c).

## What the host has to do

1. Write one byte to register 0xFF: a new search starts.
2. 48 times: read registers 0 to 7, and write what was read back to registers 0 to 7. Between two transfers the bus has to be idle for 30 µs.
3. Read the result.

| Register | Before the search ends | After it |
|---|---|---|
| 0 to 3 | 50 45 4C 32 (the text PEL2) | the same |
| 4, 5 | A5 5A | the lowest and the highest offset that worked, signed, in clocks of 20 ns |
| 6 | C3 | the middle of the two |
| 7, 8, 9 | 3C, then not used | the SCL period in clocks: whole part, 1/256 parts, high byte |
| 10 to 15 | not used | one bit for each of the 48 rounds: did its offset work |

An offset is the time between the predicted fall of SCL and the change of SDA. The lowest one that works is the time at which the host reads, seen from that fall, with the delays of the pins and of the host's input in it.

A write of one byte to register 0xFE sets the offset by hand and stops the search, so that the host can sweep the offsets itself.

## Files

| File | What it is |
|---|---|
| `i2c_target_pel_auto.pe` | the firmware |
| `test_i2c_pel_auto.py`, `run_sim.sh` | simulation of the whole chip against a host whose read time the test chooses: `CASES="low,high,read;..." bash run_sim.sh <repository> <output folder>`, times in ns, the read counted from the rise of SCL. Four to nine minutes a host with Icarus |
| `i2c_window_board.py` | the program on the ZCU104 board: it starts the vendor's driver, lets the chip search, and then sweeps the offsets itself |
| `make_images.py` | assembles the firmware and the control, a copy that never uses the launcher |
| `make_plan.py`, `plan.tsv` | the 72 SCL rates of the registered run and the ends predicted for them |
| `judge_i2c_window.py` | the judge; `--selftest` shows that it can fail |

The board program needs the bit with the processing system's I2C controller joined to the pins and the vendor's driver built for it. Both, the runner and the registration are in the evidence: [`evidence/board_i2c_window_27f8cb46_20261225`](../../../evidence/board_i2c_window_27f8cb46_20261225/summary.md).

Over wires the same firmware, with SCL on P0 and SDA on P1, met the I2C controller of an STM32G474: [`evidence/board_i2c_g474_c16c4d8b_20261226`](../../../evidence/board_i2c_g474_c16c4d8b_20261226/summary.md).

## Limits

Standard and Fast mode. No clock stretching, no general call. A search needs a host that writes back what it read. The launcher needs 33 regular falls of SCL to learn the period, so the first four bytes of every read go out as from any I2C device. Offsets go from -128 to +127 clocks; at SCL rates below 317 kHz the late end lies beyond that, and the chip then gives +127.
