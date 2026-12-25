# inject_spi against the STM32G474's SPI1 slave and CRC unit (prepared 2026-11-23)

## What runs

The chip is the SPI master: `firmware/inject_spi.pe` with only its pin defines changed (SCK 2, CS 3, MOSI 0, MISO 1), PADS bit 17, on the K3 wiring:

- P2 SCK -> J55-8 -> PA5;
- P3 CS -> J55-2 -> PA4;
- P0 MOSI -> J55-5 -> PA7;
- P1 MISO <- J55-7 <- PA6.

Settings (`inject_cases.json`): H 25 ticks (500 kHz), payload 02 5A A5 3C, MAX 8. The four cases:

| Case | Table |
|---|---|
| clean | none |
| table | CS early after byte 2; CRC byte XOR 80h; a 5-tick extra SCK pulse in bit 3 of byte 1 (each CNT 1) |
| flip_twice | byte 2 XOR 10h, CNT 2 |
| clock | SCK low of bit 2 of byte 1 shorter by 3 ticks; bit 6 of byte 3 longer by 7 |

The G474 runs `main_inject.c` (`g474_inject.bin`) and judges each frame in hardware:

- SPI1 slave, hardware NSS on PA4 (SSM 0), mode 0, MSB first, 8 bits; PA4..PA7 AF5.
- The SCK rises are counted by EXTI line 5 (PA5, rising), so a frame's bit count includes an extra pulse.
- The CRC-8 (polynomial 07h, initial 0) is computed by the CRC calculation unit.
- Status of a data frame: 2 if the bit count is not a multiple of 8, else 4 if it is not 5 bytes, else 1 if the CRC is wrong, else 0. A 16-bit frame starting with 05h is a status read and gets the status as its second MISO byte (the TX FIFO is reloaded after every CS rise).
- The frames are kept in RAM and printed 20 ms after the last CS rise.

## Prediction and judgement

`run_sim.sh` runs `test_inject_board.py`: the chip RTL against a model of the same rules. Simulation of 2026-11-23, PASS:

| Case | Chip TRY, RES | G474 frames (kind, bits, status) |
|---|---|---|
| clean | 1, 0 | data 40 0, status 16 0 |
| table | 3, 0 | data 25 2, status 2; data 40 1 (CRC E2h), status 1; data 40 0, status 0 |
| flip_twice | 3, 0 | data 40 1, status 1; data 40 1, status 1; data 40 0, status 0 |
| clock | 1, 0 | data 40 0, status 0 |

`judge_inject.py <inject.jsonl>` agrees only when the chip's TRY, RES and table counts and every G474 frame (kind, bits, status, and bytes of data frames) equal the prediction, the clean frame's last byte is the CRC-8 of the payload, the table case shows the 25-bit frame and the flipped CRC, and the record has a drand round. Controls on records made from the prediction: the unchanged copy AGREES; a 24-bit first frame, a missed CRC error, a wrong TRY and no drand each DIFFER; a wrong number of arguments exits with 2.

`../g474_fwcheck/check_fw.py inject` runs `g474_inject.bin` itself in an emulator and plays the predicted frames into it: PASS (register settings, every frame line, and the status byte loaded before every status read). The longest path from a CS rise to SPI1 enabled again was 78 instructions; the chip's next CS fall comes about 1.8 us after the rise and its first SCK rise 4.2 us after that.

## Board run (the director)

1. Flash the G474 with `g474_inject.bin` (SHA-256 `15b09c92e4367...`) after a read-back of its flash.
2. Load bit `0eeefc8d`.
3. Copy `inject_board.py`, `images_inject.json` and `inject_cases.json` to `~/pe_spis` on the ZCU104.
4. On the PC, with nothing else reading the VCP, run `python3 drive_inject.py <out>`.
5. Run `python3 judge_inject.py <out>/inject.jsonl`.

## Not measured

- The EXTI count needs the G474 to see each rise apart: the extra pulse comes 10 ticks after a fall and the next normal rise 15 ticks after it (600 ns); the polling loop is far shorter, but this is not measured on the board.
