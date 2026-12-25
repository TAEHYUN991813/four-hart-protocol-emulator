# Protocols that did not exist when the circuit was frozen

The brief asks for a chip that can take new protocols after it is made. This folder asks that question directly: twelve protocols are put together by a public lottery, written down by an author who has not seen the chip, and then run on the circuit as it was frozen. The authors are AI agents, each in a session of its own ([rules](rules.md)).

**Status: registered. The features were drawn from the public random value of 2026-12-25 22:00 UTC. There is no result yet.** All twelve outcomes will be added here, whatever they are.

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
| `SHA256SUMS` | the hashes of the registered files: every file here but `draw.json` and this page, which gets the results. Its OpenTimestamps proof shows that they existed before the draw |

## Results

<!-- results -->
None yet. The features are drawn ([`draw.json`](draw.json)), and the authors are writing the protocols, the tests and then the firmware.
<!-- /results -->

## The lottery

```sh
python3 heldout/invented/draw_features.py selftest
python3 heldout/invented/draw_features.py verify heldout/invented/draw.json
```

The first line tests the lottery itself and ends in `SELFTEST PASS`. The second draws the features again from the random value in the record, compares them and ends in `VERIFY PASS`. For each way to wire a bus there are between 12,150 and 327,600 sets of features, so no firmware could be written for the drawn ones before the draw. The features themselves are ones that real buses use; what is new is how they come together, and every number that the author of a protocol then picks.

## Practice

Before the registration the whole path was tried on two protocols from a draw with a made-up value (the SHA-256 of the text `dry run of the kit, not a beacon value`). Both were written down and got their tests; one of them also got a review and a firmware. They are not part of the round and are not counted. The instructions were corrected where the practice showed a gap: for example, the author of the tests now corrects them after the review.
