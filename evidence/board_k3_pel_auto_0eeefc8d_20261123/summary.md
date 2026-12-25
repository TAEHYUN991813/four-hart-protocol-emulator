# K3 on the board: the chip finds the host's sampling window and picks its middle itself (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`, the RTL in `src/`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 18, against SPI1 of an STM32G474 (NUCLEO-G474RE) as master, in the wiring of the G6 SPI device run (`run1/meta.txt`). Run by the director's session at 13:58 KST, with every file it judges frozen and time-stamped before it: the prediction, the chip firmware and its image (`9b1fdaf`, stamped 13:41 KST) and `judge_auto.py` (`dd0e164`, stamped 13:51 KST), see [fpga/zcu104_demo/pel_auto](../../fpga/zcu104_demo/pel_auto/README.md).

## What ran

- **Chip:** `spi_device_pel_auto.pe` (`run/images_pel_auto.json`, 196 words, SHA-256 `b4f798f4...`, the file of `fpga/zcu104_demo/pel_auto/`), loaded once by `run/pel_auto_board.py`. Read k (k = 0 to 31) is launched at the predicted SCK fall + (k - 16) x 4 clocks; the chip compares each write-back with what it sent, keeps a 32-bit bitmap and, after the 32nd write, takes the middle N of the longest passing run; later reads send the bitmap and N, launched at the offset of N.
- **Host:** `g474_spi_autooff.bin` (`logs/g474_spi_autooff.bin`, SHA-256 `5c158afc...`, built from `main_autooff.c` of `dbdd168`; flashed and verified, `logs/flash_k3.log`; the flash before it, the G6 second-run firmware, is `logs/g474_flash_before_k3.bin.xz`, `logs/flash_backup.log`). The G474's SPI1 peripheral samples MISO in hardware; the firmware only reads four bytes and writes the same four bytes back, and does not judge them.
- **Commands** (`run/drive_k3.py`, the PC's VCP): `6` (1.125 MHz), `7` (562.5 kHz), `F16` then `6` (round 16 written back with one bit changed, the control), `R` then `6` and `R` then `7` (1000 more result reads right after the result). `run1/vcp.txt` is everything the G474 printed; `run1/drive.log` the same with the send times (PC clock; the ZCU104's own clock, in its `BOARD_READY` line, is not set).

## Result: `AUTO_JUDGE AGREES`

`run1/judge.txt` is the output of the frozen `judge_auto.py` (SHA-256 `a6aaa0a5...`) on `run1/vcp.txt`, with the default `--min-repeat 1000`; the same tool gives the same lines on this copy.

| Command | Chip's bitmap (k = 0 first) | Passing offsets | N chosen | Predicted |
|---|---|---|---|---|
| `6` (BR 6) | `00000000000111111111110000000000` | -20 to +20 clocks (k 11 to 21) | 16 (off 0) | k 11 to 21, N 16 |
| `7` (BR 7) | `00000111111111111111111111100000` | -44 to +40 clocks (k 5 to 26) | 15 (off -4) | k 5 to 26, N 15 |
| `F16`, `6` | `00000000000111110111110000000000` | as BR 6, less k 16 | 13 | round 16 marked failed |
| `R`, `6` | as BR 6 | as BR 6 | 16 | 1000 result reads, 0 different |
| `R`, `7` | as BR 7 | as BR 7 | 15 | 1000 result reads, 0 different |

- In every command the chip's bitmap equals what the G474 read, round by round: bit k is 1 exactly when the G474 read `A5 5A C3 3C` in round k (and k is not the flipped round).
- Outside the window the G474 read the bytes one place early or late, as in G6 (for example BR 6 k 9 and 10 read `4b b4 87 78`, k 22 to 25 `d2 2d e1 1e`).
- The windows equal those of the G6 second run (BR 6 -22 to +20, BR 7 -44 to +40, every clock and every 4 clocks) on the 4-clock grid; the BR 7 window is twice as wide as the BR 6 one.
- In the control the G474 read round 16 right and wrote it back with bit 0 of the first byte changed; the chip marked round 16 failed, the run split into k 11 to 15 and 17 to 21, and the chip chose the middle of the first, 13.

## Wiring checks before the run

- `wirecheck/` (one `6`, not judged; `NOTE.txt` says 14:0x, but its `drive.log` sends at 13:55:14 KST): every round's first byte read `80`, the command byte the G474 sent, instead of `00`, and the data bytes were scattered; the director's session read this as the G474's MISO (D12) not on the chip's P1, and the user had D11 and D12 the other way round (`wirecheck/NOTE.txt`, in Korean). Kept as it was.
- `wirecheck2/` (one `6` after the user fixed the wiring, not judged): the same bitmap and N as `run1`'s BR 6.

## Times

| Event | Time (KST, PC clock) | Source |
|---|---|---|
| prediction, firmware and image committed | 13:41:37 | `8f8a851` |
| their SHA-256 sent to two OpenTimestamps calendars | 13:41:43 | `9b1fdaf`, `*.ots` of `fpga/zcu104_demo/pel_auto` |
| `judge_auto.py` as run committed and sent | 13:51:59 | `dd0e164`, stamp in `f93521a` |
| first command of the run | 13:58:32 | `run1/drive.log` |
| Bitcoin block of all these stamps | block 977154 | `ots upgrade`, `70e74a6` |

The Bitcoin block of each stamp came after the run, so it bounds the time from above only. That the files existed before the run rests on the time they were sent to the OpenTimestamps calendars and on the order of the commits, both read from this PC's clock (KST); `ots verify <file>.ots` with a Bitcoin node gives the block's own time.

## What this shows, and what not

The RTL in `src/`, in a device's place, against a plain SPI host (the vendor's SPI peripheral running our firmware, which only does ordinary register reads and write-backs), found the passing range of its own launch offset and chose its middle, at two SCK rates, as the simulation committed and time-stamped before the run had put it.
It does not show the window at a finer step than 4 clocks (G6 did, with the PC choosing the offset), another host, another rate, or the chip choosing an offset without the host's write-back; the G474 firmware is ours (register level, `main_autooff.c`).
