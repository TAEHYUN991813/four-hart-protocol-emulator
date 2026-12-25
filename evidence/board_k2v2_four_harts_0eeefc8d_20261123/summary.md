# K2 version 2 on the board: four harts at once, `FOUR_JUDGE AGREES` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`, the RTL in `src/`; `bitstream.sha256`, `built_from.txt`) on the ZCU104, in loop mode (PADS bit 16: every pin is the FPGA's pad model, no device on the other side). Run by the director's session, 15:39:50 to 15:40:42 KST (`logs/run_time.txt`, `meta.txt`), with the version 2 files of [fpga/zcu104_demo/four_harts](../../fpga/zcu104_demo/four_harts/README.md#version-2-changed-after-board-run-1) time-stamped at 15:39:01 KST (sub3's commits `61619cb` and `8f866b9`, recommitted in this branch as `0ed3723` and `841d497` at 15:44, after the run) and the judge of version 1 unchanged (`judge_four.py`, `four_decode.py`, stamped at 14:39 KST). The copies the run used are byte for byte the files of the repository and are not copied here.

## Version 2 was made after version 1 was seen

Version 1 ([evidence/board_k2_four_harts_0eeefc8d_20261123](../board_k2_four_harts_0eeefc8d_20261123)) differed: each run of one hart equalled its prediction in 100 of 100 repetitions, but every joint run took one of two captures, about half each. The cause: the two harts of a core own alternating clocks, `slot` keeps toggling from the last soft reset, and the CTRL byte of version 1 carried only the run bits, so which hart of a core took the first clock depended on the parity of the clock in which that byte arrived; the host's timing on the board gave both parities ([docs/architecture.md](../../docs/architecture.md)). Version 2 changes three things and nothing in the chip:

1. The CTRL byte that starts the harts carries the soft-reset bit as well, so `slot` is 0 when they start and harts 0 and 2 always take the first clock.
2. The UART bytes come from data memory, because that soft reset empties the host FIFOs.
3. The capture is armed after that byte, because the soft reset also disarms it; every hart first waits the same 64,000 ticks (2.56 ms), which leaves the host time to arm it and does not change the harts' relative phase.

It also adds two runs, `joint_a_d1` and `joint_b_d1`, that send the starting byte one clock later.

## Result: `FOUR_JUDGE AGREES`

`judge.txt` is `judge_four.py` on `four_board_v2.log` with the version 2 prediction and images (`python3 judge_four.py four_board_v2.log prediction_four_v2_20261123.json images_v2.json`, default `--min-repeat 100`); the same tool gives the same lines on this copy (unpack first: `xz -dk four_board_v2.log.xz`, MD5 of the 5,880,893-byte text `6495ca1a`).

- 100 complete repetitions of the 10 runs, and in **every one of the 100 every run equals the prediction entry for entry**: 512 capture entries, pins and the clocks between them, the capture state, no late flag, the SPI bytes stored.
- The decoding checks pass in every repetition: SPI MOSI `3c a5 0f f0 55 aa 81 7e`, UART `4hrt` with stop bits, WS2812 frames `10 80 01 a5 3c 0f` (highs of 16 and 32 clocks, bits 64 apart), DShot `82c6` (highs of 32 and 62, bits 84 apart); each protocol's edges in the joint runs the same as alone; the nop control moves the DShot edges by 2 clocks and leaves WS2812 unchanged; `joint_a_again` equals `joint_a`; the runs with one clock of host delay equal the runs without.

## Times

| Event | Time (KST, PC clock) | Source |
|---|---|---|
| version 2 files committed | 15:38:59 | `61619cb` (branch `sub3/k2v2`) |
| their SHA-256 sent to two OpenTimestamps calendars | 15:39:01 | `8f866b9` |
| run start and end | 15:39:50 to 15:40:42 | `logs/run_time.txt` |
| recommitted in this branch | 15:44:05 | `0ed3723`, `841d497` |
| Bitcoin block of these stamps | not yet (pending at 16:30) | `ots upgrade` |

The Bitcoin block of each stamp came after the run, so it bounds the time from above only. That the files existed before the run rests on the time they were sent to the OpenTimestamps calendars and on the order of the commits, both read from this PC's clock (KST); `ots verify <file>.ots` with a Bitcoin node gives the block's own time.

## What this shows, and what not

Four harts of the RTL in `src/` ran at once (SPI master through the shift unit, UART, WS2812, DShot600); each protocol decoded to what it sent and had the same edges as when its hart ran alone; with the start phase fixed by a CTRL byte that carries the soft reset, all 100 repetitions equalled, to the clock, the simulation committed and time-stamped before the run. The judge is the chip's own capture memory, read through its host interface; no device received the signals (loop mode: MISO reads high, the SPI bytes stored are `FF`). Version 2 was designed after the result of version 1 was known.
