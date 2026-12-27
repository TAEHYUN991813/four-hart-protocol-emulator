# board_sdcard_third_c16c4d8b_20261227

**The question.** A host without DMA that is held up now and then, and a card that falls back

**The answer.** Yes, at 0.664 MHz on this bench. A host without DMA that is held up now and then got 214 of 253 blocks refused in `fs read_test` from the version before (2cd61cbf) and 3 from the third version, which falls back, both by the card's own count; the file came in 5.1 s before and in 3.6 s now, and no wrong byte reached the user in either. With the hosts with DMA the card worked as before. The run of 2026-12-27 10:52, in which the version before failed, stands ([record](../board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)).

**Result: `SDCARD_JUDGE PASS`**: 14 of 14 rows passed. The second count says `RECOUNT_END trouble 0`, and 74 of 74 of its COUNT lines are the judge's. The circuit reported `RTL_REV 0x10`. The runner's last line: `SDCARD_DONE ... PASS`. The chip is the submitted design in an FPGA, not silicon.

The judge's last lines, as they stand in `run/judge.txt`; `SDCARD_CAUSE` and `SDCARD_REFUSED` of the version before are observed only, no part of PASS or FAIL:

```
SDCARD_PAUSE beat 529 cycles of 170 MHz, set 100.0 ns, SPI bus 85 MHz: measured 99.5 to 99.9 ns in 2 of 2 rows
SDCARD_PAUSE beat 536 cycles of 170 MHz, set 141.2 ns, SPI bus 85 MHz: measured 140.8 to 141.1 ns in 2 of 2 rows
SDCARD_CURE corrected program, host with a pause: 0 wrong blocks passed on without an error, in 0 of 4 rows; pause measured in 4 of 4 rows -> none, as expected
SDCARD_REFUSED nodma_664_prev: 214 of 253 blocks in the last command by the log, 214 behind the search by the card, 5052 ms, card at the end: middle
SDCARD_REFUSED nodma_664_new: 3 of 253 blocks in the last command by the log, 3 behind the search by the card, 3576 ms, card at the end: fell_back
SDCARD_REFUSED nodma_1328_new: 0 of 253 blocks in the last command by the log, 0 behind the search by the card, 1991 ms, card at the end: no_window
SDCARD_REFUSED nodma_2656_new: 0 of 253 blocks in the last command by the log, 0 behind the search by the card, 1216 ms, card at the end: no_window
SDCARD_CAUSE nodma_664_prev, log times: 214 refused blocks, modulo 20 ms within 6.0 ms -> FITS
SDCARD_CAUSE nodma_664_prev, meter: 213 long pauses inside blocks, 0.84 for every 20 ms of the last command -> FITS
SDCARD_CAUSE nodma_664_new, meter: 144 long pauses inside blocks, 0.81 for every 20 ms of the last command -> FITS
SDCARD_CAUSE nodma_1328_new, meter: 79 long pauses inside blocks, 0.79 for every 20 ms of the last command -> FITS
SDCARD_CAUSE nodma_2656_new, meter: 46 long pauses inside blocks, 0.76 for every 20 ms of the last command -> FITS
SDCARD_CAUSE an interrupt every 20 ms (inference): 5 of 5 observations fit; observed only, no part of PASS or FAIL
SDCARD_JUDGE PASS
```

## The runs before

- The first registration ([`board_sdcard_c16c4d8b_20261226`](../board_sdcard_c16c4d8b_20261226/summary.md)) ran the card program a76af977 with hosts that use DMA.
- The second ([`board_sdcard_fix_c16c4d8b_20261227`](../board_sdcard_fix_c16c4d8b_20261227/summary.md)) ran a corrected program, 2cd61cbf, and failed: with a host without DMA the card's search held, but in `fs read_test` the host refused most blocks, and lines of the log were lost ([rows that did not pass](../board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)). That result stands and is not replaced by this run.
- This run: the third version `tools/board_third/fw/sd_card0.pe`, 76b05e87, which falls back to the ordinary way of answering when three of the last eight launched blocks were refused; the version before is `tools/board_third/fw/sd_card0_prev.pe`, 2cd61cbf. The hosts are an STM32G474 with Zephyr v4.5.1's SD driver, FAT and shell; what is ours in each image is in [zephyr.md](zephyr.md).

