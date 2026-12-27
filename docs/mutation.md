# Mutation testing

How many bugs planted in the RTL does the cocotb suite catch? This page gives the
method, the rules and the numbers, so the score can be checked and reproduced. The
scripts are in [tools/mutation/](../tools/mutation/README.md).

## Results

410 source-level mutants of the RTL, sampled from 2,104 candidates (seed 1), all of which
compile, were run against the 144 test cases of the 21 cocotb modules.

A second campaign, on the integrated RTL of branch `int2` ([revisions](verification.md#revisions)) with a second sample, the first
sample carried over and every survivor checked against every case, is at the end of this
page ([Second campaign](#second-campaign-the-int2-rtl)): adjusted scores 98.0 % (seed 2)
and 98.9 % (seed 1). A third campaign, on `c74b3267` (the area-reduced RTL, before the shift unit) with a
sample weighted to the changed lines, is after it ([Third campaign](#third-campaign-the-area-reduced-rtl-c74b3267)):
as first counted, adjusted score 78.8 % and raw 78.0 %, both lower bounds because 150 survivors were not
checked against every case and 41 passing cases were missing from its case list; counted
again with the tests added for its gaps and the 41 cases, adjusted 88.9 % and raw 88.0 %,
989 killed, still lower bounds ([Recount](#recount-third-campaign-2026-11-22)); `src/pe_pblock.v`
is not in it. A fourth campaign, on `333edc3a` (the RTL with the shift unit, before v1), takes every candidate of
`pe_pblock.v` and of the lines the shift unit changed in three other files, at the end of this page
([Fourth campaign](#fourth-campaign-the-shift-unit-src-333edc3a-mut6-su)): 1,575 mutants,
adjusted 93.9 % and raw 91.2 %, both lower bounds with 88 survivors undecided. A fifth campaign, on the RTL in `src/` (`8c316b21`, measured on `042dc351`), takes a sample of every file under a cap per module, at the end of this page ([Fifth campaign](#fifth-campaign-v4-src-8c316b21)): 1,652 mutants, raw 82.6 % and adjusted 83.4 % (registered: 83.6 %, [corrected since](#wrong-labels-fifth-campaign)), both lower bounds with 252 survivors undecided. After that run further tests caught 200 of the 287 that it did not catch, 75 are proven equivalent and 4 are in a module that the chip does not use; 8 are open, because no document says which behavior is right ([account](#the-252-undecided-survivors-fifth-campaign)).

| | before | after the new tests |
|---|---:|---:|
| killed | 328 | 342 |
| equivalent (2 proven formally, 34 by reading) | 36 | 36 |
| survived, function or corner not exercised ("unreached") | 26 | 22 |
| survived, exercised but not checked ("gap") | 20 | 10 |
| **raw score** = killed / 410 | **80.0 %** | **83.4 %** |
| **adjusted score** = killed / (410 - equivalent) | **87.7 %** | **91.4 %** |

- Of the 328 kills, 301 are a failed assertion or exception in a test, 1 a simulator
  stop raised by the PDK SRAM model (`A_DLY` not tied high), 26 a test case that did not
  finish within 4 x its baseline time plus 60 s. All 26 timeouts were run again with 20 x
  the baseline plus 600 s: every one failed again, by the test's own time limit or an
  assertion.
- The 8 new test cases (`test/test_outputs.py`, one case added to `test/test_eth_rx.py`)
  kill 14 survivors: 10 gaps and 4 unreached. No existing test was changed.
- **The scores are lower bounds.** 40 of the 82 survivors were not checked against every
  case before the compute budget ran out (15 reset-value mutants miss 2 cases,
  `test_pegen_nec` and `test_uart_report_speed`; the others between 8 and 128 cases;
  each is listed with its count in
  [results_seed1.md](../tools/mutation/results_seed1.md)). An unchecked case can only
  turn a survivor into a kill.
- The lowest adjusted module scores are `pe_hart_regs` (57.1 %: reset and soft-reset
  values of flags, which matter only to a program that runs without a soft reset or
  reads a flag before setting it) and `pe_pel` (73.5 %: launcher lock and estimate
  details that no test pins down to the clock). By operator, `CONST` is lowest, and most
  of its survivors are reset values.
- Run time: about 8.5 hours wall clock (10:25 to 18:55) on the shared 32-core server,
  never more than 12 simulations at once, with the load average at 25 to 48 from other
  work. CPU time: 29.1 h of test cases with a mutant in place (6,216 runs), 37.8 h of
  shadow simulations (336 runs, each one case for many mutants), 3.8 h baseline, 1.2 h
  for the new tests on the 85 mutants then still alive, under an hour of formal checks.

### By module (each module row, then the same with the new tests)

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_core | 80 | 0 | 73 | 15 | 0 | 7 | 91.2 % | 91.2 % |
| pe_core (after) | 80 | 0 | 77 | 15 | 0 | 3 | 96.2 % | 96.2 % |
| pe_hostif | 60 | 0 | 50 | 1 | 6 | 4 | 83.3 % | 92.6 % |
| pe_hostif (after) | 60 | 0 | 53 | 1 | 6 | 1 | 88.3 % | 98.1 % |
| pe_eth_rx | 50 | 0 | 37 | 0 | 6 | 7 | 74.0 % | 84.1 % |
| pe_eth_rx (after) | 50 | 0 | 39 | 0 | 6 | 5 | 78.0 % | 88.6 % |
| pe_pel | 50 | 0 | 36 | 0 | 1 | 13 | 72.0 % | 73.5 % |
| pe_pel (after) | 50 | 0 | 37 | 0 | 1 | 12 | 74.0 % | 75.5 % |
| pe_eth_tx | 40 | 0 | 37 | 1 | 1 | 2 | 92.5 % | 94.9 % |
| pe_eth_tx (after) | 40 | 0 | 37 | 1 | 1 | 2 | 92.5 % | 94.9 % |
| project | 40 | 0 | 35 | 0 | 4 | 1 | 87.5 % | 97.2 % |
| project (after) | 40 | 0 | 36 | 0 | 4 | 0 | 90.0 % | 100.0 % |
| pe_capture | 30 | 0 | 21 | 0 | 5 | 4 | 70.0 % | 84.0 % |
| pe_capture (after) | 30 | 0 | 23 | 0 | 5 | 2 | 76.7 % | 92.0 % |
| pe_fifo | 25 | 0 | 19 | 5 | 4 | 2 | 76.0 % | 90.5 % |
| pe_fifo (after) | 25 | 0 | 19 | 5 | 4 | 2 | 76.0 % | 90.5 % |
| pe_hart_regs | 15 | 0 | 8 | 4 | 1 | 6 | 53.3 % | 57.1 % |
| pe_hart_regs (after) | 15 | 0 | 9 | 4 | 1 | 5 | 60.0 % | 64.3 % |
| pe_progmem | 10 | 0 | 4 | 0 | 6 | 0 | 40.0 % | 100.0 % |
| pe_progmem (after) | 10 | 0 | 4 | 0 | 6 | 0 | 40.0 % | 100.0 % |
| pe_ffmem | 10 | 0 | 8 | 0 | 2 | 0 | 80.0 % | 100.0 % |
| pe_ffmem (after) | 10 | 0 | 8 | 0 | 2 | 0 | 80.0 % | 100.0 % |
| **total** | 410 | 0 | 328 | 26 | 36 | 46 | 80.0 % | 87.7 % |
| **total** (after) | 410 | 0 | 342 | 26 | 36 | 32 | 83.4 % | 91.4 % |

### By operator

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AOR | 21 | 0 | 18 | 1 | 1 | 2 | 85.7 % | 90.0 % |
| AOR (after) | 21 | 0 | 18 | 1 | 1 | 2 | 85.7 % | 90.0 % |
| BOR | 8 | 0 | 8 | 1 | 0 | 0 | 100.0 % | 100.0 % |
| BOR (after) | 8 | 0 | 8 | 1 | 0 | 0 | 100.0 % | 100.0 % |
| COND | 51 | 0 | 47 | 6 | 0 | 4 | 92.2 % | 92.2 % |
| COND (after) | 51 | 0 | 47 | 6 | 0 | 4 | 92.2 % | 92.2 % |
| CONST | 92 | 0 | 45 | 1 | 25 | 22 | 48.9 % | 67.2 % |
| CONST (after) | 92 | 0 | 50 | 1 | 25 | 17 | 54.3 % | 74.6 % |
| IDX | 47 | 0 | 45 | 2 | 1 | 1 | 95.7 % | 97.8 % |
| IDX (after) | 47 | 0 | 46 | 2 | 1 | 0 | 97.9 % | 100.0 % |
| LOR | 28 | 0 | 27 | 3 | 0 | 1 | 96.4 % | 96.4 % |
| LOR (after) | 28 | 0 | 27 | 3 | 0 | 1 | 96.4 % | 96.4 % |
| ROR | 26 | 0 | 23 | 2 | 0 | 3 | 88.5 % | 88.5 % |
| ROR (after) | 26 | 0 | 23 | 2 | 0 | 3 | 88.5 % | 88.5 % |
| SDL | 106 | 0 | 85 | 5 | 9 | 12 | 80.2 % | 87.6 % |
| SDL (after) | 106 | 0 | 92 | 5 | 9 | 5 | 86.8 % | 94.8 % |
| SOR | 4 | 0 | 4 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| SOR (after) | 4 | 0 | 4 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| UOD | 27 | 0 | 26 | 5 | 0 | 1 | 96.3 % | 96.3 % |
| UOD (after) | 27 | 0 | 27 | 5 | 0 | 0 | 100.0 % | 100.0 % |
| **total** | 410 | 0 | 328 | 26 | 36 | 46 | 80.0 % | 87.7 % |
| **total** (after) | 410 | 0 | 342 | 26 | 36 | 32 | 83.4 % | 91.4 % |

"(by timeout)" counts kills by the wall-clock limit; they are part of "killed".

## Method

1. **Generate.** `mutgen.py` parses the eleven simulated source files (`test/Makefile`
   `PROJECT_SOURCES`) and lists every place where one of the operators below applies:
   2,104 candidates. It then samples a fixed number per module with a fixed seed.
2. **Baseline.** `mutrun.py baseline` runs every one of the 144 test cases of the 21
   test modules alone, as its own simulation, on the unmodified design. All 144 pass
   alone, so a case can be used on its own and in any order. The measured time of each
   case sets its order and its time limit.
3. **Run.** Each mutant run with the mutant in place gets its own sandbox: a copy of
   `src/` with the one edit, copies of `test/` and `tools/*.py`, links to `firmware/` and
   `macro/`, its own `sim_build/`. A shadow run (below) has one sandbox with the
   unmodified design and renamed copies of the mutated modules. Nothing in the
   repository is written.
4. **Judge.** A mutant is killed when one test case fails, errors or runs past its time
   limit. A survivor has passed every case it was run against and has been shown, case
   by case, unable to fail the others (shadows, below), except where a number of
   unchecked cases is reported.
5. **Classify.** Every survivor is read and put in one of three classes (below), and the
   simple test gaps are closed with new tests.

### Why source-level operators and not Yosys `mutate`

MCY drives Yosys `mutate`, which flips, inverts or ties single bits of netlist cells.
That was the other option. Source-level operators were chosen because:

- **The tests stay valid.** The simulation is the RTL the suite already passes, with one
  edit. A mutated Yosys netlist would replace the RTL by a netlist, whose X handling
  differs (an `if` on X takes the `else` branch in RTL, a `$mux` with an X select gives
  X), and three test modules read an internal signal by name
  (`user_project.u_core.slot` in `test_spi`, `test_device`, `test_i2c`).
- **The faults are design mistakes.** A wrong operator, an off-by-one constant, a missing
  assignment or a negated condition is the kind of bug a suite is meant to catch;
  stuck-at faults on netlist bits are closer to manufacturing faults.
- **Every mutant is a one-line diff** of the source, so each survivor can be read and
  classified.

Yosys is still used where it is strong: proving survivors equivalent (below). What is
lost is `mutate -list`'s coverage-guided choice of sites; the sampler spreads the sample
over source lines and operators instead.

### Operators

| Operator | Change | Example |
|---|---|---|
| `LOR` | `&&` and `\|\|` swapped | `wire fb_we = dm_we && dm_fb` to `\|\|` |
| `BOR` | `&` and `\|` swapped, `^` to `\|`, reduction `\|x` and `&x` swapped | `crc ^ poly` to `crc \| poly` |
| `AOR` | `+` and `-` swapped | `pc_q + 9'd1` to `pc_q - 9'd1` |
| `ROR` | `==` and `!=` swapped, `<` to `<=`, `<=` to `<`, `>` to `>=`, `>=` to `>` | `since >= MID_MIN` to `since > MID_MIN` |
| `SOR` | `<<` and `>>` swapped, `>>>` to `>>` | `err_r >>> 2` to `err_r >> 2` |
| `UOD` | unary `!` or `~` deleted | `!rx_own` to `rx_own` |
| `COND` | condition of an `if` or `?:` negated | `if (tmr_zero)` to `if (!(tmr_zero))` |
| `CONST` | sized literal plus one and minus one (wrapping), a 1-bit literal inverted; also case labels and sized `localparam` values | `8'd128` to `8'd127`, `6'd8` to `6'd9` |
| `IDX` | unsized number in a bit select, part select or replication count minus one (plus one at 0) | `ins[11:9]` to `ins[11:8]`, `rd_val[7]` to `rd_val[6]` |
| `SDL` | procedural assignment deleted (replaced by `;`) | `rx_arm_c = 1'b1;` deleted |

### What is not mutated, and duplicates

- Code inside `` `ifdef FORMAL `` (neither simulated nor synthesized).
- `_unused` wires (by construction they drive nothing).
- `localparam` declarations without a range: they are opcode and FSM state encodings,
  where a new value is a re-encoding, not a bug. Their uses are mutated (`state ==
  S_CTRL` by `ROR`). Sized `localparam` values are design constants (timing limits, CRC
  polynomial and residue) and are mutated by `CONST`.
- `for` loop headers, the left side of assignments, port and range declarations,
  parameter defaults (every `pe_ffmem` instance overrides them) and the port-only SRAM
  stub in `src/` (simulation uses the PDK model in `macro/`).
- Negating the condition of an `if` or `?:` is skipped when the condition is `!x`, `a ==
  b` or `a != b`: the result is the same as the `UOD` or `ROR` mutant of that operator.

A mutant that does not compile would be **invalid** and left out of every score. With
these rules all of the sampled mutants compile.

### Sample

Caps per module (all candidates where there are fewer):

| Module | Lines | Candidates | Cap | Sampled |
|---|---:|---:|---:|---:|
| `pe_core` | 598 | 530 | 80 | 80 |
| `pe_hostif` | 379 | 430 | 60 | 60 |
| `pe_eth_rx` | 227 | 276 | 50 | 50 |
| `pe_pel` | 185 | 273 | 50 | 50 |
| `pe_eth_tx` | 141 | 196 | 40 | 40 |
| top level (`project.v`) | 369 | 123 | 40 | 40 |
| `pe_capture` | 97 | 97 | 30 | 30 |
| `pe_fifo` | 57 | 85 | 25 | 25 |
| `pe_hart_regs` | 76 | 68 | 15 | 15 |
| `pe_progmem` | 35 | 16 | 10 | 10 |
| `pe_ffmem` | 45 | 10 | 10 | 10 |
| **total** | 2,209 | 2,104 | | 410 |

Sampled operators: `SDL` 106, `CONST` 92, `COND` 51, `IDX` 47, `LOR` 28, `UOD` 27, `ROR`
26, `AOR` 21, `BOR` 8, `SOR` 4.

The sampler shuffles the source lines of a module and visits them round-robin, taking
from each line the candidate whose operator has been taken least often so far, until
the cap. So the sample covers as many lines as possible, and a line with many operators
does not dominate. Mutant ids follow the pick order, so a smaller cap gives a prefix of
the same mutants.

### Test selection and judging

The full suite is 144 cases and about 3.8 CPU hours on the shared server (13,657 s
measured case by case under its usual load; 5,768 s when it was quieter). Running it
for every mutant is out of reach, so each mutant goes through stages, and every stage
either kills it or hands it on:

| Stage | Which mutants | Which cases | How |
|---|---|---|---|
| quick | all | the fastest cases of the test modules selected for the mutated RTL module, up to 120 s of baseline time | the mutant in place, one case at a time, stop at the first failure |
| shadow, module | survivors of quick, except core and top level | every remaining case | the unmodified chip plus a shadow copy of the mutated module at each of its instances (below) |
| medium | core and top-level survivors of quick; survivors whose module shadow differed | every remaining case up to 60 s of baseline time (where a shadow differed) | the mutant in place, one case at a time, stop at the first failure |
| shadow, chip | reset-branch survivors, core and top-level survivors | every remaining case | the unmodified chip plus a shadow copy of the whole chip with the mutant inside |
| rest | survivors | the cases where a shadow differed or that no shadow covered | the mutant in place, spread over the workers, stop at the first failure |
| formal | survivors | | equivalence check of the mutated module, below |

So a mutant reported as **survived** has, for each case, either passed it with the
mutant in place or been shown unable to fail it, except for the unchecked cases
reported with it. Of the 328 kills, the quick stage made 293, cases of up to 60 s made 32
more and longer cases 3 (`pe_pel_026` by `test_pel_spi_device_sweep`, `pe_eth_tx_011` and
`pe_eth_tx_026` by `test_eth_frame_and_link_pulses`).

**Shadows.** A shadow is an instance of the mutated copy of a module, fed by
hierarchical reference with the same input nets as an original instance, whose outputs
are compared with the original's (`mutshadow.py`). The chip under test is the
original, so the test runs exactly as on the original design. If no output of the
shadow ever differs from the original during a case, the mutant cannot fail that case:
put in place of the original, it hands the rest of the chip the same values at every
time, so the test bench sees the same pins and does the same thing (the tests are
deterministic; their random generators are seeded). Signals the tests read by name
(`u_core.slot`) are compared too. Every compared signal is a function of flip-flops
only (each chip input passes a register first, and the tests move `rst_n` on a rising
clock edge), so it changes only at clock edges; the comparison is taken 5 ns after every
rising and falling edge, which sees each settled value and none of the event ordering
inside a time step. A shadow that has differed once is frozen (its inputs held at 0) and
costs nothing for the rest of the case. Many mutants
share one simulation, which is where the saving comes from: the test bench and the
original chip are simulated once for all of them.

A module shadow is cheap but conservative (a difference at the module's outputs may
never reach a pin); a chip shadow costs about 0.4 of a full simulation but compares
exactly what the test bench sees (`uo_out`, `uio_out`, `uio_oe` and `u_core.slot`).

Mutants inside the `rst_n` branch of an always block (a different reset value, a deleted
reset assignment) get one more rule at chip level: such a mutant has the original's
logic as soon as reset is released. So when the whole state of its chip copy (all 337
flip-flop vectors from Yosys and the 512 SRAM words) equals the original's, and no pin
has differed so far, the rest of the case is identical and the copy is frozen as
"converged". A later reset assertion would count as a difference. Most reset mutants
converge at the first soft reset, a few microseconds into the case.

Every shadow simulation also pays for the test bench and the original chip once, and
a shadow that never differs is simulated for the whole case, so a group of shadows
runs slower than the plain suite (measured 3.1 to 3.9 times for 79 small module
shadows, 5.6 times for 10 chip copies). Mutants that would need a core or chip shadow
therefore first go through the medium stage: most of them fail one of the short
cases. Two checks of the method:

- every killed mutant must differ in the case that killed it (if a case can fail
  the mutant, the shadow must see a difference there): 63 killed mutants were checked,
  11 with module shadows and 52 with chip shadows, each in the case that killed it, and
  all 63 differed (one of them only when its case was rerun alone, after the shared run
  of that case hit its time limit)
- a shadow of an unmodified module or chip must never differ: 4 unmodified chip
  shadows over `test_pel_direct` showed no difference.

Selection rule for the quick stage: a test module is selected for an RTL module when
it exercises that module's function. The Ethernet transmitter and receiver select the
seven test modules that send or receive frames (`test_eth`, `test_eth_rx`, `test_net`,
`test_mem512`, `test_spi`, `test_swd_gen`, `test_usb_gen`); the launcher selects
`test_pel`; the capture unit selects the modules that use capture or the frame buffer.
Everything else (core, host interface, FIFO, memories, top level) is on the path of
every test and selects all 21 modules. The rule only orders the work: a wrong guess
costs time, never a verdict.

A test case kills a mutant by: an assertion failure or exception in the test, a
simulator error or a missing result (`error`), or no result within 4 x its baseline
time plus 60 s (`timeout`). Every timeout kill was rerun with a limit of 20 x baseline
plus 600 s, so that the test's own time limit or a pass decides: all 26 failed again.

### Equivalent mutants

Some mutants cannot be told from the original by any test. They are handled in two ways:

1. **Formal proof (automatic).** `mutequiv.py` compares the mutated module (with its
   submodules flattened in) with the original in Yosys: `equiv_make` matches the ports
   and every flip-flop by name, internal wire names are hidden first so a difference
   masked before a flip-flop or port does not count, then `equiv_simple -undef` and
   `equiv_induct -undef -seq 1` must prove every match. One-step induction is a
   statement about one clock step from any state in which the matched signals agree, so
   it holds for the falling-edge flip-flops and the asynchronous resets too. The check
   can miss an equivalence (a difference only in unreachable states), never claim a
   false one. `pe_ffmem` is checked at each of its three parameter sets; at the top
   level the SRAM macro is cut out (its inputs must match, its output is shared).
   Identity mutants (no edit) of `pe_core`, `pe_eth_tx` and the top level were proven, as
   a check of the check.
2. **By reading (manual).** A survivor that the proof does not cover is read and put in
   one class:
   - **equivalent**: no input sequence after reset changes an output (the reason is
     written down, for example a register value that is always overwritten before use);
   - **unreached**: the behaviour does change, but only in a function or a corner the
     suite does not exercise;
   - **gap**: the suite exercises the behaviour but does not check it.

Scores:

- raw = killed / valid mutants
- adjusted = killed / (valid mutants - equivalent), equivalent = proven + by reading

### Survivors: classes and examples

Every mutant that no case killed is listed with its class and the reason in
[tools/mutation/results_seed1.md](../tools/mutation/results_seed1.md), generated by
`mutreport.py` from the campaign records and
[tools/mutation/classes_seed1.json](../tools/mutation/classes_seed1.json).

| Class | before | after the new tests | |
|---|---:|---:|---|
| equivalent, proven by the formal check | 2 | 2 | `pe_ffmem_002`, `pe_ffmem_009` |
| equivalent, by reading | 34 | 34 | a value rewritten or cleared before anything reads it (28: reset values, arm-time and SFD-time initialisations), SRAM BIST tie-offs (6) |
| unreached | 26 | 22 | unused instructions (`rdp`, `gpo`, `capoff`), runs without a soft reset after power-on, preamble and launcher corners |
| gap | 20 | 10 | unread pins and status bits, single-pair reads of repeating status, tolerances wider than the design |

Representative cases:

- **equivalent**: `pe_ffmem_002` turns `i[ABITS-1:0]` into `i[ABITS+1:0]`; `i` never
  has bits above `ABITS-1` because every instance has `DEPTH = 2^ABITS`, and the formal
  check proves it for all three parameter sets. `pe_capture_000` gives `last` the reset
  value 255; it is rewritten every clock and read only while the capture is armed.
  `pe_progmem_*` change BIST tie-offs of the SRAM, which the macro reads only while
  `A_BIST_EN` is 1.
- **unreached**: `pe_core_000` stops `rdp` from writing its register and `pe_core_018`
  stops `gpo`: no firmware and no test used either instruction. `pe_eth_rx_021` needs 17
  instead of 16 alternating preamble bits; counted from a rising middle edge the count
  at the SFD is always odd, so a frame never sits on that boundary.
- **gap**: `project_008` inverts `uo_out[1]`, the "core has data" pin; the suite never
  read `uo_out` except bit 0 (MISO). `pe_eth_rx_048` stops the address filter from
  following the destination after the first byte; the filter test only used
  destinations that differ in the last byte. `pe_eth_tx_033` makes the link pulse
  period one clock short of 16 ms; `test_eth_frame_and_link_pulses` checks the 802.3
  window (8 to 24 ms), not the design value. Tolerance gaps like this one were not
  closed: where a standard sets the limit, an exact check would pin the design to one
  value.

### New tests

Gaps that one short test closes were closed with new test functions only (no existing
test was changed, so every mutant killed before is still killed):

| Test | Checks | Kills |
|---|---|---|
| `test_outputs.test_gpo_pins_and_data_ready` | `gpo` drives `uo_out[7:2]` (0 after reset and after a soft reset); `uo_out[1]` is high exactly while the core has data for the host | `pe_core_018`, `pe_core_031`, `project_008` |
| `test_outputs.test_whole_port_read` | `woe`/`wrp` drive P7..P4, `rdp` reads all eight pins | `pe_core_000` |
| `test_outputs.test_power_on_state` | every host register (STATUS, RX_STATUS, PEL_R, FIFO_R, capture memory, data memory) and the pins hold their reset values before anything is set up | `pe_hart_regs_011`, `pe_pel_005` |
| `test_outputs.test_status_pairs_repeat` | RX_STATUS repeats its byte pair for as long as the host clocks | `pe_host_spi_005` |
| `test_outputs.test_soft_reset_stops_capture` | a soft reset returns a running capture to idle with no entries | `pe_capture_003`, `pe_capture_016` |
| `test_outputs.test_pel_period_readout` | PEL_R repeats its pair; the fraction byte carries the half clock of a 100.5-clock reference | `pe_host_spi_042`, `pe_host_spi_051` |
| `test_outputs.test_capture_from_firmware` | `capon`/`capoff` arm and stop the capture | `pe_core_041` |
| `test_eth_rx.test_rx_address_filter_every_byte` | the address filter compares all six destination bytes | `pe_eth_rx_043`, `pe_eth_rx_048` |

The other gaps are left as found: they need a test of timing tolerance (launcher lock
and period estimate, capture tick phase, autobaud readout to the tick) where the right
limit is a design decision, not a missing check.

### What was not checked

- **Unchecked cases.** 40 survivors miss some cases (count per mutant in
  [results_seed1.md](../tools/mutation/results_seed1.md)): 15 reset-value mutants miss
  2 cases (`test_pegen_nec`, `test_uart_report_speed`); the 10 core and top-level
  survivors miss 38 to 46 of the cases longer than 60 s; 8 launcher mutants miss 11 to 37
  cases; 4 others (`pe_hart_regs_005`, `_011`, `_012`, `pe_host_spi_022`) miss 8 to 46;
  three reset-value mutants whose chip copy never converges (`pe_pel_037`,
  `pe_eth_rx_024`, `pe_eth_tx_028`) miss 119 to 128. The
  shadow stage made most cases cheap, but every shadow simulation still runs the test
  bench and the original chip, and the suite's long sweeps (up to 23 minutes for one
  case on the loaded server) dominate. The scores count these mutants as survivors.
- **The shadow argument** rests on three facts of this design and suite, each checked:
  the tests are deterministic (every random generator in `test/` is seeded); every
  signal compared is a function of flip-flops (all clocked blocks in `src/` have the
  asynchronous reset, all chip inputs pass a register first); and the tests observe
  only `uo_out`, `uio_out`, `uio_oe` and `u_core.slot` (a search of `test/` for
  `user_project.` finds only `slot`). 63 killed mutants were used as a check that a
  case that can fail a mutant does show a difference in the shadow; none failed it.
- **Formal check coverage.** It proved 2 of the survivors equivalent; it cannot prove a
  mutant whose difference is masked only by reachability (most reset values). It was
  not run for top-level survivors (one top-level check takes more than 10 minutes);
  those are classified by reading.
- **Classification by reading** is a judgement. Each note in
  [classes_seed1.json](../tools/mutation/classes_seed1.json) gives the reason; a
  reviewer who disagrees can move a mutant between classes and rerun `mutreport.py`.
  Only the "equivalent" class changes the adjusted score.
- **RTL only.** Mutants are simulated at RTL with Icarus; the gate-level netlist and the
  FPGA build are not part of the campaign.
- **One sample.** 410 of 2,104 candidates with seed 1. A larger cap gives a superset of
  the same mutants (ids follow the pick order), so the campaign can be extended without
  rerunning these.

## Reproduce

```sh
cd tools/mutation
S=/path/to/scratch; W=$S/campaign
python3 mutgen.py --seed 1 --out $S/mutants.json --cap pe_core=80 --cap pe_hostif=60 \
  --cap pe_eth_rx=50 --cap pe_pel=50 --cap pe_eth_tx=40 --cap project=40 --cap pe_capture=30 \
  --cap pe_fifo=25 --cap pe_hart_regs=15
python3 mutrun.py baseline --work $W --jobs 12
python3 mutrun.py run    --work $W --mutants $S/mutants.json --jobs 12 --no-rest              # quick
python3 mutrun.py run    --work $W --mutants $S/mutants.json --jobs 12 --no-rest --medium 60 \
  --only <core and top-level survivors>                                                          # medium
python3 mutrun.py shadow --work $W --mutants $S/mutants.json --jobs 12 --group 80 \
  --modules <the other modules>                                                                  # module shadows
python3 mutrun.py shadow --work $W --mutants $S/mutants.json --jobs 12 --level chip --order short \
  --ids <survivors whose module shadow differed>                                                 # chip shadows
python3 mutrun.py run    --work $W --mutants $S/mutants.json --jobs 12                            # rest + formal
python3 mutrun.py verify-timeouts --work $W --mutants $S/mutants.json --jobs 4
# the new tests on every mutant still alive
python3 mutrun.py baseline --work $S/after --jobs 4 --cases '^test_outputs\.|test_rx_address_filter_every_byte'
python3 mutrun.py run --work $S/after --mutants $S/mutants.json --jobs 12 --no-formal --only <alive ids>
python3 mutreport.py --work $W --mutants $S/mutants.json --classes classes_seed1.json --after $S/after
```

Every command appends to `records.jsonl` in its work directory and continues where it
stopped when run again. [tools/mutation/README.md](../tools/mutation/README.md) has the
details and the pitfalls met on the way.

## Second campaign: the int2 RTL

The first campaign (above) ran on the 512-word RTL of branch `mem512`, before the per-hart
pin registers, the extended instructions, the deep capture and the USB full-speed line
unit. The second runs on the RTL of branch `int2` (commit `156b801`, `src/` unchanged
since `72daf64`) against its whole suite: 63 cocotb modules, 365 test cases, and the 21
cases this campaign added (386 in all, 384 of which pass on the original; see What was
not checked). It had three goals: carry the first sample over and kill its 32 survivors
with tests, sample again including the new RTL, and check every survivor against every
case, so that no score is a lower bound.

### Results

| | seed 2 | seed 1, carried over |
|---|---:|---:|
| mutants | 490 | 386 |
| killed | 434 | 352 |
| equivalent, proven formally | 3 | 2 |
| equivalent by reading | 44 | 28 |
| survived, function or corner not exercised ("unreached") | 8 | 4 |
| survived, exercised but not checked ("gap") | 1 | 0 |
| **raw score** = killed / mutants | **88.6 %** | **91.2 %** |
| **adjusted score** = killed / (mutants - equivalent) | **98.0 %** | **98.9 %** |

- 659 of the 738 unique mutants are killed. 14 kills are timeouts (a case that did not
  finish within 4 x its baseline time plus 60 s); all 14 failed again with 20 x the
  baseline plus 600 s.
- **The scores are not lower bounds, with one exception.** Every survivor but 22 was
  checked against every one of the 384 cases: run with the mutant in place, shown unable
  to fail it by the weak run or a shadow, or the whole mutant proven equivalent (3). The
  22 are the 8 BIST tie-offs of the SRAM wrapper and 14 reset values of data registers
  (FIFO words, addresses, a shift register's high byte, `dt`, `fire_val`, LINE_CFG bit 2):
  their module's outputs differ in nearly every case, so neither a module shadow nor the
  weak run can pass a case, a chip shadow that never converges costs about 0.7 of the
  case's own time per mutant (7 times the case for all 14 together), and real runs would
  take about 40,000 s per mutant. 21 of them are equivalent by reading, which the adjusted
  score takes as it takes every reading; one, `s2_pe_host_spi_026` (LINE_CFG bit 2 resets to
  1), is unreached and was not simulated in 316 cases: it is the only survivor that a case
  of this suite might still kill.
- The first campaign's seed-1 survivors (32): 29 killed on int2, 2 equivalent by reading,
  1 unreached (table below). Four seed-1 mutants it called equivalent are not (below).
- The 21 new test cases are the first failing case of 90 mutants of both samples. A
  stage that ran them early can credit them with a kill an older case would also have
  made, so this is how often they were needed, at most.
- The lowest adjusted module scores are `pe_usb_fs` (92.6 %: soft reset in the middle of a
  transfer, the power-on phase of the receiver, the frame buffer read address during the
  CRC16 field, the bus reset count when the bus is already in SE0 at the arm) and
  `pe_eth_rx` (95.0 % and 95.3 %: chatter on the receive line right after reset, the
  receiver armed in the middle of a preamble). The core, the launcher, the transmitter, the
  capture, the FIFOs and the hart registers reach 100 % in both samples.
- Run time: about 16 hours wall clock (2026-11-11 22:00 to 11-12 14:10, tool work included), never more
  than 6 simulations at once, with the load average at 9 to 25 from other work. CPU time:
  22.0 h of test cases with a mutant in place (18,232 runs), 12.5 h of weak runs (431
  runs), 33.2 h of shadow simulations (366 runs, each one case for up to 77 mutants),
  11.8 h baseline (every case once), 0.4 h timeout reruns, and about 3.5 h of shadow runs
  stopped when the shadow group was rebuilt (not recorded): about 84 h in all.

#### By module

Seed 2:

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_core | 80 | 0 | 80 | 3 | 0 | 0 | 100.0 % | 100.0 % |
| pe_hostif | 60 | 0 | 54 | 0 | 5 | 1 | 90.0 % | 98.2 % |
| pe_eth_rx | 50 | 0 | 38 | 1 | 10 | 2 | 76.0 % | 95.0 % |
| pe_pel | 50 | 0 | 45 | 0 | 5 | 0 | 90.0 % | 100.0 % |
| pe_eth_tx | 40 | 0 | 37 | 0 | 3 | 0 | 92.5 % | 100.0 % |
| pe_usb_fs | 80 | 0 | 63 | 1 | 12 | 5 | 78.8 % | 92.6 % |
| project | 40 | 0 | 37 | 0 | 2 | 1 | 92.5 % | 97.4 % |
| pe_capture | 30 | 0 | 29 | 0 | 1 | 0 | 96.7 % | 100.0 % |
| pe_fifo | 25 | 0 | 23 | 3 | 2 | 0 | 92.0 % | 100.0 % |
| pe_hart_regs | 15 | 0 | 15 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_progmem | 10 | 0 | 5 | 0 | 5 | 0 | 50.0 % | 100.0 % |
| pe_ffmem | 10 | 0 | 8 | 0 | 2 | 0 | 80.0 % | 100.0 % |
| **total** | 490 | 0 | 434 | 8 | 47 | 9 | 88.6 % | 98.0 % |

Seed 1, carried over:

| | mutants | invalid | killed | (by timeout) | equivalent | survived | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_core | 75 | 0 | 75 | 3 | 0 | 0 | 100.0 % | 100.0 % |
| pe_hostif | 55 | 0 | 49 | 1 | 6 | 0 | 89.1 % | 100.0 % |
| pe_eth_rx | 50 | 0 | 41 | 0 | 7 | 2 | 82.0 % | 95.3 % |
| pe_pel | 50 | 0 | 49 | 0 | 1 | 0 | 98.0 % | 100.0 % |
| pe_eth_tx | 40 | 0 | 39 | 0 | 1 | 0 | 97.5 % | 100.0 % |
| project | 35 | 0 | 32 | 0 | 1 | 2 | 91.4 % | 94.1 % |
| pe_capture | 21 | 0 | 17 | 0 | 4 | 0 | 81.0 % | 100.0 % |
| pe_fifo | 25 | 0 | 23 | 4 | 2 | 0 | 92.0 % | 100.0 % |
| pe_hart_regs | 15 | 0 | 15 | 1 | 0 | 0 | 100.0 % | 100.0 % |
| pe_progmem | 10 | 0 | 4 | 0 | 6 | 0 | 40.0 % | 100.0 % |
| pe_ffmem | 10 | 0 | 8 | 0 | 2 | 0 | 80.0 % | 100.0 % |
| **total** | 386 | 0 | 352 | 9 | 30 | 4 | 91.2 % | 98.9 % |

The tables by operator and the list of every mutant not killed, with the cases run and
the cases passed by a shadow or the weak run, are in
[results_seed2.md](../tools/mutation/results_seed2.md); the class and reason of each
survivor are in [classes_seed2.json](../tools/mutation/classes_seed2.json).

### Samples

- **Seed 1, carried over.** `mutmap.py` moves each seed-1 mutant to the int2 source when
  every line it edits is still there unchanged apart from whitespace, and the moved edit is
  one of the generator's candidates in the new source. 385 of the 410 move; one more,
  `pe_pel_037`, by hand (its line gained `fire_hart <= 1'b0;`, the statement
  `fire_val <= 1'b0;` is the same). The other 24 lines were rewritten by the new RTL
  (capture, host interface, core decode); their first-campaign verdicts stand for the
  old RTL only.
- **Seed 2.** A new sample from the 3,159 candidates of int2 with the caps of seed 1; the
  new module `pe_usb_fs` (664 candidates, the most of any module) gets the largest cap, 80:
  490 mutants. 138 of them are also seed-1 mutants; they run once and count in both
  tables. 738 unique mutants in all, every one of which compiles.

| Module | Lines | Candidates | Cap | Seed 2 | Seed 1 carried over |
|---|---:|---:|---:|---:|---:|
| `pe_core` | 699 | 638 | 80 | 80 | 75 |
| `pe_usb_fs` (new) | 475 | 664 | 80 | 80 | - |
| `pe_hostif` | 445 | 546 | 60 | 60 | 55 |
| `pe_eth_rx` | 227 | 276 | 50 | 50 | 50 |
| `pe_pel` | 187 | 276 | 50 | 50 | 50 |
| `pe_eth_tx` | 151 | 205 | 40 | 40 | 40 |
| top level (`project.v`) | 481 | 168 | 40 | 40 | 35 |
| `pe_capture` | 160 | 193 | 30 | 30 | 21 |
| `pe_fifo` | 57 | 85 | 25 | 25 | 25 |
| `pe_hart_regs` | 87 | 82 | 15 | 15 | 15 |
| `pe_progmem` | 35 | 16 | 10 | 10 | 10 |
| `pe_ffmem` | 45 | 10 | 10 | 10 | 10 |
| **total** | 3,049 | 3,159 | | 490 | 386 |

### What changed in the method

- **Weak run (new).** `mutinf.py` puts an infection monitor for every mutant into a copy
  of the original design, and `mutrun.py weak` runs every case once on it. A procedural
  edit is marked when its innermost statement runs; an edit of a continuous assignment or
  a port connection is marked when its value differs from the original's (a twin wire of
  the same width carries the edited expression). A mutant not marked in a case simulates
  exactly like the original there, event for event, so it cannot fail that case, whatever
  the case reads. This holds for `test_iss_diff`, which reads internal signals and where
  shadows do not apply. 12 mutants (localparam values, part-select targets) have no
  monitor and count as infected everywhere. As a check, `mutrun.py weak-check` compared
  156 pairs of a killed mutant and the case that killed it: every mutant was marked in
  its killing case.
- **Strong cases first.** After the quick stage, each parked mutant ran the cases that
  check its module most closely, for real (`--first`): the lockstep test
  (`test_iss_diff`), `test_isa2`, `test_reset_state` and `test_outputs` for the core, host
  interface, FIFO, memories and top level; `test_pel_model` and `test_pel` for the
  launcher; `test_eth_rx` and `test_eth` for the Ethernet units; the capture tests for the
  capture; `test_usb_fs` for the USB unit.
- **Shadows converge at module level too.** A mutant in the `rst_n` branch acts only
  while the chip is in reset. Its module shadow is frozen as converged once every
  flip-flop of each shadow equals the original instance's and no output has differed,
  as chip shadows did in the first campaign; a later reset counts as a difference.
  Top-level mutants get chip shadows (`--level mixed`).
- **Every case.** A survivor is checked against every case: run with the mutant in
  place, shown unable to fail it by the weak run, a module shadow or a chip shadow, or
  the whole mutant proven equivalent. Where that was not affordable the results say so
  per mutant (22 mutants, listed with their counts in
  [results_seed2.md](../tools/mutation/results_seed2.md)).
- **Test cases that fail on the original** are left out (`test_eeprom93.test_mw_ops` and
  `test_mw_2mhz` fail on `156b801` when run alone; see What was not checked).
- **Fixes found on the way.** The generator ordered modules with equal candidate counts by
  Python's set order, which changes with the hash seed (int2 has `pe_eth_rx` and `pe_pel`
  at 276 each): ties are now broken by name, and seed 1 regenerates unchanged. Shadow runs
  kept only the last 20,000 characters of a log, so a mark printed early in a long log
  could be lost: they now keep the whole log (the first campaign's shadow results were
  read from truncated logs; its killed mutants all differed in their killing case, which
  does not rule this out for the passed ones). `test_sent.py` draws jitter from Python's
  global generator, which cocotb seeds from the clock unless `COCOTB_RANDOM_SEED` is set:
  the runner now sets it, since shadows and the weak run assume deterministic tests. The
  test list missed decorators with a call in their arguments
  (`skip=not hart_wired_and()`). `mutreport.py` did not count the weak run for
  `test_iss_diff`.

### Stages

| Stage | Mutants | Cases | Result |
|---|---|---|---|
| quick | all 738 | the fastest selected cases, up to 120 s of baseline time each | 496 killed, 242 parked |
| first | the parked ones | the strong checks of each module, for real (above), with the new cases as they were added | 140 killed |
| formal | 125 parked, not top level | equivalence of the mutated module (`mutequiv.py`) | 3 proven |
| weak | 138 parked | every case once on the design with their monitors | where each one is infected; no verdicts |
| rest, cheap | 32 with few infected cases | the infected cases, for real | 22 killed |
| shadow | 63 with open cases | every open case once, one simulation for all: module shadows that converge, chip shadows for the 6 top-level mutants and for 8 reset values the design rewrites at once (`--chip-ids`) | where each one can differ; no verdicts |
| rest | 55 with open cases left | the cases where a shadow differed, `test_iss_diff`, and the cases added last, for real | 1 killed (by the last new case) |
| (not affordable) | 22 | `test_iss_diff` and the cases added last, for real; the rest not simulated | none killed |

The shadow stage first ran all 77 open mutants at module level, the 8 BIST tie-offs
included. It ran 3 times slower than the cases alone (about 7 hours at 5 jobs), so it was
stopped after 3 cases and rebuilt: the tie-offs left it (equivalent by reading the SRAM
model, below), and 8 reset values whose module outputs differ only during the reset moved
to chip shadows, which converge a few clocks after it. The rebuilt group ran 2.4 times the
cases' own time on 6 jobs (5 hours). A benchmark on one 50 s case: the chip and test bench
alone 28 to 35 s, all 77 shadows 116 s, without the tie-offs 103 s; one chip shadow that
never converges adds about 20 s.

### The 32 survivors of the first campaign

Each was carried over to int2 (all 32 move; the line of `pe_capture_005` only changed its
alignment) and read again. 29 are now killed, 27 of them by the new cases below and 2 by a
test the int2 suite already had; 2 are equivalent; 1 remains, unreached.

| Seed-1 class | Mutants | On int2 |
|---|---|---|
| unreached: power-on values without a soft reset | `pe_fifo_002`, `pe_fifo_020`, `pe_hart_regs_000`, `_007`, `_009` | killed, `test_reset_state.test_program_without_soft_reset` |
| unreached: soft reset values | `pe_hart_regs_001`, `_005` | killed, the same case |
| unreached: reset value of a pad register | `pe_core_046` | killed, `test_reset_state.test_outputs_during_reset` (int2 rewrites `pin_out` every clock, so the value shows only during reset) |
| gap: MISO during the command byte | `pe_host_spi_022` | killed, `test_reset_state.test_miso_low_during_command_byte` |
| unreached and gap: launcher lock, estimate, restart, soft reset | `pe_pel_009`, `_010`, `_014`, `_016`, `_024`, `_032`, `_041`, `_047`, `_048` | killed, `test_pel_model.test_pel_estimate_and_lock_exact` and `test_pel_launch_after_pause_exact` |
| unreached: phase correction after a pause | `pe_pel_030`, `_049` | killed, `test_pel_model.test_pel_launch_after_pause_exact` |
| unreached: a stale lock cancels a pending launch | `pe_pel_042` | killed, `test_pel_model.test_pel_stale_cancels_launch` |
| unreached and gap: link pulse timing | `pe_eth_tx_028`, `_033` | killed, `test_eth.test_eth_link_pulse_timing_exact` |
| unreached: preamble count boundary | `pe_eth_rx_021`, `_044` | killed, `test_eth_rx.test_rx_preamble_threshold_exact` |
| gap: capture tick phase | `pe_capture_005`, `_010` | killed, `test_capture_deep.test_tick_grid_from_arm_exact` |
| unreached and gap: timer freeze flag | `pe_core_026`, `pe_core_037` | killed by the existing `test_iss_diff.test_iss_random` (the lockstep test compares the freeze flag every clock) |
| unreached: alternation count after a filtered frame | `pe_eth_rx_002` | equivalent by reading: the receiver returns to hunting only after 180 ns without an edge, so the next middle edge always follows a gap and sets the count to 1 before it is read |
| unreached: `lastbit` without reset | `pe_eth_rx_033` | equivalent by reading: the missing value is read only at the first middle edge after power-on; it shifts the count by one, and since the original's count at the end of the SFD is then odd, both reach the threshold at the same bit |
| unreached: `since` reset value | `pe_eth_rx_001` | still unreached: the copies differ only while the line changes less than 80 ns apart from the second clock after reset until the receiver is armed and into a preamble of exactly 16 or 17 alternations (a random search found such line patterns, so it is not equivalent); no specification defines a receiver's answer to that |

Four seed-1 mutants the first campaign called equivalent are not: `pe_eth_rx_025` (the
alternation count at arm matters when the receiver is armed while the line is busy),
and `project_018`, `project_032`, `project_038` (synchronizer reset values that show
when a pin is low through the reset, or the receive line chatters). `project_018` is now
killed by `test_reset_state.test_launcher_first_edge_after_power_on`; the other three are
unreached.

### Tolerances narrowed to design values

The first campaign left its tolerance gaps open, because where a standard sets a window an
exact check pins the design to one value. Each of them now has a design value written
down, and the new checks use that value, not the RTL's behaviour as observed:

| Gap | Window checked before | Design value now checked | Where the value is written |
|---|---|---|---|
| Link pulse period, first pulse after reset (`pe_eth_tx_033`, `_028`) | 8 to 24 ms (802.3, 16 ms +- 8 ms) | 800,000 clocks, from the reset like from a soft reset | docs/architecture.md, Ethernet: "one 100 ns positive pulse every 16 ms, counted from the start of TP_IDL or the previous pulse"; the soft reset paragraph |
| Capture tick phase (`pe_capture_005`, `_010`) | dt 10 or 11, only equal across arms | ticks on the 2^n-th clock after the arm, every 2^n clocks | formal/pe_capture_props.sv, the reference model the capture is proved against (counter 0 after the arm, a tick when its low n bits are all ones) |
| Launcher estimate and lock (`pe_pel_009`, `_010`, `_014`, `_024`, `_041`, `_047`, `_048`) | period within 0.1 clock, lock read only in steady state | the 15.8 estimate after every edge, the lock flag after every edge | the header of src/pe_pel.v (gains 1/4 for 8 updates then 1/16, + 8 rounding, lock at the 32nd consistent update, leak 1/8) and docs/architecture.md, Predictive launcher (lock lost after two periods, back at the edge after a pause, restart on a short interval or a second pause) |
| Squelch threshold (`pe_eth_rx_021`, `_044`) | full 7-byte preambles, 1-byte too short | exactly 16 alternating bits pass, 15 do not | docs/architecture.md, Receiver: "data starts only after 16 or more alternating preamble bits" |
| MISO during the command byte (`pe_host_spi_022`) | not read | 0 | the shift register is cleared while CS_N is high (src/pe_hostif.v); the check documents it as the interface |
| USB bus reset (`s2_pe_usb_fs_032`) | SE0 of 2.4 us is none, 3.0 us is one | 32 SE0 bit decisions in HUNT: 31 bit times of SE0 are none, 32 are; after a dropped SOF, 32 and 33 bit times | the header of src/pe_usb_fs.v and docs/usb_fs.md ("an SE0 that lasts 32 bit decisions (2.67 us)"; bit decisions in the middle of each bit, set by D+ edges) |

The 802.3 and USB windows are still checked by the earlier tests; the new cases add the
design value inside them. The launcher model is the only one that follows an internal
arithmetic (the rounding of the update) rather than a timing: PEL_R exposes the estimate
to the host, so its exact value is part of the interface, and the model is written from
the RTL header's description of it.

### New tests

21 test cases in 7 modules, two of them new (`test/test_reset_state.py`,
`test/test_pel_model.py`), each checking a rule written in the documents or the RTL
headers (no case checks a value only because the RTL produces it). All pass on the
original int2 RTL; no existing case was changed. The last column counts the mutants whose first failing case it was; a stage that runs the
new cases early can credit them with a kill an older case would also have made.

| Case | Checks | Kills |
|---|---|---:|
| `test_reset_state.test_program_without_soft_reset` | a program run right after power-on (no soft reset) sees the soft reset state: Z, C, timer, CRC, polynomial 0, FIFOs empty and in order | 14 |
| `test_reset_state.test_outputs_during_reset` | every output 0 and no pin enabled while `rst_n` is low | 14 |
| `test_reset_state.test_miso_low_during_command_byte` | MISO 0 during the command byte of every command | 2 |
| `test_reset_state.test_power_on_status_and_reads_outside_memory` | all 16 STATUS bytes at power-on; DATA_R reads 0 at the frame buffer addresses | 3 |
| `test_reset_state.test_timer_period_after_power_on` | period 0 after power-on: a first `twait` is late and reloads 0 | 1 |
| `test_reset_state.test_launcher_first_edge_after_power_on` | with P0 low through the reset (SCK of SPI mode 0), the first falling edge after power-on is the launcher's first edge | 2 |
| `test_pel_model.test_pel_estimate_and_lock_exact` | PEL_R, lock and err after every edge against a cycle model of the estimator: learning, lock at the 32nd update, restart, pauses, a new period, soft reset | 6 |
| `test_pel_model.test_pel_launch_after_pause_exact` | a launch on the edge that ends a pause fires at that edge + floor(per) - 1, to the clock | 7 |
| `test_pel_model.test_pel_stale_cancels_launch` | a reservation beyond two periods is cancelled when the reference stops, err set | 3 |
| `test_pel_model.test_pel_launch_offsets_exact` | launches while tracking, offsets -128 to 127, intervals 5 to 8 clocks off, to the clock | 2 |
| `test_pel_model.test_pel_stale_and_past_exact` | offsets around the stale point and an offset already past at arm, against the model | 4 |
| `test_pel_model.test_pel_period_step_exact` | a period step of +7 clocks: dph past 16 clocks, PEL_R, lock and launches to the clock | 1 |
| `test_eth.test_eth_link_pulse_timing_exact` | link pulses exactly every 800,000 clocks, the first from the reset | 7 |
| `test_eth.test_eth_soft_reset_idle_at_any_phase` | TD+ and TD- low from the clock after a soft reset, at ten consecutive clocks of a frame and in a link pulse | 1 |
| `test_eth_rx.test_rx_preamble_threshold_exact` | 16 and 17 alternating preamble bits start a frame, 14 and 15 do not | 3 |
| `test_eth_rx.test_rx_squelch_corners` | middle edges 140 ns apart still count and 150 ns restart the count; an edge 10 ns after a middle edge restarts it, one 20 ns after is skipped; a cancel clears the length; a frame shorter than a byte has no good FCS | 6 |
| `test_capture_deep.test_tick_grid_from_arm_exact` | capture ticks on the reference model's grid from the arm | 4 |
| `test_capture_deep.test_trigger_edge_on_upper_pins` | an edge trigger on P4 to P7 compares that pin's own previous level | 1 |
| `test_usb_fs.test_usb_fs_line_corners` | RX_STATUS at power-on, SYNC with 1 or 3 zero bits, zero bits before idle J, a stuffing error mid-packet, a soft reset in a transmission | 7 |
| `test_usb_fs.test_usb_fs_reset_count_exact` | the bus reset count to the bit decision | 1 |
| `test_outputs.test_fifo_r_keeps_a_byte_pushed_during_the_read` | a byte the core pushes while the host reads an empty FIFO (the byte reads 0) is not lost: the host interface pops only a byte it has shifted out (src/pe_hostif.v) | 1 |
| **total** | | **90** |

### Survivors

79 unique mutants survive (56 of seed 2, 34 of seed 1, 11 in both).

- **Equivalent (66).** 3 proven by the formal check: two generate index slices one or
  two bits wider (`pe_ffmem_002`, `_009`) and a deleted `cur <= LJ` that is already true
  (`s2_pe_usb_fs_061`). 63 by reading, each with its reason in
  [classes_seed2.json](../tools/mutation/classes_seed2.json): reset values the design
  overwrites before any read (most of them: CRC presets, counters and addresses set at
  arm or at a frame start, synchronizer flops rewritten within a clock or two), the 8 BIST
  tie-offs of the SRAM wrapper (in the PDK model every port reaches the array through a
  mux on `A_BIST_EN`, which is tied 0), comparisons that cannot differ on reachable values
  (`s2_pe_usb_fs_007`: `ph3 <= 3` for `< 3`, where `ph3` is 3 only when `ph` is 0 and the
  other bit-boundary term already holds; `s2_pe_eth_rx_014`: address flags updated with
  the seventh byte but read only for the decision at the sixth),
  two receiver count arguments (`pe_eth_rx_002`, `_033`, in the table above) and
  `s2_pe_host_spi_023` (bit 8 of an address no data path reads).
- **Unreached (12).** Chatter on the Ethernet receive line in the first clocks after
  reset, or the receiver armed in the middle of a preamble, where a synchronizer or
  counter reset value shifts the alternation count by one (`pe_eth_rx_001`, `_025`,
  `s2_pe_eth_rx_029`, `_045`, `project_032`, `_038`, `s2_project_009`): no document says
  what the receiver does then, and the instant of an arm is not specified to a bit. A soft
  reset in the middle of a USB transmission or while a received word waits for the frame
  buffer port (`s2_pe_usb_fs_011`, `_021`; the first shows only on `uio_out` of a pin
  already released). The receiver's sampling phase before the first D+ edge after
  power-on (`s2_pe_usb_fs_026`). The frame buffer read address during the CRC16 field,
  which a host could see only by reading the buffer during a transmission
  (`s2_pe_usb_fs_052`). The reset value of LINE_CFG bit 2 (`s2_pe_host_spi_026`), which
  the documents do not give and every test writes before it sends.
- **Gap (1).** `s2_pe_usb_fs_017`: when the bus is already in SE0 at the arm, the bus
  reset needs 33 SE0 decisions after it instead of 32. The new
  `test_usb_fs_reset_count_exact` pins the count from idle J and after an SOF; the case
  with SE0 at the arm would need the arm instant to the bit decision, which neither the
  host SPI nor a hart specifies.

### Findings beyond the score

- **Launcher error term overflowed at d = -8; fixed on branch `pelfix`.** `src/pe_pel.v`
  takes an interval as consistent when it is -8 to +7 clocks from the integer period
  (`d[15:3]` all zeros or all ones), while its comment said -4 to +3 "(then err_per fits 12
  bits)". At d = -8 with a non-zero fraction of `per`, `err_per = {d[3:0], 8'd0} - per[7:0]`
  was below -2048 and wrapped to a positive value near +8 clocks, so the phase correction
  `dph` moved the wrong way, and with a fraction above 8/256 the estimate too (up to 8/256
  the + 8 of the rounding wrapped `err_r` back). This campaign first wrote that no test
  reached it. That was wrong: `test_pel_launch_offsets_exact` passes d = -8 twice (fractions
  153/256 and 255/256) and passed only because its model followed the RTL, wrap included.
  On `pelfix` the model computes the error and `dph` without a width, and on the RTL of
  `a40404a` three cases fail: that one (the fourth launch 13 clocks early), and two new
  ones, `test_pel_short_interval_exact` (after an interval 8.9961 clocks short, PEL_R rises
  from 231.9961 to 232.4336; the model gives 231.4336) and `test_pel_period_step_down_exact`
  (the first launch 14 clocks early). The fix keeps the window, which every test and the
  board sweep used, and widens the arithmetic: the error to 13 bits (-2303 to 1792) and `dph`
  to 6.8. The second is needed too: with the error right, a period step of -8 clocks takes
  `dph - err` to 33.6 clocks, which wrapped the 14-bit difference (the step-down case fails on
  that intermediate RTL, its eighth launch 56 clocks early). Narrowing the window to the
  comment's -4 to +3 instead would have changed the lock behaviour two cases rely on and
  still left the 14-bit `dph - err` able to wrap (an exhaustive search of the update over
  that window reaches 9381 > 8191; for -3 to +3 it stays at 7288). Property 6 of
  `formal/pe_pel_props.sv` now proves the update without a width (k-induction): `per` never
  moves away from the measured interval, and a consistent interval gives the header's update
  on wide integers. On the old RTL it fails: k-induction at once, and BMC from reset at
  step 17 with edges 11, 3 and 1 clocks apart, where the third interval is 8 clocks short of
  `per` = 9 + 2/256 and the 12-bit `err_per` is +2046 instead of -2050
  (`formal/logs/pel_orig_20261112`). One more case, and a third step of an existing one, came
  from mutants of the fixed lines.
  All 101 candidates of the estimator and launch arithmetic and of the `per`/`dph`
  assignments (lines 80 to 105 and 170 to 175, every operator, not sampled) ran against the
  12 cases of `test_pel_model` and `test_pel`: 88 killed. Two of the 13 survivors used the
  widened bit, which only shows with `dph` beyond 32 clocks, and one a `dph` of -1/256 left
  by a pause; `test_pel_period_ramp_exact` (every interval 8 clocks short of the estimate,
  `dph` up to 58 clocks) and a third case of `test_pel_launch_after_pause_exact` (fraction 0)
  kill them (the ramp case also fails on the RTL of `a40404a` and on the intermediate one,
  its fifth launch 56 clocks early there). Of the other 10, two are proven equivalent by `mutequiv.py` (the error line
  taking its sign from `d[3]` once instead of twice, and `upd` sign-extended from bit 11,
  which equals bit 12 since `|upd|` is at most 574); three are caught only by property 6
  (integer period or interval of 16384 clocks or more, and an edge at the counter's hold
  value with `per` = 0); five remain: `dph` after a restart left as it was, or 1/256 off
  zero (32 updates pass before the lock and the launch), the integer period in the launch
  sum above 16383 clocks, and a gap of 16384 clocks or more over the estimate taken as
  neither gap nor restart (`dph` is not cleared and the lock returns one edge later). On the
  error line itself, 9 of 10 are killed and the tenth is the equivalent one.
- **Two Microwire cases fail on int2.** See What was not checked.

### What was not checked (second campaign)

- **22 survivors in part.** The 8 BIST tie-offs and 14 reset values of data registers
  (Results) were simulated only in the cases where they ran for real (17 to 87 each) or
  where a shadow passed them; 130 to 350 cases each were not simulated. 21 of them rest
  on their reading, and `s2_pe_host_spi_026` (unreached) on the fact that every test
  writes LINE_CFG before it sends a frame or a packet, which is a reading of the tests.
- **Two failing cases.** `test_eeprom93.test_mw_ops` and `test_mw_2mhz` fail on the
  original int2 RTL when run alone (the device never reports ready: "busy too long");
  `test_mw_2mhz` passes on the RTL of `05ad283`, where both harts share one pin register.
  The Microwire firmware lets hart 0 answer and hart 1 show the status on the same DO pin,
  and on int2 a pin is the wired AND of both harts, which is the likely cause (not
  traced further). They are left out of the campaign (a case that fails on the original
  kills every mutant); the firmware is outside this work.
- **The 24 seed-1 mutants whose lines int2 rewrote** were not carried over; the first
  campaign's verdicts for them stand for the old RTL only. The first campaign's scores
  themselves stay lower bounds for that RTL; the carried-over sample has exact values here.
- **Weak monitors.** 12 mutants (localparam values, assignments to part of a vector) have
  no monitor and count as infected in every case. The procedural monitor marks a statement
  that runs, not one that computes a different value, so it is conservative: it only
  sends more cases to shadows and real runs.
- **The shadow argument** rests on the facts listed for the first campaign (deterministic
  tests, every compared signal a function of flip-flops, tests reading only the pins and
  `u_core.slot`), checked again on int2 with one addition: `test_iss_diff` reads hart
  state and the host interface by name and writes the SRAM model directly, so shadows do
  not count there (the weak run and real runs do).
- **Formal check.** It proved 3 survivors equivalent (`pe_ffmem_002`, `pe_ffmem_009`,
  `s2_pe_usb_fs_061`); it cannot prove reset values masked by reachability, and it was not
  run for top-level survivors. The other equivalent survivors are classified by reading,
  a judgement whose reason is given per mutant.
- **RTL only**, as in the first campaign.

### Reproduce (second campaign)

The commands are in [tools/mutation/README.md](../tools/mutation/README.md#second-campaign-int2-rtl).

## Third campaign: the area-reduced RTL c74b3267

The third campaign runs on `src/` `c74b3267` (the area-reduced RTL with the declaration fix
of `a3aed55`, tree `d2b7a18`), 2026-11-19 08:37 to 2026-11-21 04:34, with the tools of
`ec7652a` (the mutation tools extended to the `int6` RTL: `` `elsif ``, `generate if`, the new
files, the modules with their own test bench, two SRAM sizes). It was run by a second
agent session; its records are in
[evidence/mutation_mut6_c74b3267](../evidence/mutation_mut6_c74b3267/RESULT.md) (the result
page there is in Korean; `report_final.md` and the tables below are the same numbers in
English).

**What it covers.** `c74b3267` is the RTL before the shift unit. `src/pe_pblock.v` and the lines
the shift unit added to `pe_core.v`, `pe_hostif.v` and `project.v` (the `src/` of this
tree, `333edc3a`) are not in the sample. Every other line of those files, and every other
file of `src/`, is the same in both trees.

**Sample.** Lines in three tiers: tier 1, the lines the area reduction and the declaration
fix changed (`834e279` to `c74b3267`), all 749 candidates; tier 2, lines changed since the
RTL of the previous mutation work (`422ec10`) outside tier 1 (the `int4` to `int6` blocks),
271 of 3,908; tier 3, the lines unchanged since `422ec10`, 106 of 2,438. 1,136 mutants:
1,126 scored and 10 controls (below).

**Cases.** 766 cases of the tree's cocotb modules (times from the regression of `1ace5f4`,
and the seven changed modules run again); 748 pass on the original and are used. The tree
has 807: the runner's test list (`list_tests` in `tools/mutation/mutrun.py`) missed every
test with a comment or a blank line between `@cocotb.test` and `async def`, 41 tests in 24
files, and all 41 pass in the regression of `1ace5f4` (3,925 s of simulation there), so 789
cases pass on the original and the campaign used 748 of them
([evidence/mut6_case_list_20261121](../evidence/mut6_case_list_20261121/counts.txt)). No stage
of the campaign ran the 41. The list was fixed after the campaign (`245a9d1`); the survivors
were run against them on 2026-11-21 and 22 (Recount, below). Left out of the 766: 3 gate-level cases (`test_sdf`), 13 skipped in that regression (SDF taps of
`test_dly`, the PDK variants of `test_mbist`, `test_usb_fs_fine_sdf`), and 2 that failed
when run alone (`test_mbist_chip.test_datasheet_rule_at_the_macros`,
`test_reset_release.test_staggered_release`; both depended on an earlier case of their
module and were made independent in `2b3c42c`).

### Results (third campaign)

| | mutants |
|---|---:|
| scored (controls left out) | 1,126 |
| invalid (do not compile) | 2 |
| killed | 877 (45 by timeout) |
| equivalent (8 proven formally, 3 by reading) | 11 |
| survived, every infected case run and passed ("gap") | 54 |
| survived, no case infected ("unreached") | 32 |
| survived, not decided: cases left unchecked | 150 |
| **raw score** = killed / (scored - invalid) | **78.0 %** |
| **adjusted score** = killed / (scored - invalid - equivalent) | **78.8 %** |

- **Both scores are lower bounds.** The 150 undecided mutants count as survivors; each has
  219 to 542 cases (median 507) neither run with it nor shown unable to fail by the weak
  run, about 6,166 hours of serial simulation in all, which were not run. A kill among them
  can only raise the scores.
- **"Unreached" and "gap" are relative to the 748 cases.** The 41 cases missing from the
  list (Cases, above) were run against no mutant, so a mutant classed unreached or gap may
  be infected, and killed, by one of them: the counts of survivors may be too high, and the
  877 killed and both scores stay lower bounds.
- **Not comparable with the two campaigns above.** Those checked every survivor against
  every case (scores exact but for one mutant); this one leaves 150 undecided, and its sample
  is weighted to the changed lines (tier 1 is all 749 candidates of those lines).
- By tier, adjusted: tier 1 75.0 %, tier 2 85.5 %, tier 3 88.3 %.
- **`pe_shm` is the lowest module: 39.9 %** (164 mutants, 65 killed, 98 survived: 31
  unreached, 12 gap, 55 undecided). The 31 unreached mutants sit in the write queue of the
  shared memory: none of the 748 cases stacks two or more words in the queue or merges a write into a
  queued word (lines 152 to 154, 255 to 259, 329 to 331), and none makes a hart load take
  its data from the queue (`x_fwd`, line 299). These are gaps of the tests.
- Other gaps by reading of `classes.json`: the preamble counters of `pe_eth_rx` and
  `pe_rmii` (the tests' preambles are much longer than the SFD threshold `ALT_MIN`), the
  pad byte of an odd-length USB packet and the start values of the USB SE0 counters, and
  the MBIST element order and background patterns, which a fault-free SRAM model cannot
  tell apart.
- Timeouts: the 45 kills by timeout (4 x baseline + 60 s) ran again at 20 x baseline +
  600 s: 41 failed, 4 still did not finish, none passed.
- Controls: 10 mutants of lines that the first two campaigns killed and that are unchanged
  in `c74b3267`, mapped to their new lines, run first with the same tools: 10 of 10 killed,
  and the 9 killing cases each pass alone on the original. Every killing case of the
  campaign (118) is one of the 748 cases that pass on the original.
- Weak-run check: for 92 pairs of a killed mutant and its killing case, the weak run marked
  the case infected in all 92; no case the weak run called uninfected killed its mutant.

#### By module (third campaign)

| | mutants | invalid | killed | (by timeout) | equivalent | gap | unreached | undecided | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_core | 187 | 0 | 170 | 16 | 0 | 1 | 0 | 16 | 90.9 % | 90.9 % |
| pe_shm | 164 | 1 | 65 | 1 | 0 | 12 | 31 | 55 | 39.9 % | 39.9 % |
| pe_hostif | 126 | 0 | 113 | 4 | 1 | 2 | 0 | 10 | 89.7 % | 90.4 % |
| pe_rmii | 107 | 0 | 77 | 0 | 0 | 13 | 0 | 17 | 72.0 % | 72.0 % |
| pe_usb_fs | 91 | 0 | 71 | 5 | 0 | 8 | 0 | 12 | 78.0 % | 78.0 % |
| pe_eth_rx | 83 | 0 | 64 | 4 | 4 | 10 | 0 | 5 | 77.1 % | 81.0 % |
| pe_spw | 76 | 0 | 61 | 0 | 0 | 2 | 0 | 13 | 80.3 % | 80.3 % |
| pe_fifo | 50 | 0 | 42 | 5 | 0 | 0 | 0 | 8 | 84.0 % | 84.0 % |
| pe_mbist | 50 | 0 | 41 | 1 | 0 | 4 | 0 | 5 | 82.0 % | 82.0 % |
| pe_rf | 37 | 0 | 37 | 5 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| project | 34 | 0 | 26 | 3 | 3 | 0 | 1 | 4 | 76.5 % | 83.9 % |
| pe_mbist_col | 23 | 0 | 22 | 0 | 0 | 1 | 0 | 0 | 95.7 % | 95.7 % |
| pe_dbg | 15 | 0 | 13 | 0 | 0 | 1 | 0 | 1 | 86.7 % | 86.7 % |
| pe_pel | 13 | 0 | 12 | 0 | 0 | 0 | 0 | 1 | 92.3 % | 92.3 % |
| pe_dly | 14 | 0 | 12 | 1 | 0 | 0 | 0 | 2 | 85.7 % | 85.7 % |
| pe_capture | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_tickgen | 9 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_eth_tx | 8 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_progmem | 6 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_hart_regs | 6 | 0 | 5 | 0 | 0 | 0 | 0 | 1 | 83.3 % | 83.3 % |
| pe_progmem1k | 4 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_sram512bm | 4 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_dly_chain | 3 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_dly_line | 3 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| pe_ffmem | 3 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0.0 % | - |
| **total** | 1126 | 2 | 877 | 45 | 11 | 54 | 32 | 150 | 78.0 % | 78.8 % |

#### By tier (third campaign)

| | mutants | invalid | killed | (by timeout) | equivalent | gap | unreached | undecided | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| tier 1 | 749 | 1 | 556 | 29 | 7 | 38 | 31 | 116 | 74.3 % | 75.0 % |
| tier 2 | 271 | 1 | 230 | 10 | 1 | 11 | 1 | 27 | 85.2 % | 85.5 % |
| tier 3 | 106 | 0 | 91 | 6 | 3 | 5 | 0 | 7 | 85.8 % | 88.3 % |
| **total** | 1126 | 2 | 877 | 45 | 11 | 54 | 32 | 150 | 78.0 % | 78.8 % |

### Tests for the gaps (third campaign)

Added on 2026-11-21 for the survivors of the classes above, each against a rule written in
the RTL header of its unit or in the documents, and each passing on the original
([evidence](../evidence/mut6_gap_tests_20261121)):

- `test/test_shm_unit.py` (`pe_shm` alone, `Makefile.shmunit`): a model of the 512 words
  checks every hart load and host read, the host's held read word, and every word at the
  end, while the harts hold the port and a receiver pushes into a few frame buffer words,
  so the write queue holds up to four words, two copies of one word, and is written into
  and read back by the harts and the host (`x_fwd`); 20,000 clocks of random traffic and
  three directed cases, among them the clock where a queue word that waited `QAGE` clocks
  and a read cache that lacked its word for `LAGE` clocks take the port.
- `test/test_eth_rx_unit.py` (`pe_eth_rx` alone, `Makefile.ethrxunit`; both removed from the RTL with the receiver): the count of
  alternating preamble bits after a break, after a glitch and after an arm in the middle
  of a preamble, at 15 and at 16 or 17 bits; a preamble of exactly 16 bits after an idle
  line of 0 to 31 clocks in both sample phases; the clock of `done` after the last middle
  edge (`END_GAP`).
- `test/test_rmii_unit.py` (`pe_rmii` alone, `Makefile.rmiiunit`; both removed from the RTL with the unit): 7 and 8 dibits of
  preamble after an arm, after a break and after an arm in a running preamble; the address
  filter with a frame for `mac`; frames of 61 to 66 bytes; `clear` in a frame and after it.
- Two cases of `test/test_mbist.py` on the fault model: a coupling fault seen only by the
  last read of the final element at the top word (its report after the sequencer wrapped),
  and a coupling fault between bits 3 and 7 of a word, which only the background 0x0F0F
  tells apart.

Each surviving mutant of those modules was then run against the new tests alone (the
whole module of `test_mbist` for the two MBIST files), on `src/` `333edc3a`, whose files
`pe_shm.v`, `pe_eth_rx.v`, `pe_rmii.v`, `pe_mbist.v` and `pe_mbist_col.v` are those of
`c74b3267`:

| module | survivors run | killed | still alive, all equivalent by reading |
|---|---:|---:|---:|
| `pe_shm` | 98 | 84 | 14 |
| `pe_eth_rx` | 15 | 9 | 6 |
| `pe_rmii` | 30 | 8 | 22 |
| `pe_mbist` | 9 | 7 | 2 |
| `pe_mbist_col` | 1 | 1 | 0 |
| **total** | **153** | **109** | **44** |

- `pe_shm`: all 31 unreached mutants and all 12 of the gap class are killed, and 41 of the
  55 undecided. The 14 left are reset values of the queue's word addresses (read only for
  a slot below the queue count, and each push writes its slot first), the hart's merge into
  the fourth slot (four queued words make the queue urgent, so the hart is never granted
  then) and the reset value of the read-ahead word (read only while its valid bit is set).
- The others left are reset values written again before they are read, counters that
  saturate at another value above every compare, the 10 Mbit/s RMII sample moved by one
  clock inside a dibit that the PHY holds for ten clocks, and count resets after a skipped
  frame, which the interframe gap or the end-of-frame gap makes again. The reason of each
  is in `mutants.tsv` of the evidence.
- These are kills by the new tests only. The scores of the campaign with them and with the 41
  missing cases are in the recount below.

### Recount (third campaign, 2026-11-22)

The scores above are the campaign as first counted. A second agent session counted it
again ([evidence/mutation_mut6_recount_20261121](../evidence/mutation_mut6_recount_20261121/MUT6_recount_v2.md),
whose pages are in Korean; `evidence/mutation_mut6_c74b3267` keeps the first count):

1. The 109 survivors that the tests for the gaps kill (above; that session ran them again on
   its branch, `3acc498`, 153 of 153 the same) count as killed.
2. The 41 cases missing from the campaign's list pass on the original (41 of 41). A weak run
   of the 127 survivors left on them infects 100 (all 99 undecided and 1 gap) in 4,009
   infected pairs; the 27 not infected (26 gap, 1 unreached) keep their class.
3. The infected pairs of the 38 of those cases that take 300 s or less, 3,712 pairs, ran with
   the mutant in place (3,668 runs, 79.1 CPU-h, a mutant stopped at its first failure): 3 more
   killed, `t2_pe_core_003`, `t2_pe_core_005` and `t2_project_015`, each by
   `test_iss_chip.test_iss_chip_isa3_tick`. Not run: the 291 infected pairs of the three
   cases over 300 s (`test_can_gen_limit`, `test_can_gen_rates`, `test_mdio_sta_speed`), 97
   mutants, 33.4 CPU-h.

| | first count | recount |
|---|---:|---:|
| killed | 877 | 989 |
| equivalent, proven formally | 8 | 8 |
| equivalent, by reading (`pe_ffmem`, no instance) | 3 | 3 |
| gap | 54 | 26 |
| unreached | 32 | 1 |
| undecided | 150 | 97 |
| raw score, killed / 1,124 | 78.0 % | 88.0 % |
| adjusted score, killed / 1,113 | 78.8 % | 88.9 % |

- **Both scores are still lower bounds.** The 97 undecided mutants count as survivors: the
  cases of the 748 that their first count left unchecked are still unchecked, and so are the
  291 pairs above.
- The 109 kills of step 1 are kills by the new tests run alone, not by a run of the whole
  suite with them in it.
- `pe_shm` goes from 39.9 % to 91.4 % (149 of 163 killed); the lowest module is now
  `pe_usb_fs`, 78.0 %, unchanged.

#### By module (recount; first count -> recount where they differ)

| | mutants | invalid | killed | equivalent (formal) | equivalent (reading) | gap | unreached | undecided | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pe_core` | 187 | 0 | 170 -> 172 | 0 | 0 | 1 -> 0 | 0 | 16 -> 15 | 90.9 % -> 92.0 % | 90.9 % -> 92.0 % |
| `pe_shm` | 164 | 1 | 65 -> 149 | 0 | 0 | 12 -> 0 | 31 -> 0 | 55 -> 14 | 39.9 % -> 91.4 % | 39.9 % -> 91.4 % |
| `pe_hostif` | 126 | 0 | 113 | 1 | 0 | 2 | 0 | 10 | 89.7 % | 90.4 % |
| `pe_rmii` | 107 | 0 | 77 -> 85 | 0 | 0 | 13 -> 7 | 0 | 17 -> 15 | 72.0 % -> 79.4 % | 72.0 % -> 79.4 % |
| `pe_usb_fs` | 91 | 0 | 71 | 0 | 0 | 8 | 0 | 12 | 78.0 % | 78.0 % |
| `pe_eth_rx` | 83 | 0 | 64 -> 73 | 4 | 0 | 10 -> 5 | 0 | 5 -> 1 | 77.1 % -> 88.0 % | 81.0 % -> 92.4 % |
| `pe_spw` | 76 | 0 | 61 | 0 | 0 | 2 | 0 | 13 | 80.3 % | 80.3 % |
| `pe_fifo` | 50 | 0 | 42 | 0 | 0 | 0 | 0 | 8 | 84.0 % | 84.0 % |
| `pe_mbist` | 50 | 0 | 41 -> 48 | 0 | 0 | 4 -> 1 | 0 | 5 -> 1 | 82.0 % -> 96.0 % | 82.0 % -> 96.0 % |
| `pe_rf` | 37 | 0 | 37 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `project` | 34 | 0 | 26 -> 27 | 3 | 0 | 0 | 1 | 4 -> 3 | 76.5 % -> 79.4 % | 83.9 % -> 87.1 % |
| `pe_mbist_col` | 23 | 0 | 22 -> 23 | 0 | 0 | 1 -> 0 | 0 | 0 | 95.7 % -> 100.0 % | 95.7 % -> 100.0 % |
| `pe_dbg` | 15 | 0 | 13 | 0 | 0 | 1 | 0 | 1 | 86.7 % | 86.7 % |
| `pe_dly` | 14 | 0 | 12 | 0 | 0 | 0 | 0 | 2 | 85.7 % | 85.7 % |
| `pe_pel` | 13 | 0 | 12 | 0 | 0 | 0 | 0 | 1 | 92.3 % | 92.3 % |
| `pe_capture` | 10 | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_tickgen` | 9 | 0 | 9 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_eth_tx` | 8 | 0 | 8 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_progmem` | 6 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_hart_regs` | 6 | 0 | 5 | 0 | 0 | 0 | 0 | 1 | 83.3 % | 83.3 % |
| `pe_progmem1k` | 4 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_sram512bm` | 4 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_dly_chain` | 3 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_dly_line` | 3 | 0 | 3 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_ffmem` | 3 | 0 | 0 | 0 | 3 | 0 | 0 | 0 | 0.0 % | - |
| **total** | 1126 | 2 | 877 -> 989 | 8 | 3 | 54 -> 26 | 32 -> 1 | 150 -> 97 | 78.0 % -> 88.0 % | 78.8 % -> 88.9 % |

### Tool gaps (third campaign)

Found on the way and not fixed in this campaign:

- `mutequiv.py`: the constant input pins of the SRAM macros are not outputs of the
  comparison ([closed on 2026-12-27](#wrong-labels-fifth-campaign)), so three constant mutants of the BIST tie-offs came out "equivalent"; all
  three were killed by `test_mbist_chip`, and they count as killed. Two other mutants stop
  Yosys ("Async reset yields non-constant value" on a memory array); both were judged by
  simulation.
- `mutshadow.py`: its file list is that of `int2` (12 files) and lacks `pe_shm`, `pe_rmii`,
  `pe_spw`, `pe_mbist`, `pe_mbist_col`, `pe_dly`, `pe_dbg`, `pe_tickgen`, `pe_rf` and
  `pe_progmem1k`; `vparse.py` cannot read `pe_dly.v` (an `initial` block at line 72); its
  SRAM and chip state are those of the old chip. Shadows ran only for 22 surviving
  non-reset mutants of modules it supports; weak runs and real runs did the rest.
- `mutrun.py` weak run: a mutant inside a `generate` loop of `pe_dly.v` does not compile
  with the infection monitor, and the 5 `localparam` mutants have no monitor (every case
  counts as infected; 3 of them are among the undecided). `mutreport.py` lists only the old
  modules in its tables; `final_tables.py` of the evidence sets the list while it runs.

Found after the campaign and fixed: the pattern of `list_tests` in `mutrun.py` missed every
test with a comment or a blank line between its decorator and its `def`, 41 passing cases of
this campaign (Cases, above). `245a9d1` fixed the pattern, and `list_tests` now stops when
the tests it finds in a file are fewer than its `@cocotb.test` decorators; the docs workflow
runs `mutrun.py list` for that check. The two campaigns above are not affected: the pattern
of each one's `mutrun.py`, applied to the test files of its tool and document commits, finds
one test for every decorator (144 and 152 in the first, 381 and 386 in the second;
[campaigns.txt](../evidence/mut6_case_list_20261121/campaigns.txt)). Tests added to their
case lists during a campaign were not counted this way.

The commands are in the evidence folder (`RESULT.md` section 9 and the scripts beside it);
the records (`records.jsonl.xz`), the sample (`mutants.json`) and the open cases of each
survivor (`open_cases.json.xz`) are there too.

## Fourth campaign: the shift unit, src 333edc3a (MUT6-SU)

The fourth campaign runs on `src/` `333edc3a` (the RTL with the shift unit, before v1),
2026-11-21 04:53 to 23:11, with the tools of the third campaign, the fixed test list of
`245a9d1`, and two changes: `3ec393d` (the tools read `src/pe_pblock.v` and its own bench,
`test_su` and the lockstep `test_su_model`) and `a91477b` (the formal check reads
`pe_pblock.v`). It was run by a second agent session; its records are in
[evidence/mutation_mut6su_333edc3a](../evidence/mutation_mut6su_333edc3a/RESULT.md) (the
result page there is in Korean; `final_tables.md` holds the scores of record, and
`report_final.md` counts the 19 controls as pending mutants of `pe_pblock`). Its scores are not
added to those of the third campaign.

**What it covers.** Every mutation candidate of `pe_pblock.v` (799 lines), 1,508 mutants
(tier s1), and every candidate of the lines of `pe_core.v`, `pe_hostif.v` and `project.v`
changed from `c74b3267` (the third campaign) to `333edc3a`, 67 mutants (tier s2): no
sampling. Those four files are all that differ between the two `src/` trees, so the third
campaign and this one sample every file of `src/` between them, with different sampling and
different case lists. 19 controls, the weakened copies of `test/controls_su.sh` written as
mutants, ran first in a separate work folder: 19 of 19 killed, each by a case of
`test_su:unit`.

**Cases.** 841 cases of the tree's cocotb modules with the fixed test list; 825 pass on the
original (55.1 h serial) and are used, among them every case of `test_su`, `test_su_model`
and `test_su_chip`. Left out: 16 that end without a pass on the RTL (the SDF cases of
`test_dly`, `test_sdf` and `test_usb_fs_fine_sdf`, which need a netlist, and the cases of
`test_mbist` that the other SRAM model of their variant skips). The controls ran against the baseline made before the list fix, 782
passing cases.

### Results (fourth campaign)

| | mutants |
|---|---:|
| scored (the 19 controls left out) | 1,575 |
| invalid (do not compile) | 7 |
| killed | 1,430 (271 by timeout) |
| equivalent (45 proven formally, 0 by reading) | 45 |
| survived, every infected case run and passed ("gap") | 1 |
| survived, no case infected ("unreached") | 4 |
| survived, not decided: infected cases over 10 s not run | 88 |
| **raw score**, killed / (scored - invalid) | **91.2 %** |
| **adjusted score**, killed / (scored - invalid - equivalent) | **93.9 %** |

- **Both scores are lower bounds.** The 88 undecided mutants (84 of `pe_pblock`, 3 of `project`,
  1 of `pe_hostif`) count as survivors. The weak run marks 711 to 805 of the 825 cases
  infected for each of them: the state of the shift unit moves in most chip tests. Each was
  run against its infected cases of 10 s or less: 10,005 runs, 9.7 CPU-h, all passed. The
  cases left are 53.8 to 54.8 h per mutant, 4,818 CPU-h in all (190 CPU-h for those of 60 s
  or less), and were not run.
- `pe_pblock` 1,508 mutants: raw 91.1 %, adjusted 93.9 %. `pe_core` 46 of 46 killed; `project`
  9 of 12 (3 undecided, whose formal check left 163 cells unproven); `pe_hostif` 8 of 9 (1
  undecided).
- Equivalent: all 45 proven by Yosys (`equiv_*`), none classified by reading; read against
  the source afterwards, each is a real equivalence. Defaults of line 398 that the loop after
  them writes again, deletions in the `case` of lines 403 to 405 in branches that do not use
  the value or whose value is left from the iteration before, `+` to `-` on one-bit pointers
  (lines 513, 515, 533, 535), and 6 mutants of the `ulen` expression (line 276). `ulen` goes
  only to the output `dbg_ulen` (lines 71 and 773 of `pe_pblock.v`), which no module of `src/` and
  no test reads; the formal properties of the unit (`formal/pe_su_props.sv`) connect it and
  assert on it, but the mutation tools' formal check compares the chip. The RTL is not changed.
- Unreached: `s1_pe_su_1008`, `1187`, `1258` (line 283, the saturation value 15 of the count
  of equal bits `run`): no case makes the count reach 15. `s1_pe_su_1311` (line 284, `run != 0`
  to `run != 15` in the `S_EQ` rule): no case infected; not read further.
- Gap: `s1_pe_su_793` (line 623, the reload of the unit timer, `divi == 0` to `divi == 255`):
  all 21 infected cases run with it and passed; no case checks the unit length at a divider of
  255 or 0.
- Timeouts: the 271 kills by timeout ran again at 20 x baseline + 600 s: all 271 still
  failed.
- Weak-run check: for 85 pairs of a killed mutant and its killing case (87 mutants of all four
  modules, 27 cases), the weak run marked the case infected in all 85.
- **Not comparable with the campaigns above.** The sample is every candidate of the changed
  files, not a weighted sample; the case list has no missing tests.

#### By module (fourth campaign)

| | mutants | invalid | killed | (by timeout) | equivalent | gap | unreached | undecided | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pe_pblock` | 1508 | 7 | 1367 | 270 | 45 | 1 | 4 | 84 | 91.1 % | 93.9 % |
| `pe_core` | 46 | 0 | 46 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `project` | 12 | 0 | 9 | 1 | 0 | 0 | 0 | 3 | 75.0 % | 75.0 % |
| `pe_hostif` | 9 | 0 | 8 | 0 | 0 | 0 | 0 | 1 | 88.9 % | 88.9 % |
| **total** | 1575 | 7 | 1430 | 271 | 45 | 1 | 4 | 88 | 91.2 % | 93.9 % |

#### By tier (fourth campaign)

| | mutants | invalid | killed | (by timeout) | equivalent | gap | unreached | undecided | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| s1 (`pe_pblock.v`) | 1508 | 7 | 1367 | 270 | 45 | 1 | 4 | 84 | 91.1 % | 93.9 % |
| s2 (changed lines of the other three files) | 67 | 0 | 63 | 1 | 0 | 0 | 0 | 4 | 94.0 % | 94.0 % |
| **total** | 1575 | 7 | 1430 | 271 | 45 | 1 | 4 | 88 | 91.2 % | 93.9 % |

The evidence folder holds the records (`data/records.jsonl.xz`, and those of the controls),
the sample (`data/mutants.json`), the baseline, the open cases of each survivor
(`data/open_cases.json.xz`), the logs of every mutant run and the scripts; unpacked as its
README says, they give `final_tables.md` and `report_final.md` byte for byte.

## Fifth campaign (v4): src 8c316b21

The fifth campaign runs on `src/` `8c316b21`, measured on commit `042dc351`, 2026-12-24 13:49 to 2026-12-27 00:22,
with the tools of the fourth campaign changed for this RTL (the generator reads `pe_pulse.v`,
`pe_frule.v`, `pe_sym.v` and the values of `` `define ``; the case list knows the runs with a
bench of their own) and registered before the run; its records are in
[evidence/mutation_v4_042dc351_20261227](../evidence/mutation_v4_042dc351_20261227/README.md) (the registration there is in Korean;
`final_tables.md` holds the scores of record). It was measured on `042dc351`, not on this tree:
`src/` and `macro/` are the same trees as this tree's. Since that commit the tests gained six test
files (`test_clkfollow.py`, `test_i2c_pelwin.py`, `test_usb_fs_pb_reenum.py`,
`test_su_rxn_tail_reg.py`, `test_su_rxs_end_e2.py`, `test_pel_step.py`) with their helpers and one
test in `test_mbus.py` (`test_mbus_300_ack`); `test.py` now starts one clock generator per clock,
`test_pdm.py` asks for 2.4 MHz where it asked for 1.536 MHz, and the control scripts count a run
stopped by its time limit as no verdict. The campaign used the tests and control scripts of
`042dc351` and ran none of the new tests. Its scores are not added to those of the earlier
campaigns.

**What it covers.** A sample, not every candidate: 1,652 of the 10,980 candidates of
`src/`, drawn with seed 7 under a cap per module (`run/mut_tools/caps_v4.txt`; `pe_pblock` 600 of
4,559). The total therefore depends on the caps: compare modules, not the total, with the fourth
campaign. 56 controls, the weakened copies of `test/controls_su.sh` written as mutants, ran first
in a separate work folder: all 56 were caught, two of them in a second step. In the runner's order 54 were killed by a failing case, and two (`c_su_stb_short`, `c_su_tbl_divi2_two_segments`) ended at the wall-clock limit of another case, which the registration does not count, so the gate failed at first. An addendum, written after a trial of the gate had shown this effect and before the registered run reached the gate, says what then decides: the test named for the control, run alone. Both failed it as they should.

**Cases.** 1,373 cases that pass on the original are used. Not run: the 36 cases that
test functions generate (`test_su_lmod` 15, `test_cbm_iec_edge` 11, `test_amiga_kbd_edge` 8,
`test_eth_pb` 2), which the tools do not read as tests, and `test_cbm_iec_edge_debug`, which is
not a test.

### Results (fifth campaign)

| | mutants |
|---|---:|
| scored (the 56 controls left out) | 1,652 |
| invalid (do not compile) | 2 |
| killed | 1,363 (48 by timeout) |
| equivalent (proven formally in every configuration the chip uses, 0 by reading) | 19 |
| survived, every infected case run and passed ("gap") | 5 |
| survived, no case infected ("unreached") | 11 |
| survived, not decided: infected cases not run | 252 |
| **raw score**, killed / (scored - invalid) | **82.6 %** |
| **adjusted score**, killed / (scored - invalid - equivalent) | **83.6 %** |

- **Both scores are lower bounds.** The 252 undecided mutants count as survivors.
  Each passed between 107 and 385 cases (median 356). By the weak run, between 1 and 1,266 more cases (median 951) could still catch it. They were not run, because together they would take about 32,600 hours of simulation, one after another. A kill among them can only raise the scores.
- Without the 5 mutants of `pe_ffmem`, which no module instantiates in this tree:
  raw 82.9 %, adjusted 83.8 %.
- Without the eight mutants whose results were seen before the registration (`pe_frule_000`,
  `002`, `034`, `077`, `pe_dly_chain_000`, `001`, `pe_pblock_588`, `pe_mbist_col_005`): raw
  82.5 %, adjusted 83.5 %.
- Equivalent: proven by Yosys (`equiv_*`); a module the chip instantiates in two configurations
  (`pe_pblock`, `pe_mbist_col`) counts only when both are proven. Formal checks ended by an
  error of Yosys, counted as not proven: 6 (`pe_ffmem_004`, `project_001`, `project_003`, `project_029`, `project_039`, `project_084`).
- Timeouts and errors: kills by an error of the case 3; timeout and error kills that
  passed when run again 2 (counted as undecided).
- First stage (`PREREG_mut_v4_ADD3`): the first merge of the pool's results was refused, and the 22 mutants whose killing case had ended at the wall-clock limit on the slowest PC were run again from the start on other PCs: 15 not caught, 4 caught by a timeout, 3 caught by a failure. The first result, the refusal and the rows run again are in the evidence folder (`pool_first/`, `pool_redo_a/`, `pool_redo_b/`).
- Weak-run check: every killed mutant should be infected in the case that killed it. The first check found one of 435 pairs where it was not: `pe_core_140`, which moves the connection of an instance's output port. The monitor had compared the two nets on the original design, but such a mutant moves the driver, not a value. The sample has six mutants of this kind. An addendum written before anything ran again (`PREREG_mut_v4_ADD7`) counts them as infected in every case. The only one that had survived without a proof, `project_039`, then ran the 60 short cases that it had been spared and passed them. After that all 430 pairs agree, and the scores are those of the first report (`first_report/`). Killing cases 211; not passing on the original in
  the weak run: none.
- Hosts: the weak run's cases ran on linux-mini 1,011, taehyun 181, fpga-work 172, window-mini 147 (`weak_case_hosts.tsv`); the mutants of the cheap stage that ran on seats of several PCs: taehyun 120, window-mini 86, linux-mini 70, fpga-work 13 (`mutant_stage_hosts.tsv`); the mutants of the first stage that ran on seats of several PCs: fpga-work 317, linux-mini 224, window-mini 87, taehyun 82 (`mutant_stage_hosts.tsv`); every call and move of the main run is in `stage_hosts.tsv`. Kills by a timeout of the killing case, per stage and PC (`timeouts_per_pc.tsv`; in brackets those that passed the recheck at 20 x baseline + 600 s and so count as undecided): quick on linux-mini|fpga-work 29 (0); first on local 14 (1); first on taehyun 3 (0); first on window-mini 2 (0); cheap on fpga-work 2 (1).
- **Not comparable with the campaigns above.** A capped sample of every file of `src/`, not
  every candidate of the changed files.

#### By module (fifth campaign)

| | mutants | invalid | killed | (by timeout) | equivalent | gap | unreached | undecided | raw score | adjusted score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pe_pblock` | 600 | 1 | 524 | 19 | 5 | 1 | 3 | 66 | 87.5 % | 88.2 % |
| `pe_core` | 150 | 0 | 121 | 12 | 1 | 1 | 0 | 27 | 80.7 % | 81.2 % |
| `pe_sym` | 150 | 0 | 132 | 0 | 4 | 2 | 1 | 11 | 88.0 % | 90.4 % |
| `pe_hostif` | 130 | 0 | 102 | 4 | 0 | 0 | 0 | 28 | 78.5 % | 78.5 % |
| `project` | 100 | 0 | 45 | 2 | 4 | 0 | 3 | 48 | 45.0 % | 46.9 % |
| `pe_frule` | 80 | 0 | 69 | 0 | 0 | 0 | 0 | 11 | 86.2 % | 86.2 % |
| `pe_shm` | 80 | 0 | 68 | 0 | 0 | 0 | 0 | 12 | 85.0 % | 85.0 % |
| `pe_mbist` | 50 | 0 | 43 | 7 | 0 | 0 | 0 | 7 | 86.0 % | 86.0 % |
| `pe_dly` | 40 | 0 | 25 | 0 | 2 | 0 | 0 | 13 | 62.5 % | 65.8 % |
| `pe_pel` | 40 | 0 | 34 | 0 | 0 | 0 | 0 | 6 | 85.0 % | 85.0 % |
| `pe_pulse` | 40 | 0 | 36 | 0 | 0 | 1 | 0 | 3 | 90.0 % | 90.0 % |
| `pe_capture` | 30 | 0 | 25 | 0 | 0 | 0 | 0 | 5 | 83.3 % | 83.3 % |
| `pe_dbg` | 30 | 0 | 25 | 1 | 0 | 0 | 0 | 5 | 83.3 % | 83.3 % |
| `pe_mbist_col` | 30 | 0 | 28 | 0 | 0 | 0 | 0 | 2 | 93.3 % | 93.3 % |
| `pe_tickgen` | 20 | 0 | 18 | 0 | 0 | 0 | 0 | 2 | 90.0 % | 90.0 % |
| `pe_fifo` | 15 | 0 | 13 | 2 | 0 | 0 | 0 | 2 | 86.7 % | 86.7 % |
| `pe_hart_regs` | 15 | 0 | 13 | 1 | 0 | 0 | 0 | 2 | 86.7 % | 86.7 % |
| `pe_pad` | 15 | 0 | 14 | 0 | 0 | 0 | 0 | 1 | 93.3 % | 93.3 % |
| `pe_rf` | 10 | 0 | 9 | 0 | 0 | 0 | 0 | 1 | 90.0 % | 90.0 % |
| `pe_dly_line` | 5 | 0 | 4 | 0 | 1 | 0 | 0 | 0 | 80.0 % | 100.0 % |
| `pe_ffmem` | 5 | 0 | 0 | 0 | 1 | 0 | 4 | 0 | 0.0 % | 0.0 % |
| `pe_progmem1k` | 5 | 0 | 5 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_progmem` | 5 | 0 | 4 | 0 | 1 | 0 | 0 | 0 | 80.0 % | 100.0 % |
| `pe_sram512bm` | 4 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| `pe_dly_chain` | 3 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| **total** | 1652 | 2 | 1363 | 48 | 19 | 5 | 11 | 252 | 82.6 % | 83.6 % |
| **total without `pe_ffmem`** | 1647 | 2 | 1363 | 48 | 18 | 5 | 7 | 252 | 82.9 % | 83.8 % |

The evidence folder holds the records (`data/records.jsonl.xz`, and those of the controls), the
sample (`data/mutants.json`), the baseline, the logs of the stages and of the mutant runs, the
weak run's case table with the PC that ran each case (`weak_case_hosts.tsv`) and the scripts;
unpacked as its README says, they give `final_tables.md` and `report_final.md`.

### Wrong labels (fifth campaign)

The registered run counted 19 mutants as equivalent, each by the formal check `mutequiv.py`. On 2026-12-27 a new test, written for other mutants, failed on one of the 19. So we checked all of them again with a second tool, and three labels were wrong:

| Mutant | What the change does | Why the check had missed it | The test that fails on it |
|---|---|---|---|
| `pe_progmem_001` | in a program memory, the self-test never writes one of the 16 bits | the check compared only the memory pins that a wire drives, and this pin is tied to a constant. We knew this gap from the [third campaign](#tool-gaps-third-campaign) and had not closed it | `test_mbist_chip.test_all_macros_pass` |
| `pe_dly_000` | the fine edges of a Protocol Block are off when a program turns them on, and the other way round | the check took each tap of a delay line for a plain wire. Then the lines never calibrate, and all of them stay off in both versions | `test_su_chip.test_su_chip_fine_edges` |
| `pe_dly_003` | with fine edges, the delay line of P1 is turned on by its own setting instead of that of P0 | the same | `test_usb_pb_fw.test_pbfw_tx_pb` |

All three tests are part of the campaign, but none had run on its mutant. After 137 to 333 other tests had passed, the check called the mutant equivalent, and no more tests ran.

The second tool, [`seq_equiv.py`](../evidence/mutation_equiv_recheck_20261227/seq_equiv.py), starts at the reset and follows any number of clocks. It proves the other 16 equivalent. The [corrected check](../tools/mutation/mutequiv.py) finds the three differences too. So the adjusted score is 83.4 %, not 83.6 %, and 271 mutants were not caught in the registered run, not 268. The raw score, 82.6 %, stays. The tables above keep the registered counts ([evidence](../evidence/mutation_equiv_recheck_20261227/summary.md)).

The scores of the four earlier campaigns do not change. Where they have a label of this kind, it is right, or a test had caught the mutant anyway ([list](../evidence/mutation_equiv_recheck_20261227/earlier_campaigns.tsv)).

### The 16 survivors with no case left to run (fifth campaign)

In the results above, 16 mutants have survived although there was no case left to run on them. Five had passed every case in which their change alters a signal ("gap"). For the other eleven no case alters one ("unreached"). On 2026-12-27 we took them one by one. Either the change cannot show at the pins of the chip, and we give the reason, or a new test passes on `src/` and fails on the mutant. The scores above stay as they are: they belong to the registered run, and the new tests are not in it.

| Mutants | What the change breaks | Result |
|---|---|---|
| `pe_ffmem_000`, `_001`, `_002`, `_004` | a memory built of flip-flops | not in the chip: no module below the top level is a `pe_ffmem` |
| `pe_sym_085` | an output of the symbol layer that says "this was a fill symbol" | no effect: the output is not connected. With and without the change, the netlist of the chip is the same once the logic that drives nothing is removed |
| `pe_sym_002` | a mark kept for the symbol on the line, after that symbol has ended | no effect, proven: the mark is read only while a symbol is on the line |
| `pe_pulse_004` | the mark "a pulse is running", after a frame has ended the pulse | no effect, proven: the mark is read only while the pulse counter is above zero |
| `pe_core_137` | which hart's enable bit an open-drain launch changes | caught by `test_launch_enable_each_hart` |
| `project_031` | which hart of core 0 a launch belongs to | caught by the same test and by `test_launch_output_each_hart` |
| `project_006`, `project_081` | pin changes of core 1's Protocol Block on the falling clock edge | caught by `test_core1_half_clock_edges` |
| `pe_pblock_366`, `pe_pblock_468` | reading an inverted line in the `EDGE` modes | caught by `test_edge_inv_manchester`, `_nrz` and `_interval_sum` |
| `pe_pblock_432` | which setting switches on the CRC check of received frames in line mode | caught by `test_linemode_rx_crc_init0` |
| `pe_pblock_550` | the length of the second tail entry in line mode, above 16 units | caught by `test_linemode_tail_units` |
| `pe_sym_098` | the rank of the third symbol class | caught by `test_sym_class_ranks` |

So four of the 16 are in a module that the chip does not use, three change nothing, and nine are caught by nine new tests in five files. The tests use only the pins and the host link. All nine pass on `src/` in Icarus Verilog and in Verilator; the mutants ran in Icarus Verilog. The two proofs (Yosys, k-induction) hold for any inputs after a reset. The same tool finds a difference when we plant a fault that matters.

This work also turned up a defect. One more test, written next to `pe_core_137`, moves a pin write across the moment of an open-drain launch. It failed on the unchanged circuit: [erratum 1](errata.md#1-a-h-pin-write-can-undo-an-open-drain-launch).

The 252 undecided survivors are in the [next section](#the-252-undecided-survivors-fifth-campaign). Not done here: the new tests on the other mutants of the campaign, and any run on the gate netlist or on the FPGA. Tests, logs, proofs and the script that repeats all of it (`run_survivors.sh`, about two minutes on three processor cores) are in the [evidence folder](../evidence/mutation_survivors_8c316b21_20261227).

### The 252 undecided survivors (fifth campaign)

When the registered run stopped, 252 mutants had survived the tests that had run on them, 107 to 385 of 1,373. On 2026-12-27 we gave each of them a result, by written and time-stamped rules:

| Result | Mutants | How |
|---|---:|---|
| caught | 188 | 26 by tests that we already had, 162 by new tests; each test passes on `src/` and fails on its mutant |
| no effect, proven | 56 | equivalence proofs on the whole chip |
| open | 8 | a new test shows the difference at the pins, but no document says which behavior is right |

"No effect, proven" means: from the first rising clock edge with the reset on, no input sequence makes a pin of the changed RTL differ from the original. The eight open ones change only something that no document of ours promises, for example where hart 1 starts if the host has not sent START1 since power-on. Nobody has written down which value is right, so we do not count them as caught.

The whole campaign: 1,363 caught in the registered run + 29 found later to be caught by tests that we already had + 171 caught later by new tests + 75 proven to have no effect + 4 in a module that the chip does not use + 8 open = 1,650 mutants. The table above has only the 252; the other counts come from the two sections before it: 29 = 26 + the 3 [wrong labels](#wrong-labels-fifth-campaign), 171 = 162 + 9 of the [16 with no case left](#the-16-survivors-with-no-case-left-to-run-fifth-campaign), 75 = 56 + 16 right labels + 3 of those 16. The registered score, 82.6 %, stays as it was published.

A proof tool must not say "no effect" of a mutant that does show at a pin. We tried ours on 56 controls, and it said so of none. On two it stopped with an error and gave no answer (in one it found no partner for a register of the mutant, in the other Yosys refuses a reset value that is not constant); these count as neither. In a first round it had said it of one control, `project_000`. We counted nothing of that round, looked for the cause, chose the controls again by a written rule, and ran its 35 proofs again from the start. The tool had been right: a test catches `project_000` by reading a register inside the chip, but no pin shows the change. The other 21 mutants had their result from two simpler tools. One of these was wrong on a control, because it does not understand the delay lines. So the main tool has proven these 21 too.

"Caught" means that one test fails. Of the 1,363, the first test to fail was a test of one module alone for 841, a test that sees only the pins of the chip for 359, and a test that also reads signals inside the chip for 163. Of the 188 caught here, 187 change a pin of the chip for the same inputs; for one, which removes a reset value, the simulation shows an unknown value at a pin. The 162 were caught by tests of something that the tests which had run on them did not look at:

| What the new test looks at | Mutants | Example of a change |
|---|---:|---|
| what must not happen | 42 | the host asks for one frame, and the chip sends it again and again (`pe_hostif_061`) |
| a function that those tests had not used | 40 | with the high bit first, a frame from the buffer goes out as zeros (`pe_pblock_204`) |
| what a reset leaves behind | 26 | "FIFO full" stays set over a soft reset (`pe_fifo_013`) |
| large values, and the ends of a range | 26 | the chip reports a wrong length for a frame of 400 bytes (`pe_hostif_057`) |
| the same function on the other core or hart | 15 | core 1 reads the period of the edge launcher in place of its delay line registers (`project_083`) |
| the exact clock | 13 | the first period of a timer is one tick short (`pe_core_006`) |

This work also found the third defect of the circuit ([erratum 3](errata.md#3-after-a-very-short-select-pulse-one-bit-can-be-wrong)). One sentence in our rules was wrong at first: that the netlist has no open value (`x`). It has 34, and a second proof shows that none of them reaches a pin. The new tests were written with these mutants in view, so the numbers say little about other faults, and an old test that has not run may catch some of the 162 too. Not done: the gate netlist, the FPGA, and the new tests on the campaign's other mutants. Rules, tests, logs and proofs: [evidence](../evidence/mutation_open252_8c316b21_20261227/summary.md).
