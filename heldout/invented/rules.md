# Rules of the round of invented protocols

Fixed before the value that draws the features exists. The third and fourth rounds drew existing protocols from a list that the author wrote. This round asks the other question: can the finished chip run a protocol that did not exist when the circuit was frozen?

## The chip

The circuit is the one that is entered: the git trees `src` `8c316b21` and `macro` `76c290df` and the blob `82190b69` of `info.yaml`. A result counts only if the commit of the result has these three.

## What is drawn

There is one protocol for each of the twelve wire shapes in [`features.tsv`](features.tsv). The role of the chip, the speed, the code of the bits, the bit order, the end of a frame, the check and two special features are drawn for each of them with a public random value ([`draw_features.py`](draw_features.py), rule `invented-v1`). [`commitment.json`](commitment.json) fixes the table, the tool and the round of the beacon. No protocol is dropped, swapped or drawn again.

The table was written by the project, which knows the chip. The lottery decides how its rows are put together; the project does not.

## Who does what

All of them are AI agents, each in a session of its own. A session gets the files named here and the text `kit/PROMPT_<step>.md`. Like every session on the author's computer it also starts with the author's general working rules and a list of the titles of the author's notes. Neither describes the chip.

| Step | Gets | Gives |
|---|---|---|
| 1. Author of the protocol | [`limits.md`](limits.md) and the drawn features | `<id>/spec.md` |
| 2. Author of the tests | the specification and the bench: `test/tb.v`, class `Bench` of `test/test.py`, `test/fw_host.py`, and from this folder `kit/BENCH.md` (what the bench does), `kit/node.py` (starts the chip), `kit/wires.py` with `kit/tb_wires.v` (join two models without the chip) and `kit/node_model.py` (puts the model of the node in the place of the chip) | `<id>/tests/`: the tests, a model of the partner and a second model of the node; and `<id>/questions.md`, the questions about the text |
| 3. Reviewer of the tests | the specification, the questions, the tests and the bench | `<id>/review.md`; the author of the protocol then makes the text clearer, and the author of the tests corrects the tests |
| 4. Author of the firmware | the specification, the frozen tests, the bench, `docs/architecture.md`, `docs/isa3.md`, `docs/pblock.md`, `docs/tickgen.md`, `docs/petime.md`, `docs/first_protocol/` and the header of `tools/peasm.py`; the author runs the assembler, the deadline checker and the simulator | `<id>/<id>.pe`, one more file if the second core is used, and `<id>/notes.md` |

The sessions run the same family of AI models, so they may share habits. They share no files: nobody in steps 1 to 3 sees the circuit or a firmware file. The author of the firmware does not see `src/`, any firmware file but the example in `docs/first_protocol/`, another protocol of this round or the result of an earlier round. After the round the coordinator checks in the record of each session which files it opened, and publishes what it finds.

## Order

1. The first version of every specification gets a time stamp before the first test is written.
2. The tests are frozen by a time stamp before the first firmware is written, and only after three checks and the review. The partner's model talks to the model of the node without the chip. The same model of the node passes every test of the chip in the place of the chip, so each test can be passed. An empty program fails every test. Each numbered statement of the specification is tested or is listed as not tested, with the reason.
3. Until the tests are frozen, the author of a protocol makes the text clearer where the author or the reviewer of the tests asks for it. Each change is listed at the end of the text. After that the text does not change.
4. The author of the firmware has four hours of clock time, runs the frozen tests as often as wanted, and changes neither them nor the specification. If a session breaks off for a reason outside the task, such as a computer that stops, another one takes over its files and the rest of its time, and the notes say so.

## Outcome

- `pass`: every frozen test passes in a run of [`check.sh`](check.sh) that the coordinator starts on the files as they were handed in, and no hart was late. The authors work with Verilator, which is fast. `check.sh` uses Icarus Verilog, which also knows the undefined state.
- `partial`: when the time runs out, some of the frozen tests pass. They are named.
- `fail`: when the time runs out, none of them passes.

The first count, on the files as they were frozen, is the result of the round and is given first. If a specification contradicts itself or a test contradicts its specification, the correction and the new outcome are published next to the first one, never in its place. All twelve outcomes are published, whatever they are.

## Controls

At least three faults are planted in each firmware that passes, one at a time. The frozen tests must notice them; the ones they miss are published. Every firmware that passes is also played on the FPGA board, as the other firmware was, and judged by the same tool.
