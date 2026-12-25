# K2 on the board: four harts at once, `FOUR_JUDGE DIFFERS` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`, the RTL in `src/`; `bitstream.sha256`, `built_from.txt`) on the ZCU104, in loop mode (PADS bit 16: every pin is the FPGA's pad model, no device on the other side). Run by the director's session, 14:40:55 to 14:41:34 KST (`logs/run_time.txt`), with the files of [fpga/zcu104_demo/four_harts](../../fpga/zcu104_demo/four_harts/README.md) frozen and time-stamped at 14:39 KST (sub3's commits `0f9b197` and `9309c86`, before the run; recommitted in this branch as `5df1950` and `1e3d2ee` at 14:43, after it): `four_board.py`, `four_seq.py`, `four_decode.py`, `judge_four.py`, `images.json` (SHA-256 `79af80cc...`) and the prediction `prediction_four_20261123.json`. The copies the run used are byte for byte those files and are not copied here.

## What ran

`sudo python3 four_board.py images.json four_board.log --repeat 100`: 100 repetitions of the eight runs of `images.json` (the four harts together, captured twice with two pin masks, `joint_a` and `joint_b`; each hart alone, `solo_*`; the control `ctl_nop_b`, one `nop` in front of the DShot hart; `joint_a` again). Core 0 hart 0 SPI master through the shift unit, hart 1 UART at 500 kbit/s; core 1 hart 2 WS2812, hart 3 DShot600. The instrument is the chip's own capture memory (512 entries at prescale 0) and STATUS, read through the host interface.

`four_board.log.xz`: the board's log (MD5 of the 4,742,643-byte text `cb1956a4`): a head line with the SHA-256 of `images.json`, one JSON line per run, the DONE line. `logs/board_stdout.txt`: the end of the board's output.

## Result: `FOUR_JUDGE DIFFERS`

`judge.txt` is the frozen `judge_four.py` on the log (default `--min-repeat 100`); the same tool gives the same lines on this copy (unpack the log first: `xz -dk four_board.log.xz`).

| Run | Equal to the prediction, entry for entry | Distinct captures in 100 |
|---|---|---|
| `solo_spi`, `solo_uart`, `solo_ws2812`, `solo_dshot` | 100 of 100 each | 1 each |
| `joint_a` | 51 | 2 (51, 49) |
| `joint_b` | 43 | 2 (57, 43) |
| `ctl_nop_b` | 48 | 2 (52, 48) |
| `joint_a_again` | 54 | 2 (54, 46) |

- Every repetition has 512 entries in every run, the capture stopped by itself, and no hart's late flag is set (800 of 800 runs).
- In all 100 repetitions the four signals decode to the values sent (the decoding of each run; the checks of `four_decode.check` that compare two runs with each other are counted below): SPI MOSI `3c a5 0f f0 55 aa 81 7e` (the bytes stored `FF`, MISO pulled up), UART `4hrt` with stop bits, WS2812 frames `10 80 01 a5 3c 0f` with highs of 16 and 32 clocks and bits 64 apart, DShot value `82c6` with highs of 32 and 62 clocks and bits 84 apart.
- Each joint run takes one of two captures. In repetition 0, `joint_a` first differs from the prediction at entry 130 (board `[115, 5]`, predicted `[83, 3]`); the director's session reports differences of 16 or 32 clocks from one entry on.
- So 2 of the 100 repetitions equal the prediction in all eight runs; the checks that compare two joint runs fail when they fall in different states: `joint_a_again` equal to `joint_a` in 53 repetitions, the nop control moving the DShot edges by 2 clocks in 73 (by 0 in the other 27).
- Over all repetitions, all the checks of `four_decode.check`, including those that compare two runs, pass in 38.

## Times

| Event | Time (KST, PC clock) | Source |
|---|---|---|
| prediction, images, scripts and judge committed | 14:39:28 | `0f9b197` (branch `sub3/k2`) |
| their SHA-256 sent to two OpenTimestamps calendars | 14:39:30 | `9309c86` (14:39:44) |
| run start and end | 14:40:55 to 14:41:34 | `logs/run_time.txt` |
| recommitted in this branch | 14:43:20 | `5df1950`, `1e3d2ee` |
| Bitcoin block of these stamps | block 977155 | `ots upgrade`, `70e74a6` |

The Bitcoin block of each stamp came after the run, so it bounds the time from above only. That the files existed before the run rests on the time they were sent to the OpenTimestamps calendars and on the order of the commits, both read from this PC's clock (KST); `ots verify <file>.ots` with a Bitcoin node gives the block's own time.

## What this shows, and what not

The four harts ran at once on the RTL in `src/`, and each protocol decoded to what it sent in every repetition; each hart alone matched the simulation committed and time-stamped before the run in 100 of 100 repetitions. Run together, the relative phase of the harts is one of two states, about half each, and so the joint runs did not equal the prediction. The cause, found after this run: the starting CTRL byte carried only the run bits, so which hart of a core took the first clock depended on the parity of the clock in which it arrived ([docs/architecture.md](../../docs/architecture.md)). Version 2, made after this result was seen, fixes the phase and agreed in 100 of 100 repetitions ([evidence/board_k2v2_four_harts_0eeefc8d_20261123](../board_k2v2_four_harts_0eeefc8d_20261123)); this run stays as it came out.
