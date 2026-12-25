# Microwire 93LC46B emulation against the STM32G474's SPI1 master (prepared 2026-11-23)

## What runs

The chip runs `firmware/eeprom93.pe` with only its pin defines changed (CS 3, CLK 2, DI 0, DO 1), both harts, PADS bit 18, on the K3 wiring:

- PA5 SCK -> J55-8 -> P2 (CLK);
- PA4 GPIO -> J55-2 -> P3 (CS);
- PA7 MOSI -> J55-5 -> P0 (DI);
- PA6 MISO <- J55-7 <- P1 (DO).

Before the start the host fills the 64 words with word n = (n << 8) | (FFh - n) and sets the programming time to 2500 ticks (100 us, data memory 02h, 03h = 09h, C4h).

The G474 runs `main_mw.c` (`g474_mw.bin`). SPI1 is master in mode 0 at 562.5 kHz (BR 7), MSB first, 8 bits. The points where Microwire is not plain SPI (93LC46B data sheet DS20001749K):

- **CS is active HIGH** (2.1). `cs_assert()` drives PA4 high, `cs_release()` low, and PA4 is driven low before it becomes an output.
- **Start bit and leading 0s.** Leading 0s before the start bit are ignored, so every instruction goes out as whole bytes with 0s in front (`gen_mw.py`).
- **The dummy 0 and DO after the rise.** The device changes DO after the CLK rise (2.7), and the G474 samples at the rise, so a bit put out after rise k is read at rise k + 1. A READ of n words is padded to 9 + 1 + 16 n bits; the dummy 0 is the last bit of the byte before the data, and the data are the last 2 n bytes.
- **Status.** After a WRITE or ERASE the CS fall starts the cycle; the poll raises CS without a start bit and clocks 00h until DO reads FFh.
- PA6 has the G474's pull-up, so a released DO reads 1 as in the simulation. The K3 wiring has no pull-up on P1.

Steps (`mw_seq.json`): READ 5, EWEN, WRITE 3 and WRITE 4 with busy polls, READ 3 for 2 words, ERASE 3 with a poll, READ 3, READ from 62 for 4 words (wrap to 0), EWDS, a WRITE 5 that must be refused, READ 5.

## Prediction and judgement

`run_sim.sh` runs `test_mw_board.py`: the chip RTL against a model of the G474 master with the same rate and CS timing. Simulation of 2026-11-23, PASS in 52 s:

| Step | Reply |
|---|---|
| read_5_preset | ff fe 05 fa (dummy 0, then 05FAh) |
| busy polls | done after 8 polls each |
| read_3_4 | ff fe 12 34 a5 c3 |
| read_3_erased | ff fe ff ff |
| read_62_wrap | ff fe 3e c1 3f c0 00 ff 01 fe |
| write_5_refused, then read_5_after_refused | 05FAh unchanged |

The chip's counters after the run: C_PRG 3, C_REF 1.

`judge_mw.py <mw.log>` agrees only when every T step equals the prediction byte for byte, every poll ended done with the predicted last byte, the data sheet values hold in the replies themselves (dummy bit 0 before every READ's data, the preset, the written and erased words, the wrap, the refused WRITE) and the log has a drand round and `MW END`. Controls on logs made from the prediction: the unchanged copy AGREES; dummy bit 1, a changed word after the refused WRITE, a poll that did not finish, no drand and no `MW END` each DIFFER; a wrong number of arguments exits with 2.

`../g474_fwcheck/check_fw.py mw` runs `g474_mw.bin` itself in an emulator (see there): PASS, with CS high at all 49 bytes and the bytes equal to the steps.

## Board run (the director)

1. Flash the G474 with `g474_mw.bin` (SHA-256 `6327870226b23a23...`) after a read-back of its flash.
2. Load bit `0eeefc8d`.
3. Copy `images_mw.json` to `~/pe_spis` on the ZCU104, beside `spidev_board.py` of `../g474_spidev` (unchanged).
4. On the PC, with nothing else reading the VCP, run `python3 drive_mw.py <out>`.
5. Run `python3 judge_mw.py <out>/mw.log`.
