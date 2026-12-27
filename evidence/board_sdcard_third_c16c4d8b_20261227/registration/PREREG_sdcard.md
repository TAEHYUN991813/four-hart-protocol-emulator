# Registration: a host without DMA that is held up now and then, and a card that falls back

First written on 2026-12-27 at 12:51 (KST), before any row of `plan_third.tsv` had run on a board, and corrected after the development run told below. The registered run comes after the stamp. Four of its 14 rows are not new then: `truth_664`, `truth_2656`, `nodma_664_prev` and `nodma_2656_new` were seen in the development run. The other ten have not run with this kit, among them `nodma_664_new`, the row that failed in the last run.

- **Time of this text** (from `date`): 2026-12-27 13:54 KST.
- **Development run before it** (`plan_third_dev.tsv`, 4 rows, 12:53 to 13:00, folder `sdcard_dev_c16c4d8b_20261227_1253`), all that was seen [board]:
  - The judge said PASS, the second count had no trouble, both gave the same numbers, and the original flash of the microcontroller was written back.
  - `truth_664`: right from -39 to 30 and from -39 to 31. `truth_2656`: right from -11 to 3, twice. 0 of 500 reads wrong in each.
  - `nodma_664_prev` (version before, looked at only): the failure came again. All 20,480 printed bytes were right. The card found 2 to 30 with 27 blocks, 10 of them refused, and went to 16 (bit 75.33 clocks). In `fs read_test` 214 of the 253 blocks were refused by the card's count; the file came in 5,053 ms, 25.0 KiB/s. The log lost 44 of the 214 lines again ("--- 44 messages dropped ---"), although the queue of the shell had been doubled. This extra line in the answer of `fs read_test` is why the judge wrote "files NOT right" for the row; no byte differs.
  - Its pauses by the meter: 436,051 of 0.21 to 0.53 us, 4,480 of 0.53 to 1.17 us, and 263 long ones inside blocks: 42 of 1.8 to 3.1 us, 3 of 3.1 to 4.4, 143 of 4.4 to 6.9, 56 of 6.9 to 9.5, 18 of 9.5 to 14.6, and one of 55.9 us. The capture in `fs read` shows 467 ns on average (434 to 814) at 20 places. The one in `fs read_test`, triggered by the mark of the meter, shows a byte held up for 5.75 us, and 448 ns (434 to 474) at 25 places around it.
  - `nodma_2656_new` (third version): everything right, no window found, 2 blocks refused in the search and none of the 253 in `fs read_test`, 1,215 ms. Its pauses: 317,784 of 0.77 to 1.09 us, 2,326 of 1.09 to 1.73 us, and 87 long ones inside blocks: 71 of 7.5 to 10.05 us and 16 of 10.05 to 12.3 us, the last sixteen 9.7 to 12.1 us. The captures: 1,020 ns (1,004 to 1,364) at 67 places; a byte held up for 9.76 us, and 1,014 ns (1,004 to 1,044) at 77 places around it.
  - `SDCARD_CAUSE`: the times of the 170 lines in the log lie within 6.0 ms, modulo 20 ms: FITS. The meter, long pauses for every 20 ms of the last command: 1.04 at 0.664 MHz, FITS; 1.43 at 2.656 MHz, DOES NOT FIT. Here the meter had counted over all commands of the row, and the judge had divided by the time of the last one (point 10 below).
- **What was changed because of it:** points 9 to 13 under "Changed before the registration". No rule of PASS or FAIL and no limit is among them. Where a prediction was corrected, the old one stands beside the new one.
- **Second development run**, after these changes (`plan_third_dev2.tsv`: `truth_664`, because the runner wants our own program first, and `nodma_664_prev`), what was seen: 2026-12-27, 16:29 to 16:33, folder `sdcard_dev_c16c4d8b_20261227_1629`, filled in at 2026-12-27 16:34 KST [board]. The judge said PASS. `truth_664`: right from -39 to 30, twice, 0 of 500 reads wrong. `nodma_664_prev`: the failure came once more, 214 of the 253 blocks of `fs read_test` refused, 5,053 ms; all 20,480 printed bytes were right. No line of the log was lost this time, and the log and the card both count 214. The meter found 215 long pauses inside blocks, 0.85 for every 20 ms of the last command: `SDCARD_CAUSE` FITS in both observations. Nothing was changed after this run.

