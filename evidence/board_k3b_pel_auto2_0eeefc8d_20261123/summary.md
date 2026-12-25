# K3b on the board: the chip finds both ends of the host's window to one clock itself (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`, the RTL in `src/`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 18, against SPI1 of an STM32G474 (NUCLEO-G474RE) as master, in the wiring of the K3 run, not touched since (`run1/meta.txt`). Run by the director's session at 14:30 KST with every file it judges frozen and time-stamped at 14:26 KST: the prediction, the chip firmware and its image, `judge_auto2.py` and the G474 binary (`b94e9d0`), see [fpga/zcu104_demo/pel_auto](../../fpga/zcu104_demo/pel_auto/README.md#k3b-the-ends-to-one-clock-prepared-2026-11-23).

## What ran

- **Chip:** `spi_device_pel_auto2.pe` (`run/images_pel_auto2.json`, 274 words, SHA-256 `fd7b79cc...`, the file of `fpga/zcu104_demo/pel_auto/`), loaded once by `run/pel_auto2_board.py`. Rounds 0 to 31 on the 4-clock grid of K3, (k - 16) x 4 clocks; then rounds 32 to 39 across the lower end and 40 to 47 across the upper end of the longest passing run, one clock apart; the chip computes the two ends lo and hi and their middle and sends them, launched at that middle.
- **Host:** `g474_spi_autooff2.bin` (`logs/g474_spi_autooff2.bin`, SHA-256 `06f51c29...`, `main_autooff2.c` of `92cec7c`; flashed and verified, `logs/flash_k3b.log`; the flash before it, the K3 firmware, is `logs/g474_flash_before_k3b.bin.xz`). It reads four bytes and writes the same four bytes back, 48 times, and does not judge them.
- **Commands** (`run/drive_k3b.py`): `6` (1.125 MHz), `7` (562.5 kHz), `F37` then `6` (round 37, inside the lower end, written back with one bit changed), `R` then `6`, `R` then `7` (1000 more result reads). `run1/vcp.txt` is everything the G474 printed; `run1/drive.log` adds the PC's send times.

## Result: `AUTO2_JUDGE AGREES`

`run1/judge.txt` is the frozen `judge_auto2.py` (SHA-256 `8e95ed0a...`, default `--min-repeat 1000`) on `run1/vcp.txt`; the same tool gives the same lines on this copy.

| Command | Coarse run | lo | hi | Offset chosen | Predicted (lo, hi, offset; +-1 clock) | G6, the PC choosing every clock |
|---|---|---|---|---|---|---|
| `6` (BR 6) | k 11 to 21 | -22 | +20 | -1 | -22, +21, -1 | -22 to +20 |
| `7` (BR 7) | k 5 to 26 | -44 | +43 | -1 | -44, +43, -1 | -44 to +40, in steps of 4 (+44 failed) |
| `F37`, `6` | k 11 to 21 | -18 | +20 | +1 | round 37 marked failed | |
| `R`, `6` / `R`, `7` | as above | | | | 1000 result reads each, 0 different | |

- At 1.125 MHz the chip's ends, -22 and +20 clocks, are the ends the PC's one-clock sweep of G6 found on the same bit and host; the prediction's upper end was +21, one clock off, within its tolerance.
- The cells just outside the ends read mixed bytes: -23 (`ad 12 83 7c`) and +21 (`e7 18 c3 3c`); in G6, -23 was classed mixed and +21 passed 2 of 10 reads. The step of the fine rounds is one chip clock, 20 ns.
- At 562.5 kHz no one-clock sweep by the PC exists; G6's 4-clock steps passed +40 and failed +44, and the chip's upper end +43 lies between.
- In every command the chip's 48 verdicts equal what the G474 read, round by round, and lo, hi and the offset are what the firmware's rule gives from them.

## Times

| Event | Time (KST, PC clock) | Source |
|---|---|---|
| prediction, firmware, image and judge committed | 14:26:26 | `c8ceb61` (G474 firmware `92cec7c`) |
| their SHA-256 sent to two OpenTimestamps calendars | 14:26:26 | stamps committed in `b94e9d0` (14:29:58) |
| first command of the run | 14:30:44 | `run1/drive.log` |
| Bitcoin block of these stamps | block 977154 | `ots upgrade`, `70e74a6` |

The Bitcoin block of each stamp came after the run, so it bounds the time from above only. That the files existed before the run rests on the time they were sent to the OpenTimestamps calendars and on the order of the commits, both read from this PC's clock (KST); `ots verify <file>.ots` with a Bitcoin node gives the block's own time.

## What this shows, and what not

The RTL in `src/`, in a device's place against a plain SPI host (the vendor's SPI peripheral running our firmware, which only reads and writes back), found both ends of the passing range of its own launch offset to one clock (20 ns) itself, and at 1.125 MHz they equal, to the clock, the ends the PC's own one-clock sweep (G6) found.
Each fine offset was read once; an end is where the host's single read changed from right to wrong, and the mixed reads next to the ends show the edge is not sharper than one clock. Not shown: another host or rate, or a step below one clock (the delay lines are not used here).
