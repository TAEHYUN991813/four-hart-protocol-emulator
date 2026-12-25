# I2C/SMBus against the STM32G474's I2C2 target with hardware PEC (prepared 2026-11-23)

## Wiring A

This bundle needs wiring A of `WIRING_ORDER_20261124.md` (on the work disk, beside the repository):

- J55-5 (P0, SCL) to D8 = PA9;
- J55-7 (P1, SDA) to D2 = PA10, and a jumper from the same breadboard column to D7 = PA8;
- 1.5 kΩ from the P0 column to 3V3; R5 1.5 kΩ on P1;
- J55-8 and J55-2 unplugged.

The chip pins are the firmwares' defaults (SCL = P0, SDA = P1), so no define changes and no PADS mode bit.

## What runs

The G474 runs `main_i2c.c` (`g474_i2c.bin`). Its I2C2 is an SMBus target at 42h (RM0440 39.4.12, 39.4.14 and Table 363):

- PA9 SCL and PA8 SDA on AF4 (CubeMX DB), open drain, no internal pull. PA10 stays analog.
- SBC = 1 and PECEN = 1 are set before PE.
- No RELOAD. The target stretches SCL only at ADDR and clears it at once, because `inject_i2c.pe` does not follow clock stretching.
- **A write:** NBYTES 4 with PECBYTE. The hardware compares the fourth byte with its PEC, and gives NACK and PECERR when it is wrong. A good Write Word to 20h..2Fh is stored.
- **A read after the repeated START:** NBYTES 3 with PECBYTE, so the hardware sends the PEC. For command F0h the firmware sends the right PEC XOR 5Ah itself.
- **After every STOP:** PE goes 0 and 1. This clears the PEC (39.9.9), whether or not the hardware also clears it.
- Register c holds (c << 8) | (c ^ FFh) at reset.

The steps (`i2c_cases.json`):

| Step | Chip firmware | What |
|---|---|---|
| write_20_pec | `smbus_host` | Write Word 1234h to 20h with PEC |
| read_20_pec | `smbus_host` | Read Word 20h with PEC (the G474's hardware PEC, checked by the chip) |
| read_10_pec | `smbus_host` | Read Word 10h with PEC (preset EF10h) |
| read_f0_bad_pec | `smbus_host` | Read Word F0h: the G474 sends a wrong PEC |
| addr_43_nack | `smbus_host` | Write Word to 43h: nobody answers |
| inject_pec_flip | `inject_i2c` (Q 50, tLOW 4 µs) | Write Word 5678h to 21h, PEC XOR 01h at attempt 1 |
| read_21_pec | `smbus_host` | Read Word 21h with PEC |

`smbus_host` is loaded with settings 0..6 written as 0, so it runs at its 100 kHz defaults whatever the step before left in the data memory.

## Prediction and judgement

`run_sim.sh` runs `test_i2c_board.py`. The G474's place is taken by `test/test_smbus.py`'s `Target`, written from SMBus 3.2, and a sniffer records every transaction on the bus. Simulation of 2026-11-23, PASS in 281 s:

| Step | Chip | Bus |
|---|---|---|
| write_20_pec | STATUS A0h | 84 20 34 12 F9, all ACKed |
| read_20_pec | 34 12, A0h | 84 20 Sr 85 34 12 CE(PEC) N |
| read_10_pec | EF 10, A0h | 84 10 Sr 85 EF 10 44 N |
| read_f0_bad_pec | 0F F0, **A7h (PEC wrong)** | 84 F0 Sr 85 0F F0 97 N |
| addr_43_nack | **A1h** | 86 N |
| inject_pec_flip | **TRY 2**, RES 0 | 84 21 78 56 EF **N** (PEC flipped, NACKed); 84 21 78 56 EE A |
| read_21_pec | 78 56, A0h | 84 21 Sr 85 78 56 A4 N |

`judge_i2c.py <i2c.jsonl>` agrees only when:

- every chip result equals the prediction, with no late flag;
- the G474's transaction lines equal those the bus record gives;
- the SMBus values hold in the record itself: 1234h reads back, A7h for F0h, the flipped PEC NACKed with PECERR and then taken (TRY 2), 5678h at 21h, A1h and no line for 43h;
- the record starts with a drand round.

Controls on records made from the prediction: the unchanged copy AGREES. These copies DIFFER:

- PECERR 0 on the flipped PEC;
- TRY 1;
- A0h for F0h;
- a changed read-back;
- a late flag;
- no drand.

A wrong number of arguments exits with 2.

`../g474_fwcheck/check_fw.py i2c` runs `g474_i2c.bin` in the emulator. It plays the predicted bus record into an I2C2 target model, and the ACK of every written byte and every byte sent must be the recorded ones. See there for the result and the controls.

## Board run (the director)

1. Before wiring B: flash the G474 with `g474_i2c.bin` after a read-back of its flash.
2. After the JTAG run, change to wiring A.
3. Load bit `0eeefc8d`.
4. Copy `i2c_board.py`, `images_i2c.json` and `i2c_cases.json` to `~/pe_spis`.
5. On the PC, with nothing else reading the VCP, run `python3 drive_i2c.py <out>`.
6. Run `python3 judge_i2c.py <out>/i2c.jsonl`.

## Assumed

- **[assumed]** The hardware PEC includes the address bytes (SMBus 6.4 requires it; RM0440 does not say it in words). The firmware resets the PEC at every STOP, so a PEC kept across messages cannot matter. If the address bytes were left out, the first step would show a NACKed PEC.
- **[assumed]** The ADDR stretch is shorter than the 4 µs SCL low of `inject_i2c` at Q 50. The firmware's poll loop is far shorter than that, but this is not measured.
