# Protocols that did not exist when the circuit was frozen

The brief asks for a chip that can take new protocols after it is made. This folder asks that question directly: twelve protocols are put together by a public lottery, written down by an author who has not seen the chip, and then run on the circuit as it was frozen. The authors are AI agents, each in a session of its own ([rules](rules.md)).

**Status: done.** The features were drawn from the random value of 2026-12-25 22:00 UTC ([`draw.json`](draw.json)). All 12 pass every test that was fixed before the firmware was written. At the first run of all tests, eleven of the 12 passed them all. Of 36 faults that the authors of the firmware planted in it on purpose, the tests noticed 36. All twelve outcomes are below.

## Results

<!-- results -->
| Protocol | What the lottery drew | Firmware | First run of all tests | Final run | Planted errors noticed |
|---|---|---|---|---|---|
| [`inv_w1`](inv_w1/spec.md) | One open-drain wire, 26 us a bit. Equal bytes sent as a count; two senders may start together | [307 words](inv_w1/inv_w1.pe), 2 harts | 14 of 14, 40 min | 14 of 14 | 3 of 3 |
| [Slowtail](inv_w2/spec.md) (`inv_w2`) | One wire each way, 800 ns a bit. A time stamp in each frame; the payload at another speed | [323 words](inv_w2/inv_w2.pe), 2 harts | 8 of 8, 38 min | 8 of 8 | 3 of 3 |
| [`inv_cd`](inv_cd/spec.md) | A clock and one data wire for both directions, 400 kHz. A faulty frame on command; a scrambled payload | [191 words](inv_cd/inv_cd.pe), 1 hart | 14 of 14, 29 min | 14 of 14 | 3 of 3 |
| [`inv_od`](inv_od/spec.md) | Open-drain clock and data, 400 kHz. A faulty frame on command; equal bytes sent as a count | [306 words](inv_od/inv_od.pe), 2 harts | 11 of 11, 68 min | 11 of 11 | 3 of 3 |
| [`inv_fd`](inv_fd/spec.md) | A clock, a select and a data wire each way, 625 kHz. An answer inside a time window; addresses and groups | [219 words](inv_fd/inv_fd.pe), 2 harts | 14 of 14, 32 min | 14 of 14 | 3 of 3 |
| [`inv_dp`](inv_dp/spec.md) | Two wires with opposite levels, 26 us a bit. An urgent byte inside a running frame; the speed learned from a preamble | [423 words](inv_dp/inv_dp.pe), 3 harts | 1 of 14, 21 min; all after 54 min | 14 of 14 | 3 of 3 |
| [`inv_ds`](inv_ds/spec.md) | Data and strobe, a pair each way, 1.6 us a bit. An answer inside a time window; equal bytes sent as a count | [242 words](inv_ds/inv_ds.pe), 1 hart | 14 of 14, 94 min (*) | 14 of 14 | 3 of 3 |
| [Tessel-4](inv_n4/spec.md) (`inv_n4`) | A clock and four data wires, 100 kHz. The payload in another order; numbered frames, sent again if lost | [122 words](inv_n4/inv_n4.pe), 1 hart | 9 of 9, 27 min | 9 of 9 | 3 of 3 |
| [FourDrop](inv_q1/spec.md) (`inv_q1`) | Four pulse wires and an acknowledge, no clock, 2 us a symbol or more. Numbered frames, sent again if lost; the payload in another order | [429 words](inv_q1/inv_q1.pe), 2 harts | 10 of 10, 29 min | 10 of 10 | 3 of 3 |
| [`inv_ra`](inv_ra/spec.md) | Four data wires, a request and an acknowledge, 1 us a symbol or more. Numbered frames, sent again if lost; a faulty frame on command | [488 words](inv_ra/inv_ra.pe), 2 harts | 8 of 8, 45 min (*) | 8 of 8 | 3 of 3 |
| [SlotCall](inv_t3/spec.md) (`inv_t3`) | A clock, a frame wire and a data wire each way, 625 kHz. Signs of life in idle time; numbered frames, sent again if lost | [373 words](inv_t3/inv_t3.pe), 2 harts | 11 of 11, 32 min (*) | 11 of 11 | 3 of 3 |
| [Longburst](inv_cb/spec.md) (`inv_cb`) | Bursts of a carrier, one wire each way, 36 kHz. A time stamp in each frame; a faulty frame on command | [333 words](inv_cb/inv_cb.pe), 2 harts | 3 of 3, 83 min | 3 of 3 | 3 of 3 |

