# inject_spi against the STM32G474's SPI1 slave and CRC unit, `INJ_JUDGE AGREES` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 17, in the K3 wiring. Run by the director's session, 17:53:39 to 17:53:43 KST (`logs/run_time.txt`). The chip ran `firmware/inject_spi.pe` with only its pin defines changed, as SPI master; the G474 (`g474_inject.bin`, flashed and verified, `logs/flash_inject.log`; its flash before: `logs/g474_flash_before_inject.bin.xz`, MD5 of the image `81ee64cc`) was the slave with hardware NSS, counted the SCK rises of each frame with EXTI and checked the CRC-8 with its CRC unit. Firmware, cases, images, prediction and judge are those of [fpga/zcu104_demo/g474_inject](../../fpga/zcu104_demo/g474_inject/README.md) (sub3's `7f880b0`, this branch `8250232`); they are not copied. The SHA-256 of the G474 binary, the prediction and the judge (with those of the other two G474 bundles of the same hour) were listed in `stamp/ots_inject_mw_jtag_20261123.sha256` and that list sent to the OpenTimestamps calendars at 17:52:34 KST (`stamp/*.ots`, pending at commit); the listed files equal those of the repository.

## Result: `INJ_JUDGE AGREES`

`judge.txt` is the frozen `judge_inject.py` on `run/inject.jsonl`; it gives the same lines on this copy.

| Case | Errors put in by the chip's table | Chip: tries, result | G474's frames (bits, status) |
|---|---|---|---|
| clean | none | 1, 0 | 40 bits, status 0; CRC-8 62h of the payload |
| table | CS early after byte 2, CRC byte XOR 80h, a 5-tick extra SCK pulse | 3, 0 | 25 bits, status 2 (the extra pulse); 40 bits, status 1 (the flipped CRC); 40 bits, status 0 |
| flip_twice | byte 2 XOR 10h, twice | 3, 0 | status 1, status 1, status 0 |
| clock | SCK low of one bit 3 ticks shorter, another 7 ticks longer | 1, 0 | 40 bits, status 0 |

In every case the chip read the G474's status after each frame and retried until it was 0, as predicted.

## What this shows, and what not

The chip's error-injection firmware put each chosen error at its chosen place, and a vendor's SPI slave with hardware NSS, an edge counter and a CRC unit saw exactly those errors, frame by frame, as the simulation predicted. The G474 runs our firmware; the judging of each frame (bit count, length, CRC) is that firmware's, done with the G474's hardware units.
