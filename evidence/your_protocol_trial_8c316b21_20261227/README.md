# A trial of docs/your_protocol: Stretto

An AI agent in the role of a judge who doubts the claim made the protocol up, to be hard. It had read the page and its limits, and nothing about the chip. Each side has four wires and no clock. The partner sends 1 to 32 bytes; every 1.5 us a change of one wire is a digit. The node sends as many bytes back at the same time, 11.25 us behind, on a grid of 1.5 us that it takes from the first edge. Nobody tells it the length; when the partner falls silent, the next digits of the node must be a check over both messages, by a division by 251.

**Result: 10 of 10 tests pass.** The circuit is the submitted one, in simulation.

| Step of [the page](../../docs/your_protocol/README.md) | Who | Time |
|---|---|---|
| The text, 1,999 words by `wc -w` | an AI agent in the role of a judge who doubts the claim | 14 min |
| The tests, from the text alone, with 49 mistakes to notice | a second agent | 72 min |
| The program, 248 words, from the text, the tests and the manual | a third agent | 30 min |

| Run of `check.sh` | With | Verdict | Output |
|---|---|---|---|
| 1 | the first program | PASS 10 of 10 | [`check_1.txt`](check_1.txt) |

Nothing was changed after the first verdict. The text and the tests are those from before the program.

## Run it again

```sh
mkdir -p ~/your_protocol && cp -r evidence/your_protocol_trial_8c316b21_20261227/stretto ~/your_protocol/
docs/your_protocol/check.sh stretto
```

## The files

- [`stretto/spec.md`](stretto/spec.md): the text. `stretto/tests/`, `stretto/program/`: what the two authors wrote; `questions.md` has the places that the text left open.
- [`report_of_the_first_reader.md`](report_of_the_first_reader.md): what the agent that made up the protocol thought of the page and of the limits before the tests were written, and in its section 6 of the way in which the tests read its text. The page was changed because of it.

## How it went

- The program passed all tests for the first time 16 minutes after its author had begun. One complete run before that gave 0 of 10: the author had moved the answer by 240 ns on purpose, to 330 ns too early, to measure its timing. The folder `lab/` that the notes of the program name holds measurements of this kind and is not copied.
- The author of the tests wrote down ten places that the text leaves open, each with the reading that the tests use (`stretto/tests/questions.md`). The agent that had made up the protocol went through them before the program was finished: none of the ten readings goes against the text, and three are milder than it had meant ([section 6 of its report](report_of_the_first_reader.md)).
- Because of this trial the page, its limits and its tools were made clearer while it ran. The text and the tests of Stretto did not change after the program was begun.
- Two slips of the author of the tests: one command loaded a file of another task of this computer by mistake and stopped, and one listing showed result lines of another task. Neither had to do with this protocol.

## What it does not show

It is one protocol, in simulation. The three agents are of the same kind, so all of them could read a sentence in the same wrong way. We chose to ask an agent to doubt; no judge of the contest took part.
