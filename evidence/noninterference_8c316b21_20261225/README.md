# What one program on the chip can do to another: proved for any length of time

The chip runs four programs at once, on four harts (hardware threads) in two cores. When you load a second program beside one that works, the first one must go on doing the same things at the same clocks. This folder proves that for the RTL in `src/` (tree `8c316b21`): whatever a hart runs, nothing of another hart changes, in any clock, except through what they share. [The list](#what-they-share) names all of that: in the proof, every signal between the two sides is claimed to be the same, or is on the list, or comes from the host, which does the same in both runs that are compared. [The last part](#what-it-does-not-say) says what the proof leaves out.

| What stays the same | Whatever is done by | Claims proved |
|---|---|---|
| core 0: both of its harts, its Protocol Block and its memories | core 1 | 549 of 549, in two ways |
| core 1: the same | core 0 | 331 of 331, in two ways |
| hart 0 of a core | hart 1 of that core | 75 of 75, in two ways |
| hart 1 of a core | hart 0 of that core | 74 of 74, in two ways |

Both cores are the same module, so the last two rows hold in each. It all holds for every program, every input and any number of clocks after a reset. Before this, the repository had one of the two directions inside a core (`formal/run_formal_iso.sh`, a proof) and one of the two between the cores, for the first 44 clocks after a reset only (`formal/run_formal_coreiso.sh`). A hart can start at clock 38, so that check saw programs run for a few clocks.

## What a claim says

Take two runs of the chip, side by side, with the same pins, the same host and the same reset. Every word that core 1 reads from its two memories may be anything, and something else in each copy, so core 1 runs any program in one copy and any other program in the other. The claims for core 0 say that everything of core 0 is the same in both copies in every clock: all 449 registers (2,877 bits) of core 0 and of the blocks that serve it alone, every access to its memories, and what it asks of the units that both cores share. (The registers of the pads, of the general outputs and of the `pelsel` settings sit in core 0's module but serve both cores, so they are not claimed. `run_all.txt` names them, and the few registers that nothing reads.)

The other rows are the same claim with the parts exchanged. For the two harts of a core, one core is copied, and the hart that may do anything has free instructions and free data.

## What they share

These are the ways in which one program can reach another. All are there on purpose but one, the waits at the shared memory, which are a known cost.

All four harts:

- **The pins.** A pin is the wired AND of everything that drives it, and every hart reads every pin.
- **The launcher.** There is one. An arm waits while another launch is pending. A `pelsel` of any hart sets the reference pin, its polarity and the kind of launch for all, and it can cancel a waiting launch by breaking the lock.
- **The eight delay registers.** A new delay moves the moment at which P0 to P3 change or are read, for every hart that uses them.
- **The general outputs.** The last write stays.

The two cores: **two queues** between them (`txp`, `rxp`).

The two harts of a core:

- **The core's queues** to the host and to the other core, and **the event flags**.
- **The shared memory**: its bytes, and also time. The memory serves one access per clock, and a hart uses only its own clocks, so the two harts never meet there. But the host and, in core 0, the frames of the Protocol Block wait for a clock that no hart uses. If the harts leave none, a hart is refused and tries again one turn (40 ns) later. So a `ld` or `st` of one hart can make the other one wait, while the host reads this memory or a frame is moving. A sticky flag records every such refusal (STATUS byte 6 bit 5). While it is 0, no hart was ever delayed this way.
- **The Protocol Block.** It answers only to its owner, which the host picks: for the other hart its registers read as 0, and a `pbwrite`, `txframe` or `rxarm` does nothing. A new owner finds it as the old one left it.
- **The capture unit** (core 0), which either hart can start and stop. A store to the frame buffer is dropped while a capture or a frame uses it.

The host is not a program on the chip, but what it sends may depend on what it has read, so it can connect any two harts. It also picks the owner of each Protocol Block, tells the debug unit which hart to hold or to give an instruction, and resets all harts at once. The claims are about a host that does the same in both runs.

## How it is proved

In two ways:

1. **One clock at a time.** Start with the set of all registers. Take out every register whose next value is not the same function of the same signals in both copies, and repeat until none leaves. The registers that stay are equal after the reset, and if they are equal in one clock they are equal in the next, so they are equal for ever. Between the cores a few claims are left (12 and 1), because they depend on which states can be reached. A model checker (PDR in ABC) proves those on the small circuit that remains.
2. **A second look by other tools.** Between the cores, ABC gets the whole model and none of the sets above, and finds its own proof (`lcorr`, then PDR). For the harts of a core, a SAT solver is asked whether one clock can break the sets or a claim.

Both ways start from one exported circuit, and one program writes the questions for both. Its rules for simplifying a circuit were checked against truth tables (`rules_test.py`: 360,000 functions, none wrong).

Two details matter for a claim about real hardware:

- **Falling edges.** The tools take one step per clock, but six registers of the chip change at the falling edge: two in the path of the pins, and four that let a pin change there (one of the four drives nothing). So the proofs run on a copy of the RTL that says the same with rising edges only (`half_clock.py`, six edits, `half_clock.diff`). That the copy is the chip is proved as well (`half_clock_proof.py`): if all registers agree at one rising edge, then after the falling edge and the next rising edge they agree again, for every state and every input. At each rising edge the outputs and every signal to the memories agree too. 5 of 5 wrong copies were refused. Apart from the proof, the copy ran beside the chip through four of the repository's test files: at 1,362,320 clock edges all 947 registers and the outputs were the same (`lockstep/`).
- **Undefined bits.** Some bits of the RTL have no defined value in some states, and synthesis may build anything there. A SAT check shows that none of them can change a register or a named signal in any state, whatever they are.

## Does the method see a fault?

| What was planted | Caught |
|---|---|
| a fault by which one core reaches the other (six of them are those of `formal/run_formal_coreiso.sh`) | 14 of 14 |
| a fault by which one hart reaches the other one of its core (13 are those of `formal/run_formal_iso.sh`, 13 the same the other way round) | 28 of 28 |
| a signal between the cores left out of the list of shared things | 19 of 19 |
| an undefined bit that reaches a register | 2 of 2 |

A fault counts as caught only when the tool finds two runs of the chip in which a claim is broken (for the undefined bits: values that change a register). A proof that does not go through is not enough. For the faults between the cores the search starts where the chip is in use: 480 clocks after a reset, when all four harts run, the launcher is locked to a clock on P0 and a frame can be received. The tool works that state out by itself, and Icarus Verilog reaches the same one from the same reset with the RTL of the chip: all 947 registers agree (`START_STATE` in `run_all.txt`; for a planted fault the tool works out the state of the faulty chip). For the harts of a core the search starts at the reset. The same search on the RTL as it is, with 300 seconds for each of the four directions, found nothing (`run_all.txt`).

The first run of these controls caught 51 of 57 (`logs/first_run_all.txt`). It started its searches right after the harts were started. In that state the launcher has not seen the 32 edges it needs before it takes a launch, and no frame can be received, so five faults did not show within the few clocks such a search reaches. They are the ones about the launcher's `pel_busy` and `pel_fire`, for each core, and `chip_bug9`, about a received frame. In the sixth, `hart_bug5`, the fault turned a register bit that the tool asks for into a constant, and the tool stopped with an error. The proofs passed in that run as in this one. Six controls were added after it, one for each other signal that goes with a launch.

A first version of these proofs took every launch as equal in both copies. A review pointed out that this could hide a fault in how a launch is handed to its hart. Here a launch is equal only in the clocks in which it is for the side that is claimed, and four of the planted faults are of that kind.

## What this corrects

None of these is a fault of the chip:

- [architecture.md](../../docs/architecture.md#shared-sram-branch-int5) said that whether the shared memory refuses a hart "never depends on what a hart did". That is wrong, as the list above says, and the sentence is corrected. The comment that says it in `src/pe_shm.v` stays, because the RTL is frozen.
- The property file of the 44-clock check, `formal/pe_coreiso_props.sv`, does not list `pel_fire_oe` as shared, the bit by which a launch changes an output enable instead of an output. Without it the claims about core 0 are not true: `controls/core0_without_pel_fire_oe.txt` is a run that breaks one.
- The same file claims that the launcher takes every arm of core 0. It takes an arm only while it is locked to its reference, and core 1 may choose another reference. What is true, and proved here, is that an arm the launcher takes is core 0's own.

The 44 clocks of that check were too few to show the last two: the launcher locks after 32 edges of its reference, and a program starts at clock 38.

## What it does not say

- It is about the RTL as Yosys reads it, with one value of the pins at each clock edge. A reset pulse that begins and ends between two rising edges is not covered. That the netlist of the final layout behaves like the RTL is a separate proof ([verification.md](../../docs/verification.md)).
- It is about logic: not about supply noise, crosstalk or the delays of gates. In the model the delay lines of P0 to P3 have no delay.
- The memories are models: a word that is read may be anything, the same in both copies for a core's own memories, because every access to them is claimed equal. That needs the same contents at the start in both runs.
- For the two harts of a core, the units outside the core (the memory, the queues, the Protocol Block) are not in the model. What they answer in a hart's own clocks is taken as equal, which is why the list above names each of them.

## Files, and how to run it again

- `tool/`: the scripts. `half_clock.py` makes the copy with rising edges and `half_clock_proof.py` proves that it is the chip, `start_state.py` compares the state where the searches start with Icarus, `export_chip.sh` writes the circuit, `core_iso.py` and `hart_iso.py` build the questions, `run_chip.sh` and `run_harts.sh` ask them, `run_controls.sh` plants the faults, `run_all.sh` does everything. `lockstep.py` builds the test bench that runs the copy beside the chip. `claims_*.txt`: what is claimed and what is shared, one line each with its reason.
- `run_all.txt`: the output of the logged run. `logs/`: the output of the solvers, and the names of all registers. `controls/`: each planted fault as a diff, and what the search printed. `lockstep/`: the logs of the four test files.

It needs Yosys and ABC (the logged run used 0.69+156 of the OSS CAD Suite), Icarus Verilog and Python 3. The logged run took 38 minutes on three cores of a desktop PC that was busy with other work:

```sh
YOSYS=yosys ABC=yosys-abc JOBS=3 TL=600 STUB=$PWD/formal/sram_free_stub.v MACRO=$PWD/macro \
  bash evidence/noninterference_8c316b21_20261225/tool/run_all.sh src /tmp/noninterference
```
