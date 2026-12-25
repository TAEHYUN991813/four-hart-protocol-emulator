# spi_master_gen in modes 0 to 3 and LSB first against the STM32G474's SPI1 slave, `SMG_JUDGE AGREES` (2026-11-23)

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 17, in the K3 wiring. Run by the director's session, 18:09:30 to 18:09:34 KST (`logs/run_time.txt`). The chip ran `firmware/spi_master_gen.pe` with only its pin defines changed, as SPI master at 500 kHz, one 8-byte CS frame per case sent as two host transfers of 4 bytes with CS kept low between them. The G474 (`g474_smg.bin`, flashed and verified, `logs/flash_smg.log`; its flash before: `logs/g474_flash_before_smg.bin.xz`, MD5 of the image `09c25915`) was the SPI1 slave with hardware NSS, set to the case's mode, and recorded per frame the MOSI bytes, the SCK level when CS fell and rose, and the SCK edges (EXTI). Firmware, cases, images, prediction and judge are those of [fpga/zcu104_demo/g474_smg](../../fpga/zcu104_demo/g474_smg/README.md) (sub3's `fb832f6`, this branch `a4e5402`); they are not copied. The prediction comes from `test/test_spi.py`'s `SpiSlave`, a slave written from the SPI mode definitions, not from `main_smg.c`.

The SHA-256 of the G474 binary, the prediction, the judge and the diff were listed in `stamp/ots_smg_20261123.sha256` and that list sent to the OpenTimestamps calendars at 18:08:37 KST, 53 s before the run (`stamp/*.ots`, pending at commit); the listed repository files equal those of this branch. The list also names `../WIRING_ORDER_20261124.md`, a wiring note outside the repository.

## Result: `SMG_JUDGE AGREES`

`judge.txt` is the frozen `judge_smg.py` on `run/smg.jsonl`; it gives the same lines on this copy.

| Case | MOSI bytes the G474 took | Chip's reply (MISO) | SCK at CS fall, rise | SCK edges |
|---|---|---|---|---|
| mode 0 | a1 d6 0b 40 75 aa df 14 | 3c 4d 5e 6f 80 91 a2 b3 | 0, 0 | 128 |
| mode 1 | cc 01 36 6b a0 d5 0a 3f | 7c 8d 9e af c0 d1 e2 f3 | 0, 0 | 128 |
| mode 2 | f7 2c 61 96 cb 00 35 6a | bc cd de ef 00 11 22 33 | 1, 1 | 128 |
| mode 3 | 22 57 8c c1 f6 2b 60 95 | fc 0d 1e 2f 40 51 62 73 | 1, 1 | 128 |
| mode 0, LSB first | 4d 82 b7 ec 21 56 8b c0 | 3c 4d 5e 6f 80 91 a2 b3 | 0, 0 | 128 |

In every case the G474 saw one frame of the predicted mode, the chip read the predicted bytes with no late flag, and SCK idled at the mode's CPOL at both ends of CS.

## What this shows, and what not

The chip's general SPI master firmware, in all four modes and LSB first, was read by a vendor's SPI slave with hardware NSS as the time-stamped simulation predicted, bit order and idle level included. The G474 runs our firmware.
