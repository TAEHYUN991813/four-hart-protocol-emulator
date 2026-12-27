# board_g474_soak2_c16c4d8b_20261226

The [first run of this kind](../board_g474_soak_c16c4d8b_20261226/summary.md) failed: in the list of eleven protocols against an STM32G474, some of what the chip sent did not arrive, or arrived wrong. Later tests pointed to two causes in our test bench, likely but not proved. This second run repeats the list for eight hours with new data, with both causes removed: the chip as an FPGA emulation of the submitted RTL, the same programs on both sides, the same judge.

**Result: `SOAK_JUDGE PASS rounds finished 10, with a wrong row 0, not finished 0; rows 550, controls 220; 8.70 hours`**

Every row of the ten rounds that finished was right, and every control was noticed. In the first run two of ten rounds had errors. If errors still came at that rate and nothing had been corrected, ten clean rounds in a row would still happen about once in nine runs (0.8 to the power of 10), as the registration says. So a clean run does not prove that the two causes were the right ones. The first run failed, and this run does not take that back.

## Both runs

| Run | Result |
|---|---|
| [First](../board_g474_soak_c16c4d8b_20261226/summary.md), 2026-12-26 | `SOAK_JUDGE FAIL rounds finished 10, with a wrong row 2, not finished 0; rows 550, controls 220; 8.29 hours`, 5 rows of 550 wrong |
| This one, from 2026-12-26 23:47 | `SOAK_JUDGE PASS rounds finished 10, with a wrong row 0, not finished 0; rows 550, controls 220; 8.70 hours` |

The registration said that both runs are told, whatever this one shows, and that a pass here does not take back the failure of the first one.

| The chip as | Rows | Amount | Rows with an error |
|---|---:|---|---:|
| UART | 100 | 184,000,000 characters, sent and sent back | 0 |
| CAN, both ends | 60 | 351,000 frames in both directions | 0 |
| I2C controller | 20 | 70,000 messages | 0 |
| SMBus host | 10 | 30,000 messages | 0 |
| SMBus device | 20 | 80,000 messages | 0 |
| SPI device, by a program | 40 | 400,000 transfers | 0 |
| SPI device, by the Protocol Block | 80 | 9,600 transfers | 0 |
| SPI controller, by a program | 80 | 160,000 transfers of 16 bytes | 0 |
| SPI controller, by the Protocol Block | 40 | 80,000 transfers of 16 bytes | 0 |
| LIN slave | 20 | 28,000 frames | 0 |
| Smart card | 20 | 16,020 commands and answers to reset | 0 |
| DMX512, sender and receiver | 20 | 6,010 packets of 512 slots | 0 |
| Modbus RTU device | 20 | 9,100 requests | 0 |
| Encoder signals A and B | 10 | 262,410 edges | 0 |
| Servo pulse | 10 | 600,000 pulses | 0 |

In each round 22 more rows had something wrong on purpose, 220 in all. Each one showed.

## The rounds

| Round | Hours | Judged | Second board asleep | S3 low, start and end | Voltage row (recorded only) |
|---|---|---|---|---|---|
| 01 | 0.00 to 0.86 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.98 V, S1 3.08 V while characters ran |
| 02 | 0.88 to 1.74 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.98 V, S1 3.08 V while characters ran |
| 03 | 1.75 to 2.63 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.08 V while characters ran |
| 04 | 2.65 to 3.50 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.08 V while characters ran |
| 05 | 3.52 to 4.37 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.99 V, S1 3.08 V while characters ran |
| 06 | 4.39 to 5.24 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.06 V while characters ran |
| 07 | 5.25 to 6.10 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.08 V while characters ran |
| 08 | 6.11 to 6.96 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.07 V while characters ran |
| 09 | 6.98 to 7.83 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.09 V while characters ran |
| 10 | 7.85 to 8.70 | 77 of 77 rows as wanted | 2 of 2 | 9 and 9 OK | events 0 minutes 2.0, classes none; lowest S0 2.97 V, S1 3.08 V while characters ran |

Every round finished.

The last three columns are not part of the verdict. The judges read the list `plans/`, which does not hold the row `volt_scope`; the runner judged each round with its list less that row (`plan_judged.tsv` in each archive). "Second board asleep": twice a round the microcontroller put the debug port of the NUCLEO-F446RE on the same wires back in JTAG mode, and the port had to leave ten reads unanswered. "S3 low": the pin PA4 of the microcontroller held the line S3 low and locked, read at the start and at the end of every program that does not use S3 (the programs of the SPI device and of the smart card use it and were left alone). If either check had failed, that round would have stopped and not finished. The voltage row watched the two wires for about two minutes after the last row of each round.

## How it was done

- The rows, the seeds, the rules, the changes of the bench and the end were fixed in the [registration](registration/PREREG_soak.md) before the run. Its time stamp was made at 21:40:05 on 2026-12-26 (KST); the run began at 23:47:40.
- After eight hours no round starts, and the one that runs then is finished.
- The judge and its rules are byte for byte those of the first run. A second script, which shares no code with the judge, counts the same lines again and says the same for each row.
- What changed is on the bench side only (the registration lists it): the second board put back to sleep, S3 held low, a wait of 12 ms instead of 3 ms for a late byte in the rows of the SPI controller, whose program also keeps each wrong transfer and the voltage of the data line, and the voltage row.

## What it does not show

- No silicon, and one microcontroller with one set of wires.
- Every row loads its program anew. No single program ran for eight hours without a pause.
- In the first run two of ten rounds had errors. If errors still came at that rate and nothing had been corrected, ten clean rounds in a row would still happen about once in nine runs (0.8 to the power of 10), as the registration says. So a clean run does not prove that the two causes were the right ones.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 126 of 126 files of its table are the ones that ran |
| `run/` | one line for each round, and the judge |
| `rounds/` | one archive for each round: the raw lines of the microcontroller and of the board, and the lines of the bench checks |
| `plans/`, `plans_run/` | the judged list of each round, with its seeds, and the list that ran (the same and the voltage row) |
| `tools/` | the scripts, and in its folder changed_programs the programs that differ from the first run. The other programs of both sides are those of the registered test |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/check_rounds.py .` It unpacks every round into a temporary folder and calls the judge and the second count.
