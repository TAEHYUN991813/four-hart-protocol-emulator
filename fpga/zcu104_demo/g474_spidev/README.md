# SPI device emulation bundle against the STM32G474's SPI1 master (prepared 2026-11-23)

## What runs

The chip stands in a device's place with the K3 wiring and PADS bit 18:

- J55-8 to P2, SCK in;
- J55-2 to P3, CS in;
- J55-5 to P0, MOSI in;
- J55-7 from P1, MISO out.

The chip firmwares are those of `firmware/`, with only their pin defines changed (`spidev_seq.json`, `devices.<name>.defines`):

| Device | Firmware | Defines | Harts | SCK |
|---|---|---|---|---|
| W25Q128JV NOR flash | `w25q.pe` | CLK 2, DI 0, DO 1, CS 3 (were 2, 3, 4, 5) | 2 | 1.125 MHz (BR 6) |
| MB85RS64V FRAM | `fram.pe` | SCK 2, SI 0, SO 1, CS 3 (were 2, 3, 4, 5); WP stays P6, the FPGA's pad model, pulled up | 1 | 562.5 kHz (BR 7) |
| SD card, SPI mode | `sdspi.pe` | SCK 2, DI 0, DO 1, CS 3 (were 2, 3, 4, 5) | 2 | 281.25 kHz (BR 7, APB2 / 2; the firmware is checked up to 400 kHz) |

Before each device runs, the host also writes:

- the frame buffer window (W25Q, SD);
- the W25Q busy times: tPP 0.2 ms, tSE 0.5 ms, tCE 1 ms;
- the SD settings: INIT 2 and BT 1 ms.

The G474 firmware is `main_spidev.c` with `seq.h`, built as `g474_spidev.bin`. SPI1 runs as master in mode 0, with PA4 as a GPIO CS. It sends the command sequences of `spidev_seq.json`, which `gen_seq.py` writes from the datasheets named there:

- **W25Q:** JEDEC ID, status, WREN, sector erase with busy polling, read, page program with busy polling, read back, WRDI.
- **FRAM:**
  - RDID, RDSR, WREN and WEL, then WRITE, WEL cleared after the write, and READ;
  - a write across 1FFFh to 0000h and its read-back;
  - WRSR with BP = 11 and a protected write that must change nothing, then WRSR back to 0.
- **SD:**
  - 80 clocks with CS high;
  - CMD0, CMD8 (1AAh), CMD58;
  - three CMD55 + ACMD41 (the third ready), CMD58;
  - a CMD17 read of block 0, a CMD24 write of block 0 with busy polling, the CMD17 read again, and CMD13.
  - Every command carries its CRC7. CMD0 and CMD8 give 95h and 87h, the values of the specification.

The G474 prints every reply byte. After each SD block read it runs its CRC calculation unit (polynomial 1021h, 16 bit, initial value 0) over the 512 data bytes and prints the result beside the card's two CRC bytes. This is the G474's CRC unit, not the SPI peripheral's own CRC: the SPI CRC would need the data phase framed inside one transfer.

## Prediction and judgement

`run_sim.sh` runs `test_spidev_board.py` once per device. The chip RTL faces a model of the G474 master: mode 0, MISO read 5 ns before each rise, the same rates, CS timing and steps. The replies go to `spidev_prediction_20261123.json`.

`judge_spidev.py <spidev.log>` agrees only when all of the following hold:

- every transaction equals the prediction byte for byte;
- every poll ends with the predicted last reply (the number of polls is only printed);
- the datasheet values hold:
  - W25Q: JEDEC ID EF 40 18, WEL after 06h, the programmed bytes read back;
  - FRAM: RDID 04 7F 03 02, the roll-over, and BP = 11 refusing the write;
  - SD: R1 01 after CMD0, R7 01 00 00 01 AA, R1 00 at the third ACMD41, OCR C0 FF 80 00;
