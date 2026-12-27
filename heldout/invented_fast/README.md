# Fast protocols that did not exist when the circuit was frozen

The [round before this one](../invented/README.md) drew twelve protocols by a public lottery and ran them all, but their bits lasted 800 ns or longer. A program can make such bits itself, one pin change after the other. This round draws five protocols that are too fast for that: one bit lasts 110 to 210 ns, or a clock has a period of 80 to 340 ns. The bits have to come from the chip's [Protocol Block](../../docs/pblock.md), and the question is whether its settings reach a protocol that nobody had in mind.

**Status: done.** The features were drawn from the random value of 2026-12-26 20:00 UTC ([`draw.json`](draw.json)). All five pass every test that was fixed before the firmware was written. Of 15 errors that the authors planted on purpose in the five programs, the tests noticed 14. All five outcomes are below. They ran in simulation, on the circuit that was entered.

| File | What it fixes |
|---|---|
| [`features.tsv`](features.tsv) | the table of features: five ways to wire a bus, and for each of them the speeds, codes, checks and special features that can go with it |
| [`draw_features.py`](draw_features.py) | the lottery. It turns the random value into the features of the five protocols, and anybody can run it again |
| [`limits.md`](limits.md) | all that the author of a protocol is told about the chip |
| [`rules.md`](rules.md) | who does what, who sees what, in which order, and what counts as a pass |
| [`kit/`](kit) | the instructions that the four kinds of authors get, and the scripts that make their folders, freeze the tests and draw the features |
| [`check.sh`](check.sh) | the run that decides: the frozen tests of one protocol on the circuit in `src/` |
| [`pilot/`](pilot) | one protocol from a made-up value, tried before the registration. It is not counted |
| [`commitment.json`](commitment.json) | the hashes of the table and of the tool, and the round of the random beacon (drand) |
| `draw.json` | the draw: the signed random value and the features that it gave each of the five protocols. Added after the draw |
| `SHA256SUMS` | the hashes of the registered files: every file here but `draw.json`, this page, the page of the trial and what the protocols add. Its OpenTimestamps proof shows that they existed before the draw |

## Results

<!-- results -->
| Protocol | What the lottery drew | Firmware | First run of all tests | Final run | Planted errors noticed |
|---|---|---|---|---|---|
| [`inv_f2`](inv_f2/spec.md) | One wire each way, no clock; 130 ns a bit, Manchester. Signs of life in idle time; addresses and groups | [376 words](inv_f2/inv_f2.pe), 2 harts | 7 of 8, 21 min; all after 28 min | 8 of 8 | 3 of 3 |
| [`inv_fp`](inv_fp/spec.md) | Two wires with opposite levels, no clock; 150 ns a bit, plain levels. Numbered frames, sent again if lost; an answer inside a time window | [359 words](inv_fp/inv_fp.pe), 3 harts | 9 of 9, 26 min | 9 of 9 | 3 of 3 |
| [`inv_fm`](inv_fm/spec.md) | A clock, a select and a data wire each way; the chip drives the clock; a clock of 120 ns, read at the falling edge. Signs of life in idle time; a scrambled payload | [174 words](inv_fm/inv_fm.pe), 1 hart | 0 of 9, 6 min; all after 10 min | 9 of 9 | 3 of 3 |
| [`inv_fs`](inv_fs/spec.md) | A clock, a select and a data wire each way; the partner drives the clock; a clock of 340 ns, read at the falling edge. Signs of life in idle time; numbered frames, sent again if lost | [339 words](inv_fs/inv_fs.pe), 3 harts | 8 of 8, 46 min | 8 of 8 | 3 of 3 |
| [`inv_f4`](inv_f4/spec.md) | A clock, a frame wire and four data wires; a clock of 140 ns, read at the falling edge. Numbered frames, sent again if lost; a time stamp in each frame | [149 words](inv_f4/inv_f4.pe), 2 harts | 12 of 12, 14 min | 12 of 12 | 2 of 3 |

- **First run**: the first run of all frozen tests that the author of the firmware let go to its end, with the minutes from the moment the author got the folder to the end of that run. The log is `first_run.log` in the folder of each protocol.
- **Final run**: [`check.sh`](check.sh) on the files as handed in, started by the coordinator; its output is `judge.log`.
- **Planted errors**: each author put errors into copies of the own firmware (`bugs/`) and wrote down before the run which test would notice each one.
- **Tool**: the table is made by [`collect_fast.py`](collect_fast.py), a corrected copy of the registered `kit/collect6.py`; its first lines say what was corrected.
<!-- /results -->

