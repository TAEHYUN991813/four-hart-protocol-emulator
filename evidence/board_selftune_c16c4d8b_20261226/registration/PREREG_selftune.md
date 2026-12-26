# Registration: a device that sets its reply to its host

Written on 2026-12-26 (KST). The draft of 17:13 was written before any of these programs had run on a board. After the development run below, the changes in the third point were made, and no others. After the stamp neither this text nor a file of the table at the end is changed.

Filled in by the director before the stamp:

- Time of the registration (from `date`): 2026-12-26 23:12:11 KST
- Runs on a board before it:
  - The development run `selftune_dev_c16c4d8b_20261226_2255`, the ten rows of `plan_dev.tsv` with 2,000 to 5,000 pairs each. What was seen, all of it: `tuned_1125`: 1125 kHz: right from -23 to 16, set to -4, bit 44.46 clocks; predicted -24 to 15: inside; 1125 kHz: 0 of 2000 reads wrong; 1125 kHz: 0 of 3000 reads wrong; `fall_1125`: 1125 kHz: 0 of 2000 reads wrong; 1125 kHz: 0 of 3000 reads wrong; `tuned_2250`: 2250 kHz: right from -12 to 5, set to -4, bit 22.20 clocks; predicted -13 to 4: inside; 2250 kHz: 0 of 2000 reads wrong; 2250 kHz: 0 of 3000 reads wrong; `fall_2250`: 2250 kHz: 523 of 2000 reads wrong; `tuned_3000`: 3000 kHz: right from -10 to 3, set to -4, bit 16.66 clocks; predicted -11 to 2: inside; 3000 kHz: 0 of 2000 reads wrong; 3000 kHz: 0 of 3000 reads wrong; `forced12_3000`: 3000 kHz: right from -10 to 3 as the host saw it, offset forced to 8; 3000 kHz: 2000 of 2000 reads wrong; `flip13_3000`: 3000 kHz: right from -8 to 3, set to -3, bit 16.66 clocks; 3000 kHz: 0 of 2000 reads wrong; `shifter_4500`: 4500 kHz: 0 of 2000 reads wrong; `shifter_5000`: 5000 kHz: 597 of 2000 reads wrong; `tuned_5000`: 5000 kHz: right from -6 to 0, set to -3, bit 9.98 clocks; predicted -8 to -2: inside; 5000 kHz: 0 of 2000 reads wrong. **By the rules of the draft this was a FAIL:** the draft asked for at least 1,000 wrong reads of 2,000 in `fall_2250`, and there were 523.
  - The program `spi_device_selftune.pe` also ran on the same evening with another host program of ours, in the rows `truth` of three runs of the chip as an SD card, at 0.664, 1.328 and 2.656 MHz. In the first (`sdcard_dev_c16c4d8b_20261226_2142`) the host program stopped. In the other two (`sdcard_dev_c16c4d8b_20261226_2215`, `sdcard_c16c4d8b_20261226_2228`) no read of 500 at each clock was wrong.
- What was changed because of them:
  1. `fall_2250` is reported and no longer decides (`make_plan_tune.py`, `plan_tune.tsv`, rule 2 below). At 2.25 MHz this program is at its limit on our wires: in the simulation 2 ns less delay leaves no wrong read, and 2 ns more makes more than half of them wrong. So this row would tell about the delay of the day and not about the program. `fall_3000` alone decides that the program that waits fails at a faster clock.
  2. The columns "fitted" of the predictions are new, and the predicted ranges in the plan are taken from them.
  3. Before the development run `main_tune.c` was changed. In the first SD card run a host program with the same start had stopped, because its first write to the request router of the DMA (DMAMUX), right after the clock of that unit was switched on, was lost. `main_tune.c` now writes until the value reads back.
  
  The programs of the chip, the judge, the second count, the seeds and the numbers of pairs are those of the draft.

## The question

Over the same wires, up to which clock does a program work that waits for the clock edge and then answers, and up to which clock does the program work that measured its host first?

## What runs

