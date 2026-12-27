# board_fast_wires_dev_c16c4d8b_20261227

**Three fast protocols could not be tested over real wires on this bench.** We tried `inv_f2`, `inv_fs` and `inv_fp`, three of the [five faster protocols that did not exist](../../heldout/invented_fast/README.md) when the circuit was fixed. What the chip received was right in all 15 replays. What it sent reached the other side outside the limits in all 15.

These are development runs of 2026-12-27, not a registered test. No limit was changed. The result says something about the bench, and nothing for or against the chip's programs. The chip was the submitted design in an FPGA, not silicon.

## What ran

An STM32G474 microcontroller played the examples that are printed in the three texts, bit by bit, and recorded the chip's answers. Each set of examples ran five times. The recorder counts in steps of 5.9 ns.

This is less than a test against a partner. Partner programs for `inv_f2` and `inv_fs` had been written, but they never met the chip. We stopped before that.

| Protocol | What the chip reported of the frames it received | What the microcontroller heard of the chip |
|---|---|---|
| `inv_f2` | right in 5 of 5 | outside the limits in 5 of 5 |
| `inv_fs` | right in 5 of 5 | outside the limits in 5 of 5 |
| `inv_fp` | right in 5 of 5 | outside the limits in 5 of 5 |

In `inv_fs` three pin numbers of the chip's program were changed to fit the wires. The other two programs ran as handed in.

## Why

The chip's signal rises too late. Medians, with the range in brackets:

| Protocol, wire | Falls, ns | Rises, ns | The text allows, ns |
|---|---|---|---|
| `inv_f2`, W1 | -11 (-17 to 0) | +56 (46 to 65) | -15 to +15 |
| `inv_fp`, W0 | -3 (-9 to 6) | +38 (29 to 50) | -15 to +15 |
| `inv_fp`, W1 | +3 (-9 to 21) | +74 (65 to 79) | -15 to +15 |
| `inv_fs`, W1 | 131 (119 to 149) | 202 (187 to 226) | 40 to 125 |

For `inv_f2` and `inv_fp` the times count from the first fall of the answer, for `inv_fs` from the rise of the clock before the change.

- **A rise comes 41 to 71 ns later than a fall.** For `inv_f2` and `inv_fp` no other choice of time 0 helps: the changes of each wire spread over 59 to 88 ns, and the limits leave 30.
- **In `inv_f2` most short pulses vanish.** Of 745 times that W1 should go high, the microcontroller saw 225.
- **In `inv_fs` the falls are late as well.** In simulation the chip changes this wire 74 to 97 ns after the clock. We did not measure where the rest comes from. Read at the falling edge of the clock, as the text says, 310 of 2,000 bits were wrong.

**It is not the recorder, as far as we can tell.** On W0 the same recorder also hears the microcontroller's own signal, and each of those changes was at most one step off. A [check](run/03_logs/loop.txt) without the chip passed just before the replays. On W1 that check covered the distance between changes, not their absolute time, so the times on W1 may all be shifted by the same small amount. The gap between falls and rises does not depend on that.

**What we assume, but did not measure:** the FPGA's output pins were weakened when the board was damaged on 2026-12-22 or before. [Another measurement](../board_pin_drive_c16c4d8b_20261226/summary.md) found pins of this board that pull a line down properly but raise it to about 1.4 V only. It included the pin of W0, not the one of W1. In this run no voltage was measured.

Swapping the wires does not help: the chip can drive only W0 and W1 on this bench, and both rise too late. The slower protocols [passed on the same wires](../board_invented_c16c4d8b_20261227/README.md), because their bits last 800 ns or longer.

## The runs before

The table above is from the fifth start. The first four ended before the chip was asked anything, because of mistakes in our own test programs:

| Began | What stopped it | What was changed |
|---|---|---|
| 22:11 | The check without the chip failed: no wire came back from its first change | The timer gets time to load its first value |
| 22:16 | The same check: 1 of 100 random frames wrong, right after a part that overloads the recorder on purpose | The frames are now also sent before the overload, and that part is judged |
| 22:18 | The same check: one change on W1 not counted | The test wave stops before the changes are counted |
| 22:21 | The check passed. The player of the examples began with the wrong pins, and a safety check refused it | The player begins with the pins of its protocol |

## Files

| File | What |
|---|---|
| `run/judge.txt` | the verdict, `INV_JUDGE FAIL rows=15`. A row fails as a whole, so its `right=0` does not mean that the chip read nothing |
| `run/run_main/` | for each replay the signals sent, the expected answer and the logs of both sides |
| `recount.txt` | the numbers of this page, made by `python3 tools/recount.py run`, a second count that does not use the judge's code |
| `tools_run/` | the programs of the run. `python3 tools_run/judge_inv.py tools_run/plan_replay.tsv run` gives `run/judge.txt` again |
| `development/` | the results of the four earlier starts, with the two source files that changed |
| `simulation/replays.txt` | the same examples in simulation, before the board |
| `redactions.tsv`, `original_files.sha256` | where addresses, paths and serial numbers were taken out, and the hashes of all original files |
| `bitstream.sha256` | the bit, which is not copied |

In `inv_fp` the judge also counts one change too many on W1. That is the end of the microcontroller's own frame and not a mistake of the chip. Without it all five replays still fail, because every rise is too late.