Marks: [board] read in the files of a board run, [simulation] measured in the simulation of the submitted Verilog with a model of the host and of the wires, [calculated], [inference].

## Why there is another run

The run that was registered on 2026-12-27 at 09:52:57 (folder `sdcard_c16c4d8b_20261227_1052`) ended with `SDCARD_JUDGE FAIL`: 30 of its 31 rows passed, `nodma_664_new` did not [board]. That result stands and is not replaced by this run. In that row the host has no DMA. The card (program 2cd61cbf) searched while the first 40 sectors were read, found the range 3 to 30 and went to its middle, 16. In the `fs read_test` behind it the host refused 214 of the 253 blocks that were launched there and asked for each of them again; the repeat goes out the ordinary way and was right every time. No wrong byte reached the user, but the file came at 25.0 KiB/s (from the host with DMA it comes at 35.5), and 44 of the lines about it were lost in the log, so the two witnesses did not agree.

The same run did not reproduce the fault of the first program: with pauses of 100, 118 and 141 ns between the bytes both programs passed no wrong block on in nine rows each. Why the simulation had said otherwise is not known; the question is not asked again here.

### The cause: it looks like the time-slice interrupt that comes every 20 ms (inference)

It looks like the interrupt of Zephyr's time slice, which comes every 20 ms [inference]. The images are built with `CONFIG_TIMESLICE_SIZE=20`. In `fs read_test` the thread of the shell never sleeps, so the timer that ends its slice fires again and again; without DMA the driver writes byte after byte by itself, and while the interrupt runs no byte follows. The pause then becomes longer than the found place allows, and the block is refused. In `fs read` the shell sleeps most of the time, while its lines go out, so this interrupt seldom falls into a block there. (The draft said that nothing at all was held up during the search. The development run does not bear that out: about 60 of the 263 long pauses of `nodma_664_prev` and about 40 of the 87 of `nodma_2656_new` belong to the commands before `fs read_test` [calculated: all of them minus those that the predictions below expect in the last command]. What held the host up there was not looked at.) Three grounds, side by side:

| Ground | What it shows | What it does not show |
|---|---|---|
| The times of the refused blocks, folded with 20 ms [board, last run] | 170 lines "Bad data CRC" of `fs read_test` have a time in the log. Their distances are 21 ms (139 times), 35 (15) and 36 (15). Modulo 20 ms all of them lie within 5.0 ms of the circle (development run: 170 lines, within 6.0 ms) | that it is the time slice, and not something else that comes every 20 ms |
| The simulation [simulation] | A host that pauses for 434 to 454 ns behind each byte, reads 40 sectors in peace and is then held up for up to 15 us every 20 ms: 219 of 253 blocks refused, the 253 sectors in 5,059 ms. The board had 214 of 253 in 5,053 ms. With shorter interruptions fewer blocks are refused: of 45 blocks 1 to 3 with 1 to 4 us, 9 with 6, 12 with 8, 23 with 10, 37 with 12 and with 14, 39 with 20 us. So the 85 % of the board need about 12 us or more. The third version had 3 refused blocks in the same 253, in 3,556 ms | how long the interrupt is in truth: 15 us was put in (the pauses of the development run speak for about 12) |
| The pauses themselves, counted by the meter that is described below [board, development run] | Long pauses inside blocks at both clocks, 263 and 87 of them. The last sixteen of each row are kept with their place in the block: from one to the next the place moves by 86 bytes towards the start of the block at 0.664 MHz and by 186 bytes towards its end at 2.656 MHz, until it leaves the block. With the time of a block (7.02 and 2.40 ms, the time of `fs read_test` divided by its 720 and 506 blocks) that is one pause every 20.0 ms at both clocks [calculated] | that it is the time slice. The registered run counts them again in four rows; whether the numbers fit is printed, not judged |

## What is new in the card