The submitted circuit (`src/` 8c316b21, bit c16c4d8b) in the FPGA at 50 MHz is the SPI device. The SPI unit of an STM32G474 (SPI1, mode 0, 8 bit, bytes from DMA) is the host, over the wires of the runs of 2026-12-24 to 2026-12-26. All programs have the same commands: a write of four bytes, and a read that returns them.

| Name | Program | What it does |
|---|---|---|
| `tuned` | `spi_device_selftune.pe` | learns the bit length, searches 48 moments for its reply, takes the middle of the range that was right, then works as the register device |
| `fall` | `spi_device_plain.pe` | changes its reply as soon as it sees the falling clock edge |
| `rise` | `spi_device_plain_rise.pe` | changes its reply as soon as it sees the rising edge, at which the host has just read: half a bit early |
| `shifter` | `spi_device_plain_shifter.pe` | lets the shifter of the chip answer, which also reacts to the rising edge |
| `forced12` | `spi_device_selftune_ctl12.pe` | control: `tuned` with 12 clocks (240 ns) added to the offset that it chose |

## Predictions

From the simulation of the submitted Verilog with the delays of these wires, with this plan and its seeds (the long runs had 3,000 pairs there, all right). A falling reply edge reaches the host 32 ns after the chip's pin and the host reads 24 ns before its own rising edge. For a rising reply edge there are two numbers:

- **103 ns**, from the two searches on the board of 2026-12-24 (-24 and +15 at 1.125 MHz, -46 and +37, once +38, at 562.5 kHz).
- **95 ns**, which agrees with these searches (+15, +38) and also with the units run of 2026-12-26: there another program of the unit that `shifter` uses had all 90 reads of 16 bytes right at 4.5 MHz in this clock mode, with the same settings of the host's pins as here. With 103 ns most of them would have been wrong.

- **Fitted to the development run** (added after it): the host reads 12 ns before its own rising edge and not 24, and a rising reply edge needs 92 ns. In the development run every range came out about one clock (20 ns) later than with the delays above, at both ends.

**The prediction of this registration is the fitted one.** With 95 ns only one row comes out another way than with 103 ns: `shifter_4500`, predicted right. The limit is near there (4.56 MHz with 95 ns, 4.40 MHz with 103 ns; with 99 ns about one read in four is wrong at 4.5 MHz), and in the units run 8 of 60 reads were wrong in each of the modes 1 and 2.

| Row | SPI clock, MHz | First to last right offset, offset in use: 103 ns | 95 ns | **fitted** | Wrong reads of 2,000: 103 ns | 95 ns | **fitted** | Wrong reads of 300, six other delays |
|---|---|---|---|---|---|---|---|---|
| `tuned_1125` | 1.125 | -24 to 15, -5 | -24 to 15, -5 | -23 to 16, -4 | 0 | 0 | 0 | 0 |
| `fall_1125` | 1.125 | - | - | - | 0 | 0 | 0 | 0 |
| `tuned_2250` | 2.25 | -13 to 4, -5 | -13 to 4, -5 | -12 to 5, -4 | 0 | 0 | 0 | 0 |
| `fall_2250` | 2.25 | - | - | - | 2,000 | 1,994 | 528 | 297 to 300 |
| `tuned_3000` | 3 | -10 to 1, -5 | -10 to 2, -4 | -10 to 2, -4 | 0 | 0 | 0 | 0 |
| `fall_3000` | 3 | - | - | - | 2,000 | 2,000 | 2,000 | 300 |
| `forced12_2250` | 2.25 | -13 to 4, 7 | -13 to 4, 7 | -12 to 5, 8 | 2,000 | 2,000 | 2,000 | - |
| `flip13_2250` | 2.25 | turned bit in round 13 | turned bit in round 13 | turned bit in round 13 | 0 | 0 | 0 | - |
| `forced12_3000` | 3 | -10 to 1, 7 | -10 to 2, 8 | -10 to 2, 8 | 2,000 | 2,000 | 2,000 | - |
| `flip13_3000` | 3 | turned bit in round 13 | turned bit in round 13 | turned bit in round 13 | 0 | 0 | 0 | - |
| `rise_1125` | 1.125 | - | - | - | 0 | 0 | 0 | 0 |
| `rise_2250` | 2.25 | - | - | - | 0 | 0 | 0 | 0 |
| `rise_3000` | 3 | - | - | - | 0 | 0 | 0 | 0 |
| `rise_4500` | 4.5 | - | - | - | 1,993 | 1,952 | 542 | 285 to 300 |
| `shifter_3000` | 3 | - | - | - | 0 | 0 | 0 | - |
| `shifter_4500` | 4.5 | - | - | - | 1,849 | 0 | 0 | - |
| `shifter_5000` | 5 | - | - | - | 2,000 | 1,891 | 397 | - |
| `fall_4500` | 4.5 | - | - | - | 2,000 | 2,000 | 2,000 | 300 |
| `tuned_4500` | 4.5 | -8 to -2, -5 | -8 to -1, -5 | -7 to -1, -4 | 0 | 0 | 0 | 0 |
| `tuned_5000` | 5 | -8 to -3, -6 | -8 to -2, -5 | -8 to -2, -5 | 0 | 0 | 0 | - |
| `tuned_5500` | 5.5 | -7 to -3, -5 | -7 to -2, -5 | -6 to -2, -4 | 0 | 0 | 0 | - |
| `retune` | 1.125, 3, 2.25 | -24 to 15, -5; -10 to 1, -5; -13 to 4, -5 | -24 to 15, -5; -10 to 2, -4; -13 to 4, -5 | -23 to 16, -4; -10 to 2, -4; -12 to 5, -4 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | - |

