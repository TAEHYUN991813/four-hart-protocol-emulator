# W25Q flash, FRAM and SD card emulated against the STM32G474's SPI1 master (2026-11-23): first run DIFFERS, second run AGREES

Bit `0eeefc8d` (built from `e28ae09`: `src/` `333edc3a`; `bitstream.sha256`, `built_from.txt`) on the ZCU104 with PADS bit 18, in the K3 wiring (SCK, CS, MOSI into the chip, MISO out). The chip ran `firmware/w25q.pe`, `fram.pe` and `sdspi.pe` with only their pin defines changed; the G474 ran `main_spidev.c` as an SPI master sending the command sequences of the datasheets (`spidev_seq.json`). Firmware, images, sequences, the prediction and the judge are those of [fpga/zcu104_demo/g474_spidev](../../fpga/zcu104_demo/g474_spidev/README.md), committed and time-stamped before the first run; they are not copied. Run by the director's session.

## First run, 17:22:57 to 17:23:00 KST: `SPIDEV_JUDGE DIFFERS`

`run1/judge.txt`, `run1/spidev.log`, with the G474 binary `g474_spidev.bin` of `874a372` (SHA-256 `cfdb2302...`): every MISO byte of the three devices read `FF`, the JEDEC ID, the RDID and the SD R1 included.

**Diagnosis** (`diag/`, run with `spidev_diag_board.py` and `drive_spidev_diag.py` of `fpga/zcu104_demo/g474_spidev`, the same G474 binary): a deep capture of the chip's P0 to P3, triggered at the first CS fall, held two changes: CS fell while SCK was high (entry `0xF6`), and 26 clocks later SCK fell (`0xF2`); then nothing changed for 2.6 ms. **Cause:** `cs(int low)` of `main_spidev.c` drove CS low when its argument was 1, while every call used `cs(0)` for "CS low"; so the G474 held CS high during each transfer and the device firmwares ignored the clocked bytes. The simulation did not show it, because its master model is written apart from the G474 firmware. The fault was in our G474 firmware, not in the chip.

## Second run, 17:30:27 to 17:30:31 KST: `SPIDEV_JUDGE AGREES`

Only the G474 firmware changed: `cs()` fixed (`cs(int level)`), binary `g474_spidev.bin` SHA-256 `6128ac0b...` (`d220c13`), stamped before the run; the prediction, the judge, the chip images and the steps are those of the first run.

`run2/judge.txt`, `run2/spidev.log`: every transaction of the three devices equals the prediction byte for byte (W25Q 12 of 12, FRAM 20 of 20, SD 15 of 15), and the named checks hold:

- W25Q: JEDEC ID `EF 40 18`, WEL after WREN, page program read back, busy polling done;
- FRAM: RDID `04 7F 03 02`, the address roll-over from `1FFFh` to `0000h`, block protect `BP = 11` refusing a write;
- SD in SPI mode: CMD0 R1 `01`, CMD8 R7, ACMD41 until R1 `00`, the OCR when ready, and the block CRC16 `8EBD` and `35C3`, computed alike by the G474's CRC unit and sent by the card.

## Times

| Event | Time (KST, PC clock) | Source |
|---|---|---|
| prediction, sequences, images, G474 firmware and judge committed | 17:21:58 | sub3's `efcfa1b` (this branch `8e3fc6a`) |
| their SHA-256 sent to two OpenTimestamps calendars | 17:22:02 | sub3's `9e2a5f0` (this branch `874a372`) |
| first run | 17:22:57 to 17:23:00 | `logs/run_time.txt` |
| fixed G474 binary committed and sent to the calendars | 17:29:14, 17:29:16 | sub3's `9d8faee`, `ea72ece` (this branch `d220c13`, `774ba4c`) |
| second run | 17:30:27 to 17:30:31 | `logs/run_time.txt` |

## What this shows, and what not

The chip, running its existing W25Q, FRAM and SD-card firmwares, answered a vendor's SPI master exactly as the time-stamped simulation predicted, CRC16 included. The second run's G474 firmware was fixed after the first run's result was seen; the prediction and the judge were not changed. The G474 runs our firmware; no real flash, FRAM or SD card was involved, and the master's sequences come from the datasheets, not from a vendor driver.
