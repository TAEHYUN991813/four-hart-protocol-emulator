# Report of an AI agent in the role of a judge on docs/your_protocol, with the protocol Stretto

Times are clock times of an AI agent in the role of the judge. I read the README, limits.md, the example text, the outline, the small scripts new.sh and task.sh, and what the commands printed or logged; nothing else of the repository.

## 1. My protocol: Stretto

The partner sends 1 to 32 bytes as single level changes on four wires, without a clock and without a rest level: the distance from the last wire is the digit.
The node sends as many bytes on four other wires at the same time, 11.25 us behind, in the same free rhythm, each digit mixed with the partner's digit.
Nobody tells it the length: when the partner falls silent, the last four changes that the node still owes must become its check, over both messages, by division by 251.

Why I expect it to be hard (a guess, I have not seen the manual): everything comes at once. Every 1.5 us (75 clocks) up to one change comes in and one goes out within 80 ns, for up to 388 us after a single edge.
Meanwhile the node decodes, keeps up to eight places in flight, packs bytes and divides. The end is known 3.57 us before the check is due. The check runs over the partner's bytes first, so the plain way has 5 clocks left for each of up to 32 own bytes.
A serial, clock or CRC unit does not help. It is inside the numbered limits as I read them: 570 ns between changes (200 asked), 80 ns (60), 3.57 us (3), 32 + 32 bytes.
One case is open to argument: my fault "chord", where two of the partner's wires change together. The node must notice it, not tell the two apart.

## 2. The steps

**Reading** (06:27:57 to 06:28:09; about 2,200 words). The page is short and in the right order. I stopped at these sentences of limits.md:
- "No two changes on the wires that the node makes, or has to tell apart, are closer than 200 ns." Read three times. May two wires change together, as on any parallel bus? Does it cover a change of the node next to one of the partner? I kept 570 ns.
- "The node gets at least 3 us between the last change that it needs to see and the first change of its answer." Read twice. A clock edge of the partner is such a change, so a partner can never clock data out of the node quickly? Is a silence such a change?
- "A program alone reaches about 3 million bits a second." It is not among the numbered limits. One direction or both? I guessed both together and went from a step of 1 us to 1.5 us.
- "No limit for the time of a change that the node makes is tighter than 60 ns to either side." Counted from its own last change, or from one of the partner that it must first notice?
- "The latest time of a report with n bytes is at least 200 us + n x 10 us after its cause." Read twice. For a command of n bytes there is no such number: I guessed 1200 us.
- "After a frame that makes the node report n bytes, the partner waits at least this long before its next frame." In Stretto the node calls when it is ready. I guessed that this replaces the wait.
- "A frame has at most 64 payload bytes." In both directions together? I guessed yes.
- Not said at all: how finely the node can measure the time of a change. I wanted digits coded in time and gave that up.

**Step 1** (4 min 27 s; the page says 5). It worked at once. The printed hashes are those of `git rev-parse HEAD:src HEAD:macro`; the page could say so. "5 of 5 fail, as they must" is a weak check: the log shows that all five fail only because no byte came.

**Step 2** (06:34:46 to 06:41:10, after some minutes of thinking during step 1). The outline is good. I wrote a small model of both sides to compute the examples; that found no gap, but reading as the author of the tests found two: an example that broke my own rule, and own digits that I had not fixed for faulty frames.
- "2,000 words at most": my first text had 2,446 by `wc -w`, much of it bars of tables. Four rounds to 1,999. The command does not check: it took 2,417 words in a trial.
- Good: `task.sh` stops at a line that still says TODO, and `new.sh` does not overwrite a folder.

**Step 3, first command** (0.2 s). I would give this task to an engineer as it is. "So a test that asks for more than the text, or for something else, makes the whole result worthless" is the right spirit. Three problems:
- "All tests together need at most 20 ms of simulated time." I learn this after my text is finished. My R5 said "for every L from 1 to 32", and the task says "Where the text names a set of values or cases, all of them": about 15 of the 20 ms by my estimate. I changed R5.
- "A node that keeps to the text must pass, also the slowest one that the text allows." My slowest node needs about 1.7 ms a frame, so twenty random frames take 34 ms. For which node do the 20 ms count?
- May I still correct my text? Neither page nor command says it. A second run silently replaced the copy in `tests/`; with a throwaway name it did so even when a test file was already there.

## 3. What would make me give up

Nothing in these steps did. Two things later on might:
- Two agent sessions, one to two hours plus half an hour to one and a half, and three visits by me before I know anything about my protocol. The only quick part is the entrant's own example, "not evidence for the chip".
- The thought of a FAIL. The page does not say what it means (chip, program or tests?), nor how often one may try again.

## 4. What I would believe after a PASS

I would believe that this circuit, in simulation, has the speed, memory and exactness for Stretto as far as the tests look, and that somebody who knows only the manual can program it. That answers the question of the rules for one hard case.
I would not believe that it works in silicon, that untested rules hold, or that the next protocol passes too.
The page is honest about wrong tests, simulation and speed. It leaves out three things:
- The limits were drawn by people who know the chip, so "inside the limits" already removes what it cannot do.
- Does anything record that text and tests stayed the same once the program was begun? The page speaks only of the circuit.
- It gives the minutes for "our twelve protocols", but not how many failed first or were dropped. The linked page may say it; I was told not to open it.

## 5. Three changes

1. Say what a FAIL means and what to do then: how to tell a wrong test from a weak program from a limit of the chip, how many tries count, and how the twelve did at the first try.
2. Complete limits.md for the author of the text: the 20 ms, the time that a command needs, how finely the node measures, two wires that change together, one or both directions for 3 Mbit/s and 64 bytes, how words are counted.
3. One command for the whole chain, with the command line of my agent as a parameter, that writes down the hashes of text and tests before the program is begun and prints them with the verdict. Then I write a text in the evening and read a result that I can trust in the morning.

## 6. After the tests were written

2026-12-27 08:18 KST. In the folder of the tests I read only `questions.md` (ten places, numbered here in its order); beside it my own text, README.md and limits.md. No reading goes against my text, and nothing has to change.

- **Meant so: 1, 5, 6, 7, 8, 9, 10.** I had not thought of 131 notes after a full command (place 1), but section 4 settles it, and my own model gives the same zeros.
- **Open in my text, and read more mildly than I meant: 2, 3, 4.** No node that I would call right fails by these readings.
  - Place 2: I meant the 1200 us to include the way of the bytes into the node. That a node which takes none must fail is right; my text forgot to say it.
  - Place 3: I meant the time at the computer, as limits.md does ("Bytes need time to reach it"). So a report up to 60 us late goes unnoticed. I accept that.
  - Place 4: my own gap. limits.md lets the partner wait until the report is out. I put the call in its place and did not see that two limits can then cross: 246 us before 540 us. The reading is the fair way out.

This step is worth far more than the time it took me (08:17 to 08:18). The questions are exact, and they found what I had missed: all three open places are on the computer's side.
- It shows only the doubts that the author of the tests noticed. A sentence misread without a doubt is not in the list. One line for each of R1 to R16, saying what the tests ask there, would show that too.
- README.md does not mention this step. It should, and the step belongs before the program is begun, with my answer kept beside the verdict. The folder of the tests should also get limits.md, which it did not have when I made it: that page answers place 3.