`fw/sd_card0.pe` is the third version, 76b05e8700f9a33c1d691b9c60af10aff69bdde076b816542f60fef896183f68 (510 + 486 of 1,024 words of core 0; before: 494 + 484). Core 1 is unchanged (7fdb7352). One thing was added: behind the search the card remembers for the last eight launched blocks whether the host refused them. If three of the eight were refused, the card falls back: from then on every block goes out the ordinary way, in which each bit follows the edge of the host's clock, until the host changes its clock. The record says so (state `fell_back`, the eight results at 0xA3).

Why three of eight: with the hosts with DMA no block behind the search was refused in the last run (0 of 263, 270 and 271 [board]), so the limit costs them nothing. One or two refused blocks may be chance, and each costs one more block time. With the pattern of the failed row the card falls back after three or four blocks. At most two of any eight can be refused for ever without a fall-back, that is 64 of 253 blocks; the rule below comes from this number.

In the simulation all tables of the version before were run again with the third one, run by run with the same seeds: 554 runs with hosts with DMA, without DMA and with bytes at the beat of a timer, whole files, resets and controls. 3 differ: in two rows with a pause of 141 ns the card fell back, in one the measured length of a bit is another one by 0.02 clocks; refused blocks, errors and bytes are the same in all of them (`sim/table_regression.sh`).

## What runs

The submitted circuit (`src/` 8c316b21, bit c16c4d8b) in the FPGA at 50 MHz plays an SD card in SPI mode with a FAT16 volume of 4 MB. The host is an STM32G474 with Zephyr v4.5.1: its SD driver, its FAT file system, its shell. 14 rows, `plan_third.tsv`:

| Rows | Host | Card |
|---|---|---|
| `truth_*`, 3 rows | our own test program, as in the runs before | `spi_device_selftune.pe`, as before |
| `dma_*_new`, 3 rows | the images of the first registration (24a011ed, 6a0b2eed, 50abbd57) | third version, as it is to be published |
| `nodma_664_prev` | without DMA (`CONFIG_SPI_STM32_DMA=n`), with a larger log buffer | the version before (2cd61cbf), with the meter. This row looks whether the failure comes again; it is no part of PASS or FAIL |
| `nodma_*_new`, 3 rows | the same three hosts without DMA | third version, with the meter |
| `paced_2656_t529_new_*`, `paced_2656_t536_new_*`, 2 rows each | the image of the last run (ad47c0b0), the bytes come at the beat of timer 6: the clock stops for 100 or 141 ns after every byte | third version, as it is to be published |

The host of the rows `paced_*` is not called "an unchanged Zephyr" anywhere: its driver source is unchanged, its DMA request number and the timer are ours.

### The meter

In the four rows `nodma_*` the fourth hart of the chip, which is free otherwise, runs a small program that measures the pauses of the host (`fw/sd_card1_meter.pe`, faceebb071e593e47b81e5bf1e4abaf67732628664d0a2fc45dc1185f1beb577). It looks at SCK and CS and drives only P7, a pin that leads to no wire of the board (`check_pins.py` looks this up in the source of the bit) and only starts the second capture.

- **The words of the three harts of the card are the same.** `make_images_sdcard.py` compares them word by word and stops if one differs: all words of core 0 and of hart 2 in core 1 are those of the image without the meter, hart 3 stands behind them at word 820.
- **The pins are the same.** In the simulation the same image ran twice, with hart 3 stopped and with hart 3 running, in five pairs (third version: with DMA at 2.656 MHz, without DMA at 0.664, 1.328 and 2.656 MHz; the version before: without DMA at 0.664 MHz). Level and enable of P0 to P3 were the same at every rising clock, 41 to 88 million of them in each pair, and so was the record of the card (`sim/run_meter.sh`: METER_CHECK PASS). The meter counted all 77 long pauses that the bench had made inside blocks behind the last silence, and the lengths that it keeps, the last 16, were right to one tick.
- **What the numbers mean** stands in the table `card_layout.tsv`, which the judge reads: a number is the low phase of SCK between two clocks while CS is low, from the fall to the next rise, in ticks of 40 ns; the pause is that minus half a bit (752.9, 376.5 or 188.2 ns), right to one tick. Counted from 24 ticks (0.96 us) on. From 48 ticks (1.92 us) on it is a long one: behind the bytes 32 to 479 of a transfer the host was held up inside a block, anywhere else the transfer had ended. The counters start again at 0 behind 65,535 (between transfers) and 16,777,215 (classes); the longest one stops at 4,121 ticks (164.8 us).
- **They belong to the last command only.** At the first transfer behind 0.5 s without one the meter sets everything to 0 and starts anew; this takes it 31 us, which it does not look at. The PC waits for 1.5 s of silence before it sends the next command. In the simulation a silence of 0.6 s starts it anew and one of 0.3 s does not.

