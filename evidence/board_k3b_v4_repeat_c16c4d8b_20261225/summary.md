# The chip's search for the window, repeated for eight hours

The first test on the board made five searches. Five cannot show an error that happens once in a thousand. So the same search ran for 8.0 hours.

**No search was wrong: 47,522 searches, 47,063,000 repeated reads of the result, no difference (`REP_JUDGE AGREES` in all five runs).** Both ends stayed within one clock (20 ns) of what the host itself had measured before the chip's first search.

The circuit is the submitted one (v4, `src/` tree `8c316b21`) as an FPGA emulation on the ZCU104, not a made chip. The host is an STM32G474 with our own firmware. Plan written 2026-12-24 21:04:56, time stamp 2026-12-24 21:04:58. An English summary of the plan is in `registration/SUMMARY_en.md`.

## Result

| | |
|---|---|
| Searches | 47,522: 23,766 at 1.125 MHz, 23,297 at 562.5 kHz, 459 controls |
| **Wrong searches** | **0** |
| Unreadable | 0 |
| Marks of the chip compared with what the host read | 2,281,056, none different |
| Repeated reads of the result | 47,063,000, none different |
| Controls caught | 459 of 459 |

A control is a search in which the host returns one bit changed. The chip has to mark that round as wrong.

No error in 47,063 searches means, with 95 % confidence, fewer than 7 in 100,000 under these conditions. It does not mean never.

The window the chip found, in clocks of 20 ns from the fall of the host's clock:

| Host clock | Early end | Late end | Offset chosen | Searches | Share |
|---|---|---|---|---|---|
| 1.125 MHz | -24 | +15 | -5 | 23,326 | 98.15 % |
| 1.125 MHz | -24 | +16 | -4 | 373 | 1.57 % |
| 1.125 MHz | -23 | +15 | -4 | 61 | 0.26 % |
| 1.125 MHz | -25 | +15 | -5 | 6 | 0.03 % |
| 562.5 kHz | -46 | +37 | -5 | 17,513 | 75.17 % |
| 562.5 kHz | -46 | +38 | -4 | 5,769 | 24.76 % |
| 562.5 kHz | -47 | +37 | -5 | 14 | 0.06 % |
| 562.5 kHz | -47 | +38 | -5 | 1 | under 0.01 % |

Predicted, from the host's own sweep of 2026-12-24 (stamped before the chip's first search): -24 and +15 at 1.125 MHz, -46 and +37 at 562.5 kHz, each within one clock. The late end at 562.5 kHz changes between +37 and +38. We take that to come from the two clocks, which are not locked to each other, but did not test it.

## The five runs

| Run | Start | End | Searches | Wrong | Repeated reads | Different | Controls caught | Why it ended |
|---|---|---|---|---|---|---|---|---|
| 1 | 12-24 21:07:12 | 12-24 22:09:28 | 6,145 | 0 | 6,086,000 | 0 | 59 of 59 | lent to the clock-follow test |
| 2 | 12-24 23:31:42 | 12-25 00:01:11 | 2,909 | 0 | 2,881,000 | 0 | 28 of 28 | lent to the first known-answer test |
| 3 | 12-25 00:41:01 | 12-25 01:19:13 | 3,773 | 0 | 3,737,000 | 0 | 36 of 36 | lent to the second known-answer test |
| 4 | 12-25 01:31:23 | 12-25 05:35:59 | 24,122 | 0 | 23,888,000 | 0 | 234 of 234 | lent to the launcher comparison |
| 5 | 12-25 05:55:53 | 12-25 07:43:07 | 10,573 | 0 | 10,471,000 | 0 | 102 of 102 | the registered time was up |

The board was needed for other tests four times. The plan allows a stop for that reason only, and the addition of 2026-12-24 23:25:07 (time stamp 2026-12-24 23:25:09) says that the rest follows with nothing changed. Each run is judged alone by the same rule.

The FPGA stood at 46 to 50 C and the board drew 750 to 750 mA at 3.3 V (489 readings, one a minute).

## Checks

- The judge was run again on the raw text for this folder and gave the same output in all five runs.
- An independent recount that shares no code with the judge gives the same counts (`recount/`). It derives the two ends from what the host read, by the rule at the head of the firmware.
- Before the time stamp the judge was tried on made-up records: two sound ones passed, and four with one fault each were caught (`selftest/selftest.out`).

## What it does not show

- A made chip, another board, host, wiring or temperature.
- An error of the offset scale. The launcher's own edge is the ruler here. The [known-answer test](../board_known_answer_c16c4d8b_20261225) checks that against a second clock.

## Files

`registration/`: the plan, its addition and their time stamps, byte for byte; `registration_check.txt` compares its table of 16 files with the files used. `run1/` to `run5/`: the raw text of every segment (`run_main/seg*/vcp.txt.gz`), the judge's output, the wiring check, the load, flash and current logs. `recount/`: the recount. `tools/`, `selftest/`: the tools as registered. `redactions.tsv`: files in which private paths, addresses and serial numbers were replaced, with their hashes before and after. Left out: the flash backup of the host board and the table `searches.tsv` that the runner writes for its own display.

Again: `python3 evidence/board_k3b_v4_repeat_c16c4d8b_20261225/recount/recount_rep.py evidence/board_k3b_v4_repeat_c16c4d8b_20261225/run1 evidence/board_k3b_v4_repeat_c16c4d8b_20261225/run2 evidence/board_k3b_v4_repeat_c16c4d8b_20261225/run3 evidence/board_k3b_v4_repeat_c16c4d8b_20261225/run4 evidence/board_k3b_v4_repeat_c16c4d8b_20261225/run5`
