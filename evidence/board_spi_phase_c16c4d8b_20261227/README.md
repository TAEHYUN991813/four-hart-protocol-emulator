# board_spi_phase_c16c4d8b_20261227

**The question.** An SPI host reads each bit at one edge of its clock: at the rising edge (clock phase 0) or at the falling edge, half a bit later (clock phase 1). A hash picks the phase and the speed, and nobody tells the chip. Is the program that searches for the moment of reading first right every time? And what does the fixed setting do that was right for the first host at every speed?

**The answer.** The program that searches first was right in every read: 1,224,000 with the settings of the table and 12,000 in 60 rounds with hidden settings. The fixed setting that was right for the first host at every speed (the reply changes 80 ns before the clock falls) had 0 wrong reads of 12,000 in phase 0 and 12,000 of 12,000 in phase 1.

**Result: PASS.** The judge says `PHASE_JUDGE PASS`: 27 of 27 rows passed. The second count says the same in every number. The chip is the submitted design in an FPGA, not silicon.

## What was counted

The chip is an SPI device with a memory of four bytes. The host, the SPI unit of an STM32G474 microcontroller, writes four random bytes and reads them back.

| SPI clock | Phase (the host reads at this edge) | Range found | Set to | Searches first: wrong reads | Fixed setting (-4): wrong reads |
|---|---|---|---|---|---|
| 1.125 MHz | 0 (rising) | -24 to +16 | -4 | 0 of 202,000 | 0 of 2,000 |
| 1.125 MHz | 1 (falling) | -1 to +37 | +18 | 0 of 202,000 | 2,000 of 2,000 |
| 2.25 MHz | 0 (rising) | -13 to +5 | -4 | 0 of 2,000 | 0 of 2,000 |
| 2.25 MHz | 1 (falling) | -1 to +15 | +7 | 0 of 2,000 | 2,000 of 2,000 |
| 3.0 MHz | 0 (rising) | -10 to +3 | -4 | 0 of 202,000 | 0 of 2,000 |
| 3.0 MHz | 1 (falling) | -2 to +9 | +3 | 0 of 202,000 | 2,000 of 2,000 |
| 4.5 MHz | 0 (rising) | -7 to -1 | -4 | 0 of 202,000 | 0 of 2,000 |
| 4.5 MHz | 1 (falling) | -1 to +4 | +1 | 0 of 202,000 | 2,000 of 2,000 |
| 5.0 MHz | 0 (rising) | -8 to -1 | -5 | 0 of 2,000 | 0 of 2,000 |
| 5.0 MHz | 1 (falling) | -2 to +2 | +0 | 0 of 2,000 | 2,000 of 2,000 |
| 5.5 MHz | 0 (rising) | -6 to -2 | -4 | 0 of 2,000 | 0 of 2,000 |
| 5.5 MHz | 1 (falling) | -1 to +2 | +0 | 0 of 2,000 | 2,000 of 2,000 |

The range is the one in which the reply may change and is still read right, in clocks of the chip (20 ns) after the falling clock edge; a negative number is before it.

**Hidden settings.** One load of the chip, then 60 rounds. SHA-256 of a text with the number of the round picks one of the 12 settings; the commands to the chip are the same in every round. 0 of 12,000 reads were wrong.

**One setting for all?** Counted from the twelve ranges of the table: no single setting lies inside all twelve ranges; it misses by 1 clock (20 ns): the latest range begins at -1, the earliest ends at -2. This was reported and did not decide.

## The programs

- **Searches first**, [`spi_device_selftune.pe`](tools/fw/spi_device_selftune.pe), the program of the run of 2026-12-26, unchanged: sends a known word at 48 different moments, gets back what the host read, and takes the middle of the range that was right.
- **Fixed setting**, [`spi_device_fixed.pe`](tools/fw/spi_device_fixed.pe): the same program with one instruction changed ([make_fixed.py](tools/fw/make_fixed.py)); it always changes its reply 4 clocks before the clock falls.

## The controls

| Row | Wrong on purpose | What was seen | |
|---|---|---|---|
| `flip21_p1_2250` | the host sends back one wrong bit during the search | the turned bit is in the chip's record, in exactly its round | noticed |
| `forced12_p1_2250` | the chip's setting moved 12 clocks (240 ns) away from the one that it had found | 2,000 of 2,000 reads wrong | noticed |

## What this run does not show

- That no fixed setting could do: see the count above.
- Other hosts: both phases come from the same microcontroller, with the clock low when idle. One set of wires, one room temperature, an even clock.
- A device for any host: a command of the host starts each search, and during the search the host has to send back what it read.

## How it was done

- The rows, their amounts, the predicted numbers and the rules were fixed in the [registration](registration/PREREG_spi_phase.md) before the run. Its time stamp was made at 16:29:41 on 2026-12-27; the bit was loaded at 16:43 and the judge spoke at 16:51 (KST). Run once.
- The seeds of the random bytes come from a hash too ([make_plan_phase.py](tools/board/make_plan_phase.py)), so nobody picked them.
- The host's clock phase is read back from its register before each search. Its cycle counter timed the transfers, and the judge checks that the clock ran without a pause.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz.
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)). The second count is another program in another language: it makes the written bytes again from the seed and works the range out from what the host read ([`recount/`](recount/recount.txt)).
- What ran before the registration, and what was changed because of it, is told in the registration; the logs are in `development/`.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 19 of 19 files of its table are the ones that ran |
| `run/` | the run: every line of the host for each row (`run_main/`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | what was run before the registration; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count, run again on this copy |
| `tools/` | the programs of the chip (`fw/`), of the host (`g474/`), the runner, the judge, the second count and the plan (`board/`) |
| `simulation/` | the simulation made before the run, and its bench |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/board/judge_phase.py tools/board/plan_phase.tsv run/run_main` and `perl tools/board/recount_phase.pl tools/board/plan_phase.tsv run/run_main`. The bit is not copied (`bitstream.sha256`).