- **First run**: the first run of all frozen tests that the author of the firmware let go to its end, with the minutes from the moment the author got the folder to the end of that run. The log is `first_run.log` in the folder of each protocol.
- **(*)** The author had stopped an earlier run by hand, because the processor core was busy. Every test that had ended by then had passed: 3 in `inv_ds`, 1 in `inv_ra`, 1 in `inv_t3`. In `inv_t3` the program was changed between the two runs.
- **Final run**: [`check.sh`](check.sh) on the files as handed in, started by the coordinator; its output is `judge.log`. Two of these runs (`inv_w2`, `inv_ds`) were broken off without a result when their computer stopped, and were started again on another one.
- **Planted errors**: each author put errors into copies of the own firmware (`bugs/`) and wrote down before the run which test would notice each one. Those of `inv_cb` ran beside the final run, not after it, because its tests take hours.

**Passing all tests is not the same as being right in every case.** The authors looked for the limits of their own programs and wrote them into `notes.md`. In three of them a rule of the specification is broken where no frozen test looks. The programs stay as they were handed in; a repaired version stands beside each:

- `inv_ds`, rule 5.1: if the computer leaves the last bytes of a report unread for more than about 1 ms, the next request starts before the computer has the report. This is a limit of the chip: a program cannot see that the queue to the computer is empty. [Repaired version](inv_ds/repair/repair.md): with a wire from `uo[1]` to `ui[3]` it passes two new tests of this rule, which the first program fails with the same wire, and without the wire all 14 tests of the round. The wire was only simulated.
- `inv_od`, section 7.3: the text says that the chip keeps under 64 bytes beside the running frame, and the program keeps up to 255 bytes of reports. [Repaired version](inv_od/repair/repair.md): it passes a new test of this rule, which the first program fails, and all 11 tests of the round.
- `inv_q1`: an acknowledge wire that is released between about 445.5 and 450 us after the start of a request is reported as a fault, though the text still allows a reply. [Repaired version](inv_q1/repair/repair.md): it passes a new test of this rule, which the first program fails, and all 10 tests of the round.

All twelve run in simulation, on the source of the submitted circuit. Where the authors left the working rules is in [`slips.md`](slips.md). The table is made by [`collect_results.py`](collect_results.py), a corrected copy of the registered tool; its first lines say what was corrected.
<!-- /results -->

**On the FPGA.** The firmware of the 12 was also run in an FPGA emulation of the submitted circuit (bit `8ead8296`), with the inputs that each frozen test gave the chip in simulation. 121 of the 130 tests gave the outputs of their simulation in two runs. The other 9 were not replayed, because their recordings need more than the 262,144 lines that the table of the replayer has: `inv_cb` example_1 (850,309), longest_request (1,769,113), too_long_request (2,141,308); `inv_dp` longest_frames (299,761), random_frames (285,419); `inv_w1` t06_random_frames (281,337), t14_stuck_wire (591,350); `inv_w2` random (493,006), wrong_length_and_low_end (356,197). The replay plays recorded inputs into the circuit, so the other side cannot react to what the chip sends; whether the outputs follow the specification is decided by the tests above ([board replay](../../evidence/board_invented_8ead8296_20261227/README.md), [`inv_w2`](../../evidence/board_fast_second_8ead8296_20261227/README.md)).

## Make up one yourself

The folder [`docs/your_protocol`](../../docs/your_protocol/README.md) has a short form of this path for a protocol of your own: you write the text, your coding agent writes the tests and the program, and one command gives the verdict.

## Second tests

Four of these programs did not run over wires (their wiring does not fit the bench). For them a new agent wrote second tests from the frozen text and the bench alone, and they ran once on the program as handed in.

