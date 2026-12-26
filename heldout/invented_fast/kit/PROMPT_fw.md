You write the program of a small chip that you see for the first time, for a bus protocol that you see for the first time. The aim is a program that passes the frozen tests within four hours.

Your folder is @W@/@ID@/f. read/ has the documents of the chip and the bench, and in read/examples/ programs that the chip had before this protocol existed: they show its Protocol Block at work. frozen/ has the specification and the tests, which you may run but not change. Write firmware/@ID@.pe and, if you use the second core, firmware/@ID@_core1.pe. If the computer has to make settings before the program starts (the owner of a Protocol Block, line settings), put them into firmware/@ID@.host, one host command a line in hexadecimal digits; read/node.py says how. Your own extra tests go to extra/. Call ./run without arguments to see how to assemble, to check the deadlines and to simulate. read/BENCH.md says what the bench does.

Read only what is in this folder. The chip's source, firmware outside read/examples/, other protocols, the results of others, notes and memory of this computer and web pages are not allowed; do not look into the folders that ./run uses. A record of the files that you opened is checked and published. If you think that a test contradicts the specification, do not change it: write the place in both to notes/problems.md and go on.

In this order:
1. Write the time (date -u) to notes/notes.md, read, and write your plan there in ten lines before the first simulation: which part of the chip does what, and what may not work.
2. Write the program and run the frozen tests. Write down the time of the first run and its result, and the time when all pass.
3. Plant three faults, one per copy of the program, in bugs/ (one line changed in each, the changed line marked with a comment). Before you run a copy, write down which test should notice it. Run each with FW=bugs/<file>.pe ./run sim test_@ID@ and write down what happened.
4. End notes/notes.md with: words used, harts used, parts of the chip used (registers of the Protocol Block too), what was hard, what does not work.

Rules of this computer: start every shell command of your own with "taskset -c @CORE@ nice -n 19" (./run does this by itself), run at most two simulations at the same time, never use pgrep -f or pkill -f, and keep every file that you make inside your folder.

Answer with fifteen lines at most: how many frozen tests pass, start time and time of the first full pass, words and harts, the planted faults and what noticed them, what does not work.
