# board_g474_soak_c16c4d8b_20261226

Does everything that was right once stay right? The chip, as an FPGA emulation of the submitted RTL, worked for 8.3 hours with an STM32G474 microcontroller, whose hardware units look for errors; our program beside them compares the data. It was the list of the [registered test](../board_g474_units_c16c4d8b_20261226/summary.md) again and again, each time with new data.

**Result: `SOAK_JUDGE FAIL rounds finished 10, with a wrong row 2, not finished 0; rows 550, controls 220; 8.29 hours`**

| The chip as | Rows | Amount | Rows with an error |
|---|---:|---|---:|
| UART | 100 | 184,000,000 characters, sent and sent back | 3 |
| CAN, both ends | 60 | 351,000 frames in both directions | 0 |
| I2C controller | 20 | 70,000 messages | 0 |
| SMBus host | 10 | 30,000 messages | 0 |
| SMBus device | 20 | 80,000 messages | 0 |
| SPI device, by a program | 40 | 400,000 transfers | 0 |
| SPI device, by the Protocol Block | 80 | 9,600 transfers | 0 |
| SPI controller, by a program | 80 | 160,000 transfers of 16 bytes | 2 |
| SPI controller, by the Protocol Block | 40 | 80,000 transfers of 16 bytes | 0 |
| LIN slave | 20 | 28,000 frames | 0 |
| Smart card | 20 | 16,020 commands and answers to reset | 0 |
| DMX512, sender and receiver | 20 | 6,010 packets of 512 slots | 0 |
| Modbus RTU device | 20 | 9,100 requests | 0 |
| Encoder signals A and B | 10 | 262,410 edges | 0 |
| Servo pulse | 10 | 600,000 pulses | 0 |

In each round 22 more rows had something wrong on purpose, 220 in all. Each one showed.

## The rounds

| Round | Hours | |
|---|---|---|
| 01 | 0.00 to 0.80 | 77 of 77 rows as wanted |
| 02 | 0.82 to 1.63 | 77 of 77 rows as wanted |
| 03 | 1.65 to 2.47 | 77 of 77 rows as wanted |
| 04 | 2.49 to 3.30 | 77 of 77 rows as wanted |
| 05 | 3.32 to 4.15 | 76 of 77 rows as wanted |
| 06 | 4.17 to 4.99 | 77 of 77 rows as wanted |
| 07 | 5.00 to 5.81 | 73 of 77 rows as wanted |
| 08 | 5.83 to 6.63 | 77 of 77 rows as wanted |
| 09 | 6.65 to 7.46 | 77 of 77 rows as wanted |
| 10 | 7.48 to 8.29 | 77 of 77 rows as wanted |

Every round finished.

## The rows that failed

By the rule written before, one row with an error makes the whole run fail.

| Round | Row | What was counted |
|---:|---|---|
| 5 | `spic_m0_1042` | 2,000 transfers of 16 bytes sent by the chip; 210 bytes counted as wrong, 15 in each of 14 transfers; the answers were right at the chip |
| 7 | `uart_115200_8O1` | 100,000 characters sent and sent back by the chip; 1 came back wrong; 0 framing and 0 parity errors at the microcontroller, none at the chip |
| 7 | `uart_1000000_8N1` | 3,000,000 characters sent and sent back by the chip; 5 did not come back, in 1 of 3 parts; 2 framing and 0 parity errors at the microcontroller, none at the chip |
| 7 | `uart_1000000_8O1` | 3,000,000 characters sent and sent back by the chip; 34 did not come back, in 2 of 3 parts; 15 framing and 13 parity errors at the microcontroller, none at the chip |
| 7 | `spic_m1_500` | 2,000 transfers of 16 bytes sent by the chip; 1 transfer arrived with 1 of 16 bytes missing; the answers were right at the chip |

- In each of these rows some of what the chip sent did not arrive, or arrived wrong. In the other direction nothing was wrong.
- The same rows were right in the other rounds and in the registered run before them.
- A transfer of the SPI rows carries its number in the first byte, and the microcontroller works out the other 15 from it. If the first one is wrong, all 15 count as wrong.

**What we found afterwards.** Most likely both causes are in our test bench, not in the chip. Neither is proved, because this run counted the errors and did not record the voltage.

- **Four of the five rows** (all but `spic_m1_500`): a second microcontroller board, a NUCLEO-F446RE, was still wired to the same lines. In a separate test it pulled down the line that carries the chip's output, to the voltage that we had seen in a record of an error ([the measurement](../board_line_voltage_c16c4d8b_20261226/summary.md)).
- **`spic_m1_500`**: our program on the microcontroller gave up a transfer when no byte came for 3 ms. The Linux of the FPGA board, which hands the bytes to the chip, paused longer than that in 35 of the 80 rows of this kind. In an emulator the same program loses exactly one byte when such a pause comes just before the last byte, and none when it comes earlier.

**A second run passed.** The same list ran again from 23:47 on 2026-12-26 (KST), for 8.7 hours, with new data and with both likely causes removed. Its rules were time-stamped at 21:40, before it began. None of its 550 rows had an error, and every control was noticed ([record](../board_g474_soak2_c16c4d8b_20261226/summary.md)). That does not take back the failure of this run, and it does not prove the two causes: ten clean rounds in a row would still come about once in nine runs if errors still came at the rate of the first run (two of ten rounds) and nothing had been corrected.

## How it was done

- The rows, the seeds, the rules and the end were fixed in the [registration](registration/PREREG_soak.md) before the run. Its time stamp was made at 11:16:24 on 2026-12-26 (KST); the run began at 11:16:45.
- After eight hours no round starts, and the one that runs then is finished.
- The judge is the one of the registered test with one rule corrected, the one that had failed there ([why](../board_g474_units_c16c4d8b_20261226/summary.md#the-row-that-failed)).
- A second script, which shares no code with the judge, counts the same lines again and says the same for each row.

## What it does not show

- No silicon, and one microcontroller with one set of wires.
- Every row loads its program anew. No single program ran for eight hours without a pause.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 100 of 100 files of its table are the ones that ran |
| `run/` | one line for each round, and the judge |
| `rounds/` | one archive for each round: the raw lines of the microcontroller and of the board |
| `plans/` | the list of each round, with its seeds |
| `tools/` | the scripts. The programs of both sides are those of the registered test, `../board_g474_units_c16c4d8b_20261226/tools/` |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/check_rounds.py .` It unpacks every round into a temporary folder and calls the judge and the second count.
