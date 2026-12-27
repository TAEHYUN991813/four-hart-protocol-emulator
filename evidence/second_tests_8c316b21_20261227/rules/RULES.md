# Second tests for nine of the protocols that did not exist

Written on 2026-12-27 at 12:55:30 (KST), before any of these tests exists. The time stamp of this file and of the list of programs is in `SHA256SUMS_rules` and its `.ots`.

## The question

The author of each program saw the tests that the program had to pass. So a program could fit the tests and not the text. Eight of the 17 programs have met a second test since: other agents wrote the other side for a microcontroller from the texts alone, and the two sides met on real wires. The other nine have not: `inv_n4`, `inv_q1`, `inv_ra`, `inv_t3` of the first round, because their wires do not fit the wires on the bench, and the five fast ones, `inv_f2`, `inv_f4`, `inv_fm`, `inv_fp`, `inv_fs`, because the microcontroller is too slow for them. For these nine, somebody new writes a second set of tests in simulation.

## Who does what

All of them are AI agents of the same family as in the two rounds, each in a session of its own.

1. **Author of the second tests**, one for each protocol. Gets the final text of the protocol (`spec.md`, the one that was frozen) and the bench of its round (`kit/`), and nothing else: not the first tests, not the review, not the questions of the first author, not the program, not the circuit, not the result of the first round. Writes a model of the partner, a model of the node, and eight to fourteen tests.
2. **The coordinator** freezes the tests by a time stamp after the three checks of the round: the two models talk to each other without the chip; the model of the node passes every test in the place of the chip; an empty program fails every test. Then the coordinator runs them once on the program exactly as it was handed in (`programs.sha256`), with Icarus Verilog on the frozen circuit (`src` `8c316b21`).
3. **Judge**, for each test that fails: a new agent that gets the text, the second tests and the record of the wires. It does not get the first tests or the program's source. It decides, with the statement of the text: the program breaks the text, or the test asks for something that the text does not say, or the text can be read in both ways.

## What counts

- The first run on the frozen second tests is the result, and it is given first: how many of the nine programs pass all of their second tests, and how many of all second tests pass.
- Every test that fails is listed with the decision of the judge. A program is not changed for this result. If a repaired program exists later, it is published beside the old one with its own result.
- If the judge finds that a test was wrong, the corrected test is frozen again and run again, and both results are published.
- The planted mistakes of the first round (three for each program) are run against the second tests as well. How many of them the second tests notice is published, whatever the number is. The second tests are not changed to catch more.
- All nine results are published, whatever they are.
- If a session breaks off for a reason outside the task, another one goes on with its files, and the notes say so.

## What this does not show

The authors of the second tests belong to the same family of AI models as the others and may share habits of reading. The texts were made clearer in the first round at the request of their first test authors and reviewers, so they are easier to read than a first version. Nothing here runs on real wires.
