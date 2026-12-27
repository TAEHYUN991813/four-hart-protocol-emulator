# Second tests for nine protocols that did not exist

**Of the nine programs, 8 pass all of their second tests; of all 90 second tests, 89 pass.** This is the first run, and it stays the result.

After the judge's decision the author of the tests of `inv_q1` corrected them; they were frozen again and run on the same program. All 12 corrected tests pass.

The question: the author of each program saw the tests that it had to pass, so a program could fit those tests and not its text. For the nine programs that did not meet a second partner on real wires (four of the first round, whose wiring does not fit the bench, and the five fast ones), a new AI agent wrote a second set of tests from the frozen text and the bench alone: not the first tests, not the program, not the circuit, not the results. The coordinator froze them with a time stamp after the round's three checks and ran them once on each program exactly as it was handed in, in simulation on the submitted circuit (`src` `8c316b21`). The rules were written and stamped before any of these tests existed ([rules/RULES.md](rules/RULES.md)).

| Protocol | Second tests | Pass | Planted mistakes noticed (of the first round's three) | Tests of the first round |
|---|---|---|---|---|
| [`inv_n4`](../../heldout/invented/inv_n4/spec.md) | 11 | 11 of 11 | 3 of 3 | 9 |
| [`inv_q1`](../../heldout/invented/inv_q1/spec.md) | 12 | 11 of 12; corrected tests: 12 of 12 | 2 of 3; corrected tests: 2 of 3 | 10 |
| [`inv_ra`](../../heldout/invented/inv_ra/spec.md) | 8 | 8 of 8 | 3 of 3 | 8 |
| [`inv_t3`](../../heldout/invented/inv_t3/spec.md) | 11 | 11 of 11 | 3 of 3 | 11 |
| [`inv_f2`](../../heldout/invented_fast/inv_f2/spec.md) | 8 | 8 of 8 | 2 of 3 | 8 |
| [`inv_f4`](../../heldout/invented_fast/inv_f4/spec.md) | 12 | 12 of 12 | 1 of 3 | 12 |
| [`inv_fm`](../../heldout/invented_fast/inv_fm/spec.md) | 12 | 12 of 12 | 3 of 3 | 9 |
| [`inv_fp`](../../heldout/invented_fast/inv_fp/spec.md) | 8 | 8 of 8 | 3 of 3 | 9 |
| [`inv_fs`](../../heldout/invented_fast/inv_fs/spec.md) | 8 | 8 of 8 | 3 of 3 | 8 |

A planted mistake counts as noticed only when a test fails that passes on the program as handed in. Not counted for this reason, because only a test that fails there too failed: `inv_q1`, `bug1_quiet.pe`.

## Tests that failed, with the judge's decision

- `inv_q1`, `test_inv_q1.t09_new_request_in_open_exchange`: the judge: The test asks for something that the text does not say. The text: “The node begins its reply, with the same s, 150 to 600 us after t0 of the request.” ([judge/inv_q1/t09_new_request_in_open_exchange.md](judge/inv_q1/t09_new_request_in_open_exchange.md))

A judge is a new agent that gets the text, the second tests and the record of the wires, not the first tests or the program. It decides whether the program breaks the text, the test asks for something that the text does not say, or the text can be read both ways. A program is not changed for this result.

## Corrected tests

After the judge's decision the author of the tests of `inv_q1` corrected them; they were frozen again and run on the same program. All 12 corrected tests pass. The first tests failed at `t09_new_request_in_open_exchange`. What the author changed: [corrected/changes_inv_q1.diff](corrected/changes_inv_q1.diff) (node_inv_q1.py, partner_inv_q1.py, test_inv_q1.py). The first result above is not replaced.

## What was not done

- Nothing here ran on real wires; this is simulation only.
- The authors of the second tests are AI agents of the same family as the authors of the programs and of the first tests, and may read a text in the same way.
- The texts were made clearer in the first round at the request of its test authors and reviewers.
- The second tests were not changed to catch more planted mistakes, and no program was changed.

## Files

| File | What |
|---|---|
| `rules/` | the rules, the list of programs as handed in, and their time stamp (byte for byte); `agents.tsv` names the session of each author |
| `frozen/<id>/`, `frozen/SHA256SUMS_frozen_<id>(.ots)` | the second tests as frozen, and their time stamp (byte for byte) |
| `audit/<id>.txt` | every file that the author of the second tests opened, from the record of its session; a FLAG is a place for a person to read |
| `runs/<id>/` | the one run that counts (`first.txt`, `first.log`) and the planted mistakes (`planted.txt`, `planted_<name>.log`) |
| `judge/<id>/` | the judge's decision for each test that failed |
| `corrected/` | the corrected tests as frozen again, with their time stamp (`frozen/`), what changed (`changes_<id>.diff`) and the runs with them (`runs/<id>/`) |
| `results.json` | the numbers of this page |
| `redactions.tsv`, `original_files.sha256` | paths of this PC were replaced; SHA-256 of every file before that |

Run one again (from the top of the repository): `bash evidence/second_tests_8c316b21_20261227/rerun.sh inv_f4`; with the corrected tests: `bash evidence/second_tests_8c316b21_20261227/rerun.sh inv_q1 corrected`
