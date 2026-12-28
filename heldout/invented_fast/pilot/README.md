# The trial before the draw: Pendula

One protocol went through the whole round before the table, the limits and the instructions were fixed. A value that we made up drew its features, so it is not part of the count. This page says what it was, how it ended and what it changed.

## The protocol

Pendula has one wire each way and no clock. One bit lasts 110 ns. The wire changes at the start of every bit, and once more in the middle for a 0. A node asks, a partner answers, and frames carry an address, a check of 8 bits and a payload mixed with a shift register of 9 stages. The author of the text chose the name and everything that the features leave open.

| Step | Start (KST, 2026-12-26) | Result |
|---|---|---|
| Author of the protocol | 18:52 | a text of about 2,900 words, with two worked examples |
| Author of the tests | 19:13 | ten tests, a model of the partner and a model of the node |
| Reviewer of the tests | 20:34 | no wrong number; its remarks on the tests went into the next step |
| Changes to text and tests, freeze | 22:45 | the text answers six questions; the tests check the wires all the time and let a good exchange follow every wrong frame |
| Author of the firmware | 22:46 | 205 words of program on one hart with its Protocol Block. The first run of all ten tests passed, 14 minutes after the start, and the program was never changed |

The coordinator then ran [`check.sh`](../check.sh) on the program as it was handed in, with the slower simulator: `INVENTED_CHECK inv_f2 PASS 10 of 10`.

The author had planted three errors in copies of the program and had written down before the runs which tests would notice them. The frozen tests noticed all three, in the author's runs and in the coordinator's: ten, one and five tests failed, the ones that the author had named.

## What it changed

- **`limits.md`, point 10.** One sentence was added: the computer may take the bytes of a report late, and then the node keeps them.
- **`kit/PROMPT_test.md`.** It asks the authors of the tests to watch who drives each wire during the whole test, to make the node give up from every state, to let a good exchange follow every wrong frame, and to allow for a report that reaches the computer later than the event on the wires.
- **`kit/PROMPT_spec.md`, `kit/PROMPT_test.md`, `kit/PROMPT_review.md`** say in words that the notes of this computer and the records of sessions are not to be opened.
- The table of features and the tool that draws did not change.

## What the sessions read

A script read the records of the four sessions and marked every path outside their folders, and we looked at each mark. No author opened the chip's source or anybody else's program. What they opened outside their folders was a page of working rules on this computer, temporary files, and the record of the own session.

## Files

Nothing of the trial is kept here but this page: the five protocols of the round get folders of their own.