## Predictions

First and last right offset in chip clocks of 20 ns from the falling clock edge.

| Rows | Card at the end | First | Last | Refused in the search | Refused in `fs read_test`, of 253 | Time of `fs read_test` |
|---|---|---|---|---|---|---|
| `dma_664_new` | middle | -39 | 30 | 6 | 0 | 3.56 s |
| `dma_1328_new` | middle | -21 | 11 or 12 | 6 to 9 | 0 | 1.91 s |
| `dma_2656_new` | middle | -11 | 2 or 3 | 6 to 11 | 0 | 1.04 s |
| `nodma_664_prev` | middle | 2 to 6 (draft: 3 to 6) | 30 | 6 to 12 | 190 to 235 | 4.9 to 5.2 s |
| `nodma_664_new` | fell back | 2 to 6 (draft: 3 to 6) | 30 | 6 to 12 | 3, once in a while up to 10 | 3.5 to 3.7 s |
| `nodma_1328_new`, `nodma_2656_new` | no window | - | - | 2 | 0 | 1.99 s, 1.22 s |
| `paced_2656_t529_new_*` | middle, once in a while still searching | -7 or -6 | -2 | 6 to 26 | not run | - |
| `paced_2656_t536_new_*` | middle, fell back or still searching | -4 or -3 | -3 or -2 | 6 to 25 | not run | - |

Wrong bytes: none in any row. Lines lost in the log: none.

**Number of long pauses.** If the inference is right, in every row `nodma_*` about 0.75 to 0.80 of them inside a block for every 20 ms of `fs read_test` [calculated: the rest of the interrupts falls between two blocks or into the first or last 32 bytes], that is about 200 in `nodma_664_prev`, 140 in `nodma_664_new`, 78 at 1.328 MHz and 46 at 2.656 MHz. These numbers are those of the draft.

**Lengths of the long pauses.** The pause is the interrupt minus what was left of the running byte, so the lengths lie within one byte time below the length of the interrupt. Corrected after the development run, which speaks for an interrupt of about 12 us; the draft stands beside it:

| | Draft | Now | Seen in the development run |
|---|---|---|---|
| at 0.664 MHz | spread over 12.5 us [calculated] | anything up to about 12.5 us | 217 of 263 in the classes from 4.4 to 14.6 us, 45 between 1.8 and 4.4 us, one of 55.9 us |
| at 1.328 MHz | spread over 6.9 us [calculated] | about 5 to 12.5 us [calculated] | not run |
| at 2.656 MHz | spread over 4.0 us [calculated] | about 8 to 12.5 us | 71 of 87 between 7.5 and 10.05 us, 16 between 10.05 and 12.3 us; the last sixteen 9.7 to 12.1 us |
| the longest one | "about the same at the three clocks; by the sweep above it is about 12 us or more" | 10 to 15 us in each row, but once in a while there is a much longer one, and its cause is not known | 55.9 us at 0.664 MHz, 12.3 us at 2.656 MHz |

The usual pause lies in the first class (0.43 to 0.45 us at 0.664 MHz, 0.81 to 0.85 at 1.328, 1.00 to 1.04 at 2.656 [board, last run]), the pause behind the first byte of a transfer in the second one.

These numbers come from the last board run and from the simulation. They do not decide, except where the next section says so.

### What the development runs had to answer

`plan_third_dev.tsv` has four rows: `truth_664`, `truth_2656`, `nodma_664_prev`, `nodma_2656_new`. It leaves out `nodma_664_new`, the row that failed: its result is not known before the stamp.

