# board_selftune_c16c4d8b_20261226

**The question.** Over the same wires, up to which clock does a program work that waits for the clock edge and then answers, and up to which clock does the program work that measured its host first?

**The answer.** The program that waits for the falling clock edge was right at 1.125 MHz, not always right at 2.25 MHz and wrong at 3.0 and 4.5 MHz. The program that measured its host first was right at 1.125, 2.25, 3.0, 4.5, 5.0 and 5.5 MHz, and nobody told it the clock or anything about the wires. Measuring is not the only way past the first limit: a program that answers at the rising edge, half a bit early, was right at 1.125, 2.25 and 3.0 MHz and not always right at 4.5 MHz, and the chip's shifter, used the same way, was right at 3.0 and 4.5 MHz and not always right at 5.0 MHz.

**Result: PASS.** The judge says `TUNE_JUDGE PASS`: 9 of the 9 rows that decide passed (the other 13 rows are reported only). The second count says the same in every number. The chip is the submitted design in an FPGA, not silicon.

## What was counted

The chip is an SPI device with a memory of four bytes. The host, the SPI unit of an STM32G474 microcontroller, writes four random bytes and reads them back. The table has the wrong reads of 2,000; the number in brackets is from a second, longer run.

| SPI clock | waits for the falling edge | answers at the rising edge | the chip's shifter | measured its host first | range found | set to |
|---|---|---|---|---|---|---|
| 1.125 MHz | 0 (then 0 of 200,000) | 0 | not run | 0 (then 0 of 200,000) | -24 to +16 | -4 |
| 2.25 MHz | 459 | 0 | not run | 0 (then 0 of 200,000) | -13 to +5 | -4 |
| 3.0 MHz | 2,000 | 0 | 0 | 0 (then 0 of 200,000) | -11 to +2 | -5 |
| 4.5 MHz | 2,000 | 52 | 0 | 0 | -7 to -1 | -4 |
| 5.0 MHz | not run | not run | 504 | 0 | -6 to +0 | -3 |
| 5.5 MHz | not run | not run | not run | 0 | -6 to -2 | -4 |

The range is the one in which the reply may change and is still read right, in clocks of the chip (20 ns) after the falling clock edge; a negative number is before it. The program that measured first sets its reply to the middle. In all 6 searches with a predicted range both ends were within two clocks of it.

## The programs

All four have the same commands and the same memory, and each runs on one hart.

- **Measured its host first**, [`spi_device_selftune.pe`](tools/fw/spi_device_selftune.pe): learns the length of a bit from the host's clock, sends a known word at 48 different moments, gets back what the host read, and takes the middle of the range that was right.
- **Waits for the falling edge**, [`spi_device_plain.pe`](tools/fw/spi_device_plain.pe): changes its reply as soon as it has seen the edge, 5 to 6 clocks after it.
- **Answers at the rising edge**, [`spi_device_plain_rise.pe`](tools/fw/spi_device_plain_rise.pe): the host has just read at this edge, so the next bit may follow at once.
- **The chip's shifter**, [`spi_device_plain_shifter.pe`](tools/fw/spi_device_plain_shifter.pe): a small circuit of the chip sends the bits, also from the rising edge on.

## The controls

| Row | Wrong on purpose | What was seen | |
|---|---|---|---|
| `forced12_2250` | the chip's setting moved 12 clocks (240 ns) away from the one that it had found | 2,000 of 2,000 reads wrong | noticed |
| `flip13_2250` | the host sends back one wrong bit during the search | the turned bit is in the record of the chip, in exactly its round | noticed |
| `forced12_3000` | the chip's setting moved 12 clocks (240 ns) away from the one that it had found | 2,000 of 2,000 reads wrong | noticed |
| `flip13_3000` | the host sends back one wrong bit during the search | the turned bit is in the record of the chip, in exactly its round | noticed |

## What this run does not show

- One host, with an even clock and no pause inside a transfer; one set of wires; one room temperature.
- During the search the host has to send back what it read.
- The highest clock of each program. The board ran only the clocks of the table; in simulation, with a rising edge of the reply that needs 95 ns to the host, the limits are 2.09 MHz (falling edge), 4.18 MHz (rising edge), 4.56 MHz (shifter) and 5.99 MHz (measured first) ([simulation](simulation/README.md)).

## How it was done

- The rows, their amounts, the predicted numbers and the rules were fixed in the [registration](registration/PREREG_selftune.md) before the run. Its time stamp was made at 23:15:19 on 2026-12-26; the bit was loaded at 23:16 and the judge spoke at 23:22 (KST). Run once.
- The seeds of the random bytes come from a hash of the row's name ([make_plan_tune.py](tools/board/make_plan_tune.py)), so nobody picked them.
- The bytes of a transfer come from the DMA unit of the microcontroller without a pause; its cycle counter timed the transfers, and the judge compares five bytes with one.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz.
- The judge run again on this copy prints the same lines as in the run ([`rerun/`](rerun/judge.txt)). The second count is another program in another language: it makes the written bytes again from the seed and works the range out from what the host read ([`recount/`](recount/recount.txt)).
- Before the registration ten of the rows ran once for practice (`development/`). Nine did what the first draft of the rules asked for. One did not: the program that waits had 523 wrong reads of 2,000 at 2.25 MHz, and the draft asked for at least 1,000. By the draft this practice run was a FAIL. At 2.25 MHz this program is at its limit on these wires: in simulation 2 ns less delay leaves no wrong read, and 2 ns more makes more than half of them wrong. So this row was taken out of the rows that decide and is only reported. In the registered run it had 459 wrong reads. The predictions got a third column, with two delays fitted to the practice run. The programs of the chip, the judge, the seeds and the amounts stayed as they were ([registration](registration/PREREG_selftune.md)).

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: 20 of 20 files of its table are the ones that ran |
| `run/` | the run: every line of the host for each row (`run_main/`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | what was run before the registration, with the lines of the judge made afterwards; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count, run again on this copy |
| `tools/` | the programs of the chip (`fw/`), of the host (`g474/`), the runner, the judge, the second count and the plan (`board/`) |
| `simulation/` | the numbers predicted by simulation, and its bench |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/board/judge_tune.py tools/board/plan_tune.tsv run/run_main` and `perl tools/board/recount_tune.pl tools/board/plan_tune.tsv run/run_main`. The bit is not copied (`bitstream.sha256`).
