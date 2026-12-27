# Fast protocols that did not exist when the circuit was frozen

The [round before this one](../invented/README.md) drew twelve protocols by a public lottery and ran them all, but their bits lasted 800 ns or longer. A program can make such bits itself, one pin change after the other. This round draws five protocols that are too fast for that: one bit lasts 110 to 210 ns, or a clock has a period of 80 to 340 ns. The bits have to come from the chip's [Protocol Block](../../docs/pblock.md), and the question is whether its settings reach a protocol that nobody had in mind.

**Status: registered. The features were drawn from the public random value of 2026-12-26 20:00 UTC, drand round 6762806 ([`draw.json`](draw.json)). There is no published result yet.** All five outcomes will be added here, whatever they are.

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
None published yet.
<!-- /results -->

## The lottery

```sh
python3 heldout/invented_fast/draw_features.py selftest
python3 heldout/invented_fast/draw_features.py verify heldout/invented_fast/draw.json
```

The first line tests the lottery itself and ends in `SELFTEST PASS`. The second draws the features again from the random value in the record, compares them and ends in `VERIFY PASS`. For each way to wire a bus there are between 7,776 and 108,864 sets of features, so no firmware could be written for the drawn ones before the draw.

## What this round can and cannot show

The rows of the table are things that the documents of the chip say it can do; a rate or a code that they rule out is not in it. The round tests whether they also hold together, in combinations that the lottery makes, for an author who has only the documents. It runs in simulation. The chip's clock is 50 MHz: an edge of the chip lies on a grid of 10 ns, and the protocols allow it to be up to 15 ns off.
