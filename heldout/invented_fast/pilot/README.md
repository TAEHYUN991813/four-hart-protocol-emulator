# The trial before the draw: Pendula

One protocol went through the whole round before the table, the limits and the instructions were fixed. A value that we made up drew its features, so it is not part of the count. This page says what it was, how it ended and what it changed.

## The protocol

Pendula has one wire each way and no clock. One bit lasts 110 ns. The wire changes at the start of every bit, and once more in the middle for a 0. A node asks, a partner answers, and frames carry an address, a check of 8 bits and a payload mixed with a shift register of 9 stages. The author of the text chose the name and everything that the features leave open.

| Step | Start (KST, 2026-12-26) | Result |
|---|---|---|
| Author of the protocol | 18:52 | a text of about 2,900 words, with two worked examples |
| Author of the tests | 19:13 | ten tests, a model of the partner and a model of the node |
| Reviewer of the tests | 20:34 | no wrong number; one demand that the text did not make, and three gaps that let wrong nodes pass |
| Correction of text and tests, freeze | 22:45 | the text answers six questions; the tests check the wires all the time and let a good exchange follow every wrong frame |
| Author of the firmware | 22:46 | 205 words of program on one hart with its Protocol Block. The first run of all ten tests passed, 14 minutes after the start, and the program was never changed |

The coordinator then ran [`check.sh`](../check.sh) on the program as it was handed in, with the slower simulator: `INVENTED_CHECK inv_f2 PASS 10 of 10`. (Its first start ended at once, because the folder `kit/` was missing in the coordinator's copy; the script now says so.)

The author had planted three errors in copies of the program and had written down before the runs which tests would notice them. The frozen tests noticed all three, in the author's runs and in the coordinator's: ten, one and five tests failed, the ones that the author had named. Two of the five failed for another reason than the author had expected.

## What it changed

- **`limits.md`, point 10.** One sentence was added: the computer may take the bytes of a report late, and then the node keeps them. The test author had asked, and the text had said nothing about it.
- **`kit/PROMPT_test.md`.** It now names four gaps, so that the authors of the five do not leave them open. The review found three: watch who drives each wire during the whole test, make the node give up from every state, and let a good exchange follow every wrong frame. A planted error of the firmware's author showed the fourth: a report reaches the computer later than the event on the wires, so its time alone does not show that the node gave up too early.
- **`kit/PROMPT_spec.md`, `kit/PROMPT_test.md`, `kit/PROMPT_review.md`** now say in words that the notes of this computer and the records of sessions are not to be opened (see below).
- **`check.sh`** stops with a message when `kit/` is missing.
- **`kit/audit_reads6.py`, `kit/collect6.py`.** The two scripts that look at the records after the round knew the folders of the round before. No author sees them.
- The table of features and the tool that draws did not change.

## Where the sessions left their instructions

A script read the records of the four sessions and marked every path outside their folders, and we looked at each mark. No author opened the chip's source or anybody else's program. What did not follow the instructions:

- The author of the protocol opened, as the first step, a page of this computer's notes with working rules for this contest.
- The author of the tests kept two lists in a temporary folder for two minutes, and later looked up earlier commands in the record of the own session.
- The reviewer started some short commands without the given processor core.
- The author of the firmware counted the files in the temporary folder of the test runner and opened none.

## Files

Nothing of the trial is kept here but this page: the five protocols of the round get folders of their own.
