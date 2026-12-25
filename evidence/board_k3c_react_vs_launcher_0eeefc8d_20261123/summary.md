# K3c on the board: the launcher against a reactive reply, `K3C_JUDGE AGREES` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 18, in the SPI device wiring of G6, against SPI1 of an STM32G474 as master running the G6 firmware `g474_spi_sweep.bin` (the file of `fpga/zcu104_demo/g474_spi_master`, flashed and verified: `logs/flash_g6.log`; the flash before it: `logs/g474_flash_before_k3c.bin.xz`, MD5 of the image `8db6f4cf`). The chip images, the prediction and the judge are those of [fpga/zcu104_demo/k3c](../../fpga/zcu104_demo/k3c/README.md), committed and time-stamped before the run (sub3's commits `46c0e71` and `a022d34`, OTS 16:38:26 KST); they are not copied. Run by the director's session, 17:04 KST (`logs/run_time.txt`).

## What ran

Three chip firmwares, each read 10 times per setting by the G474 (`run/*/sweep.tsv`, `run/*/drive.log`; `logs/d1.txt` lists the pass counts):

- `react`: every bit by `shout` right after the SCK fall, the reactive reply; at 1.125 MHz (BR 6) and 562.5 kHz (BR 7).
- `reactd`: the same with a delay before each `shout`, stepped (BR 6: 0 to 8, BR 7: 0 to 20 in steps of 2).
- `pel8`: every bit by the launcher, offsets -26 to +24 clocks in steps of 2 at BR 6.

## Result: `K3C_JUDGE AGREES`

`judge.txt` is the frozen `judge_k3c.py` on `run/`; it gives the same lines on this copy.

| Firmware | BR 6 (1.125 MHz) | BR 7 (562.5 kHz) | Predicted |
|---|---|---|---|
| `react` | 10 of 10 | 10 of 10 | pass at both |
| `reactd`, last delay that passes | 4 (0 to 4 pass, 5 to 8 fail) | 14 (0 to 14 pass, 16 to 20 fail) | 4 +- 1, 16 +- 2 |
| `pel8`, window | -22 to +20 clocks (10 of 10 inside, 0 of 10 at -24 and +22) | | -22 to +20, +- 2 |

The `pel8` window equals that of G6 (the PC choosing the offset) and K3b (the chip choosing it) on the same bit and host.

## What this shows, and what not

At the same SCK, the launcher's reply passes from 22 clocks before the host's predicted SCK fall; a reactive reply cannot change MISO before the fall it reacts to. The simulation puts its earliest MISO change 4.1 clocks after the fall (synchronizer, `waitp`, `shout`, pad register); this run did not measure that position on the board, but the board's last passing delays of `reactd` agree with the simulation's. So the part of the window from -22 to about +3 clocks is reached by the launcher and not by a reactive reply.
Not shown: that the launcher is faster. In the simulation the reactive reply passes down to a half period of 10 clocks and the launcher firmware to 12 (README of `fpga/zcu104_demo/k3c`); no rate where only the launcher passes was found. The G474 runs our firmware, a plain SPI host.