1. Do the hosts with room for more log lines start, and does `nodma_664_prev` lose no message? **They start, but 44 messages were lost again:** the draft had made the wrong buffer larger (points 3 and 9 below).
2. Does P7 trigger the second capture? **Yes, in both rows:** in `<row>_long.csv` a long pause ends shortly before sample 8,192.
3. Does the meter count at all: usual pauses in the first class, a longest one that is not 0? **Yes.** But its numbers belonged to all commands of the row (point 10 below).

`plan_third_dev2.tsv` looks at the two corrections, with `nodma_664_prev` alone: no message lost, as many lines "Bad data CRC" as the card counted refused blocks, and about 200 long pauses instead of 263.

If a second capture or the meter fails in the registered run, the rows still run and are judged; only the third ground is then left with the development run.

## The run

`SDCARD_GO=1 bash board_third/run_sdcard.sh`, once: the 14 rows in their order, about 11 minutes [calculated from the times of the development run]. The development runs are started with `SDCARD_DEV=1 PLAN=<full path of the plan> bash board_third/run_sdcard.sh`; the first took a little more than 6 minutes [board], the second needs about 6 [calculated]. For each row of a card: load the chip, reset the microcontroller, (rows `paced_*`: set the timer), `fs mount fat /SD:`, `fs ls /SD:`, `fs cat /SD:/HELLO.TXT`, `fs read /SD:/DATA.BIN 20480`, which prints 40 sectors as bytes; the rows `dma_*` and `nodma_*` then read the whole file with `fs read_test`.

In the rows `nodma_*`, `paced_*` and `dma_2656_new` the pins are captured once during `fs read`, as in the last run. In the rows `nodma_*` a second capture (`<row>_long.csv`) waits during `fs read_test` for the mark of the meter: 8,192 samples of 20 ns on each side of a long pause. Without a trigger such a capture would show one in about 60 tries [calculated], because the analyser holds 0.33 ms and the interrupt comes every 20 ms.

## What decides

The rules are those of the last registration, with one more (rule 2, second sentence).

1. `paced_*_new`, four rows: no wrong block passed on, `HELLO.TXT`, the listing and the size right, no error of a command, no line of the level "error" in the host's log except "Bad data CRC", and as many of these as the card counted wrong blocks. One row that misses is a FAIL of the whole run.
2. `nodma_*_new`, three rows: the same, and the whole file read by `fs read_test` without an error. **New:** in `fs read_test` the host refused at most 65 of the 253 blocks (two of every eight without a fall-back, and the one that makes it).
3. `dma_*_new`, three rows: as `find` in the first registration: everything right, a first and a last right offset within 2 clocks of the `truth` row of the same clock, the last block in the middle of the range, and no block asked for again in `fs read_test`. A card that fell back is a FAIL here.
4. `truth_*`, three rows: as in the registrations before.
5. The second count (`recount_sdcard.pl`) has no trouble and gives the same numbers as the judge, for the bytes, the record of the card, the meter and the captures.

## Said in one line, not part of PASS or FAIL

- `nodma_664_prev` is no part of PASS or FAIL: `SDCARD_REFUSED` tells how many blocks were refused. If there are few, the text says that the failure of the last run did not come again; the row `nodma_664_new` then shows no difference between the two versions. One exception, as for the role `fault` of the last registration: if the row was not carried out to its end, the run is no PASS. The judge finds that when a step of the plan is missing in the log or has no end there, when the record of the chip is missing or not complete, or when its two dumps differ. Lines of the log that were lost ("messages dropped") are told and are no FAIL in this row: the card's own count is the number of refused blocks in every case, and the log is then only a lower bound. In the other rows `nodma_*` and in all other rows of a card a lost line is a FAIL, as before.
- `SDCARD_CAUSE`: does what was measured fit an interrupt every 20 ms? Two looks, with limits that are set here: the times of at least 20 refused blocks lie, modulo 20 ms, within 8 ms (the interrupt has to fall into the 6.4 ms of the data of a block); the meter, which holds the numbers of `fs read_test` alone, counts 0.6 to 1.1 long pauses inside blocks for every 20 ms of it. Each look prints "FITS" or "DOES NOT FIT". If it does not fit, the text says that the cause is open, and the inference above is taken back. **Corrected after the development run:** the limits and the division are those of the draft, but the meter of that run counted from the start of the row, over all commands, and was divided by the time of the last command alone. That gave 1.43 at 2.656 MHz (87 pauses, 1,215 ms) and 1.04 at 0.664 MHz (263, 5,053 ms); about 46 and 200 of them belong to the last command [calculated]. (The draft also named a case in which too few long pauses would be counted at 0.664 MHz, an interrupt shorter than about 10 us. It did not come up.)
- `SDCARD_CURE` and `SDCARD_PAUSE`: as in the last registration.