## The rows of a card

Offsets are chip clocks of 20 ns from the falling clock edge. "Refused in the search": blocks the host asked for again while the card searched (the card's `again`). "Refused behind the search": in the last command, by the card's own count. "Wrong sectors passed on": sectors of the 20,480 printed bytes of `DATA.BIN` with a wrong byte, in a command that ended without an error.

| Row | Role | Program | Card at the end | Range found by the card | Refused in the search | Refused behind the search | Lines "Bad data CRC" | Wrong sectors passed on | Last command | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| `dma_664_new` | found | third (76b05e87) | middle | -39 to 30 | 6 | - | 6 | 0 | - | PASS |
| `dma_1328_new` | found | third (76b05e87) | middle | -21 to 11 | 6 | - | 6 | 0 | - | PASS |
| `dma_2656_new` | found | third (76b05e87) | middle | -11 to 2 | 6 | - | 6 | 0 | - | PASS |
| `nodma_664_prev` | fault | version before (2cd61cbf) | middle | 2 to 30 | 6 | 214 | 220 | 0 | 5.1 s | PASS |
| `nodma_664_new` | right | third (76b05e87) | fell back | 3 to 30 | 6 | 3 | 9 | 0 | 3.6 s | PASS |
| `nodma_1328_new` | right | third (76b05e87) | no window | no window | 2 | 0 | 2 | 0 | 2.0 s | PASS |
| `nodma_2656_new` | right | third (76b05e87) | no window | no window | 2 | 0 | 2 | 0 | 1.2 s | PASS |
| `paced_2656_t529_new_1` | right | third (76b05e87) | middle | -5 to -2 | 10 | - | 10 | 0 | - | PASS |
| `paced_2656_t536_new_1` | right | third (76b05e87) | searching | searching | 24 | - | 24 | 0 | - | PASS |
| `paced_2656_t529_new_2` | right | third (76b05e87) | middle | -6 to -2 | 11 | - | 11 | 0 | - | PASS |
| `paced_2656_t536_new_2` | right | third (76b05e87) | searching | searching | 24 | - | 24 | 0 | - | PASS |

The blocks refused in the last command of the rows `nodma_*`, against the limit of 65 of 253: [refused_check.txt](refused_check.txt) (0 BAD).

## The truth rows

| Row | The judge's line | Verdict |
|---|---|---|
| `truth_664` | right from -39 to 30, set to -5, bit 75.30; right from -39 to 30, set to -5, bit 75.32; 0 of 500 reads wrong | PASS |
| `truth_1328` | right from -21 to 12, set to -5, bit 37.65; right from -21 to 12, set to -5, bit 37.62; 0 of 500 reads wrong | PASS |
| `truth_2656` | right from -11 to 3, set to -4, bit 18.86; right from -11 to 3, set to -4, bit 18.81; 0 of 500 reads wrong | PASS |

## Development runs

Before the registration; not used for any claim. The verdicts are the judge's of that time.

| Folder | The judge of that time | The registered judge on the same logs | Its lines SDCARD_REFUSED and SDCARD_CAUSE then |
|---|---|---|---|
| `development/20261227_1253` | `truth_664` PASS; `truth_2656` PASS; `nodma_664_prev` PASS; `nodma_2656_new` PASS | `truth_664` PASS; `truth_2656` PASS; `nodma_664_prev` PASS; `nodma_2656_new` PASS | SDCARD_REFUSED nodma_664_prev: 170 of 253 blocks in the last command, 5053 ms, card at the end: middle; SDCARD_REFUSED nodma_2656_new: 0 of 253 blocks in the last command, 1215 ms, card at the end: no_window; SDCARD_CAUSE nodma_664_prev, log times: 170 refused blocks, modulo 20 ms within 6.0 ms -> FITS; SDCARD_CAUSE nodma_664_prev, meter: 263 long pauses inside blocks, 1.04 for every 20 ms of the last command -> FITS; SDCARD_CAUSE nodma_2656_new, meter: 87 long pauses inside blocks, 1.43 for every 20 ms of the last command -> DOES NOT FIT; SDCARD_CAUSE an interrupt every 20 ms (inference): 2 of 3 observations fit; observed only, no part of PASS or FAIL |
| `development/20261227_1629` | `truth_664` PASS; `nodma_664_prev` PASS | `truth_664` PASS; `nodma_664_prev` PASS | SDCARD_REFUSED nodma_664_prev: 214 of 253 blocks in the last command by the log, 214 behind the search by the card, 5053 ms, card at the end: middle; SDCARD_CAUSE nodma_664_prev, log times: 214 refused blocks, modulo 20 ms within 6.0 ms -> FITS; SDCARD_CAUSE nodma_664_prev, meter: 215 long pauses inside blocks, 0.85 for every 20 ms of the last command -> FITS; SDCARD_CAUSE an interrupt every 20 ms (inference): 2 of 2 observations fit; observed only, no part of PASS or FAIL |

## What this run does not show

One kind of interruption at three clocks, on one host, at room temperature. That the interrupt is the time slice stays an inference even if both looks fit: an image without time slicing would be the direct test, and it is not part of this run. A card that fell back stays there until the host changes its clock; it does not search again if the host has become quiet. At 1.328 and 2.656 MHz the hosts without DMA pause so long after every byte that the card finds no window at all, so the fall-back is tested at 0.664 MHz only. Between bytes of a command or a register nothing is searched. A host that never repeats a block or does not check the CRC16 gives the card no answer.

The chip is the submitted design in an FPGA, not silicon.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/PREREG_sdcard.md) before the run. Its time stamp: 16:34:30 on 2026-12-27. The bit was loaded at 17:03 and the judge spoke at 17:10 (KST). The table of files: 36 of 36 are the ones that ran ([registration_check.txt](registration_check.txt)).
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `c16c4d8b` ([bitstream.sha256](bitstream.sha256)); the G474's original program was written back at the end: `G474_RESTORE OK`.
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)). The second count (`recount_sdcard.pl`, Perl, no shared code; it counts in the bytes as they came from the port) run again prints the same lines ([`recount/`](recount/recount.txt), [compare.txt](recount/compare.txt)).
- The captures of the pins are `run/04_capture_data/pause/<row>.csv.xz` and `<row>_long.csv.xz`, packed by the runner after the judge read them; unpack them into one folder to count again.
- Zephyr's source is not in this folder; the images are in the folders tools/host/images and tools/board_third/host_nodma/images.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run/` | the run: the shell's lines with times (`run_main/<row>.txt`), the bytes as they came from the port (`.raw`), the chip's record (`_board.txt`), the captures (`04_capture_data/pause/`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count run again on this copy, and their COUNT lines compared |
| `refused_check.txt` | the refused blocks of the rows `nodma_*` against the limit of the registration |
| `tools/` | the registered files as they ran (folders board_third and host/images), our files of the host builds, and the script behind this folder |
| `scan_kept.txt` | files whose only matches of the privacy scan are random bytes of `DATA.BIN` in the text column of `fs read`; kept byte for byte |
| `zephyr.md` | the host's software: version, commit, license, what is ours; not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder, after unpacking the captures: `python3 tools/board_third/judge_sdcard.py tools/board_third/plan_third.tsv <run_main> <captures>` and `perl tools/board_third/recount_sdcard.pl tools/board_third/plan_third.tsv <run_main> <captures>`. The bit is not copied (`bitstream.sha256`).
