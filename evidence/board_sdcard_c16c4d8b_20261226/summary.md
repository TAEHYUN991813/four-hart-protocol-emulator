# board_sdcard_c16c4d8b_20261226

**The question.** A public SD host that nobody changed reads files from a card. Can the card find out from when to when this host reads a bit, only by watching which blocks the host asks for again, while the commands of the host's user work and every byte is right?

**The answer.** Yes, on this bench. Zephyr's own SD driver read the files from the chip, in an FPGA, with no error of a command and no wrong byte; from the driver's repeats alone the card found from when to when the host reads a bit, at 0.664, 1.328 and 2.656 MHz, each end within 1 clock (20 ns) of the range that our own host program found.

**Result: `SDCARD_JUDGE PASS`**: 11 of 11 rows passed. The second count says `RECOUNT_END trouble 0`, and 41 of 41 of its COUNT lines are the judge's. The circuit reported `RTL_REV 0x10`. The runner's last line: `SDCARD_DONE ... PASS`. The chip is the submitted design in an FPGA, not silicon.

## How the host shows what it read

The host is an STM32G474 with Zephyr v4.5.1: its SD driver, its FAT file system and its file system shell, not one line changed ([zephyr.md](zephyr.md)). No program of ours runs on it in the rows of a card. The driver checks the check sum (CRC16) of every block it reads; when it is wrong, it says "Bad data CRC", stops the read and asks for the same block again. So the next command tells the card whether the block was read right. A CAN controller that misses the acknowledge bit sends its frame again in the same way.

## The search, against the range found in another way

Offsets are chip clocks of 20 ns from the falling clock edge; negative is before it. The range "found in another way" comes from the rows `truth`, where our own host program sends back what it read.

| SPI clock, MHz | Row | Range found by the card | Range of the truth row | Largest difference, clocks | Bit length, clocks | Blocks of the search | Blocks after the search | Lines "Bad data CRC" | Bytes printed by `fs read` | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.664 | `find_664` | -39 to 30 | -39 to 31 | 1 | 75.30 | 29 (6 read again) | 982 (0 read again) | 6 | 129,536 (0 wrong) | PASS |
| 1.328 | `find_1328` | -21 to 11 | -21 to 12 | 1 | 37.66 | 22 (6 read again) | 989 (0 read again) | 6 | 129,536 (0 wrong) | PASS |
| 2.656 | `find_2656` | -11 to 3 | -11 to 3 | 0 | 18.80 | 18 (6 read again) | 993 (0 read again) | 6 | 129,536 (0 wrong) | PASS |

## The other rows

| Row | What it is | The judge's count | Verdict |
|---|---|---|---|
| `truth_664` | our own host program sends back what it read (the range found in another way) | right from -39 to 30, set to -5, bit 75.30; right from -39 to 31, set to -4, bit 75.33; 0 of 500 reads wrong | PASS |
| `truth_1328` | our own host program sends back what it read (the range found in another way) | right from -21 to 12, set to -5, bit 37.64; right from -21 to 12, set to -5, bit 37.63; 0 of 500 reads wrong | PASS |
| `truth_2656` | our own host program sends back what it read (the range found in another way) | right from -11 to 3, set to -4, bit 18.84; right from -11 to 3, set to -4, bit 18.84; 0 of 500 reads wrong | PASS |
| `plain_664` | an ordinary card (its answers change after the clock falls, no search) | files right, 129536 bytes compared, 0 differ; "Bad data CRC" 0 (by command 0 0 0 0 0), card: 0 of 0 launched blocks wrong, 0 ordinary ones wrong; state none, range 0..0, last block at 0, bit 0.00, search 0 blocks, 0 wron | PASS |
| `plain_1328` | an ordinary card (its answers change after the clock falls, no search) | files right, 129536 bytes compared, 0 differ; "Bad data CRC" 0 (by command 0 0 0 0 0), card: 0 of 0 launched blocks wrong, 0 ordinary ones wrong; state none, range 0..0, last block at 0, bit 0.00, search 0 blocks, 0 wron | PASS |
| `forced_1328` | control: every moved block 16 clocks (320 ns) later than the program believes | files right, 16384 bytes compared, 0 differ; "Bad data CRC" 2 (by command 0 0 0 2 0 0), card: 2 of 2 launched blocks wrong, 0 ordinary ones wrong; state no_window, range 0..0, last block at 5, bit 37.67, search 2 blocks, | PASS |
| `once_1328` | control: no search; one block goes out once with a wrong check sum | files right, 129536 bytes compared, 0 differ; "Bad data CRC" 1 (by command 0 0 0 1 0), card: 0 of 0 launched blocks wrong, 1 ordinary ones wrong; state none, range 0..0, last block at 0, bit 0.00, search 0 blocks, 0 wron | PASS |
| `plain_2656` | the same ordinary card at the fast clock | files NOT right, 0 bytes compared, 0 differ; "Bad data CRC" 1 (by command 1 0 0 0), card: 0 of 0 launched blocks wrong, 0 ordinary ones wrong; state none, range 0..0, last block at 0, bit 0.00, search 0 blocks, 0 wrong;  | PASS |