## Changed before the registration

Everything that is different from the kit of the last registration (`board_next/`), and why:

1. **The card's program:** third version instead of 2cd61cbf in the rows `dma_*`, `nodma_*_new` and `paced_*`. Why: the failed row.
2. **One more rule:** at most 65 of 253 blocks refused in the last command of `nodma_*_new`. Why: the row of the last run failed only because log lines were lost. With the larger log buffer of point 3 the version before would keep every old rule, although nothing was cured. The new rule can only turn a PASS into a FAIL. No old rule was taken out or made wider.
3. **The hosts without DMA hold more log lines:** `CONFIG_LOG_BUFFER_SIZE=16384` instead of 4096 (`host_nodma/log.conf`). Why: 170 of 214 lines were left in the last run. While a command runs without ever waiting, the thread that passes the log on gets no time, and every line stays in this buffer of the kernel. A line "Bad data CRC" takes 24 bytes there, so 4,096 bytes hold 170 of them, and the oldest are overwritten [read in the Zephyr source and in the image]. 16,384 bytes hold 682, and one command can give 253. The queue of the shell makes no difference: with 8,192 bytes (last run) and with 16,384 (development run) the same 170 were left. In an emulator a small program with the same settings shows the same: of 214 lines 170 are left with 4,096 bytes, and all of 214 and of 253 with 16,384 (`test/log_loss/run.sh`). New images: nodma_700000 4bdce09f, nodma_1400000 370cd1d0, nodma_2700000 6f289b94 (last run: ccc7140c, 23a0c6a3, effa1071). In their `.config` only this line differs, the devicetree is the same. The images of the rows `dma_*` and `paced_*` are the registered ones.
4. **The meter in the rows `nodma_*`** and the bit of hart 3 in the run bits of these images (27 instead of 11). Why: the length of the pauses behind the search was not known. The rows `truth_*`, `dma_*` and `paced_*` run the images that are to be published, without the meter. It holds the numbers of the last command (point 10).
5. **A second capture** in the rows `nodma_*`, triggered by P7. `check_pins.py` allows this one pin to this one program, `ila_series.tcl` has the second trigger, and `sdcard_pc.py` asks for the capture (step `long:<command>`).
6. **The rows:** `nodma_664_prev` is new; `nodma_*_new` come before `paced_*`; all rows of the first program (`*_reg`), the pause of 118 ns, the control without a pause and the third repetitions are left out. Why: the question about the first program was answered by the last run, and the run is to stay below 15 minutes.
7. **The judge and the second count** know the state `fell_back`, the meter, the second capture and the rule of point 2, and print the lines `SDCARD_REFUSED` and `SDCARD_CAUSE`. The role `fault` (looked at, not judged) now stands for the version before. The second count prints what it does not like in such a row, but does not count it. Both were tried on the real logs of the last run (`old_logs.sh` (in the folder "test" beside this file)): the same verdict in all 31 rows, all 145 lines of numbers the same, and judge and second count agree (tried again after point 13); new is that `nodma_664_new` also breaks the rule of point 2 (170 refused blocks in the log, more than 65).
8. **The runner** `run_sdcard.sh` has other names of plans, one more file with a sum (`log.conf`), and starts Vivado for the rows with a second capture too. Nothing else in it is different; `sdcard_board.py`, `truth_pc.py`, `expected_pins.json` and the files in `g474/` are the same.

