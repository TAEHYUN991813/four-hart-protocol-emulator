# Every instruction word, proven against the manual

**Every one of the 65,536 instruction words does what the manual says, on both harts of a core, from any state.** (A hart is one of the two processors that take turns on a core, clock by clock.)

- **What was compared.** The circuit of a core, [`src/pe_core.v`](../../src/pe_core.v), with a model of its instruction set, [`model/isa_step.v`](model/isa_step.v). Both get the same state, the same word and the same inputs. After the turn of the hart, 92 checks ask whether its registers, its pins and what it asks of the units around the core are the same.
- **Who wrote the two sides.** The circuit was finished and frozen. An AI agent wrote the model from the manual alone; it had not seen the circuit, its tests or its tools. A second agent, which had read both, connected the two and ran the proof.
- **What "from any state" means.** Nothing is assumed about what ran before: every register and every input can have any value, but for a few facts that have [proofs of their own](#what-was-assumed). A solver, a program that decides such a question for all values at once, looked for one case in which the two sides differ. There is none.

Each step of a program starts in some state, so this covers every program. To get there, the manual had to be completed at seven places and for the words that its tables do not print; the circuit was not changed ([what the proof found](#what-the-proof-found)).

A form in this table is one kind of instruction word, for example `low` or `low.h`:

| Opcode | Instructions | Forms | Words | Hart 0 | Hart 1 |
|---|---|---|---|---|---|
| 1 to 4 | `ldi addi cmpi`; arithmetic, logic and shifts of registers | 23 | 16,384 | proven, 5.1 s | proven, 4.9 s |
| 0 | `nop halt twait tpre tgeth tgetl evs evc pelsel capon capoff rxarm txframe rxwait rxbytes` | 16 | 4,096 | proven, 4.3 s | proven, 4.1 s |
| 5, 6 | `jmp jz jnz jc jnc call ret jtab djnz` | 9 | 8,192 | proven, 4.5 s | proven, 5.1 s |
| 7 | `low high rel shout shin rdp wrp woe gpo gpi`, also with `.h` | 16 | 4,096 | proven, 5.8 s | proven, 6.4 s |
| 8 | `waitp waitp2 waitm waite`, also with `.to` and `.frz` | 4 | 4,096 | proven, 4.5 s | proven, 5.5 s |
| 9, A | `tset tsetr` | 2 | 8,192 | proven, 5.5 s | proven, 7.3 s |
| B | `rxb txb rxp txp`, also with `.nb` | 4 | 4,096 | proven, 8.4 s | proven, 8.2 s |
| C | `plaunch plaunchr` | 2 | 4,096 | proven, 5.5 s | proven, 7.1 s |
| D | `ld st` | 4 | 4,096 | proven, 5.1 s | proven, 4.6 s |
| E | `crc crcset crcpoly crcgh crcgl` | 6 | 4,096 | proven, 8.1 s | proven, 7.4 s |
| F | `ljmp lcall ldx stx dlyw dlyr pelper tfn tfk tfm twait.f pbread pbwrite` | 15 | 4,096 | proven, 5.1 s | proven, 6.1 s |
| all | any word while the hart is stopped or halted |  | 65,536 | proven, 4.8 s | proven, 4.1 s |

These are 24 of 24 runs of the solver Bitwuzla, 2.3 minutes in all on one core of a PC. Yices, a solver by other authors, gives the same answer in 24 of 24. All words in one single run are proven too, in 13 seconds for each hart. The words that do nothing are form 102; they are in opcodes 0, E and F.

The checks look at a hart again after the turn of the other one, which runs any word: no word of one hart changes a register of the other. Only four things may still happen to a hart until its next turn, and the checks follow each: the byte of its last load arrives, its last `.h` pin write lands, a launch that it armed fires, and its tick generator counts.

The chip has two cores. Both are the same module with the same parameter, and every input was free, so the proof holds for both.

## It is not the whole chip

The proof ends at the edge of the core. Inside are the decoder, the registers, flags and timers, and both tick generators. Outside are the program and data memories, the FIFOs, the launcher, the delay lines, the capture and frame unit, the Protocol Block, the debug unit, the pad registers and the host link. For these the proof shows that an instruction sends the right request with the right data, whatever they answer. Whether they do the right thing with it is the subject of [other proofs and tests](../../docs/verification.md).

## What the proof found

It found no error in the circuit. Where the two sides differed at first, the reason lay in the manual or in the model. [`readings.tsv`](readings.tsv) has all ten places in the order found:

- **7 gaps of the manual.** Six times it was silent or could be read in two ways. Once it had left out a condition: `tfn` starts the accumulator of the tick generator at k only if the fraction is on at that moment, else at 0. The source of the circuit has this condition. A reader of the old sentence could get ticks one clock earlier than expected ([simulation](proof/sim)). The manual now says at all seven places what the circuit does, and so does the copy of the model that the proof uses ([`proof/readings.py`](proof/readings.py)). None of the 330 programs in `firmware/` and `heldout/` relies on one of them ([search](proof/search_programs.py), and the last column of the table).
- **2 errors of the model.** Its author had not been given the page of the manual on the Protocol Block. It then read the page and corrected the model. These and one of the gaps are the only differences that it was told of before the model was finished ([its notes](model/notes.md#where-the-model-is-not-blind)).
- **32,448 words without a description.** The tables of the manual print 33,088 words. For the others it had one general sentence, and two later pages contradicted it. The model makes no claim about them, so the second agent wrote down what they do ([`proof/isa_open.vh`](proof/isa_open.vh)). The proof covers them, and the manual now says it too ([`open_words.tsv`](open_words.tsv)).

The author of the model also wrote down 34 places at which the manual left a choice. The circuit does what it chose at 29 of them and something else at 5. 33 more sentences and two tables in the manual, one of them on what every instruction does to the flags ([`flags.tsv`](flags.tsv)), now leave no choice.

## Would it notice a mistake?

**195 changed circuits.** The [mutation campaign](../mutation_v4_042dc351_20261227) of this repository had made small changes in the circuit, such as another constant or a condition left out, to see whether the tests notice them. We ran the whole proof on each of its changes in the four files that hold the core. It sees 190 of them. (15 more are in `pe_pad.v`, the pad registers, which have [proofs of their own](../../formal/README.md).)

| File | Changes | Seen by the proof | Same behavior | Not seen | Tests: caught at once | by a later test | left open | same behavior |
|---|---|---|---|---|---|---|---|---|
| `pe_core.v`: the core itself: decoder, arithmetic, pins, requests | 150 | 145 | 5 | 0 | 121 | 25 | 1 | 3 |
| `pe_hart_regs.v`: PC, flags, timer, CRC of a hart | 15 | 15 | 0 | 0 | 13 | 0 | 1 | 1 |
| `pe_rf.v`: registers r0 to r7 | 10 | 10 | 0 | 0 | 9 | 1 | 0 | 0 |
| `pe_tickgen.v`: tick generator | 20 | 20 | 0 | 0 | 18 | 1 | 0 | 1 |
| **all** | 195 | 190 | 5 | 0 | 161 | 27 | 2 | 5 |

The 5 that it does not see change nothing that the chip does. Two touch registers of a delayed pin write in clocks in which nobody looks at them, two are wires that only test probes read, and one is an output that nothing reads ([reasons](changed_circuits.tsv)). Two of the 190 have no effect outside the core either; the proof sees them because it also checks the registers inside. Four changes had to be written in another way, because Yosys refuses them as they stand; the table says how.

The campaign itself had run tests on the simulated chip ([outcome of each](../mutation_open252_8c316b21_20261227/account_1650.tsv)). Its registered run caught 161 of the 195, and tests written later caught 27 more; 2 stayed open, because no document said which behavior is right. The proof sees all 29 of these.

**Planted controls.** Each of them must fail, and does:

| Planted | Result |
|---|---|
| 13 mistakes that give an effect to a bit that the core ignores | 13 seen by the runs over all words, none by the runs over the listed words alone |
| 14 mistakes in a copy of `src/project.v`, in the wiring between cores, memories and delay lines | 14 seen; each of the 18 comparisons of the wiring fails for at least one |
| 10 mistakes for the checks that none of the changed circuits had touched | 10 seen; with them each of the 118 checks of the proof has failed for some mistake, so none is empty |
| each of the 7 gaps of the manual put back into the model | the proof fails, and only at the checks of that place |
| the reset taken out of the two proofs that start with one | both fail |

Every form can also be reached: for each of the 102 and both harts, the solver finds a run that starts with a reset and executes the instruction.

## What was assumed

| Assumption | Why it may be assumed |
|---|---|
| There is no soft reset in the two clocks of the turn | The state after a soft reset and after `rst_n`, from any state, has a proof of its own for each hart ([logs](logs/state)) |
| A byte that a load still waits for belongs to the hart that does not own this clock | Proven by induction from reset, for every input ([log](logs/state/inv.log)) |
| The ticks of a timer unit that are over are fewer than the unit has | The same proof |
| The clock counter of a running tick generator is at least 1, and its flag for the last clock is right | The same proof |
| The gates between the core and its neighbors, which the proof has as a copy ([`proof/isa_world.vh`](proof/isa_world.vh)), are those of `src/project.v`, `pe_shm.v` and `pe_dly.v` | 18 of 18 comparisons on the whole chip pass, for both cores ([log](logs/glue/glue.log)) |

The words that the debug unit puts into a hart are covered too, also when the hart is stopped.

## What it does not show

- What the parts outside the core do (see above), the time that the gates need, the layout, and the FPGA.
- That a rule is the one that was wanted: at the places of `readings.tsv` the manual was changed to say what the circuit does.
- A sentence that the author of the model and the designer of the circuit misread in the same way.
- The counter and the accumulator of a tick generator while it is stopped (N = 0); `tfn` sets both anew.

## Run it again

```sh
evidence/isa_proof_8c316b21_20261227/run_all.sh runs/isa_proof 4
```

The first argument is the folder for the results, the second the number of proofs at the same time. The last line is `ISA PROOF PASS`. The [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) in the `PATH` has all the tools (used here: Yosys 0.69+156, Bitwuzla 0.9.1, Yices 2.7.0, Icarus Verilog 14.0 (devel); Python 3.10.12). The 18 stages took 18 minutes one after the other on one core. A proof needs less than 1 GB of memory.

`CHANGED=1` in front of the command adds the 195 changed circuits (40 minutes, 6 at the same time, on another PC), and `CHANGED=pe_core_124,pe_hart_regs_014` only these two. The run of [`logs/run_all.txt`](logs/run_all.txt) has eight of them as its last stage.

## The files

| File | What it is |
|---|---|
| [`run_all.sh`](run_all.sh) | the one command |
| [`model/`](model) | the model, its author's notes with the source of each rule, and the author's 530 cases worked out by hand (`isa_check.py`). Line numbers there are those of the manual at commit `839c0bf2`, which the author read |
| [`proof/`](proof) | `isa_proof.sv` and the `.vh` files put core and model side by side; the checks are in `isa_checks.vh`, `isa_requests.vh` and `isa_pins.vh` |
| [`changed_circuits.tsv`](changed_circuits.tsv) | each change, the checks that fail, what the tests said, and the reason for each one that is not seen |
| [`logs/`](logs) | what each stage printed and the solver's log of each run. `changed_all.txt` has the nine runs on each changed circuit, `yosys_logs.tar.xz` the scripts and logs of Yosys (without the mail address in its banner) |
| [`facts.json`](facts.json) | the numbers of this page, read from the logs |
