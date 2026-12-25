# ABZ encoder signals against the STM32G474's encoder hardware, `ABZ_JUDGE AGREES` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 17, in the K3 wiring (A = P0 to PA7, B = P1 to PA6, Z = P2 to PA5). Run by the director's session, 17:22:54 to 17:22:57 KST (`logs/run_time.txt`). The chip firmware `firmware/abz.pe` as it is, its board image, the G474 firmware `g474_abz.bin` (flashed and verified, `logs/flash_abz.log`; the flash before it: `logs/g474_flash_before_abz.bin.xz`, MD5 of the image `298ba2e7`), the moves, the prediction and the judge are those of [fpga/zcu104_demo/g474_abz](../../fpga/zcu104_demo/g474_abz/README.md), committed and time-stamped before the run; they are not copied.

## What ran

Hart 0 of the chip generated A, B and Z for six moves (forward and reverse, 200 and 31 ticks per state, 400 states per revolution); hart 1 counted the same pins as the chip's own 4x counter. The G474 counted in hardware: TIM3 in encoder mode x4 on A and B, TIM2 on the rising edges of Z; its firmware only sets the timers up and reads them. `abz/abz.jsonl`: after each move, TIM3, the Z count and the chip's counter (CNT, CERR, CIDX, the last count).

## Result: `ABZ_JUDGE AGREES`

`judge.txt` is the frozen `judge_abz.py` on `abz/abz.jsonl`; it gives the same lines on this copy. In all six moves the G474's TIM3 and Z count and the chip's CNT, CERR (0), CIDX and last count equal the prediction, including the two moves at 31 ticks per state (806 k states/s, the firmware's fastest).

## Times

| Event | Time (KST, PC clock) | Source |
|---|---|---|
| prediction, moves, images, G474 firmware and judge committed | 17:21:58 | sub3's `efcfa1b` (this branch `8e3fc6a`) |
| their SHA-256 sent to two OpenTimestamps calendars | 17:22:02 | sub3's `9e2a5f0` (this branch `874a372`) |
| run | 17:22:54 to 17:22:57 | `logs/run_time.txt` |

The calendar submission came 52 s before the run; the Bitcoin attestation, when the stamps are upgraded, can only bound the time from above.

## What this shows, and what not

The chip's quadrature and index signals were counted by a vendor's hardware encoder interface exactly as predicted, at up to 806 k states/s, and the chip's own counter on the same pins agreed. The G474 runs our firmware; no motor or real encoder was involved.