| Protocol | Second tests passed | Planted mistakes noticed | Failed tests |
|---|---|---|---|
| `inv_n4` | 11 of 11 | 3 of 3 | - |
| `inv_q1` | 11 of 12 | 2 of 3; corrected tests: 2 of 3 | `t09_new_request_in_open_exchange`: judge: The test asks for something that the text does not say. Corrected and frozen again: all 12 pass on the same program |
| `inv_ra` | 8 of 8 | 3 of 3 | - |
| `inv_t3` | 11 of 11 | 3 of 3 | - |

With the five [faster protocols](../invented_fast/README.md), which got second tests too, 89 of 90 tests passed at the first run, and they noticed 23 of 27 planted mistakes ([what this means](../../docs/flexibility.md), [record](../../evidence/second_tests_8c316b21_20261227/README.md)).

## Eight of them on real wires

After these results three other authors, again AI agents, wrote the other side of eight protocols for a microcontroller. They had the texts and the wiring, but not the chip's programs or tests. After the first runs on the board we made some waits of the other side longer. On real wires 4,000 of 4,000 exchanges were right, 928 of them with a mistake made on purpose ([how, with a table](../../docs/board/README.md#protocols-that-did-not-exist-on-real-wires)). The programs of the chip are the ones above, unchanged; in `inv_fd` only the pin numbers differ.

## Run one again

```sh
pip install -r test/requirements.txt    # cocotb 2.0.1
heldout/invented/check.sh inv_cd        # Icarus Verilog, as in the runs that count: over an hour
# the same with Verilator 5.036 or newer: a few minutes
SIM=verilator FST= EXTRA_ARGS="--timing -O3 -Wno-fatal -Wno-lint -Wno-style" \
  heldout/invented/check.sh inv_cd
heldout/invented/check.sh inv_cd null   # a chip that only halts: every test must fail
```

Each run ends in a line like `INVENTED_CHECK inv_cd PASS 14 of 14`. A [workflow](../../.github/workflows/invented.yaml) runs all twelve and their controls on GitHub, with Verilator, whenever these files change. It also runs the [five faster ones](../invented_fast/README.md) and the second tests.

## What was fixed before the draw

| File | What it fixes |
|---|---|
| [`features.tsv`](features.tsv) | the table of features: twelve ways to wire a bus, and for each of them the speeds, codes, checks and special features that can go with it |
| [`draw_features.py`](draw_features.py) | the lottery. It turns the random value into the features of the twelve protocols, and anybody can run it again |
| [`limits.md`](limits.md) | all that the author of a protocol is told about the chip |
| [`rules.md`](rules.md) | who does what, who sees what, in which order, and what counts as a pass |
| [`kit/`](kit) | the instructions that the four kinds of authors get, and the scripts that make their folders, freeze the tests and draw the features |
| [`check.sh`](check.sh) | the run that decides: the frozen tests of one protocol on the circuit in `src/` |
| [`commitment.json`](commitment.json) | the hashes of the table and of the tool, and the round of the random beacon (drand) |
| [`draw.json`](draw.json) | the draw: the signed random value and the features that it gave each of the twelve protocols. Added after the draw |
| `SHA256SUMS` | the hashes of the registered files: the ones of this table but `draw.json`. Its OpenTimestamps proof shows that they existed before the draw |

## The lottery

```sh
python3 heldout/invented/draw_features.py selftest
python3 heldout/invented/draw_features.py verify heldout/invented/draw.json
```

The first line tests the lottery itself and ends in `SELFTEST PASS`. The second draws the features again from the random value in the record, compares them and ends in `VERIFY PASS`. For each way to wire a bus there are between 12,150 and 327,600 sets of features, so no firmware could be written for the drawn ones before the draw. The features themselves are ones that real buses use; what is new is how they come together, and every number that the author of a protocol then picks.

## Practice

Before the registration the whole path was tried on two protocols from a draw with a made-up value (the SHA-256 of the text `dry run of the kit, not a beacon value`). Both were written down and got their tests; one of them also got a review and a firmware. They are not part of the round and are not counted. The instructions were corrected where the practice showed a gap: for example, the author of the tests now corrects them after the review.
