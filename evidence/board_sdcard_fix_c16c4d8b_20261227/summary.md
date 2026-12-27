# board_sdcard_fix_c16c4d8b_20261227

**The question.** The card program of the first registration (`fw/sd_card0.pe`, a76af977, called `reg` here) passed its board run. The simulation then showed a limit of it: if the host stops its clock for about 0.1 us between the bytes of a block at 2.656 MHz, some blocks reach the host with wrong bits, the driver asks for them again, and because of the way in which it asks, a wrong block can get to its user without an error. Does a real host show this on the board, and does the corrected program (`fw/sd_card0.pe` of this folder, 2cd61cbf, called `new` here) remove it?

**The answer.** The fault did not appear on the board. With pauses of 100, 117 and 141 ns no wrong block got through without an error, in 9 rows of each program. So the board does not show whether the corrected program removes the fault. The run as a whole counts as failed: with a host without DMA, which pauses after every byte, the search did not work, and the row `nodma_664_new` missed its rules ([what happened](#rows-that-did-not-pass)).

**Result: `SDCARD_JUDGE FAIL`**: 30 of 31 rows passed. The second count says `RECOUNT_END trouble 1`, and 145 of 145 of its COUNT lines are the judge's. The circuit reported `RTL_REV 0x10`. The runner's last line: `SDCARD_DONE ... FAIL`. The chip is the submitted design in an FPGA, not silicon.

The judge's last lines, not part of PASS or FAIL except `SDCARD_JUDGE`:

```
SDCARD_PAUSE beat 529 cycles of 170 MHz, set 100.0 ns, SPI bus 85 MHz: measured 99.2 to 100.5 ns in 6 of 6 rows
SDCARD_PAUSE beat 532 cycles of 170 MHz, set 117.6 ns, SPI bus 85 MHz: measured 117.1 to 117.4 ns in 6 of 6 rows
SDCARD_PAUSE beat 536 cycles of 170 MHz, set 141.2 ns, SPI bus 85 MHz: measured 140.4 to 141.4 ns in 6 of 6 rows
SDCARD_FAULT registered program, host with a pause: 0 wrong blocks passed on without an error, in 0 of 9 rows; pause measured in 9 of 9 rows -> NOT REPRODUCED on the board
SDCARD_CURE corrected program, host with a pause: 0 wrong blocks passed on without an error, in 0 of 9 rows; pause measured in 9 of 9 rows -> none, as expected
SDCARD_JUDGE FAIL
```

## The two programs and the hosts

The first registration ([`board_sdcard_c16c4d8b_20261226`](../board_sdcard_c16c4d8b_20261226/summary.md)) ran the card program `sd_card0.pe` a76af977, here called registered (`tools/board_next/fw/sd_card0_reg.pe`). The corrected one is `tools/board_next/fw/sd_card0.pe`, 2cd61cbf. The hosts are an STM32G474 with Zephyr v4.5.1's SD driver, FAT and shell; what is ours in each image is in [zephyr.md](zephyr.md). In the simulation of the card program the corrected one gave the same results as the registered one in tables 2, 3, 5 and 9 and in the three rows `mode1` of table 6; tables 4, 10 and 11 were not run again with it.

Offsets are chip clocks of 20 ns from the falling clock edge; negative is before it. "Wrong, no error": sectors of the 20,480 printed bytes of `DATA.BIN` with a wrong byte, in a command that ended without an error.

## Hosts of the first registration, and the timer with no pause

| SPI clock, MHz | Row | Program | Range found by the card | Range of the truth row | Largest difference, clocks | Blocks after the search | Lines "Bad data CRC" | Verdict |
|---|---|---|---|---|---|---|---|---|
| 0.664 | `dma_664_reg` | registered | -39 to 30 | -39 to 30 | 0 | 263 | 6 | PASS |
| 0.664 | `dma_664_new` | corrected | -39 to 30 | -39 to 30 | 0 | 263 | 6 | PASS |
| 1.328 | `dma_1328_reg` | registered | -21 to 11 | -21 to 12 | 1 | 270 | 6 | PASS |
| 1.328 | `dma_1328_new` | corrected | -21 to 11 | -21 to 12 | 1 | 270 | 6 | PASS |
| 2.656 | `dma_2656_reg` | registered | -11 to 2 | -11 to 3 | 1 | 268 | 9 | PASS |
| 2.656 | `dma_2656_new` | corrected | -11 to 2 | -11 to 3 | 1 | 271 | 8 | PASS |
| 2.656 | `paced_2656_t512_reg_1` | registered | -11 to 2 | -11 to 3 | 1 | 270 | 8 | PASS |

## The host without DMA

| SPI clock, MHz | Row | Pause on the wires | Range found by the card | Lines "Bad data CRC" | Wrong, no error | Verdict |
|---|---|---|---|---|---|---|
| 0.664 | `nodma_664_new` | 466 ns (434 to 794) at 20 places, 154 bits without one | 3 to 30 | 178 | 0 | FAIL |
| 1.328 | `nodma_1328_new` | 835 ns (807 to 1187) at 38 places, 280 bits without one | no window | 2 | 0 | PASS |
| 2.656 | `nodma_2656_new` | 1020 ns (1004 to 1364) at 67 places, 476 bits without one | no window | 2 | 0 | PASS |

## The host whose bytes come at the beat of a timer, 2.656 MHz

Rows of the registered program have the role `fault`: they are not judged by the rules of the others and fail only if a log or the record is not complete.

| Row | Pause set | Program | Pause on the wires | Range found by the card | Lines "Bad data CRC" | Wrong, no error | Verdict |
|---|---|---|---|---|---|---|---|
| `paced_2656_t529_reg_1` | 100.0 ns | registered | 100.2 ns | -6 to -2 | 16 | 0 | PASS |
| `paced_2656_t529_new_1` | 100.0 ns | corrected | 99.9 ns | -6 to -2 | 9 | 0 | PASS |
| `paced_2656_t532_reg_1` | 117.6 ns | registered | 117.1 ns | -6 to -2 | 9 | 0 | PASS |
| `paced_2656_t532_new_1` | 117.6 ns | corrected | 117.1 ns | -5 to -2 | 17 | 0 | PASS |
| `paced_2656_t536_reg_1` | 141.2 ns | registered | 141.4 ns | -4 to -3 | 16 | 0 | PASS |
| `paced_2656_t536_new_1` | 141.2 ns | corrected | 140.4 ns | -3 to -3 | 14 | 0 | PASS |
| `paced_2656_t529_reg_2` | 100.0 ns | registered | 99.2 ns | -5 to -2 | 10 | 0 | PASS |
| `paced_2656_t529_new_2` | 100.0 ns | corrected | 99.5 ns | -6 to -2 | 16 | 0 | PASS |
| `paced_2656_t532_reg_2` | 117.6 ns | registered | 117.1 ns | -5 to -2 | 6 | 0 | PASS |
| `paced_2656_t532_new_2` | 117.6 ns | corrected | 117.4 ns | -5 to -2 | 8 | 0 | PASS |
| `paced_2656_t536_reg_2` | 141.2 ns | registered | 140.4 ns | -4 to -3 | 18 | 0 | PASS |
| `paced_2656_t536_new_2` | 141.2 ns | corrected | 141.4 ns | -4 to -3 | 14 | 0 | PASS |
| `paced_2656_t529_reg_3` | 100.0 ns | registered | 99.9 ns | -6 to -2 | 11 | 0 | PASS |
| `paced_2656_t529_new_3` | 100.0 ns | corrected | 100.5 ns | -6 to -2 | 9 | 0 | PASS |
| `paced_2656_t532_reg_3` | 117.6 ns | registered | 117.1 ns | -6 to -2 | 7 | 0 | PASS |
| `paced_2656_t532_new_3` | 117.6 ns | corrected | 117.4 ns | -6 to -2 | 9 | 0 | PASS |
| `paced_2656_t536_reg_3` | 141.2 ns | registered | 141.1 ns | searching | 24 | 0 | PASS |
| `paced_2656_t536_new_3` | 141.2 ns | corrected | 141.4 ns | searching | 25 | 0 | PASS |

## The truth rows

| Row | The judge's line | Verdict |
|---|---|---|
| `truth_664` | right from -39 to 30, set to -5, bit 75.30; right from -39 to 30, set to -5, bit 75.32; 0 of 500 reads wrong | PASS |
| `truth_1328` | right from -21 to 12, set to -5, bit 37.64; right from -21 to 12, set to -5, bit 37.66; 0 of 500 reads wrong | PASS |
| `truth_2656` | right from -11 to 3, set to -4, bit 18.80; right from -11 to 3, set to -4, bit 18.80; 0 of 500 reads wrong | PASS |

## Rows that did not pass

- `nodma_664_new` (right): **FAIL**. The judge's line: `files NOT right, 20480 bytes compared, 0 differ; "Bad data CRC" 178 (by command 0 0 0 8 170), card: 222 of 292 launched blocks wrong, 0 ordinary ones wrong; state middle, range 3..30, last block at 16, bit 75.29, search 24 blocks, 8 wrong; pause 466 ns (434 to 794) at 20 places, 154 bits without one; ** the shell lost log messages; ** the two witnesses do not agree: host 178, card 222; ** fs read_test /SD:/DATA.BIN 1 NOT as expected: File size: 126.5KiB | Loop #1 done in 5053ms. | Total: 5053ms, Per loop: ~5053ms, Speed: ~25.0KiBps | --- 44 messages dr`

One row that misses is a FAIL of the whole run (registration, "What decides").

What happened in this row: the host has no DMA and pauses after every byte. While it read the first 40 sectors, the card searched. Changes from 3 to 30 clocks after the falling edge were read right, and the card took 16, the middle. Then the host read the whole file. It refused 214 of the next 268 blocks and asked for them again. The 20,480 printed bytes are all right, and the reading of the whole file ended without an error, but the moment that the card had found did not hold. The host's log lost 44 lines in this time; with them its count (178 + 44) is the card's (222).

A longer pause in the later blocks would have this effect. We did not record those blocks, so we do not know. An earlier simulation, of the chip's search program for SPI hosts, had the same limit: a clock that now and then stops for 0.35 us or more inside a transfer gave a wrong window in most searches ([evidence](../sim_without_launcher_20261225#hosts-with-an-uneven-clock)). At 1.328 and 2.656 MHz the recorded pauses are longer; there the card found no window, answered without the launcher, and no later block was refused.

## Development runs

Before the registration; not used for any claim. The verdicts are the judge's of that time.

| Folder | The judge of that time | The registered judge on the same logs | Its last lines then |
|---|---|---|---|
| `development/20261227_0922` | no judge's lines | `truth_2656` PASS; `nodma_2656_new` FAIL (no log); `paced_2656_t512_reg_1` FAIL (no log); `paced_2656_t529_reg_1` FAIL (no log); `paced_2656_t536_reg_1` FAIL (no log); `paced_2656_t529_reg_fast` FAIL (no log) | - |
| `development/20261227_0934` | `truth_2656` PASS; `nodma_2656_new` PASS; `paced_2656_t512_reg_1` PASS; `paced_2656_t529_reg_1` PASS; `paced_2656_t536_reg_1` PASS; `paced_2656_t529_reg_fast` PASS | `truth_2656` PASS; `nodma_2656_new` PASS; `paced_2656_t512_reg_1` PASS; `paced_2656_t529_reg_1` PASS; `paced_2656_t536_reg_1` PASS; `paced_2656_t529_reg_fast` PASS | SDCARD_PAUSE beat 529 cycles of 170 MHz, set 100.0 ns, SPI bus 85 MHz: measured nothing in 0 of 1 rows; SDCARD_PAUSE beat 536 cycles of 170 MHz, set 141.2 ns, SPI bus 85 MHz: measured nothing in 0 of 1 rows; SDCARD_PAUSE beat 529 cycles of 170 MHz, set 100.0 ns, SPI bus 170 MHz: measured nothing in 0 of 1 rows; SDCARD_FAULT registered program, host with a pause: 0 wrong blocks passed on without an error, in 0 of 3 rows; pause measured in 0 of 3 rows -> NOT REPRODUCED on the board |
| `development/20261227_0945` | `truth_2656` PASS; `nodma_2656_new` PASS; `paced_2656_t512_reg_1` PASS; `paced_2656_t529_reg_1` PASS; `paced_2656_t536_reg_1` PASS; `paced_2656_t529_reg_fast` PASS | `truth_2656` PASS; `nodma_2656_new` PASS; `paced_2656_t512_reg_1` PASS; `paced_2656_t529_reg_1` PASS; `paced_2656_t536_reg_1` PASS; `paced_2656_t529_reg_fast` PASS | SDCARD_PAUSE beat 529 cycles of 170 MHz, set 100.0 ns, SPI bus 85 MHz: measured 99.9 to 99.9 ns in 1 of 1 rows; SDCARD_PAUSE beat 536 cycles of 170 MHz, set 141.2 ns, SPI bus 85 MHz: measured 141.1 to 141.1 ns in 1 of 1 rows; SDCARD_PAUSE beat 529 cycles of 170 MHz, set 100.0 ns, SPI bus 170 MHz: measured 100.3 to 100.3 ns in 1 of 1 rows; SDCARD_FAULT registered program, host with a pause: 0 wrong blocks passed on without an error, in 0 of 3 rows; pause measured in 3 of 3 rows -> NOT REPRODUCED on the board |

## What this run does not show

Three lengths of the pause at one clock, on one host, at room temperature. Pauses that come irregularly, for example from interrupts, were only simulated. Between bytes of a command or a register nothing is searched. A host that never repeats a block or does not check the CRC16 gives the card no answer.

The card tells its host a limit of 2.5 Mbit/s. A host that ignores it and runs at 3.6 MHz can get a wrong block without an error, with both programs (simulation: in 4 of 5 runs one or two wrong blocks reached the user, the same for the registered and the corrected program).

The chip is the submitted design in an FPGA, not silicon.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/PREREG_sdcard.md) before the run. Its time stamp: 09:53:00 on 2026-12-27. The bit was loaded at 10:53 and the judge spoke at 11:07 (KST). The table of files: 34 of 34 are the ones that ran ([registration_check.txt](registration_check.txt)).
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `c16c4d8b` ([bitstream.sha256](bitstream.sha256)); the G474's original program was written back at the end: `G474_RESTORE OK`.
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)). The second count (`recount_sdcard.pl`, Perl, no shared code; it counts in the bytes as they came from the port) run again prints the same lines ([`recount/`](recount/recount.txt), [compare.txt](recount/compare.txt)).
- The captures of the pins are `run/04_capture_data/pause/<row>.csv.xz`, packed by the runner after the judge read them; unpack them into one folder to count again.
- Zephyr's source is not in this folder; the images are in the folders tools/host/images and tools/board_next/host_nodma/images.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run/` | the run: the shell's lines with times (`run_main/<row>.txt`), the bytes as they came from the port (`.raw`), the chip's record (`_board.txt`), the captures (`04_capture_data/pause/`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count run again on this copy, and their COUNT lines compared |
| `tools/` | the registered files as they ran (folders board_next and host/images), our files of the host builds, and the script behind this folder |
| `scan_kept.txt` | files whose only matches of the privacy scan are random bytes of `DATA.BIN` in the text column of `fs read`; kept byte for byte |
| `zephyr.md` | the host's software: version, commit, license, what is ours; not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder, after unpacking the captures: `python3 tools/board_next/judge_sdcard.py tools/board_next/plan_compare.tsv <run_main> <captures>` and `perl tools/board_next/recount_sdcard.pl tools/board_next/plan_compare.tsv <run_main> <captures>`. The bit is not copied (`bitstream.sha256`).