- the G474's CRC16 equals both the card's CRC and the CRC of the expected block;
- the log starts with a drand round.

Simulation of 2026-11-23 (`run_sim.sh`, three runs in parallel, the longest SD at 1,167 s): every step as the datasheets give it.

- **W25Q:**
  - JEDEC ID EF 40 18;
  - status 00, then 02 after 06h;
  - the erase is done after 30 polls and reads FFh;
  - the programmed bytes read back;
  - status 00 at the end.
- **FRAM:**
  - RDID 04 7F 03 02;
  - WEL 02 after 06h and 00 after the WRITE;
  - the 8 bytes read back;
  - across 1FFFh, 0000h..0003h hold the last four bytes;
  - BP = 11 gives status 0C and the protected write changes nothing.
- **SD:**
  - R1 01 after CMD0;
  - R7 01 00 00 01 AA;
  - R3 01 00 FF 80 00 while idle;
  - R1 01, 01, 00 for the three ACMD41s;
  - OCR C0 FF 80 00 when ready.
  - The block 0 read is the preset window, with CRC16 8EBD equal to the block's CRC.
  - The CMD24 data response is 05, and busy ends after 35 polls.
  - The block read again is the written window, with CRC16 35C3.
  - CMD13 gets R1 04 (illegal command: this card firmware does not take CMD13).

Controls of the judge, on logs made from the prediction:

- The unchanged copy AGREES.
- These copies DIFFER:
  - one FRAM RDID byte changed;
  - a poll that did not finish;
  - a missing `SPIDEV sd END`;
  - a CRC unit value off by one bit.
- A wrong number of arguments exits with 2.

## Board run (the director)

1. Flash the G474 with `g474_spidev.bin` after a read-back of its flash.
2. Load bit `0eeefc8d`.
3. Copy `spidev_board.py` and `images_spidev.json` to `~/pe_spis` on the ZCU104.
4. On the PC run `python3 drive_spidev.py <out>`, which runs w25q, fram and sd in turn.
5. Run `python3 judge_spidev.py <out>/spidev.log`.

The P1 line (J55-7) has the 1.5 k resistor of the K3 wiring. The bytes where the chip releases MISO read FFh in the simulation, which has a pull-up. If the board reads them otherwise, the byte comparison shows it.

## Board run 1 (2026-11-23 17:23): SPIDEV_JUDGE DIFFERS, a bug of the G474 firmware

The record is in `40_BOARD_EVIDENCE_20261119/breadth_spidev_20261123/` on the work disk. With `g474_spidev.bin` SHA-256 `cfdb2302...`, every MISO byte of the three devices read FFh, including the JEDEC ID, the RDID and the SD R1.

**Diagnosis.** `spidev_diag_board.py` with `drive_spidev_diag.py` and the same G474 bin ran a deep capture of the chip's own pins P0..P3, triggered at the first CS fall. The capture held two changes:

- CS (P3) fell while SCK (P2) was high (entry 0xF6);
- 26 clocks later SCK fell (entry 0xF2).

After that nothing changed for 2.6 ms: CS stayed low, and there was not one SCK edge.

**Cause.** In `main_spidev.c`, `cs(int low)` drove CS low when its argument was 1, but every call used `cs(0)` for "CS low" and `cs(1)` for "CS high". So the G474 held CS **high** during each transfer and **low** between transfers, and the device firmwares ignored every clocked byte. The simulation did not show it because its master model is written apart from the G474 firmware.

**Fix.** `cs()` now drives CS high for 1 and low for 0 (`cs(int level)`); nothing else changed. The new bin is `g474_spidev.bin`, SHA-256 `6128ac0b...`. The prediction, the judge, the chip images and the steps are those of the first run.

## Not done

- `eeprom93.pe` (Microwire) and `inject_spi.pe` (the chip as master into the G474's SPI1 slave with hardware NSS) are not prepared here.
