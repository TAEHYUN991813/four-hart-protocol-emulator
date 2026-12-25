# The search with and without the launcher, on the board

The chip finds when its host reads by moving its own reply edge. Our firmware does that with the predictive edge launcher. This run asks whether the launcher is needed: the same search, once with the launcher and once with a program that has no launcher instruction and only counts clocks from the host's earlier clock edge. Both met the same host, an STM32G474 that hides its bit length and its read moment in a sealed envelope until the chip has answered.

**`CMP_JUDGE SAME`: the two firmwares found the window equally well, as predicted.** The registration predicted `SAME` from simulation and says that this outcome speaks against a claim that the launcher is needed.

The circuit is the submitted one (v4, `src/` tree `8c316b21`) as an FPGA emulation on the ZCU104, not a made chip. Plan written 2026-12-25 05:28:25, time stamp 2026-12-25 05:28:34, run 2026-12-25 05:42:07 to 2026-12-25 05:51:42. An English summary of the Korean plan: [registration/SUMMARY_en.md](registration/SUMMARY_en.md).

## Result

| | With the launcher | Without it |
|---|---|---|
| Firmware | `spi_device_pel_auto2.pe` | `spi_device_edge_auto2.pe` |
| Harts | 1 | 2 |
| Program | 274 words | 751 words |
| Hidden settings tried | 5,000 | 5,000 |
| **Wrong answers** | **0** | **0** |
| True envelopes with both ends within 2.5 clocks (50 ns) of the line | 4,672 of 4,672 | 4,721 of 4,721 |
| False envelopes noticed | 328 of 328 | 279 of 279 |
| Chip's record of right and wrong reads differs from the host's | 0 | 0 |
| Unreadable trials | 0 | 0 |
| **Error of the read moment, mean** | **5.62 ns** (standard error 0.06) | **5.38 ns** (standard error 0.05) |
| the same, largest | 27.8 ns | 22.3 ns |
| the same from the early end, mean and largest | 5.82 and 32.2 ns | 7.27 and 32.1 ns |
| Early end minus its line, in clocks of 20 ns (spread) | -1.61 to +0.91 (0.35) | -1.60 to +1.10 (0.43) |
| Late end, the same | -1.03 to +1.39 (0.34) | -0.71 to +1.12 (0.32) |

Difference of the two means, without minus with: -0.24 ns, 95 % interval -0.39 to -0.09 ns. That interval holds the scatter from trial to trial but not that of the two constants, which every block sets anew from 64 open settings; the plan therefore counts means within 1.0 ns as the same.

The verdict uses the late end only, as registered. From the early end the mean error without the launcher is 1.45 ns larger: there the launcher is the more exact one.

Predicted in the plan, and measured:

| | Predicted with | Measured with | Predicted without | Measured without |
|---|---|---|---|---|
| mean error of the read moment [ns] | 5.4 to 6.1 | 5.62 | 5.2 to 6.3 | 5.38 |
| largest error [ns] | 25 to 36 | 27.8 | 25 to 40 | 22.3 |
| end farthest from its line [clock] | 1.3 to 2.0 | 1.61 | 1.3 to 2.2 | 1.60 |
| spread of the early end [clock] | 0.3 to 0.4 | 0.35 | 0.4 to 0.5 | 0.43 |
| constant of the early end [clock] | -0.6 ± 0.3 | -0.65 to -0.59 | -0.6 ± 0.5 | -0.59 to -0.49 |
| constant of the late end [clock] | -5.9 ± 0.3 | -5.97 to -5.91 | -5.5 ± 0.5 | -5.52 to -5.50 |

Outside its predicted range: largest error without the launcher, 22.3 against 25 to 40 (below it).

Block by block:

| Block | Firmware | Constants, early and late end [clock] | Wrong | Mean error [ns] |
|---|---|---|---|---|
| 1 | with | -0.59, -5.96 | 0 of 1,250 | 5.68 |
| 2 | without | -0.57, -5.52 | 0 of 1,250 | 5.44 |
| 3 | without | -0.59, -5.50 | 0 of 1,250 | 5.41 |
| 4 | with | -0.62, -5.96 | 0 of 1,250 | 5.50 |
| 5 | with | -0.65, -5.91 | 0 of 1,250 | 5.74 |
| 6 | without | -0.49, -5.50 | 0 of 1,250 | 5.43 |
| 7 | without | -0.59, -5.50 | 0 of 1,250 | 5.24 |
| 8 | with | -0.60, -5.97 | 0 of 1,250 | 5.56 |

## How it ran

- Order: with, without, without, with, with, without, without, with; 1,250 hidden settings each. A slow drift hits both alike.
- Every block loaded its firmware anew, measured 64 open settings to fix the two constants, wrote them down, and only then began the hidden trials.
- A trial: the host draws a bit length from 128 to 256 ticks of 6.94 ns (0.56 to 1.1 MHz) and a read moment, sends the SHA-256 of both, the chip searches, the PC writes down the guess, and only then the envelope opens. One envelope in 16 holds a setting that was not used.
- Host firmware, bit, wiring and the rules of a trial are those of the [first known-answer test](../board_known_answer_c16c4d8b_20261225).

## Checks

- The judge was run again on the raw text for this folder and gave the same output (`run/judge_rerun.txt`).
- An independent recount that shares no code with the judge gives the same counts and means (`recount/`).
- Before the time stamp the judge was tried on thirteen made-up records with known faults (`selftest/result_20261225.txt`: CMP_SELFTEST PASS). The plan tells which three of the first twelve did not behave as expected and why.

## What it does not show

- Bits shorter than 44 clocks or longer than 89: there the two differ in [simulation](../sim_without_launcher_20261225) only.
- A host whose clock is uneven. The G474 makes its clock with a timer.
- Another board, host, wiring or temperature, or a made chip.
- What a PIO or another device can do. The program without the launcher is ours, for this chip.

## Files

`registration/`: the plan and its time stamp, byte for byte; `registration_check.txt` compares its table of 22 files with the files used. `run/`: raw text of every block (`run_<block>_<L with, E without>/vcp.txt.gz`), logs, currents, the judge's output. `tools/`: runner, judge, host program, both firmwares. `original_files.sha256`: every file before private strings (paths, addresses, serial numbers) were replaced; `redactions.tsv` lists those replacements. The flash backup of the G474 is not here.