Changed after the development run, before the stamp. No rule of PASS or FAIL and no limit was changed:

9. **The right log buffer.** The draft had doubled the queue of the shell (`CONFIG_SHELL_BACKEND_SERIAL_LOG_MESSAGE_QUEUE_SIZE=16384`) with the reason that its 8,192 bytes held only 170 lines. That was wrong: this queue would have held 341, and the development run lost 44 lines again. It is back at 8,192, and the buffer of point 3 was enlarged instead. The images of the development run were ffa15a00, ee90ca44 and b251176f.
10. **The meter holds the last command only.** Before, it counted from the start of the row (image 508e6eba), while `SDCARD_CAUSE` divided by the time of the last command: a mistake in the draft, seen at 2.656 MHz. Now it starts anew behind 0.5 s of silence. The comparison of the pins was made again with the new image, and `check_pins.py` knows two more instructions, `waitp.to` and `tpre`, which change no pin [read in the source of the circuit].
11. **The text about `nodma_664_prev`.** The draft said that a log that is not complete makes the run no PASS; the judge had printed PASS for the development run although 44 lines were missing. The judge is the same as before in this point, and the text now says what it does.
12. **Predictions:** the first right offset of the hosts without DMA at 0.664 MHz (2 instead of 3 as the lowest), the lengths of the long pauses, and the sentence that nothing was held up during the search.
13. **One more number in the line `SDCARD_REFUSED`:** the blocks refused behind the search by the card's own count, beside those of the log.

## How the result is told

