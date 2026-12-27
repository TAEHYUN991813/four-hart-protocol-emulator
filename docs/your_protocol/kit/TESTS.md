# Your task: the tests of an invented protocol

You write the tests of a bus protocol that does not exist, from its text alone. A small programmable chip, the **node**, will speak this protocol. Your code plays the device at the other end of the wires, the **partner**, and it looks at what the computer behind the node gets. Later somebody else writes the program of the chip and is judged by your tests. So a test that asks for more than the text, or for something else, makes the whole result worthless.

**Work in this folder only.** Read `spec.md` first, then `read/limits.md`, the page that the author of the text had, and `read/BENCH.md`. The code of the bench lies beside it, and `read/example/` has the text and the tests of another small protocol, to show the form. Open nothing outside this folder: no file of the chip, no manual, no other tests, no web page. The tests must come from the text alone; `limits.md` only helps you to understand it.

Work in small pieces: write one file or one test, run it, go on. A plan for everything in one go can use up a whole answer before a single file is written.

## Write four files into this folder

1. `partner.py`: a model of the partner. It uses the wires through `drive(pin, level or None)`, `line(pin)`, `level(pin)` and `other(pin)`. It checks everything that the text demands of the node, each time with its limits, and its messages name the statement that was broken (R1, R2, ...).
2. `node_model.py`: a simple model of the node on the same four functions, `class Node`. It is made as `Node(side, pc)` and works from then on. `await pc.take()` gives it the next byte of the computer, and `await pc.give([...])` hands over a report. At the top of the file the dictionary `MISTAKES` names at least six mistakes, and for each one the test that must notice it: `MISTAKES = {"answers_too_late": "test_times", ...}`. The model makes the mistake that the environment variable `MISTAKE` names, and none if this variable is not set.
3. `test_protocol.py`: six to ten tests. Each is an `async def test_...(dut)` under `@cocotb.test()`. It begins with `bench, pc = await start_node(dut)` and ends with `await end_node(bench, pc)`. The wires get the pins that the text names, or else P0, P1 and so on in the order of the text; write them at the top of the file.
4. `questions.md`: first each place where the text is unclear or contradicts itself, with your question and the reading that you chose. Do not guess in silence; choose the one that is meant most probably. Then, also if you have no question, one line for each statement R1, R2, ...: what the tests ask there, in a few words, or why no test checks it. The author of the text reads this file before the program is begun. Your questions show only the doubts that you noticed; the list also shows a silent misreading.

More `.py` files of your own are possible.

## What the tests cover

- Every numbered statement that the node can break, and both examples of the text, byte by byte.
- The ends of every range that the text allows the partner. Where the text names a set of values or cases, all of them; of a long one both ends and some between. Break one thing at a time.
- Wrong frames of the partner, each followed by a good exchange, because the node may carry something over.
- A computer that is slow, and at least twenty frames with random contents from a fixed seed.

A node that keeps to the text must pass, also the slowest one that the text allows. So a limit that ends a wait counts from the last change on the wires or from the last byte, not from the start of the wait.

Three gaps that were found in earlier tests:

- Where the text says who drives a wire, watch the drivers of all wires during the whole test, with `other(pin)`. A wire that is driven high looks like a released one.
- Where the node has to give up, for example because an answer does not come, start this from every state in which the node can be.
- A report comes later than its cause, so its time alone does not show that the node gave up too early. Let an answer come as late as the text allows, and ask that it still counts.

Wait for one thing at a time, each with its own limit, so that a test ends soon when the node does nothing. All tests together need at most 20 ms of simulated time on your own model; `./run model` prints the sum.

## Check them

```
./run model       the tests on your own model of the node: every test must pass
./run mistakes    the model makes each mistake: the test that MISTAKES names must fail
./run empty       the tests on the chip with a program that does nothing: every test must fail
```

`./run model test_times` runs one test. Each of the three must end with `AS WANTED`. Aim to be done within ninety minutes.

Answer at the end with twenty lines at most: each test with the statements that it checks, the statements that no test checks and why, your questions, and the last line of each of the three runs.