Unit of the offsets: chip clocks of 20 ns, counted from the falling clock edge; negative is before it. The search moves in steps of a clock, so an end may differ by one. The six other delays are fall 24 to 40 ns, rise 95 to 111 ns, reading moment 18 to 30 ns before the edge; with them no end moves by more than one clock. The judge says "inside" up to two clocks from the plan's numbers. This comparison is told and does not decide.

## The run

`TUNE_GO=1 bash run_tune.sh`, once: the 22 rows of `plan_tune.tsv` in their order, about 25 minutes. The seeds come from a hash of the row's name. Rows that decide have 2,000 pairs that are printed one by one, and 200,000 more of which counts and check sums are printed.

## What decides

The verdict is PASS only if all of this holds; one row that misses is a FAIL of the whole run and is told as one.

1. `tuned` at 1.125, 2.25 and 3.0 MHz: no wrong read in 202,000 pairs each.
2. `fall` at 1.125 MHz: no wrong read in 202,000 pairs. At 3.0 MHz: at least 1,000 of 2,000 reads wrong.
3. Every search in these rows: the host sent back what it had read, the chip's record is what came back, the ends and the offset follow from the record, the bit length is right within 0.15 clocks, and the record is the same after the pairs.
4. Controls: `forced12` at 2.25 and 3.0 MHz has at least 1,000 of 2,000 reads wrong, so the check can fail and the offset is what makes the reads right. In `flip13_2250` and `flip13_3000` the host turns one bit in round 13; the chip's record has to differ from what the host read in exactly that round.
5. The clock runs without a pause between the bytes of a transfer: five bytes take 32 bits longer than one byte. The cycle counter of the host times every transfer of five bytes and 200 of one byte; the shortest of both kinds are compared and the longest, each within a quarter of a bit or 16 clocks of the host, whichever is more.
6. The second count (`recount_tune.pl`, another language, no shared code; it makes the written words again from the seed) has no trouble and gives the same counts and ends as the judge (`judge_tune.py`), and the circuit reports `RTL_REV` 0x10.

`forced12` is not run at 1.125 MHz, because there the range is wider than 24 clocks and the forced offset is still inside it.

The deciding row `fall_3000` does not hang on the exact delay: in the simulation every one of its reads is wrong with a rising edge at any delay from 79 to 107 ns. `fall_2250` does, so it is only reported: between 79 and 83 ns the wrong reads go from 26 to 197 of 300.

## Reported, not deciding

