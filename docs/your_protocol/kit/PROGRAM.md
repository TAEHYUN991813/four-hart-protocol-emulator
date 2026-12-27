# Your task: the program

You write the program of a small chip that you see for the first time, for a bus protocol that did not exist before. The chip has four small processors, called harts, and eight pins. On it every protocol is a program. Yours is right when the tests in `frozen/` pass on the chip.

**Work in this folder only.** Read, in this order:

1. `frozen/spec.md`, the protocol, and `frozen/questions.md`, if it is there: how the tests read the places that are not clear, and what they ask for each statement.
2. `read/BENCH.md`: what stands around the chip.
3. `read/architecture.md`: the pins, the timing, the instructions, the memory. `read/isa3.md` has a few more instructions, `read/peasm.txt` the rules of the assembler.
4. `read/example/` and `read/first_protocol/`: two small programs.
5. Only if you need them: `read/tickgen.md` for bit times that are no multiple of 40 ns, `read/petime.md` for the check of the deadlines, and `read/pblock.md` for a block that sends and receives bits by itself.

These pages were written for the whole repository. Most of their links and commands do not work here; `./run` does what you need.

Do not change `frozen/`, and do not look at the source of the chip or at other programs for it. If a test contradicts the text, write the place in both to `problems.md` and go on.

## Write

- `program.pe`: the program of core 0, for hart 0 and, from the label `hart1:`, for hart 1.
- `program_core1.pe`, only if you need the second core: for hart 2 and, from the label `hart3:`, for hart 3. The bytes of the computer go to core 0 and come from core 0; `txp` and `rxp` pass bytes between the cores.
- `program.host`, only if the computer has to set something up before the program starts: one command a line, its bytes in hexadecimal digits. The commands are in `read/architecture.md`, section Host SPI.
- `notes.md`, at the end: ten lines on which hart does what, what was hard, and what does not work.

## Check

```
./run words       assembles the program and counts its words
./run petime      looks for a twait that can come too late, without a simulation; read/petime.md says when it is a false alarm
./run chip        the frozen tests on the chip with your program
```

`./run chip test_times` runs one test. `AS WANTED` at the end means that every test passes.

## What others stumbled over

- A hart has eight registers of eight bits, one timer and one level of `call`. Two things that wait at the same time often need two harts.
- A `twait` that comes after the end of its period sets a flag, and every test fails at its end if a flag is set. To wait for the rest of a time that may be over, use `waitp.to` with a level that does not come.
- A wait with `.to` that gives up leaves the timer at its end. The next one gives up at once, unless `tset`, `tsetr` or `twait` comes in between.
- `rxb` waits for a byte of the computer, and `txb` waits while four bytes are waiting for the computer. The `.nb` forms do not wait.
- The program sees a change of a pin up to 40 ns late. Directly after `rel` it can still read its own level.

First write a plan of ten lines: which hart does what, and what may not work. Then work in small pieces: write for one test, run it, go on. A plan for everything in one go can use up a whole answer before a single file is written. Aim to be done within two hours.

Answer at the end with ten lines at most: how many tests pass, the time that it took, words and harts, and what does not work.
