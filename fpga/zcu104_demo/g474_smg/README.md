# spi_master_gen modes 0 to 3 against the STM32G474's SPI1 slave (prepared 2026-11-23)

## What runs

The chip is the SPI master: `firmware/spi_master_gen.pe` with only its pin defines changed (SCK 2, CS 3, MOSI 0, MISO 1), PADS bit 17, on the K3 wiring (no change):

- P2 SCK -> J55-8 -> PA5;
- P3 CS -> J55-2 -> PA4;
- P0 MOSI -> J55-5 -> PA7;
- P1 MISO <- J55-7 <- PA6.

HALF is 25 ticks (500 kHz). Each case is one MODE byte: modes 0, 1, 2, 3 MSB first, and mode 0 LSB first (MODE 4). In each case the host sends one CS frame of 8 bytes as two transfers of 4 (FLAGS KEEP, then 0), so CS also stays low across a host transfer.

The G474 runs `main_smg.c` (`g474_smg.bin`):

- SPI1 slave with hardware NSS on PA4 (SSM 0); PA4..PA7 AF5.
- VCP `M<d>` sets CPHA, CPOL and LSBFIRST from d, as the chip's MODE byte.
- MISO byte i of a frame is (3Ch + 40h d + 11h i) & FFh, refilled while the TX FIFO is not full.
- Per frame it records the SCK level (IDR bit 5) when it sees CS fall and rise, the SCK edges (EXTI line 5, both edges) and the MOSI bytes, and prints them 20 ms after the frame.
- The hardware NSS also keeps out the SCK rise that the J55-8 pull-up makes while the chip is loaded (the mode 0 trouble of the SU SPI run, `docs/overview.md`): CS is high then too.

## Prediction and judgement

`run_sim.sh` runs `test_smg_board.py`. The G474's place is taken by `test/test_spi.py`'s `SpiSlave`, a slave written from the SPI mode definitions (not from `main_smg.c`), with its pins moved to this wiring and its reply bytes those of `main_smg.c`. It also checks the master's waveform. Simulation of 2026-11-23, PASS in 107 s:

| Case | MOSI bytes the slave took | Chip reply | SCK at CS fall, rise | Edges |
|---|---|---|---|---|
| mode0 | a1 d6 0b 40 75 aa df 14 | 3c 4d 5e 6f 80 91 a2 b3 | 0, 0 | 128 |
| mode1 | cc 01 36 6b a0 d5 0a 3f | 7c 8d 9e af c0 d1 e2 f3 | 0, 0 | 128 |
| mode2 | f7 2c 61 96 cb 00 35 6a | bc cd de ef 00 11 22 33 | 1, 1 | 128 |
| mode3 | 22 57 8c c1 f6 2b 60 95 | fc 0d 1e 2f 40 51 62 73 | 1, 1 | 128 |
| mode0_lsb | 4d 82 b7 ec 21 56 8b c0 | 3c 4d 5e 6f 80 91 a2 b3 | 0, 0 | 128 |

No waveform error of the slave model, no late flag.

`judge_smg.py <smg.jsonl>` agrees only when, for every case, the chip's reply equals the predicted bytes with no late flag, the G474 saw one frame of the predicted mode with the predicted MOSI bytes, the SCK level at both CS edges is the mode's CPOL, there were 128 edges, and the record starts with a drand round. Controls on records made from the prediction: the unchanged copy AGREES; one reply bit, SCK at the CS fall in mode 3, 127 edges, the LSB case read MSB first, a late flag and no drand each DIFFER; a wrong number of arguments exits with 2.

`../g474_fwcheck/check_fw.py smg` runs `g474_smg.bin` in the emulator: for every case CPHA, CPOL, LSBFIRST, SSM 0, slave, the pins, EXTI on both edges, and the frame line and MISO bytes for the predicted frame: PASS. See there for the controls.

## Board run (the director)

1. Flash the G474 with `g474_smg.bin` after a read-back of its flash.
2. Load bit `0eeefc8d`.
3. Copy `smg_board.py`, `images_smg.json` and `smg_cases.json` to `~/pe_spis` on the ZCU104.
4. On the PC, with nothing else reading the VCP, run `python3 drive_smg.py <out>`.
5. Run `python3 judge_smg.py <out>/smg.jsonl`.

## What it does not show

- A host-side mode mismatch is not a case: with this master's timing, a mode 0 master and a mode 1 slave read the same MOSI bits (the slave samples at the fall, just before the master changes MOSI), so such a case would not tell the modes apart. The modes are told apart by the SCK idle level, which the G474 records, and by the MISO bytes, which the chip reads in its own mode.