`rise` at 1.125 to 4.5 MHz, `shifter` at 3.0, 4.5 and 5.0 MHz, `fall` at 2.25 and 4.5 MHz, `tuned` at 4.5, 5.0 and 5.5 MHz, and `retune`: one load of the chip, then three clocks one after the other, each with a new search by command.

## How the result is told

If the verdict is PASS: over the same wires the program that waits for the falling clock edge was right at 1.125 MHz and wrong at 3.0 MHz; the program that measured its host first was right at 1.125, 2.25 and 3.0 MHz, and what the waiting program did at 2.25 MHz, its limit, is told beside it; nobody told the measuring program anything about the wires or the clock. Not "the fastest way": `rise` and `shifter`, which answer half a bit early, are told in the same place with the clocks that they reached.

## Stop rules

- The runner stops before it reaches any device if the board has an owner, a file differs from this registration, or the bit is not c16c4d8b; and before it writes anything if the flash of the G474 is not the original.
- It stops if the pins of the G474 are not all analog after its program is written, if J87-8 is driven while no program runs, or if the board is not ready twice.
- However it ends, it stops the chip, gives the board back, writes the original flash of the G474 back and checks it.
- If a tool fails (cable, debugger, network), the whole run is started again once, and both attempts are kept and told. A wrong count is not a tool failure.

## What this run does not show

One host with an even clock; a host that sends back what it read during the search; one set of wires, one room temperature. The highest clock of each program is a result of the simulation; the board gives only the clocks of the table.

## Files

`PRINT_HASHES=1 bash run_tune.sh` prints this table; the runner compares it.

```
464180a76bc066d170d0e047dfd1a9fad6a2a77bbc98127e2ab7cff2667ad60e  plan_tune.tsv
30c376978cf9b717a5dfcc95dca9c04246d73d3c3a7d1a58f2f1636e27adfce0  run_tune.sh
31474c7ce45ff09cde88d780aa2d736a01828df6e904024b70bb2d047e31c089  tune_board.py
3fb842ae1ecebc8dad253b1cfaa33718911e1e34485ed283824e0253d91d88c9  tune_pc.py
a3eac7c041d719f2122e0bd9a938c8f03d6128313b9032b70b907c4661f6da51  judge_tune.py
480e866743c8ceb6a30af5fa863277df6bf7d1fce9f5bcd99f174ba8db3912ce  recount_tune.pl
e8a83c3199ea070fccadd62dc3f61c655555a083ec1774803e98cfc357c6889b  images_tune.json
036678a8e71349d5b91422d56f470e4142a53131dc669307264b56ccb45bdf89  make_images_tune.py
a1ec801875a60e8717cf577dc74879e626f9710f23b962e2529d31ec9abba632  make_plan_tune.py
4a566426fbfb44e592394cba98177b5ff444ea1e427ddeb4ed8de927e9c52ce6  g474_tune.bin
8dad39e482ca6697af145c760ff593afdacbe3d45c9fb282a65b7d9cd4c4d527  main_tune.c
351da7bb1eaaefa71548e391d5605609f17d991d6ba9f56c510baacc0df82391  startup.c
f397fd179a9a52ff81e7069ae5f2e30ca6a5db6917e343091fc2fd470a75b797  g474.ld
5b8f5b6ee60c353bec75b360cb084a27b90dfd6ff6dc3e14ff0ec822a9d1114f  build_tune.sh
50c74fc81bd1b7657144d5d058350d9880662e77c606c357cf49a455d49d89dc  spi_device_plain.pe
2b6c5fc5b3cbcdbe3d397c9e3a36a5fb003c4bff0143238e6d2f804ea26eeece  spi_device_plain_rise.pe
17d88facb8728ff346820c0fb8719c461aeb9158314a48ce602ab44b070fa1c6  spi_device_plain_shifter.pe
c72cd3f86d85d79b95b1c98c1c0c73e318f1479469b1856bc6339f29888d5fad  spi_device_selftune.pe
a5def53cce4aca6fa540b5bbbbc8519796f89b430dceb92b6d2dcef90729fab6  spi_device_selftune_ctl12.pe
5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9  zcu104_demo_e3_strip.bit
```
