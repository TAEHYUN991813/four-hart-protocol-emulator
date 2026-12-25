# Predictions for B1 and B2 of the 24 h MISO analysis (written 2026-11-23, before any run)

Context: the 12 wrong MISO transfers of the 24 h SPI master run (`evidence/board_su_spi_weekend_f6e7c3de_20261120`) are each the G474's MISO byte stream advanced by k whole bits (k = 3, 6, 8, 2, 3, 1, 1, 1, 2, 1, 1, 1). That is the shape of a slave that counted k extra SCK cycles before the transfer.

Hypothesis H1 has three parts:

- Between transfers the chip releases SCK during each load, and pad 7 (J55-8) is then held only by the FPGA's weak pull-up.
- PA5 of the NUCLEO also carries the LED LD2, so the released line may sit near the G474's input threshold.
- Noise there gave extra edges to a slave that ran without NSS.

Board, bit and wiring are as for K3: J55-8 SCK, J55-2 CS, J55-5 MOSI and J55-7 MISO to PA5, PA4, PA7 and PA6. Bit `0eeefc8d`, PADS bit 17 (`spi_out`).

## B1: pin levels (`g474_spi_probe.bin`, VCP command `A`)

States:

- **D (driven):** the SPI image has run and halted, so the chip drives SCK and CS high.
- **R (released):** stop and soft reset, PADS bit 17 on.
- **O (off):** PADS bit 17 off.

| State | PA4 (CS, pull-up only) | PA5 (SCK, pull-up and LD2) |
|---|---|---|
| D | 3.0 V or more | 3.0 V or more |
| R | 3.0 V or more | H1 premise: 1.0 to 2.3 V (0.3 to 0.7 VDD, where the input level is not guaranteed) |
| O | as R within 50 mV | as R within 50 mV |

- If PA5 in R reads 2.6 V or more, the premise of H1 (a released SCK near the threshold) is false.
- If PA5 in R reads below 1.0 V, the line is a firm low. A mode 3 slave then sees one falling edge at every release and one rising edge at every drive, which is one extra cycle per transfer. That is not what the 24 h run showed: it was right except in 190 s. So this case also argues against H1 as stated.
- The mV values assume VDDA = 3300 mV. The probe line also prints the raw VREFINT reading and the value read at 0x1FFF75AA, so the values can be recalibrated afterwards.

## B2: extra SCK edges per transfer (`g474_spi_count.bin`, `judge_count.py`)

- Run `su_spi_weekend.py images_su_spi_map.json 0.5`: MAP, then LONG at 12.5 MHz, SMP 1, 50 ms between transfers, 30 minutes.
- Record the VCP with PC time.

Predictions:

1. Every G474 line is the chip's 32 bytes (`SU SPI 12.5 MHz from the PE chip`), or that message delayed by k bits with `extra` = k.
2. Every line with `extra` > 0 is delayed by exactly `extra` bits.
3. The board's LONG_BAD lines have the same k values as the G474 lines with `extra` > 0.
4. In a quiet run (no USB event), every `extra` is 0 and there is no LONG_BAD: `COUNT_JUDGE NO_EVENT`. The run is then extended (4 h, then 24 h), without changing anything else.
5. `falls` is 0 to 2 in lines with `extra` 0. These are the transfer's own first edges, which come inside the last 2 us before the first byte.
6. H1 is contradicted by any of the following, and `judge_count.py` reports `H1_CONTRADICTED`:
   - a line with `extra` > 0 and the right bytes;
   - a wrong line with `extra` 0;
   - a LONG_BAD without a matching `extra`.