**On the FPGA.** The recorded inputs of 39 of the 46 tests were played into an FPGA copy of the submitted circuit. All 39 gave the outputs of their simulation, in two runs ([record](../../evidence/board_fast_second_8ead8296_20261227/README.md)). This was a second registration. In the first run 37 of 39 had done so, and 8 of 39 input controls missed their prediction. The causes were in our own tools, not in the circuit. One tool rounded a moment just before a clock edge up, another one down. And where chip and test drive one wire at once, the bench for the controls showed another value than the FPGA. One of our checks had found the two tests before that run, and our script did not look at it ([what went wrong](../../evidence/board_fast_first_8ead8296_20261227/README.md)). We corrected the tools; the circuit, the programs and the frozen tests stayed the same. The other 7 tests cannot be played this way, because the replayer changes its outputs once per clock and the Protocol Block samples twice.

**Over wires.** We also tried `inv_f2`, `inv_fs` and `inv_fp` over real wires against a microcontroller, and this bench cannot carry them ([record](../../evidence/board_fast_wires_dev_c16c4d8b_20261227/README.md)). In development runs, not a registered test, the examples of the three texts were replayed. What the chip received was right in 15 of 15 replays, but what it sent arrived outside the limits in 15 of 15, because its rising edges arrive 41 to 71 ns later than its falling ones; in `inv_fs` the falls are late as well. We assume that damage to the board weakened these pins, but we have not measured it.

## Second tests

A new agent wrote second tests for each of the five from the frozen text and the bench alone, without the first tests or the program; they were frozen and run once on the program as handed in.

| Protocol | Second tests passed | Planted mistakes noticed | Failed tests |
|---|---|---|---|
| `inv_f2` | 8 of 8 | 2 of 3 | - |
| `inv_f4` | 12 of 12 | 1 of 3 | - |
| `inv_fm` | 12 of 12 | 3 of 3 | - |
| `inv_fp` | 8 of 8 | 3 of 3 | - |
| `inv_fs` | 8 of 8 | 3 of 3 | - |

The record: [second tests](../../evidence/second_tests_8c316b21_20261227/README.md).

A [workflow](../../.github/workflows/invented.yaml) runs all five and their controls on GitHub, with a second simulator, Verilator, whenever these files change.

## What the frozen tests do not see

Each author wrote down what the program does not do (`notes.md` in each folder). In three places a program breaks a sentence of its text, and no frozen test reaches the place:

- [`inv_fp`](inv_fp/notes.md): both wires low for 5 us or less must have no effect. After such a low the program needs 3 us of rest. A request that comes earlier gets no answer and no report. The tests leave more than 100 us there.
- [`inv_f2`](inv_f2/notes.md): the text draws a line at 165 ns between two kinds of change on the wire. Between 160 and 170 ns the program decides by the phase of its clock. In a frame that the text allows, no change comes that late.
- [`inv_fs`](inv_fs/notes.md): reports must come in the order of their causes. A wrong header that ends in the first 0.8 us after the partner was declared missing is reported before that, not after it. The author read this from the program; no test shows it.

One margin is thin. In `inv_fs` the text allows 125 ns from the fall of the select wire until the chip drives its answer wire. The program does it after 100 to 120 ns. The simulation has no delays of gates and pads, so a real chip could be too late.

One planted mistake passes all frozen tests: `count_torn` in [`inv_f4`](inv_f4/notes.md), a counter that is read in two halves. The author's own test finds it.

## The lottery

```sh
python3 heldout/invented_fast/draw_features.py selftest
python3 heldout/invented_fast/draw_features.py verify heldout/invented_fast/draw.json
```

The first line tests the lottery itself and ends in `SELFTEST PASS`. The second draws the features again from the random value in the record, compares them and ends in `VERIFY PASS`. For each way to wire a bus there are between 7,776 and 108,864 sets of features, so no firmware could be written for the drawn ones before the draw.

## What this round can and cannot show

The rows of the table are things that the documents of the chip say it can do; a rate or a code that they rule out is not in it. The round tests whether they also hold together, in combinations that the lottery makes, for an author who has only the documents. It runs in simulation. The chip's clock is 50 MHz: an edge of the chip lies on a grid of 10 ns, and the protocols allow it to be up to 15 ns off.