## Two limits

- The driver writes `<err> sdhc_spi: Bad data CRC` on the console for each repeat. No command fails and no byte is wrong, but a reader of the log of errors sees the search.
- The searching card can be mounted at 2.656 MHz because its ordinary answers come after the rising edge there, by the bit length that it measures, not because of the search: the search moves only the 512 data bytes of blocks of `DATA.BIN`.

## Before us

Tuning, on the host's side, the moment at which a host reads a card is known (TI's application report SPRACT9; a thread of the Parallax forums). We did not find an example of a device that finds it.

## Development runs

Before the registration; not used for any claim. The verdicts are the judge's of that time.

| Folder | The judge of that time | The registered judge on the same logs | What happened |
|---|---|---|---|
| `development/20261226_2142` | `truth_1328` FAIL (the log does not hold every command with its end); `truth_2656` FAIL (the log does not hold every command with its end); `find_1328` FAIL (an echo of the shell is not what was sent); `once_1328` FAIL (an echo of the shell is not what was sent); `plain_2656` FAIL (an echo of the shell is not what was sent) | `truth_1328` FAIL (the log does not hold every command with its end); `truth_2656` FAIL (the log does not hold every command with its end); `find_1328` FAIL (no truth row to compare with); `once_1328` PASS; `plain_2656` PASS | `truth_1328` and `truth_2656` ended at their time limit: our program on the microcontroller stopped; it is fixed (the program of that run is `development/20261226_2142/main_truth.c`). Zephyr mounted the card, listed it and read the files; 129,536 bytes compared, 0 different |
| `development/20261226_2215` | `truth_1328` PASS; `truth_2656` PASS; `find_1328` PASS; `once_1328` PASS; `find_2656` PASS; `plain_2656` PASS | `truth_1328` PASS; `truth_2656` PASS; `find_1328` PASS; `once_1328` PASS; `find_2656` PASS; `plain_2656` PASS | Zephyr mounted the card, listed it and read the files; 129,536 bytes compared, 0 different |

The diagnosis (`development/diag_20261226_2151`, the chip's bit not loaded) ran our program 3 times (A, B, C) and read its registers with the debugger. The program switches on the clock of the DMAMUX and then writes 10 (SPI1_RX) to its channel 0 and 11 (SPI1_TX) to its channel 1. Each time channel 0 read 00000000 and channel 1 read 0000000B, and the receiving DMA channel was left with CNDTR1 = 00000001: the first write after the clock was switched on was lost, and the program waited for ever. The registered program writes until the value reads back.

## What this run does not show

One host, one driver, one set of wires, one room temperature; a host that switches the check sums on (CMD59) and repeats a wrong block. A host without them would give the card no answer. The card is read only, no write was tried. The two ends come from blocks of one file with pseudo-random contents. The offset of the other answers (commands, registers, tokens, check sums) is not searched. The highest clock of each program is a result of the simulation; the board gives only the clocks of the table.

**A host that pauses between the bytes of a block.** This host reads each block in one piece, with DMA. Another host may wait after each byte. A simulation after this run tried three clocks with five pauses each. In 14 of the 15 combinations every block that reached the reader was right. At 2.656 MHz with pauses of 100 ns, 4 of 60 blocks reached it with wrong data and without an error ([table and logs](simulation_pauses/README.md)).

The chip is the submitted design in an FPGA, not silicon.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/PREREG_sdcard.md) before the run. Its time stamp: 22:24:56 on 2026-12-26. The bit was loaded at 22:30 and the judge spoke at 22:40 (KST). The table of files: 25 of 25 are the ones that ran ([registration_check.txt](registration_check.txt)).
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `c16c4d8b` ([bitstream.sha256](bitstream.sha256)); the G474's original program was written back at the end: `G474_RESTORE OK`.
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)). The second count (`recount_sdcard.pl`, Perl, no shared code; it counts in the bytes as they came from the port) run again prints the same lines ([`recount/`](recount/recount.txt), [compare.txt](recount/compare.txt)).
- Zephyr's source is not in this folder; the images are in the folder tools/host/images.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run/` | the run: the shell's lines with times (`run_main/<row>.txt`), the bytes as they came from the port (`.raw`), the chip's record (`_board.txt`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | development runs before the registration; not used for any claim |
| `simulation_pauses/` | 15 simulated runs with a host that pauses between the bytes, made after the run |
| `rerun/`, `recount/` | the judge and the second count run again on this copy, and their COUNT lines compared |
| `tools/` | the registered files as they ran (folders board and host/images), our two files of the host build, and the script behind this folder |
| `scan_kept.txt` | files whose only matches of the privacy scan are random bytes of `DATA.BIN` in the text column of `fs read`; kept byte for byte |
| `zephyr.md` | the host's software: version, commit, license; not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/board/judge_sdcard.py tools/board/plan_main.tsv run/run_main` and `perl tools/board/recount_sdcard.pl tools/board/plan_main.tsv run/run_main`. The bit is not copied (`bitstream.sha256`).