If the run passes and `nodma_664_prev` was refused often again: a host without DMA that is held up every 20 ms got N of 253 blocks refused from the version before, and M from the version that falls back (both by the card's own count); the file came at A KiB/s before and at B KiB/s now, no wrong byte in either; with DMA the card works as before. If `nodma_664_prev` was not refused often, only the passed rows are told, without a comparison. The failed run of 10:52 is told together with this one in every case.

## Stop rules

Those of the registrations before: the runner stops before it reaches any device if the board has an owner, a file differs from this registration, or the bit is not c16c4d8b; before it writes anything if the flash of the G474 is not the original; and if the pins are not as expected after an image is written. However it ends, it stops the chip and Vivado, gives the board back and writes the original flash back. If a tool fails (cable, debugger, network), the whole run is started again once, and both attempts are kept and told. If only captures are missing, the run is not repeated; the pauses are then not claimed.

## What this run does not show

One kind of interruption at three clocks, on one host, at room temperature. That the interrupt is the time slice stays an inference even if both looks fit: an image without time slicing would be the direct test, and it is not part of this run. A card that fell back stays there until the host changes its clock; it does not search again if the host has become quiet. At 1.328 and 2.656 MHz the hosts without DMA pause so long after every byte that the card finds no window at all, so the fall-back is tested at 0.664 MHz only. Between bytes of a command or a register nothing is searched. A host that never repeats a block or does not check the CRC16 gives the card no answer.

## Files

SHA-256 of every file of the run:

```
d5c6c1fbac1a44f93921f29b2aee91e45fd7965d84e905d1d9dc12331e2a0938  board_third/plan_third.tsv
df730e8fd6cc6628ac8aaec13aa682fcc14de9d0002fba87b5034bf9e2c1584f  board_third/run_sdcard.sh
fb9afcfce1e7a100506c142540fe925e5ac1355172976483a638a475330dfc28  board_third/ila_series.tcl
f528dd3f055e1d16ad0cb6b165965e058289dca87df9d30c253326b9f1cf25f5  board_third/sdcard_board.py
264b3fbdcc8c672ce63263e3a29e278a4d13ae4c7cdc56c3546927b82ca9926e  board_third/sdcard_pc.py
351cc9cc2dc49c95c7a2d7bbd560db742618a84796133bb49d665ca208c63c1f  board_third/truth_pc.py
a7ea65971b24b187b9dcff28055a991e15121c5f03baff75e8d62de4f95b31f2  board_third/judge_sdcard.py
39b620ac5fcdddbaff58b1e98d8d265e6db0a9aa12dae122f7b31e8818807321  board_third/recount_sdcard.pl
8efc4a21f7917d21a0b18bf662e9f90efb3d0483e98934021dc3e7f8aa26b116  board_third/card_layout.tsv
4e393f775cc74ff0e79fdd97ef5c0cdf531955955f63202025645a79da40bf5f  board_third/images_sdcard.json
f894472a8aa9075d79396a53051fd6ac52a4258343a1a75632237b621e3001e6  board_third/make_images_sdcard.py
c0e4811ba0e384daa68f9434be91d6b74326adefea353099111aff5d895571c2  board_third/make_plan_sdcard.py
543be2632f9f3821842651ee5d2c92c52f47d54d900eb63c117a452a40f68147  board_third/check_pins.py
97196ac175b0c274bb348002c89a6a67f730d46e77e87dbcad354f12f27ad42b  board_third/expected_pins.json
48e5916f798f063126cff2d1b13c1854758e21eeffa354beaa4c109c5f233477  board_third/g474/main_truth.c
351da7bb1eaaefa71548e391d5605609f17d991d6ba9f56c510baacc0df82391  board_third/g474/startup.c
f397fd179a9a52ff81e7069ae5f2e30ca6a5db6917e343091fc2fd470a75b797  board_third/g474/g474.ld
d128b6f01253aeda5823ab750092d96fceaeedbd8e86eac62060a488c0dcf053  board_third/g474/build_truth.sh
76b05e8700f9a33c1d691b9c60af10aff69bdde076b816542f60fef896183f68  board_third/fw/sd_card0.pe
2cd61cbf4a981e958159612dab50be83a288da317309891a44264546b168bd26  board_third/fw/sd_card0_prev.pe
7fdb7352c7d47eb351dd586485d6528f86dc3f20f7e7cf6ea41844a8a2dbc605  board_third/fw/sd_card1.pe
faceebb071e593e47b81e5bf1e4abaf67732628664d0a2fc45dc1185f1beb577  board_third/fw/sd_card1_meter.pe
c72cd3f86d85d79b95b1c98c1c0c73e318f1479469b1856bc6339f29888d5fad  board_third/fw/spi_device_selftune.pe
33844fe853e334523ac75f9eca84649ada79ade4bb3f24532b8d9efd7253a699  board_third/g474/build/g474_truth.bin
24a011ed32045d6d13fef1cef679c21322e652343a8634a5180b8cc90a16feab  host/images/max_700000/zephyr.bin
6a0b2eed2a61527e9d05a6ffa5aedb6d817b10f51589172f127eca0777ecf4cd  host/images/max_1400000/zephyr.bin
50abbd57606a7d6422eb1ebcfa6c6fcc6e4d2ebb0b74a6889fa5c2b11647f329  host/images/max_2700000/zephyr.bin
4bdce09f3140492fb71e216f7252f5ae33b54ffd8ccbab32ed9aa7e159682077  board_third/host_nodma/images/nodma_700000/zephyr.bin
370cd1d002389464fa2da3a6d60e44f5696a82e6c875eda46893422f1bbd7074  board_third/host_nodma/images/nodma_1400000/zephyr.bin
6f289b9498060d07ba04d17bbea1d75d0620d618e8a4700160618ca6c8a724a3  board_third/host_nodma/images/nodma_2700000/zephyr.bin
ad47c0b0249372a31c69b31c90db15661534373a1f65c313d6434e3887ecb3fc  board_third/host_nodma/images/paced_2700000/zephyr.bin
5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9  zcu104_demo_e3_strip.bit
a236c345aa4648915a3b5d43e4a87e2032b2b0f67421310d0ffdaddb801e1a81  board_third/host_nodma/nodma.conf
5d0aa045c1cc35853d77e0006493cb1fd66004bd8d0d7f52595001ae1c37316c  board_third/host_nodma/log.conf
54623e330872e2c8a3eadfb1aac14d9fa910f7fa4c84f26acef269f9540328df  board_third/host_nodma/paced.overlay
a2cb5f36da7a3edad5fb3b79122a480071f6380e75e77fef572a5d6a206a1004  board_third/host_nodma/build.sh
```
